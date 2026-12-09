"""Persistent memory: a small SQLite table of facts and preferences the user asked Zeno to keep.

Stored only on this PC (data/zeno.db, git-ignored). Whatever is saved here is included in the model's
system prompt, so it is deliberately small, plain text and easy to inspect or wipe.
"""
from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

MAX_FACTS = 60
MAX_KEY = 60
MAX_VALUE = 240

# Never store things that look like secrets, even if asked.
_SECRET = re.compile(
    r"(password|passcode|\bpin\b|api[-_ ]?key|secret|token|\bcvv\b|card number|\bssn\b|aadhaar|passport|private key|sk-[A-Za-z0-9]{10,})",
    re.I,
)


def normalise_key(key: str) -> str:
    return re.sub(r"\s+", " ", key.strip().lower())


class MemoryStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with closing(self._conn()) as c, c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated TEXT NOT NULL)"
            )

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA secure_delete = ON")  # deleted rows are overwritten, not just unlinked
        return conn

    def remember(self, key: str, value: str) -> str:
        key, value = normalise_key(key), value.strip()
        if not key or not value:
            raise ValueError("Both a topic and a value are needed.")
        if len(key) > MAX_KEY or len(value) > MAX_VALUE:
            raise ValueError(f"Too long: keep the topic under {MAX_KEY} and the fact under {MAX_VALUE} characters.")
        if _SECRET.search(key) or _SECRET.search(value):
            raise ValueError("That looks like a password, key or ID number. I don't store those.")
        with self._lock, closing(self._conn()) as c, c:
            exists = c.execute("SELECT 1 FROM facts WHERE key=?", (key,)).fetchone()
            if not exists and c.execute("SELECT COUNT(*) FROM facts").fetchone()[0] >= MAX_FACTS:
                raise ValueError("My memory is full. Ask me to forget something first.")
            c.execute(
                "INSERT INTO facts(key, value, updated) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                (key, value, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
        return key

    def forget(self, key: str) -> bool:
        key = normalise_key(key)
        with self._lock, closing(self._conn()) as c, c:
            return c.execute("DELETE FROM facts WHERE key=?", (key,)).rowcount > 0

    def all(self) -> list[tuple[str, str]]:
        with self._lock, closing(self._conn()) as c:
            return c.execute("SELECT key, value FROM facts ORDER BY key").fetchall()

    def count(self) -> int:
        return len(self.all())

    def clear(self) -> None:
        """Wipe every fact and compact the file so nothing recoverable stays behind."""
        with self._lock, closing(self._conn()) as c:
            c.execute("DELETE FROM facts")
            c.commit()
            c.execute("VACUUM")

    def prompt_block(self) -> str:
        facts = self.all()
        if not facts:
            return ""
        return "\n".join(f"- {k}: {v}" for k, v in facts)
