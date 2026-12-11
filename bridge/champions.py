"""Mapa championId -> nome, vindo do Data Dragon, com cache em %APPDATA%.

Os ícones o celular carrega direto da CommunityDragon pelo ID numérico (ver web/app.js).
"""
from __future__ import annotations

import json
import logging

import aiohttp

from .config import app_dir

log = logging.getLogger(__name__)

VERSIONS_URL = "https://ddragon.leagueoflegends.com/api/versions.json"
CHAMPIONS_URL = "https://ddragon.leagueoflegends.com/cdn/{version}/data/pt_BR/champion.json"


def _cache_files():
    return sorted(app_dir().glob("champions-*.json"))


def _message(version: str, names: dict[str, str]) -> dict:
    return {"type": "champions", "version": version, "names": names}


def load_cached() -> dict | None:
    files = _cache_files()
    if not files:
        return None
    try:
        data = json.loads(files[-1].read_text(encoding="utf-8"))
        return _message(data["version"], data["names"])
    except (OSError, ValueError, KeyError):
        return None


async def fetch_champions() -> dict | None:
    """Baixa (uma vez por versão) e devolve a mensagem `champions`. Sem internet: cache."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.get(VERSIONS_URL) as r:
                version = (await r.json())[0]
            cache = app_dir() / f"champions-{version}.json"
            if cache.exists():
                return load_cached()
            async with s.get(CHAMPIONS_URL.format(version=version)) as r:
                data = (await r.json())["data"]
        names = {c["key"]: c["name"] for c in data.values()}
        for old in _cache_files():
            old.unlink(missing_ok=True)
        cache.write_text(json.dumps({"version": version, "names": names}), encoding="utf-8")
        return _message(version, names)
    except (aiohttp.ClientError, OSError, ValueError, KeyError, IndexError) as exc:
        log.warning("Não deu para baixar os campeões (%s); usando cache.", exc)
        return load_cached()
