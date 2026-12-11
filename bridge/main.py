"""Inicialização da ponte: config, estado, fonte do LoL (real ou mock), servidor e QR."""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import traceback
import webbrowser

from aiohttp import web

from . import champions
from .config import VERSION, Config, app_dir, bundled_web_dir
from .lcu import LcuClient
from .netutils import local_ip
from .qr import print_qr
from .recorder import Recorder
from .server import create_app
from .state import BridgeState

log = logging.getLogger("bridge")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="pocket-client", description="Ponte PC <-> celular para o LoL")
    p.add_argument("--mock", action="store_true", help="simula a LCU (sem abrir o LoL)")
    p.add_argument("--port", type=int, help="porta do servidor (padrão: a da config, 8765)")
    p.add_argument("--no-qr", action="store_true", help="não imprime o QR code no terminal")
    p.add_argument("--record", action="store_true",
                   help="grava os eventos da LCU em %%APPDATA%%\\PocketClient\\recordings (Fase 0)")
    p.add_argument("--open", action="store_true", help="abre o painel do PC no navegador (no .exe é o padrão)")
    p.add_argument("--no-open", action="store_true", help="não abre o painel do PC no navegador")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def load_champions(state: BridgeState) -> None:
    cached = champions.load_cached()
    if cached:
        await state.set_champions(cached)
    fresh = await champions.fetch_champions()
    if fresh and fresh != cached:
        await state.set_champions(fresh)


async def run(args: argparse.Namespace) -> None:
    cfg = Config.load()
    if args.port:
        cfg.port = args.port
    state = BridgeState()

    recorder = None
    if args.mock:
        from mock.fake_lcu import MockLcu
        source = MockLcu(state)
    else:
        if args.record:
            recorder = Recorder(app_dir() / "recordings")
        source = LcuClient(state, recorder)

    url = f"http://{local_ip()}:{cfg.port}/?t={cfg.token}"
    panel_url = f"http://127.0.0.1:{cfg.port}/pc"
    app = create_app(state, source, cfg.token, bundled_web_dir(), url)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    except OSError:
        await runner.cleanup()
        raise SystemExit(
            f"A porta {cfg.port} já está em uso. O Pocket Client já está aberto em outra janela?"
        )

    print(f"\nPocket Client {VERSION}{' (MOCK)' if args.mock else ''}")
    print(f"Abra no celular (mesma rede Wi-Fi):\n  {url}\n")
    if not args.no_qr:
        print_qr(url)
    print(f"Painel do PC (QR code + status): {panel_url}")
    if (args.open or getattr(sys, "frozen", False)) and not args.no_open:
        webbrowser.open(panel_url)  # quem usa o .exe nem precisa olhar o terminal
    if recorder:
        print(f"Gravando os eventos do LoL em: {recorder.folder}")
    print("Se o Windows perguntar sobre o firewall, permita em 'Redes privadas'.\n", flush=True)

    tasks = [asyncio.create_task(source.run()), asyncio.create_task(load_champions(state))]
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            t.cancel()
        await runner.cleanup()


def main(argv=None) -> None:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nAté mais!")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            print(f"\n{exc.code}")
            _pause_if_exe()
    except Exception:
        traceback.print_exc()
        print("\nO Pocket Client parou por causa de um erro. Mande um print desta janela.")
        _pause_if_exe()


def _pause_if_exe() -> None:
    """No .exe a janela fecharia na hora e a pessoa não veria o erro."""
    if getattr(sys, "frozen", False):
        try:
            input("Aperte Enter para fechar.")
        except EOFError:
            pass


if __name__ == "__main__":
    main()
