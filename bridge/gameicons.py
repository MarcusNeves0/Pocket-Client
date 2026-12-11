"""Ícones dos jogos, lidos da instalação local da Riot (nada de arte da Riot no repositório).

O Riot Client guarda o ícone de cada jogo instalado em
C:\\ProgramData\\Riot Games\\Metadata\\<produto>.<patchline>\\<produto>.<patchline>.ico
"""
from __future__ import annotations

import io
import os
from pathlib import Path

from PIL import Image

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


def icon_png(game: str) -> bytes | None:
    """PNG no maior tamanho que o .ico tiver. Só guarda em cache quando acha."""
    if game in _cache:
        return _cache[game]
    path = find_icon(game)
    if not path:
        return None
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
    return {"type": "gameIcons", **{game: find_icon(game) is not None for game in PRODUCTS}}
