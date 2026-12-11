"""Configuração persistente: token de acesso, porta e caminhos em %APPDATA%."""
from __future__ import annotations

import json
import os
import secrets
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "PocketClient"
VERSION = "0.1.0"
DEFAULT_PORT = 8765


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def bundled_web_dir() -> Path:
    """Pasta web/ embutida (PyInstaller) ou a do repositório."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "web"
    return Path(__file__).resolve().parent.parent / "web"


@dataclass
class Config:
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    port: int = DEFAULT_PORT

    @classmethod
    def load(cls) -> "Config":
        path = app_dir() / "config.json"
        cfg = cls()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                cfg.token = data.get("token") or cfg.token
                cfg.port = int(data.get("port") or cfg.port)
            except (ValueError, OSError):
                pass
        cfg.save()
        return cfg

    def save(self) -> None:
        path = app_dir() / "config.json"
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
