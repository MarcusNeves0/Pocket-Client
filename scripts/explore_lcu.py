"""Fase 0: conecta na LCU e loga TODOS os eventos de fila, ready check e seleção.

Uso (com o cliente do LoL aberto):
    python scripts/explore_lcu.py            # só os endpoints que interessam
    python scripts/explore_lcu.py --all      # tudo (muito barulho)

Cada payload é gravado em scripts/recordings/ (pasta ignorada pelo git, porque pode ter
nome de invocador). Use as gravações para conferir os campos e virar fixtures do mock.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bridge.lcu import find_credentials  # noqa: E402
from bridge.state import WATCHED_URIS  # noqa: E402

OUT = Path(__file__).parent / "recordings"


async def main(all_events: bool) -> None:
    creds = find_credentials()
    if not creds:
        print("Cliente do LoL não encontrado. Abra o cliente e tente de novo.")
        return
    OUT.mkdir(exist_ok=True)
    print(f"Conectando na porta {creds.port}…")
    async with aiohttp.ClientSession(
        auth=aiohttp.BasicAuth("riot", creds.password), connector=aiohttp.TCPConnector(ssl=False)
    ) as s:
        for uri in WATCHED_URIS:
            async with s.get(creds.base_url + uri) as r:
                body = await r.text()
            print(f"GET {uri} -> {r.status}")
            save(uri, "GET", json.loads(body) if body else None)

        async with s.ws_connect(f"wss://127.0.0.1:{creds.port}/") as ws:
            await ws.send_json([5, "OnJsonApiEvent"])
            print("Escutando eventos. Ctrl+C para sair.\n")
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT or not msg.data:
                    continue
                _op, _topic, payload = json.loads(msg.data)
                uri = payload.get("uri", "")
                if not all_events and not any(uri.startswith(u) for u in WATCHED_URIS):
                    continue
                print(f"{time.strftime('%H:%M:%S')} {payload.get('eventType'):7} {uri}")
                save(uri, payload.get("eventType", ""), payload.get("data"))


def save(uri: str, kind: str, data) -> None:
    name = uri.strip("/").replace("/", "_") or "root"
    path = OUT / f"{time.strftime('%Y%m%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}-{name}-{kind}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--all", action="store_true")
    try:
        asyncio.run(main(p.parse_args().all))
    except KeyboardInterrupt:
        pass
