"""Local speech-to-text. faster-whisper first, offline PocketSphinx fallback.

Audio is processed in memory only. Nothing is written to disk or sent over the network
unless you explicitly set stt.allow_online_fallback: true.
"""
from __future__ import annotations

import logging

import numpy as np

from core.config import Config

log = logging.getLogger(__name__)


class Transcriber:
    def __init__(self, cfg: Config, model_size: str | None = None):
        self.cfg = cfg
        self.model_size = model_size or cfg.get("stt.model", "base.en")
        self.language = cfg.get("stt.language", "en")
        self.sr = int(cfg.get("audio.sample_rate", 16000))
        phrases = cfg.get("wake.phrases", ["zeno"])
        self.hint = "Hey Zeno. Zeno, " + ", ".join(p.title() for p in phrases) + "."
        self._model = None
        self._backend: str | None = None

    def _load(self) -> None:
        if self._backend:
            return
        try:
            from faster_whisper import WhisperModel

            log.info("Loading faster-whisper model %s", self.model_size)
            self._model = WhisperModel(
                self.model_size,
                device=self.cfg.get("stt.device", "cpu"),
                compute_type=self.cfg.get("stt.compute_type", "int8"),
            )
            self._backend = "whisper"
        except ImportError:
            log.warning("faster-whisper not installed; falling back to SpeechRecognition")
            import speech_recognition as sr  # noqa: F401  (raises if missing)

            self._backend = "sr"

    def transcribe(self, audio: np.ndarray) -> str:
        self._load()
        if self._backend == "whisper":
            segments, _ = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=False,
                initial_prompt=self.hint,  # biases spelling toward "Zeno"
            )
            return " ".join(s.text.strip() for s in segments).strip()
        return self._transcribe_sr(audio)

    def _transcribe_sr(self, audio: np.ndarray) -> str:
        import speech_recognition as sr

        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
        data = sr.AudioData(pcm, self.sr, 2)
        r = sr.Recognizer()
        try:
            if self.cfg.get("stt.allow_online_fallback", False):
                return r.recognize_google(data)  # uploads audio: opt-in only
            return r.recognize_sphinx(data)  # fully offline
        except sr.UnknownValueError:
            return ""
        except Exception:
            log.exception("SpeechRecognition fallback failed")
            return ""
