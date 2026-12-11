"""Riot Client local: lockfile e tokens da sessão já logada.

Só conversa com 127.0.0.1. Os tokens servem para ler a loja do VALORANT (valorant.py) e
nunca saem do PC: nem para a nuvem, nem para as gravações, nem para o log.
"""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from pathlib import Path

import aiohttp
import psutil


def lockfile_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData/Local")
    return Path(base) / "Riot Games" / "Riot Client" / "Config" / "lockfile"


@dataclass(frozen=True)
class Credentials:
    port: int
    password: str

    @property
    def base_url(self) -> str:
        return f"https://127.0.0.1:{self.port}"

    @property
    def auth_header(self) -> str:
        return "Basic " + base64.b64encode(f"riot:{self.password}".encode()).decode()


@dataclass(frozen=True)
class Tokens:
    access_token: str
    entitlements: str
    puuid: str

    def __repr__(self) -> str:  # nunca mostrar os tokens em log/traceback
        return f"Tokens(puuid={self.puuid[:4]}…)"


def parse_lockfile(text: str) -> tuple[int, int, str] | None:
    """'Riot Client:pid:porta:senha:https' -> (pid, porta, senha)."""
    parts = text.strip().split(":")
    if len(parts) != 5:
        return None
    try:
        return int(parts[1]), int(parts[2]), parts[3]
    except ValueError:
        return None


def find_credentials() -> Credentials | None:
    """Credenciais do Riot Client aberto, ou None se ele estiver fechado."""
    try:
        parsed = parse_lockfile(lockfile_path().read_text(encoding="utf-8"))
    except OSError:
        return None
    if not parsed:
        return None
    pid, port, password = parsed
    # O lockfile pode sobrar de uma execução que fechou mal.
    if not psutil.pid_exists(pid):
        return None
    return Credentials(port, password)


async def _get(session: aiohttp.ClientSession, creds: Credentials, path: str):
    async with session.get(creds.base_url + path, headers={"Authorization": creds.auth_header},
                           ssl=False, timeout=aiohttp.ClientTimeout(total=5)) as r:
        if r.status != 200:
            return None
        return await r.json()


async def get_tokens(session: aiohttp.ClientSession, creds: Credentials) -> Tokens | None:
    """Tokens da conta logada. None se o Riot Client estiver aberto mas sem login."""
    data = await _get(session, creds, "/entitlements/v1/token")
    if not data or not data.get("accessToken") or not data.get("token") or not data.get("subject"):
        return None
    return Tokens(data["accessToken"], data["token"], data["subject"])


async def get_region(session: aiohttp.ClientSession, creds: Credentials) -> str | None:
    """Região da conta, ex.: 'BR1'."""
    data = await _get(session, creds, "/riotclient/region-locale")
    return (data or {}).get("region")
