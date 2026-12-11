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
from dataclasses import dataclass
from pathlib import Path

import aiohttp
import psutil

from .recorder import Recorder
from .state import WATCHED_URIS, BridgeState

log = logging.getLogger(__name__)

DEFAULT_LOCKFILES = [
    Path(r"C:\Riot Games\League of Legends\lockfile"),
]
CLIENT_PROCESS_NAMES = {"LeagueClientUx.exe", "LeagueClientUx"}
RETRY_SECONDS = 3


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
                for uri in WATCHED_URIS:
                    await ws.send_json([5, event_name(uri)])
                log.info("Conectado à LCU na porta %s", creds.port)
                await self.state.set_lol_connected(True)

                # Snapshot inicial: os eventos só chegam quando algo muda.
                for uri in WATCHED_URIS:
                    data = await self.request("GET", uri)
                    if self.recorder:
                        self.recorder.save(uri, "GET", data)
                    await self.state.handle_lcu_event(uri, data)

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
                    await self.state.handle_lcu_event(payload.get("uri", ""), data)

    # -- ações permitidas pelo protocolo (nada além disso) ------------------
    async def accept(self) -> None:
        await self.request("POST", "/lol-matchmaking/v1/ready-check/accept")

    async def decline(self) -> None:
        await self.request("POST", "/lol-matchmaking/v1/ready-check/decline")
