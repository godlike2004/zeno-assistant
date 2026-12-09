"""Wake word: "Zeno" / "Hey Zeno".

Keyword spotting: the mic is monitored locally; each burst of speech is transcribed by a tiny
local Whisper model and fuzzy-matched against the configured phrases. Nothing leaves the PC.
(openwakeword has no pre-trained "Zeno" model, so it would need a custom-trained one.)
"""
from __future__ import annotations

import logging
import re
import threading
from difflib import SequenceMatcher

from core.audio import Mic
from core.config import Config
from core.stt import Transcriber

log = logging.getLogger(__name__)


def match_wake(text: str, phrases: list[str], sensitivity: float = 0.6, ignore: list[str] | None = None):
    """Return (matched, remainder_text). Remainder is whatever followed the wake phrase."""
    words = re.findall(r"[\w']+", text)
    low = [w.lower() for w in words]
    ignore_set = {w.lower() for w in (ignore or [])}
    threshold = 0.95 - 0.35 * max(0.0, min(1.0, sensitivity))
    for phrase in sorted(phrases, key=lambda p: -len(p.split())):  # prefer "hey zeno" over "zeno"
        target = phrase.lower().split()
        n = len(target)
        for i in range(len(low) - n + 1):
            window = low[i : i + n]
            if any(w in ignore_set for w in window):
                continue
            if SequenceMatcher(None, " ".join(window), " ".join(target)).ratio() >= threshold:
                return True, " ".join(words[i + n :]).strip()
    return False, ""


class WakeWordDetector:
    def __init__(self, cfg: Config, mic: Mic):
        self.mic = mic
        self.phrases = list(cfg.get("wake.phrases", ["zeno", "hey zeno"]))
        self.sensitivity = float(cfg.get("wake.sensitivity", 0.6))
        self.ignore = list(cfg.get("wake.ignore", []))
        self.stt = Transcriber(cfg, model_size=cfg.get("wake.model", "tiny.en"))

    def wait_for_wake(self, stop: threading.Event | None = None) -> str | None:
        """Block until the wake word is heard. Returns trailing speech ('' if none), or None if stopped."""
        while stop is None or not stop.is_set():
            audio = self.mic.utterance(max_seconds=4, silence_seconds=0.6, stop=stop)
            if audio is None:
                continue
            text = self.stt.transcribe(audio)
            if not text:
                continue
            ok, rest = match_wake(text, self.phrases, self.sensitivity, self.ignore)
            log.debug("wake check: matched=%s", ok)  # transcript deliberately not logged
            if ok:
                return rest
        return None
