"""Local audit log of everything sent to the Claude API.

Records only the *type* and *size* of each payload, never its content.
Review it any time: logs/audit.jsonl (one JSON object per line).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, kind: str, size: int, unit: str = "chars", destination: str = "claude_api", note: str = "") -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "type": kind,
            "size": int(size),
            "unit": unit,
            "to": destination,
        }
        if note:
            entry["note"] = note
        with self._lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
