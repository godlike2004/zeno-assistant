"""Microphone capture with simple energy-based endpointing. Audio stays in RAM, never saved or sent."""
from __future__ import annotations

import logging
import queue
import threading
from collections import deque
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)


MIC_SETTINGS_URI = "ms-settings:privacy-microphone"


_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


def mic_permission_denied() -> list[str]:
    """Windows privacy switches set to Deny (empty list = allowed, or not Windows)."""
    import sys

    if sys.platform != "win32":
        return []
    import winreg

    denied = []
    for hive, sub, label in (
        (winreg.HKEY_LOCAL_MACHINE, _CONSENT, "Microphone access (device-wide)"),
        (winreg.HKEY_CURRENT_USER, _CONSENT, "Microphone access (your account)"),
        (winreg.HKEY_CURRENT_USER, _CONSENT + r"\NonPackaged", "Let desktop apps access your microphone"),
    ):
        try:
            with winreg.OpenKey(hive, sub) as k:
                if str(winreg.QueryValueEx(k, "Value")[0]).lower() == "deny":
                    denied.append(label)
        except OSError:
            pass  # key absent = not restricted
    return denied


def ensure_mic_access(ask=input) -> bool:
    """Warn if Windows blocks the mic; offer to open the settings page (the user flips the switch)."""
    import os

    denied = mic_permission_denied()
    if not denied:
        return True
    print("Zeno: Windows is blocking my microphone. Switch these ON in Privacy & security > Microphone:")
    for d in denied:
        print(f"      - {d}")
    try:
        if ask("Open the Windows microphone settings now? [y/N] ").strip().lower().startswith("y"):
            os.startfile(MIC_SETTINGS_URI)
            ask("Turn the switches on, then press Enter to re-check... ")
            return not mic_permission_denied()
    except EOFError:
        pass  # no console to answer on
    return False


class Mic:
    def __init__(
        self,
        sample_rate: int = 16000,
        energy_threshold: float | None = None,
        level_cb: Callable[[float], None] | None = None,
        active_cb: Callable[[bool], None] | None = None,
    ):
        self.sr = sample_rate
        self.fixed_threshold = energy_threshold
        self.level_cb = level_cb      # HUD: live input level 0..1
        self.active_cb = active_cb    # HUD: mic-in-use indicator
        self.block = int(sample_rate * 0.03)

    def utterance(
        self,
        start_timeout: float | None = None,
        max_seconds: float = 20,
        silence_seconds: float = 0.9,
        stop: threading.Event | None = None,
    ) -> np.ndarray | None:
        """Block until one spoken phrase is captured. Returns float32 mono audio, or None."""
        import sounddevice as sd

        q: queue.Queue = queue.Queue()

        def cb(indata, frames, t, status):
            q.put(indata[:, 0].copy())

        preroll: deque = deque(maxlen=10)  # ~0.3 s so the first syllable isn't clipped
        chunks: list[np.ndarray] = []
        noise: list[float] = []
        speaking = False
        silent_blocks = 0
        waited = 0.0
        block_s = self.block / self.sr
        need_silent = int(silence_seconds / block_s)
        threshold = self.fixed_threshold

        if self.active_cb:
            self.active_cb(True)
        try:
            with sd.InputStream(samplerate=self.sr, channels=1, dtype="float32", blocksize=self.block, callback=cb):
                while True:
                    if stop is not None and stop.is_set():
                        return None
                    try:
                        blk = q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    rms = float(np.sqrt(np.mean(blk**2)))
                    if self.level_cb:
                        self.level_cb(min(1.0, rms * 8))
                    if threshold is None:  # calibrate on the first ~0.4 s of room noise
                        noise.append(rms)
                        if len(noise) >= 13:
                            threshold = max(0.012, float(np.mean(noise)) * 3.0)
                        continue
                    if not speaking:
                        preroll.append(blk)
                        if rms > threshold:
                            speaking = True
                            chunks = list(preroll)
                        else:
                            waited += block_s
                            if start_timeout is not None and waited >= start_timeout:
                                return None
                    else:
                        chunks.append(blk)
                        silent_blocks = 0 if rms > threshold else silent_blocks + 1
                        if silent_blocks >= need_silent or len(chunks) * block_s >= max_seconds:
                            break
        finally:
            if self.active_cb:
                self.active_cb(False)
            if self.level_cb:
                self.level_cb(0.0)

        audio = np.concatenate(chunks) if chunks else None
        # Ignore blips shorter than 0.25 s (coughs, clicks)
        if audio is None or len(audio) < self.sr * 0.25:
            return None
        return audio.astype(np.float32)
