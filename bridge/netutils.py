"""Utilitários de rede."""
from __future__ import annotations

import socket


def local_ip() -> str:
    """IP da interface com rota para a internet (não envia nenhum pacote)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
