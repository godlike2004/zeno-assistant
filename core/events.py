"""The interface between the assistant and whatever front-end is attached (console, HUD...).

All methods are no-ops by default and may be called from any thread.
"""
from __future__ import annotations


class UI:
    def state(self, s: str) -> None:
        """idle | listening | thinking | speaking"""

    def level(self, v: float) -> None:
        """Live audio level 0..1 (microphone while listening, speaker while talking)."""

    def user(self, text: str, source: str = "voice") -> None:
        """What the user said (source='voice') or typed (source='typed')."""

    def assistant_delta(self, text: str) -> None:
        """A streamed fragment of the model's reply."""

    def assistant_end(self) -> None:
        """The streamed reply is complete."""

    def assistant_message(self, text: str) -> None:
        """A complete spoken/written message that did not stream (confirmations, reminders, errors)."""

    def note(self, text: str) -> None:
        """A system notice (e.g. microphone blocked)."""

    def indicator(self, kind: str, on: bool) -> None:
        """A sensor is in use: 'mic' | 'screen' | 'camera'."""

    def privacy(self, on: bool) -> None:
        """Privacy mode changed."""

    def chat_mode(self, on: bool) -> None:
        """Text-chat mode changed (microphone paused while on)."""

    def closing(self) -> None:
        """The assistant loop has ended."""
