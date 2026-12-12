"""Loja do dia do VALORANT (só leitura).

⚠️ Não oficial: a loja vem de uma API interna dos servidores do VALORANT, mapeada pela
comunidade (valapidocs.techchrism.me). Quando a Riot mudar algo, o conserto fica todo aqui.

Fluxo:
  Riot Client (127.0.0.1) -> tokens da conta logada (riotclient.py)
  valorant-api.com        -> versão do cliente (header obrigatório) e nome/imagem das skins
  pd.{shard}.a.pvp.net    -> POST /store/v3/storefront/{puuid}

Também lê a loja noturna (BonusStore), que vem na mesma resposta quando está aberta.
Os tokens nunca saem do PC. Para o celular (e a nuvem) vão só nomes, preços e imagens.
A loja fica salva em %APPDATA%\\PocketClient\\valorant-store.json para aparecer mesmo com o
Riot Client fechado, até o reset do dia.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import aiohttp

from . import riotclient
from .config import app_dir
from .state import BridgeState

log = logging.getLogger(__name__)

VP = "85ad13f7-3d1b-5128-9eb2-7cd8ee0b5741"  # id da moeda VALORANT Points
VERSION_URL = "https://valorant-api.com/v1/version"
SKIN_URL = "https://valorant-api.com/v1/weapons/skinlevels/{uuid}?language=pt-BR"
STORE_URL = "https://pd.{shard}.a.pvp.net/store/v3/storefront/{puuid}"
# Blob fixo que o próprio jogo manda; o servidor exige o header, não confere o conteúdo.
PLATFORM = base64.b64encode(json.dumps({
    "platformType": "PC", "platformOS": "Windows",
    "platformOSVersion": "10.0.19042.1.256.64bit", "platformChipset": "Unknown",
}).encode()).decode()

# Região da conta (Riot Client) -> shard dos servidores do VALORANT.
SHARD_BY_REGION = {
    "na": "na", "br": "na", "la": "na", "pbe": "na",
    "eu": "eu", "tr": "eu", "ru": "eu", "me": "eu",
    "kr": "kr",
    "jp": "ap", "oc": "ap", "sg": "ap", "ph": "ap", "th": "ap", "tw": "ap", "vn": "ap", "ap": "ap",
}

HTTP_TIMEOUT = aiohttp.ClientTimeout(total=15)
CACHE_VERSION = 2  # 2: inclui a loja noturna


class StoreError(Exception):
    pass


# --------------------------------------------------------------------------- funções puras

def shard_for_region(region: str | None) -> str | None:
    """'BR1' -> 'na', 'EUW1' -> 'eu', 'KR' -> 'kr'."""
    if not region:
        return None
    prefix = re.match(r"[a-z]+", region.lower())
    if not prefix:
        return None
    p = prefix.group(0)
    return SHARD_BY_REGION.get(p) or SHARD_BY_REGION.get(p[:2])


def shard_from_log(text: str) -> str | None:
    """Último shard usado pelo jogo, pelo ShooterGame.log."""
    found = re.findall(r"https://pd\.([a-z]+)\.a\.pvp\.net", text)
    return found[-1] if found else None


def version_from_log(text: str) -> str | None:
    found = re.findall(r"CI server version: (\S+)", text)
    return found[-1] if found else None


def parse_storefront(data: dict[str, Any]) -> tuple[list[tuple[str, int]], int]:
    """Resposta do storefront -> ([(uuid da skin, preço em VP)], segundos até o reset)."""
    panel = data.get("SkinsPanelLayout") or {}
    remaining = int(panel.get("SingleItemOffersRemainingDurationInSeconds") or 0)
    offers = panel.get("SingleItemStoreOffers")
    items: list[tuple[str, int]] = []
    if offers:
        for o in offers:
            rewards = o.get("Rewards") or [{}]
            uuid = rewards[0].get("ItemID") or o.get("OfferID")
            if uuid:
                items.append((uuid, int((o.get("Cost") or {}).get(VP) or 0)))
    else:  # formato antigo: só a lista de ids, sem preço
        items = [(u, 0) for u in panel.get("SingleItemOffers") or []]
    if not items:
        raise StoreError("loja sem itens (formato mudou?)")
    return items, remaining


def parse_night_market(data: dict[str, Any]) -> tuple[list[dict[str, Any]], int] | None:
    """Loja noturna (BonusStore) -> ([ofertas], segundos até acabar), ou None se fechada."""
    bonus = data.get("BonusStore") or {}
    offers = bonus.get("BonusStoreOffers") or []
    remaining = int(bonus.get("BonusStoreRemainingDurationInSeconds") or 0)
    if not offers or remaining <= 0:
        return None
    items = []
    for o in offers:
        offer = o.get("Offer") or {}
        rewards = offer.get("Rewards") or [{}]
        uuid = rewards[0].get("ItemID") or offer.get("OfferID")
        if not uuid:
            continue
        items.append({
            "uuid": uuid,
            "basePrice": int((offer.get("Cost") or {}).get(VP) or 0),
            "price": int((o.get("DiscountCosts") or {}).get(VP) or 0),
            "discount": int(o.get("DiscountPercent") or 0),
            "seen": bool(o.get("IsSeen")),
        })
    return (items, remaining) if items else None


def account_id(puuid: str) -> str:
    """Identifica a conta no cache sem guardar o PUUID em texto puro."""
    return hashlib.sha256(puuid.encode()).hexdigest()[:16]


def store_message(store: dict[str, Any], source: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    expires_at = float(store["expiresAt"])
    msg = {
        "type": "valorantStore",
        "source": source,
        "savedAt": store["savedAt"],
        "expiresAt": int(expires_at * 1000),
        "expiresInSec": max(0, int(expires_at - now)),
        "skins": store["skins"],
    }
    return with_night_market(msg, store, now)


def with_night_market(msg: dict[str, Any], store: dict[str, Any] | None, now: float) -> dict[str, Any]:
    """A loja noturna dura dias: segue aparecendo mesmo depois do reset da loja do dia."""
    nm = (store or {}).get("nightMarket")
    if nm and float(nm["expiresAt"]) > now:
        msg = {**msg, "nightMarket": {"expiresAt": int(float(nm["expiresAt"]) * 1000), "offers": nm["offers"]}}
    return msg


CLOSED = {"type": "valorantStore", "closed": True}


# --------------------------------------------------------------------------- rede

def _shooter_log() -> str:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData/Local")
    try:
        return (Path(base) / "VALORANT/Saved/Logs/ShooterGame.log").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


async def client_version(session: aiohttp.ClientSession) -> str:
    try:
        async with session.get(VERSION_URL, timeout=HTTP_TIMEOUT) as r:
            if r.status == 200:
                v = ((await r.json()).get("data") or {}).get("riotClientVersion")
                if v:
                    return v
    except (aiohttp.ClientError, asyncio.TimeoutError):
        pass
    v = version_from_log(_shooter_log())
    if not v:
        raise StoreError("não deu para descobrir a versão do VALORANT")
    return v


class SkinCatalog:
    """Nome e imagem de cada skin (valorant-api.com), com cache em disco."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or app_dir() / "valorant-skins-pt-BR.json"
        try:
            self.data: dict[str, dict[str, str]] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    async def get(self, session: aiohttp.ClientSession, uuid: str) -> dict[str, str]:
        if uuid in self.data:
            return self.data[uuid]
        try:
            async with session.get(SKIN_URL.format(uuid=uuid), timeout=HTTP_TIMEOUT) as r:
                d = (await r.json()).get("data") if r.status == 200 else None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            d = None
        if not d:
            return {"name": "Skin", "image": ""}  # sem cache: tenta de novo na próxima loja
        info = {"name": d.get("displayName") or "Skin", "image": d.get("displayIcon") or ""}
        self.data[uuid] = info
        try:
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return info


