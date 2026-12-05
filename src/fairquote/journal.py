"""Append-only JSON-lines journal: equity samples, decisions, actions and errors. No secrets."""
from __future__ import annotations

import json
import time
from decimal import Decimal
from pathlib import Path


def _default(o):
    if isinstance(o, Decimal):
        return format(o, "f")
    return str(o)


class Journal:
    def __init__(self, directory: Path, name: str):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{name}.jsonl"

    def write(self, kind: str, **data) -> None:
        row = {"t": int(time.time() * 1000), "kind": kind, **data}
        with self.path.open("a") as fh:
            fh.write(json.dumps(row, default=_default) + "\n")

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]
