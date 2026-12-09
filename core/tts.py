"""Text-to-speech: edge-tts (natural voice) with pyttsx3 offline fallback.

Sentences are synthesised ahead of playback in a pipeline so streamed replies start speaking fast.
Note: edge-tts sends the *reply text* to Microsoft's TTS service. Set tts.engine: offline to avoid that.
"""
from __future__ import annotations

import asyncio
import logging
import queue
import re
import threading
from typing import Callable

import numpy as np

from core.config import Config

log = logging.getLogger(__name__)

_SR = 24000


def clean_for_speech(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_`#>~|]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    def __init__(
        self,
        cfg: Config,
        level_cb: Callable[[float], None] | None = None,
        speaking_cb: Callable[[bool], None] | None = None,
    ):
        self.engine = cfg.get("tts.engine", "edge")
        self.voice = cfg.get("tts.voice", "en-GB-RyanNeural")
        self.rate = cfg.get("tts.rate", "+0%")
        self.fallback = bool(cfg.get("tts.fallback_offline", True))
        self.level_cb = level_cb
        self.speaking_cb = speaking_cb
        self._text_q: queue.Queue = queue.Queue()
        self._audio_q: queue.Queue = queue.Queue(maxsize=3)
        self._stop = threading.Event()
        self._edge_ok = self.engine == "edge"
        self._pending = 0
        self._idle = threading.Condition()
        threading.Thread(target=self._synth_loop, daemon=True, name="tts-synth").start()
        threading.Thread(target=self._play_loop, daemon=True, name="tts-play").start()

    # ---- public API ----
    def say(self, text: str) -> None:
        text = clean_for_speech(text)
        if not text:
            return
        with self._idle:
            self._pending += 1
        self._stop.clear()
        self._text_q.put(text)

    def wait(self) -> None:
        with self._idle:
            self._idle.wait_for(lambda: self._pending == 0)

    def stop(self) -> None:
        self._stop.set()
        for q in (self._text_q, self._audio_q):
            while not q.empty():
                try:
                    q.get_nowait()
                    if q is self._text_q:
                        self._done()
                except queue.Empty:
                    break
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass

    # ---- internals ----
    def _done(self) -> None:
        with self._idle:
            self._pending = max(0, self._pending - 1)
            self._idle.notify_all()

    def _synth_loop(self) -> None:
        while True:
            text = self._text_q.get()
            if self._stop.is_set():
                self._done()
                continue
            samples = None
            if self._edge_ok:
                try:
                    samples = self._edge_synth(text)
                except Exception as e:
                    log.warning("edge-tts failed (%s); using offline voice", type(e).__name__)
                    self._edge_ok = False
                    if not self.fallback:
                        self._done()
                        continue
            if samples is None:
                self._audio_q.put(("offline", text))
            else:
                self._audio_q.put(("pcm", samples))

    def _edge_synth(self, text: str) -> np.ndarray:
        import edge_tts
        import miniaudio

        async def run() -> bytes:
            buf = bytearray()
            async for chunk in edge_tts.Communicate(text, self.voice, rate=self.rate).stream():
                if chunk["type"] == "audio":
                    buf.extend(chunk["data"])
            return bytes(buf)

        mp3 = asyncio.run(run())
        dec = miniaudio.decode(
            mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=_SR
        )
        return np.frombuffer(dec.samples, dtype=np.int16)

    def _play_loop(self) -> None:
        while True:
            kind, payload = self._audio_q.get()
            try:
                if self._stop.is_set():
                    continue
                if self.speaking_cb:
                    self.speaking_cb(True)
                if kind == "pcm":
                    self._play_pcm(payload)
                else:
                    self._speak_offline(payload)
            except Exception:
                log.exception("Playback failed")
            finally:
                if self.level_cb:
                    self.level_cb(0.0)
                if self.speaking_cb and self._audio_q.empty() and self._text_q.empty():
                    self.speaking_cb(False)
                self._done()

    def _play_pcm(self, samples: np.ndarray) -> None:
        import sounddevice as sd

        pos = 0
        finished = threading.Event()

        def cb(outdata, frames, t, status):
            nonlocal pos
            if self._stop.is_set():
                raise sd.CallbackStop
            chunk = samples[pos : pos + frames]
            n = len(chunk)
            outdata[:n, 0] = chunk
            outdata[n:, 0] = 0
            pos += n
            if self.level_cb and n:
                self.level_cb(min(1.0, float(np.sqrt(np.mean((chunk / 32768.0) ** 2))) * 4))
            if n < frames:
                raise sd.CallbackStop

        with sd.OutputStream(samplerate=_SR, channels=1, dtype="int16", callback=cb, finished_callback=finished.set):
            finished.wait()

    def _speak_offline(self, text: str) -> None:
        import pyttsx3

        eng = pyttsx3.init()
        eng.say(text)
        eng.runAndWait()
