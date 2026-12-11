"""QR code com a URL de acesso, no terminal (o painel do PC usa SVG, ver server.py)."""
from __future__ import annotations

import io
import sys

import qrcode


def print_qr(url: str) -> None:
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    try:
        sys.stdout.write(buf.getvalue())
    except UnicodeEncodeError:
        print("(o terminal não suporta o QR; use o painel do PC no navegador)")
    sys.stdout.flush()

