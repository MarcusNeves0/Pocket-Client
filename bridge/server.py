"""Servidor aiohttp: interface estática + WebSocket do celular, protegidos por token."""
from __future__ import annotations

import hmac
import json
import logging
from pathlib import Path
from typing import Protocol

from aiohttp import WSMsgType, web

from .state import BridgeState, Message

log = logging.getLogger(__name__)

COOKIE = "pc_token"


class LolActions(Protocol):
    async def accept(self) -> None: ...
    async def decline(self) -> None: ...


DENIED_HTML = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<body style="background:#0b0f17;color:#e6e9ef;font-family:sans-serif;padding:2rem;text-align:center">
<h2>Acesso negado</h2><p>Escaneie o QR code mostrado na janela da ponte no PC.</p></body>"""


def create_app(state: BridgeState, lol: LolActions, token: str, web_dir: Path) -> web.Application:
    clients: set[web.WebSocketResponse] = set()

    def authorized(request: web.Request) -> bool:
        given = request.query.get("t") or request.cookies.get(COOKIE) or ""
        return hmac.compare_digest(given, token)

    async def index(request: web.Request) -> web.StreamResponse:
        if not authorized(request):
            return web.Response(text=DENIED_HTML, content_type="text/html", status=403)
        resp = web.FileResponse(web_dir / "index.html", headers={"Cache-Control": "no-cache"})
        # Cookie para o atalho da tela inicial (PWA) continuar funcionando sem o ?t=.
        resp.set_cookie(COOKIE, token, max_age=10 * 365 * 24 * 3600, httponly=True, samesite="Strict")
        return resp

    async def broadcast(msg: Message) -> None:
        data = json.dumps(msg)
        for ws in list(clients):
            try:
                await ws.send_str(data)
            except ConnectionError:
                clients.discard(ws)

    state.subscribe(broadcast)

    async def websocket(request: web.Request) -> web.StreamResponse:
        if not authorized(request):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        for msg in state.snapshot():
            await ws.send_json(msg)
        clients.add(ws)
        log.info("Celular conectado (%s)", request.remote)
        try:
            async for raw in ws:
                if raw.type != WSMsgType.TEXT:
                    continue
                try:
                    kind = json.loads(raw.data).get("type")
                except (ValueError, AttributeError):
                    continue
                # Só o que está no protocolo. Nada de repassar chamadas arbitrárias para a LCU.
                if kind == "accept":
                    await lol.accept()
                elif kind == "decline":
                    await lol.decline()
                elif kind == "getValorantStore":
                    if state.valorant_store:
                        await ws.send_json(state.valorant_store)
                elif kind == "ping":
                    await ws.send_json({"type": "pong"})
        finally:
            clients.discard(ws)
            log.info("Celular desconectado (%s)", request.remote)
        return ws

    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/index.html", index)
    app.router.add_get("/ws", websocket)
    app.router.add_static("/", web_dir, show_index=False)
    return app
