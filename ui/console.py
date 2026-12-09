"""Plain terminal front-end."""
from __future__ import annotations

import sys

from core.events import UI


class ConsoleUI(UI):
    def __init__(self, user_name: str, voice: bool):
        self.name = user_name
        self.voice = voice
        self._streaming = False
        self._last_state = ""

    def state(self, s: str) -> None:
        if self.voice and s != self._last_state and s in ("idle", "listening"):
            print("[waiting for wake word...]" if s == "idle" else "[listening...]")
        self._last_state = s

    def user(self, text: str, source: str = "voice") -> None:
        if source == "voice":  # typed text is already on the terminal
            print(f"{self.name}: {text}")

    def assistant_delta(self, text: str) -> None:
        if not self._streaming:
            print("Zeno: ", end="")
            self._streaming = True
        print(text, end="", flush=True)

    def assistant_end(self) -> None:
        if self._streaming:
            print()
        self._streaming = False

    def assistant_message(self, text: str) -> None:
        self.assistant_end()
        print(f"Zeno: {text}")

    def note(self, text: str) -> None:
        print(f"[{text}]")

    def indicator(self, kind: str, on: bool) -> None:
        if kind != "mic":  # the mic is on whenever Zeno is listening; the HUD shows it
            print(f"[{'● ' + kind.upper() + ' IN USE' if on else kind + ' released'}]")

    def privacy(self, on: bool) -> None:
        print(f"[privacy mode {'ON' if on else 'off'}]")

    def closing(self) -> None:
        print("\nZeno: Goodbye.")
        sys.stdout.flush()
