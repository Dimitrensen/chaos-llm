"""One JSON object per line. Each call is stored once."""

from __future__ import annotations

import json
from pathlib import Path

_TEXT_LIMIT = 8192


class Trace:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._sequence = 0
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

    def append(self, event: dict) -> dict:
        self._sequence += 1
        row = {"sequence": self._sequence, **event}
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                handle.flush()
        return row


def read_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def clip(text: str) -> str:
    if len(text) <= _TEXT_LIMIT:
        return text
    return text[:_TEXT_LIMIT]
