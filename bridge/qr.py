"""QR code com a URL de acesso, no terminal e em PNG."""
from __future__ import annotations

import io
import sys
from pathlib import Path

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
        print("(o terminal não suporta o QR; abra o PNG salvo)")
    sys.stdout.flush()


def save_qr_png(url: str, path: Path) -> Path | None:
    try:
        qrcode.make(url).save(path)
        return path
    except Exception:  # pillow pode não estar instalado
        return None
