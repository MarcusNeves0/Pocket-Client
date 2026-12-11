"""Configuração persistente: token, porta, identidade do PC na nuvem e caminhos em %APPDATA%."""
from __future__ import annotations

import json
import os
import secrets
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

APP_NAME = "PocketClient"
VERSION = "0.2.0"
DEFAULT_PORT = 8765
# Site da ponte na Cloudflare (pasta cloud/). Vazio = só conexão local pelo QR.
DEFAULT_RELAY_URL = "https://pocket-client.marcusneves0.workers.dev"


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
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))  # acesso pela rede local
    port: int = DEFAULT_PORT
    pc_id: str = field(default_factory=lambda: secrets.token_hex(16))  # identifica o PC na nuvem
    pc_secret: str = field(default_factory=lambda: secrets.token_urlsafe(32))  # prova que é este PC
    relay_url: str = ""  # sobrescreve DEFAULT_RELAY_URL (ex.: http://127.0.0.1:8787 em testes)

    @property
    def effective_relay_url(self) -> str:
        return (self.relay_url or DEFAULT_RELAY_URL).rstrip("/")

    @classmethod
    def load(cls) -> "Config":
        path = app_dir() / "config.json"
        cfg = cls()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for f in fields(cls):
                    value = data.get(f.name)
                    if value not in (None, ""):
                        setattr(cfg, f.name, int(value) if f.name == "port" else str(value))
            except (ValueError, OSError):
                pass
        cfg.save()
        return cfg

    def save(self) -> None:
        path = app_dir() / "config.json"
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
