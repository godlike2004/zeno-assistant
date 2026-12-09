"""Short-term conversation memory (in RAM only).

Phase 4 adds a persistent SQLite store for preferences in this module.
"""
from __future__ import annotations

from collections import deque


class ConversationMemory:
    def __init__(self, max_turns: int = 10):
        self.max_turns = max_turns
        self._turns: deque[tuple[str, str]] = deque(maxlen=max_turns)  # completed (user, assistant)
        self._pending: str | None = None

    def begin_turn(self, user_text: str) -> None:
        self._pending = user_text

    def complete_turn(self, assistant_text: str) -> None:
        if self._pending is not None and assistant_text.strip():
            self._turns.append((self._pending, assistant_text))
        self._pending = None

    def abort_turn(self) -> None:
        self._pending = None

    def messages(self) -> list[dict]:
        """Recent history plus the pending user message, ready for the API."""
        msgs: list[dict] = []
        for u, a in self._turns:
            msgs.append({"role": "user", "content": u})
            msgs.append({"role": "assistant", "content": a})
        if self._pending is not None:
            msgs.append({"role": "user", "content": self._pending})
        return msgs

    def clear(self) -> None:
        self._turns.clear()
        self._pending = None
