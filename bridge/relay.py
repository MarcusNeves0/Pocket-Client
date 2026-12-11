"""Cliente da ponte na Cloudflare (pasta cloud/).

O PC abre uma conexão de SAÍDA para a nuvem: nada fica exposto na internet. Tudo que o
estado emite vai para a nuvem, que repassa aos celulares pareados. Da nuvem chegam só os
comandos do protocolo (aceitar/recusar), o código de pareamento e quantos celulares estão on.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import aiohttp

from .server import LolActions
from .state import BridgeState, Message

log = logging.getLogger(__name__)

PING_SECONDS = 25
# Tipos que só fazem sentido no PC (painel local); não vão para a nuvem.
LOCAL_ONLY = {"relay", "clients"}


def ws_url(base: str, pc_id: str, secret: str) -> str:
    scheme = "wss" if base.startswith("https://") else "ws"
    host = base.split("://", 1)[-1].rstrip("/")
    return f"{scheme}://{host}/ws/bridge?pc={pc_id}&secret={secret}"


class RelayClient:
    def __init__(self, state: BridgeState, lol: LolActions, base_url: str, pc_id: str, secret: str) -> None:
        self.state = state
        self.lol = lol
        self.base_url = base_url
        self.pc_id = pc_id
        self.secret = secret
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self.online = False
        self.code: str | None = None
        self.expires_at = 0.0  # epoch em segundos
        self.phones = 0
        self.error: str | None = None
        state.subscribe(self._forward)

    # -- estado publicado para o painel do PC ---------------------------------
    def info(self) -> Message:
        return {
            "type": "relay", "enabled": True, "online": self.online, "site": self.base_url,
            "code": self.code if self.online else None, "expiresAt": self.expires_at,
            "phones": self.phones, "error": self.error,
        }

    async def _publish(self) -> None:
        await self.state.set_relay(self.info())

    # -- envio ------------------------------------------------------------------
    async def _send(self, msg: Any) -> None:
        ws = self._ws
        if ws is None or ws.closed:
            return
        try:
            await ws.send_str(msg if isinstance(msg, str) else json.dumps(msg))
        except (ConnectionError, RuntimeError):
            pass

    async def _forward(self, msg: Message) -> None:
        if msg.get("type") not in LOCAL_ONLY:
            await self._send(msg)

    async def new_code(self) -> None:
        await self._send({"type": "newPairCode"})

    async def revoke_devices(self) -> None:
        await self._send({"type": "revokeDevices"})

    # -- laço principal -----------------------------------------------------------
    async def run(self) -> None:
        backoff = 1
        await self._publish()
        while True:
            try:
                await self._run_once()
                backoff = 1
            except aiohttp.WSServerHandshakeError as exc:
                self.error = "Este PC foi recusado pela nuvem (segredo inválido)." if exc.status == 401 else f"Erro {exc.status}"
                log.warning("Nuvem recusou a conexão: %s", exc.status)
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
                self.error = "Sem conexão com a nuvem"
                log.info("Sem conexão com a nuvem (%s)", exc.__class__.__name__)
            finally:
                self._ws = None
                self.online = False
                self.phones = 0
                await self._publish()
            await asyncio.sleep(backoff)
            backoff = min(30, backoff * 2)

    async def _run_once(self) -> None:
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.ws_connect(ws_url(self.base_url, self.pc_id, self.secret), heartbeat=None) as ws:
                self._ws = ws
                self.online, self.error = True, None
                log.info("Conectado à nuvem (%s)", self.base_url)
                for msg in self.state.snapshot():
                    await self._forward(msg)
                await self.new_code()
                await self._publish()
                pinger = asyncio.create_task(self._keepalive())
                try:
                    async for raw in ws:
                        if raw.type == aiohttp.WSMsgType.TEXT:
                            await self._handle(raw.data)
                        elif raw.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.ERROR):
                            break
                finally:
                    pinger.cancel()

    async def _keepalive(self) -> None:
        """Ping de manutenção (a nuvem responde sem acordar) + troca do código antes de vencer."""
        while True:
            await asyncio.sleep(PING_SECONDS)
            await self._send("ping")
            if self.code and time.time() > self.expires_at - 30:
                await self.new_code()

    async def _handle(self, data: str) -> None:
        if data == "pong":
            return
        try:
            msg = json.loads(data)
        except ValueError:
            return
        kind = msg.get("type")
        if kind == "accept":
            await self.lol.accept()
        elif kind == "decline":
            await self.lol.decline()
        elif kind == "pairCode":
            self.code = msg.get("code")
            self.expires_at = float(msg.get("expiresAt") or 0) / 1000
            log.info("Código para o celular: %s (abra %s)", self.code, self.base_url)
            await self._publish()
        elif kind == "paired":
            log.info("Celular pareado pela nuvem")
            await self.new_code()  # o código anterior acabou de ser usado
        elif kind == "clients":
            self.phones = int(msg.get("count") or 0)
            await self._publish()
