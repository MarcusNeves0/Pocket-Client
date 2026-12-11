"""Ícones dos jogos.

1. Se o jogo estiver instalado, usa o ícone que o Riot Client guarda em
   C:\\ProgramData\\Riot Games\\Metadata\\<produto>.<patchline>\\<produto>.<patchline>.ico
2. Se não, usa a reserva em web/icons/games/<jogo>.png (quando existir).
"""
from __future__ import annotations

import base64
import io
import os
from pathlib import Path

from PIL import Image

from .config import bundled_web_dir

METADATA = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Riot Games" / "Metadata"
PRODUCTS = {"lol": "league_of_legends", "valorant": "valorant"}
PATCHLINES = ("live", "pbe")

_cache: dict[str, bytes] = {}


def find_icon(game: str) -> Path | None:
    product = PRODUCTS.get(game)
    if not product:
        return None
    for line in PATCHLINES:
        path = METADATA / f"{product}.{line}" / f"{product}.{line}.ico"
        if path.is_file():
            return path
    return None


def fallback_icon(game: str) -> Path | None:
    if game not in PRODUCTS:
        return None
    path = bundled_web_dir() / "icons" / "games" / f"{game}.png"
    return path if path.is_file() else None


def icon_png(game: str) -> bytes | None:
    """PNG do ícone local (maior tamanho do .ico) ou da reserva. Só guarda em cache quando acha."""
    if game in _cache:
        return _cache[game]
    path = find_icon(game)
    if not path:
        fallback = fallback_icon(game)
        if not fallback:
            return None
        _cache[game] = fallback.read_bytes()
        return _cache[game]
    try:
        with Image.open(path) as im:
            sizes = im.info.get("sizes")
            if sizes:
                im.size = max(sizes)
            im.load()
            buf = io.BytesIO()
            im.convert("RGBA").save(buf, "PNG")
    except (OSError, ValueError):
        return None
    _cache[game] = buf.getvalue()
    return _cache[game]


def available() -> dict:
    return {"type": "gameIcons",
            **{game: bool(find_icon(game) or fallback_icon(game)) for game in PRODUCTS}}


def message(size: int = 128) -> dict:
    """Mensagem gameIcons com as imagens embutidas (data URL), para funcionar também pela
    nuvem, que não alcança o PC. Reduzidas para não pesar no WebSocket."""
    msg = available()
    images = {}
    for game in PRODUCTS:
        png = icon_png(game)
        if not png:
            continue
        try:
            with Image.open(io.BytesIO(png)) as im:
                im = im.convert("RGBA")
                im.thumbnail((size, size), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG", optimize=True)
            images[game] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        except (OSError, ValueError):
            continue
    msg["images"] = images
    return msg
