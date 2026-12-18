"""Conexão com a LCU (cliente do LoL): HTTPS + WebSocket WAMP em 127.0.0.1.

Implementação própria com aiohttp em vez do lcu-driver: o lcu-driver controla o próprio
event loop, o que atrapalha rodar junto com o servidor aiohttp. Aqui é um laço simples:
acha as credenciais -> conecta -> assina os eventos -> reconecta quando o cliente fecha.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import aiohttp
import psutil

from .recorder import Recorder
from .config import app_dir
from .state import (URI_YOURSHOP_OFFERS, URI_YOURSHOP_STATUS, WATCHED_URIS, BridgeState,
                    convert_lol_shop)

log = logging.getLogger(__name__)

DEFAULT_LOCKFILES = [
    Path(r"C:\Riot Games\League of Legends\lockfile"),
]
CLIENT_PROCESS_NAMES = {"LeagueClientUx.exe", "LeagueClientUx"}
RETRY_SECONDS = 3
SHOP_REFRESH_SECONDS = 300


@dataclass
class Credentials:
    port: int
    password: str

    @property
    def base_url(self) -> str:
        return f"https://127.0.0.1:{self.port}"


def _from_process() -> Credentials | None:
    """Lê --app-port e --remoting-auth-token da linha de comando do LeagueClientUx."""
    for proc in psutil.process_iter(["name", "cmdline"]):
        try:
            if proc.info["name"] not in CLIENT_PROCESS_NAMES:
                continue
            cmd = " ".join(proc.info["cmdline"] or [])
        except (psutil.Error, TypeError):
            continue
        port = re.search(r"--app-port=(\d+)", cmd)
        token = re.search(r"--remoting-auth-token=([\w-]+)", cmd)
        if port and token:
            return Credentials(int(port.group(1)), token.group(1))
    return None


def _from_lockfile(path: Path) -> Credentials | None:
    """Formato: nome:pid:porta:senha:protocolo"""
    try:
        parts = path.read_text(encoding="utf-8").strip().split(":")
        return Credentials(int(parts[2]), parts[3])
    except (OSError, IndexError, ValueError):
        return None


def find_credentials() -> Credentials | None:
    creds = _from_process()
    if creds:
        return creds
    for path in DEFAULT_LOCKFILES:
        creds = _from_lockfile(path)
        if creds:
            return creds
    return None


# --------------------------------------------------------------------------- Sua Loja salva

def shop_cache_path() -> Path:
    return app_dir() / "lol-yourshop.json"


def load_shop_cache(now_ms: int | None = None) -> dict | None:
    """Sua Loja salva, se o evento ainda não acabou."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    try:
        msg = json.loads(shop_cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not msg.get("active") or not msg.get("offers") or (msg.get("endsAt") or 0) <= now_ms:
        return None
    return {**msg, "source": "cache"}


def save_shop_cache(msg: dict) -> None:
    try:
        shop_cache_path().write_text(json.dumps(msg, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def clear_shop_cache() -> None:
    try:
        shop_cache_path().unlink(missing_ok=True)
    except OSError:
        pass


def event_name(uri: str) -> str:
    """'/lol-matchmaking/v1/search' -> 'OnJsonApiEvent_lol-matchmaking_v1_search'"""
    return "OnJsonApiEvent" + uri.replace("/", "_")


class LcuClient:
    """Fonte real de eventos do LoL. Mesma interface do mock (run/accept/decline)."""

    def __init__(self, state: BridgeState, recorder: Recorder | None = None) -> None:
        self.state = state
        self.recorder = recorder
        self._session: aiohttp.ClientSession | None = None
        self._creds: Credentials | None = None
        self._shop_status: dict | None = None
        self._shop_recorded = False

    def _new_session(self, creds: Credentials) -> aiohttp.ClientSession:
        # Certificado autoassinado da Riot: verificação desligada SÓ para 127.0.0.1.
        return aiohttp.ClientSession(
            auth=aiohttp.BasicAuth("riot", creds.password),
            connector=aiohttp.TCPConnector(ssl=False),
            timeout=aiohttp.ClientTimeout(total=10),
        )

    async def request(self, method: str, uri: str):
        if not (self._session and self._creds):
            return None
        async with self._session.request(method, self._creds.base_url + uri) as resp:
            if resp.status >= 400:
                return None
            text = await resp.text()
            return json.loads(text) if text else None

    async def run(self) -> None:
        cached = load_shop_cache()
        if cached:  # mostra a Sua Loja salva antes mesmo de o LoL abrir
            await self.state.set_lol_shop(cached)
        while True:
            creds = find_credentials()
            if not creds:
                await self.state.set_lol_connected(False)
                await asyncio.sleep(RETRY_SECONDS)
                continue
            try:
                await self._run_once(creds)
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
                log.info("LCU desconectada: %s", exc)
            finally:
                self._session, self._creds = None, None
                await self.state.set_lol_connected(False)
            await asyncio.sleep(RETRY_SECONDS)

    async def _run_once(self, creds: Credentials) -> None:
        async with self._new_session(creds) as session:
            self._session, self._creds = session, creds
            async with session.ws_connect(
                f"wss://127.0.0.1:{creds.port}/", timeout=aiohttp.ClientWSTimeout(ws_close=5),
                heartbeat=30,
            ) as ws:
                for uri in (*WATCHED_URIS, URI_YOURSHOP_STATUS):
                    await ws.send_json([5, event_name(uri)])
                log.info("Conectado à LCU na porta %s", creds.port)
                await self.state.set_lol_connected(True)

                # Snapshot inicial: os eventos só chegam quando algo muda.
                for uri in WATCHED_URIS:
                    data = await self.request("GET", uri)
                    if self.recorder:
                        self.recorder.save(uri, "GET", data)
                    await self.state.handle_lcu_event(uri, data)
                await self._refresh_shop(await self.request("GET", URI_YOURSHOP_STATUS))
                shop_task = asyncio.create_task(self._shop_loop())
                try:
                    await self._read_events(ws)
                finally:
                    shop_task.cancel()

    async def _read_events(self, ws) -> None:
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT or not msg.data:
                continue
            try:
                opcode, _topic, payload = json.loads(msg.data)
            except ValueError:
                continue
            if opcode != 8:
                continue
            if self.recorder:
                self.recorder.save(payload.get("uri", ""), payload.get("eventType", ""),
                                   payload.get("data"))
            data = None if payload.get("eventType") == "Delete" else payload.get("data")
            if payload.get("uri") == URI_YOURSHOP_STATUS:
                await self._refresh_shop(data)
                continue
            await self.state.handle_lcu_event(payload.get("uri", ""), data)

    # -- "Sua Loja" (só leitura) -------------------------------------------
    async def _refresh_shop(self, status) -> None:
        if not isinstance(status, dict):
            return  # sem resposta do cliente: não dá para saber, mantém como está
        self._shop_status = status
        offers = None
        if status.get("hubEnabled"):
            offers = await self.request("GET", URI_YOURSHOP_OFFERS)
            if offers is None:
                return  # falha ao ler as ofertas: tenta de novo na próxima
            if offers and not self._shop_recorded:
                self._record_shop(status, offers)
        msg = convert_lol_shop(status, offers)
        current = self.state.lol_shop or {}
        if not msg.get("active"):
            clear_shop_cache()
            if current.get("active") or not current:
                await self.state.set_lol_shop(msg)
            return
        same = (current.get("source") == "live" and current.get("offers") == msg["offers"]
                and current.get("endsAt") == msg["endsAt"])
        if same:
            return
        msg.update(source="live", savedAt=datetime.now().isoformat(timespec="seconds"))
        save_shop_cache(msg)
        if not current.get("active"):
            log.info("Sua Loja do LoL aberta: %d ofertas", len(msg["offers"]))
        await self.state.set_lol_shop(msg)

    async def _shop_loop(self) -> None:
        # Revelar uma oferta no cliente não gera evento de status: confere de tempos em tempos.
        while True:
            await asyncio.sleep(SHOP_REFRESH_SECONDS)
            if self._shop_status and self._shop_status.get("hubEnabled"):
                try:
                    await self._refresh_shop(self._shop_status)
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    pass

    def _record_shop(self, status, offers) -> None:
        """Guarda a primeira resposta real da Sua Loja, para conferir o formato depois."""
        self._shop_recorded = True
        try:
            folder = app_dir() / "recordings"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            (folder / f"lol-yourshop-{stamp}.json").write_text(
                json.dumps({"status": status, "offers": offers}, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    # -- ações permitidas pelo protocolo (nada além disso) ------------------
    async def accept(self) -> None:
        await self._answer("accept")

    async def decline(self) -> None:
        await self._answer("decline")

    async def _answer(self, action: str) -> None:
        """Responde a partida encontrada. Registra o resultado (ajuda a diagnosticar)."""
        if not (self._session and self._creds):
            log.warning("Celular pediu '%s', mas o LoL não está conectado", action)
            return
        url = self._creds.base_url + f"/lol-matchmaking/v1/ready-check/{action}"
        try:
            async with self._session.post(url) as resp:
                if resp.status < 300:
                    log.info("Partida: %s pelo celular (ok)", "aceita" if action == "accept" else "recusada")
                else:
                    log.warning("Partida: '%s' recusado pelo LoL (HTTP %s)", action, resp.status)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            log.warning("Partida: falha ao enviar '%s' ao LoL: %s", action, exc)
