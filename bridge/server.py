"""Servidor aiohttp: interface estática + WebSocket do celular, protegidos por token.

/pc é o painel do próprio PC (QR code + status). Só responde para 127.0.0.1.
"""
from __future__ import annotations

import hmac
import html
import json
import logging
from pathlib import Path
from typing import Protocol

import qrcode
import qrcode.image.svg
from aiohttp import WSMsgType, web

from . import gameicons
from .state import BridgeState, Message

log = logging.getLogger(__name__)

COOKIE = "pc_token"
LOCAL_ADDRESSES = {"127.0.0.1", "::1"}


class LolActions(Protocol):
    async def accept(self) -> None: ...
    async def decline(self) -> None: ...


DENIED_HTML = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<body style="background:#070b12;color:#e6e9ef;font-family:system-ui,sans-serif;padding:2rem;text-align:center">
<h2>Acesso negado</h2><p>Escaneie o QR code mostrado no PC.</p></body>"""


def qr_svg(url: str) -> str:
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=2)
    return img.to_string(encoding="unicode")


def create_app(state: BridgeState, lol: LolActions, token: str, web_dir: Path,
               phone_url: str) -> web.Application:
    phones: set[web.WebSocketResponse] = set()
    panels: set[web.WebSocketResponse] = set()  # painel do PC (não conta como celular)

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

    async def pc_panel(request: web.Request) -> web.StreamResponse:
        if request.remote not in LOCAL_ADDRESSES:
            raise web.HTTPForbidden()
        page = (web_dir / "pc.html").read_text(encoding="utf-8")
        page = (page.replace("{{QR}}", qr_svg(phone_url))
                    .replace("{{URL}}", html.escape(phone_url))
                    .replace("{{TOKEN}}", html.escape(token)))
        return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def game_icon(request: web.Request) -> web.StreamResponse:
        png = gameicons.icon_png(request.match_info["game"])
        if not png:
            raise web.HTTPNotFound()
        return web.Response(body=png, content_type="image/png")

    async def send_all(msg: Message) -> None:
        data = json.dumps(msg)
        for ws in list(phones | panels):
            try:
                await ws.send_str(data)
            except ConnectionError:
                phones.discard(ws)
                panels.discard(ws)

    state.subscribe(send_all)

    async def websocket(request: web.Request) -> web.StreamResponse:
        if not authorized(request):
            raise web.HTTPForbidden()
        is_panel = request.query.get("pc") == "1" and request.remote in LOCAL_ADDRESSES
        group = panels if is_panel else phones
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        for msg in state.snapshot():
            await ws.send_json(msg)
        await ws.send_json(gameicons.available())
        group.add(ws)
        if not is_panel:
            log.info("Celular conectado (%s)", request.remote)
        await send_all({"type": "clients", "count": len(phones)})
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
            group.discard(ws)
            if not is_panel:
                log.info("Celular desconectado (%s)", request.remote)
            await send_all({"type": "clients", "count": len(phones)})
        return ws

    @web.middleware
    async def no_cache(request: web.Request, handler):
        # A interface muda com as atualizações: o celular sempre confere se há versão nova.
        resp = await handler(request)
        resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    app = web.Application(middlewares=[no_cache])
    app.router.add_get("/", index)
    app.router.add_get("/index.html", index)
    app.router.add_get("/pc", pc_panel)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/game-icon/{game}.png", game_icon)
    app.router.add_static("/", web_dir, show_index=False)
    return app