async def fetch_store(session: aiohttp.ClientSession, creds: riotclient.Credentials,
                      tokens: riotclient.Tokens, catalog: SkinCatalog) -> dict[str, Any]:
    region = await riotclient.get_region(session, creds)
    shard = shard_for_region(region) or shard_from_log(_shooter_log())
    if not shard:
        raise StoreError(f"região desconhecida: {region}")
    headers = {
        "Authorization": f"Bearer {tokens.access_token}",
        "X-Riot-Entitlements-JWT": tokens.entitlements,
        "X-Riot-ClientVersion": await client_version(session),
        "X-Riot-ClientPlatform": PLATFORM,
    }
    url = STORE_URL.format(shard=shard, puuid=tokens.puuid)
    async with session.post(url, headers=headers, json={}, timeout=HTTP_TIMEOUT) as r:
        if r.status != 200:
            raise StoreError(f"storefront respondeu HTTP {r.status}")
        data = await r.json()
    items, remaining = parse_storefront(data)
    skins = []
    for uuid, price in items:
        info = await catalog.get(session, uuid)
        skins.append({"uuid": uuid, "name": info["name"], "priceVP": price, "image": info["image"]})
    now = time.time()
    store = {
        "version": CACHE_VERSION,
        "account": account_id(tokens.puuid),
        "savedAt": datetime.now().isoformat(timespec="seconds"),
        "expiresAt": now + remaining,
        "skins": skins,
    }
    night = parse_night_market(data)
    if night:
        offers, nm_remaining = night
        for o in offers:
            o.update(await catalog.get(session, o["uuid"]))
        store["nightMarket"] = {"expiresAt": now + nm_remaining, "offers": offers}
    return store


