"""Grava os payloads da LCU em JSON (Fase 0: conferir campos e gerar fixtures reais)."""
from __future__ import annotations

import json
import time
from pathlib import Path


class Recorder:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)

    def save(self, uri: str, kind: str, data) -> None:
        name = uri.strip("/").replace("/", "_") or "root"
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
        path = self.folder / f"{stamp}-{name}-{kind}.json"
        try:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
