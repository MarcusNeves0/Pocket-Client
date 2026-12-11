"""Gera os ícones PNG/ICO (mesmo desenho do web/icons/icon.svg). Rodar quando mudar o desenho."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
S = 512


def draw(size: int) -> Image.Image:
    k = 4  # desenha maior e reduz, para suavizar as bordas
    n = size * k
    f = n / S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=96 * f, fill="#0b0f17")
    d.rounded_rectangle([156 * f, 76 * f, 356 * f, 436 * f], radius=36 * f, outline="#c8aa6e", width=round(24 * f))
    d.line([(206 * f, 262 * f), (242 * f, 298 * f), (312 * f, 218 * f)], fill="#2fbf71", width=round(32 * f), joint="curve")
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    icons = ROOT / "web" / "icons"
    draw(192).save(icons / "icon-192.png")
    draw(512).save(icons / "icon-512.png")
    draw(180).save(icons / "apple-touch-icon.png")
    draw(256).save(icons / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok")