# --------------------------------------------------------------------------- vigia

class ValorantWatcher:
    """Confere o Riot Client de tempos em tempos e mantém a loja do dia no estado."""

    POLL_SECONDS = 30
    RETRY_SECONDS = 300  # depois de um erro, espera 5 min para não martelar a Riot

    def __init__(self, state: BridgeState, cache_path: Path | None = None,
                 catalog: SkinCatalog | None = None) -> None:
        self.state = state
        self.cache_path = cache_path or app_dir() / "valorant-store.json"
        self.catalog = catalog or SkinCatalog()
        self.session: aiohttp.ClientSession | None = None
        self.store = self._load_cache()  # loja salva (ou None)
        self.retry_at = 0.0
        self._published_key: tuple | None = None

    # -- cache -------------------------------------------------------------
    def _load_cache(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            ok = data.get("version") == CACHE_VERSION and data.get("skins") and data.get("expiresAt")
            return data if ok else None  # cache de versão antiga: busca de novo
        except (OSError, ValueError):
            return None

    def _save_cache(self) -> None:
        try:
            self.cache_path.write_text(json.dumps(self.store, ensure_ascii=False), encoding="utf-8")
        except OSError:
            log.warning("Não deu para salvar a loja do VALORANT")

    def _valid(self, now: float, account: str | None = None) -> bool:
        s = self.store
        return bool(s and s["expiresAt"] > now and (account is None or s.get("account") == account))

    # -- publicação ----------------------------------------------------------
    async def _publish(self, key: tuple, msg: dict[str, Any]) -> None:
        if key == self._published_key:
            return
        self._published_key = key
        await self.state.set_valorant_store(msg)

    async def _publish_store(self, source: str, now: float) -> None:
        s = self.store
        await self._publish((source, s["account"], s["expiresAt"], self._night_key(now)),
                            store_message(s, source, now))

    def _night_key(self, now: float) -> float | None:
        nm = (self.store or {}).get("nightMarket")
        return nm["expiresAt"] if nm and nm["expiresAt"] > now else None

    async def _publish_offline(self, now: float) -> None:
        if self._valid(now):
            await self._publish_store("cache", now)
        else:  # loja do dia vencida: só a noturna (se ainda valer)
            await self._publish(("closed", self._night_key(now)), with_night_market(CLOSED, self.store, now))

    # -- ciclo ---------------------------------------------------------------
    async def check(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        creds = riotclient.find_credentials()
        tokens = None
        if creds:
            try:
                tokens = await riotclient.get_tokens(self.session, creds)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                tokens = None
        if tokens is None:  # Riot Client fechado ou sem login
            await self._publish_offline(now)
            return

        account = account_id(tokens.puuid)
        if self._valid(now, account):  # já temos a loja de hoje desta conta
            await self._publish_store("live", now)
            return
        if now < self.retry_at:
            return
        try:
            self.store = await fetch_store(self.session, creds, tokens, self.catalog)
        except (StoreError, aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError) as e:
            self.retry_at = now + self.RETRY_SECONDS
            log.warning("Loja do VALORANT: %s", e)
            msg = with_night_market({"type": "valorantStore", "error": str(e)}, self.store, now)
            await self._publish(("error", str(e), self._night_key(now)), msg)
            return
        self.retry_at = 0.0
        self._save_cache()
        names = ", ".join(s["name"] for s in self.store["skins"])
        log.info("Loja do VALORANT atualizada: %s", names)
        if self.store.get("nightMarket"):
            log.info("Loja noturna aberta: %d ofertas", len(self.store["nightMarket"]["offers"]))
        await self._publish_store("live", now)

    async def run(self) -> None:
        async with aiohttp.ClientSession() as session:
            self.session = session
            while True:
                try:
                    await self.check()
                except Exception:  # noqa: BLE001 - a loja nunca derruba a ponte
                    log.exception("Erro inesperado na loja do VALORANT")
                await asyncio.sleep(self.POLL_SECONDS)
