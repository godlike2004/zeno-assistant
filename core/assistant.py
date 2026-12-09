"""The ZENO assistant: wires wake word, STT, brain, tools and TTS to a pluggable UI."""
from __future__ import annotations

import logging
import queue
import re
import sys
import threading

from core.audit import AuditLog
from core.brain import Brain, BrainError, SentenceChunker
from core.config import Config
from core.events import UI
from core.memory import ConversationMemory
from core.privacy import PrivacyState
from core.store import MemoryStore
from core.vision import VisionClient

log = logging.getLogger(__name__)

QUIT_RE = re.compile(r"^(goodbye|good night|shut ?down|exit|quit|go to sleep)\b", re.I)


class Zeno:
    def __init__(self, cfg: Config, ui: UI | None = None, text_mode: bool = False, mute: bool = False,
                 client=None, console_input: bool = False):
        self.cfg = cfg
        self.ui = ui or UI()
        self.name = cfg.get("user.name", "there")
        self.text_mode = text_mode          # no microphone at all
        self.chat_mode = text_mode          # typed chat; microphone paused
        self.state = "idle"
        self._speaking = False
        self._typed: queue.Queue = queue.Queue()   # typed input from console/HUD; None = quit
        self._wake_stop = threading.Event()        # interrupts wake-word listening
        self._interrupt = threading.Event()
        self._quit = threading.Event()
        self._input_ready = threading.Event()
        self._client = client

        self.privacy = PrivacyState()
        self.privacy.on_change(self.ui.privacy)
        self.audit = AuditLog(cfg.path("privacy.audit_log", "logs/audit.jsonl"))
        self.memory = ConversationMemory(int(cfg.get("claude.history_turns", 10)))
        self.speaker = self.mic = self.wake = self.stt = self.scheduler = None

        if not mute:
            from core.tts import Speaker

            self.speaker = Speaker(cfg, level_cb=self.ui.level, speaking_cb=self._on_speaking)
        if not text_mode:
            from core.audio import Mic, mic_permission_denied
            from core.stt import Transcriber
            from core.wake import WakeWordDetector

            denied = mic_permission_denied()
            if denied:
                self.ui.note("Windows is blocking the microphone: switch on " + "; ".join(denied) + " in Privacy & security > Microphone")
            self.mic = Mic(
                int(cfg.get("audio.sample_rate", 16000)), cfg.get("audio.energy_threshold"),
                level_cb=self.ui.level, active_cb=lambda on: self.ui.indicator("mic", on),
            )
            self.stt = Transcriber(cfg)
            self.wake = WakeWordDetector(cfg, self.mic) if cfg.get("wake.enabled", True) else None
        self._build_tools()
        if console_input:
            threading.Thread(target=self._stdin_reader, daemon=True, name="stdin").start()

    # ---------- wiring ----------
    def _build_tools(self) -> None:
        from core.confirm import Confirmer
        from tools import build_registry
        from tools.productivity import Scheduler
        from tools.registry import ToolContext

        workspace = self.cfg.path("files.workspace", "zeno_workspace")
        workspace.mkdir(parents=True, exist_ok=True)
        ctx = ToolContext(
            cfg=self.cfg, privacy=self.privacy, audit=self.audit, workspace=workspace,
            confirm=Confirmer(self._ask), notify=self._announce, indicate=self.ui.indicator,
        )
        self.scheduler = ctx.scheduler = Scheduler(self.cfg.path("data.reminders", "data/reminders.json"), self._announce)
        self.store = ctx.store = (
            MemoryStore(self.cfg.path("data.memory_db", "data/zeno.db")) if self.cfg.get("memory.persistent", True) else None
        )
        # The vision client resolves the brain lazily: the brain is created after the registry.
        ctx.vision = VisionClient(self.cfg, self.audit, lambda: self.brain.client, lambda: self.brain.provider)
        self.registry = build_registry(ctx)
        self.brain = Brain(self.cfg, self.memory, self.audit, client=self._client, registry=self.registry, store=self.store)

    def _on_speaking(self, on: bool) -> None:
        self._speaking = on
        self._publish_state()

    def _set_state(self, s: str) -> None:
        self.state = s
        self._publish_state()

    def _publish_state(self) -> None:
        self.ui.state("speaking" if self._speaking else self.state)

    def _stdin_reader(self) -> None:
        while not self._quit.is_set():
            self._input_ready.wait()
            self._input_ready.clear()
            try:
                line = input(f"{self.name}> ")
            except EOFError:
                self._typed.put(None)
                return
            self.submit_text(line)

    # ---------- controls (safe to call from any thread) ----------
    def submit_text(self, text: str) -> None:
        self._typed.put(text)
        self._wake_stop.set()  # stop listening for the wake word so the text is handled now

    def set_chat_mode(self, on: bool) -> None:
        self.chat_mode = on or self.text_mode
        self._wake_stop.set()
        self.ui.chat_mode(self.chat_mode)

    def set_privacy(self, on: bool) -> None:
        self.privacy.set(on)

    def interrupt(self) -> None:
        """Stop talking and abandon the current reply."""
        self._interrupt.set()
        if self.speaker:
            self.speaker.stop()

    def shutdown(self) -> None:
        self._quit.set()
        self._wake_stop.set()
        self._input_ready.set()
        self._typed.put(None)

    def close(self) -> None:
        if self.scheduler:
            self.scheduler.stop()
        if self.speaker:
            self.speaker.stop()

    # ---------- speaking ----------
    def say(self, text: str, wait: bool = True) -> None:
        self.ui.assistant_message(text)
        if self.speaker:
            self.speaker.say(text)
            if wait:
                self.speaker.wait()

    def _announce(self, text: str) -> None:
        """Scheduler thread: a timer or reminder fired."""
        self.ui.assistant_message(text)
        if self.speaker:
            self.speaker.say(text)

    # ---------- confirmation ----------
    def _ask(self, question: str) -> str:
        """Ask a yes/no question by voice, or by typing in chat mode. '' means no answer."""
        self.say(question)
        if self.chat_mode or not self.mic:
            self._input_ready.set()
            try:
                return self._typed.get(timeout=60) or ""
            except queue.Empty:
                return ""
        self._set_state("listening")
        audio = self.mic.utterance(start_timeout=7, max_seconds=6, silence_seconds=0.7)
        return self.stt.transcribe(audio) if audio is not None else ""

    # ---------- local commands (never sent to the model) ----------
    _PRIVACY_ON = re.compile(r"\b(enable|turn on|activate|start|enter)\b.*\bprivacy mode\b|\bprivacy mode (on|please)\b", re.I)
    _PRIVACY_OFF = re.compile(r"\b(disable|turn off|deactivate|stop|exit|leave)\b.*\bprivacy mode\b|\bprivacy mode off\b", re.I)
    _FORGET = re.compile(r"\bforget (everything|all)\b|\bwipe (your |my )?memory\b", re.I)
    _CHAT_ON = re.compile(r"\b(chat|text) mode( on)?\b|\bswitch to (chat|text|typing)\b", re.I)
    _CHAT_OFF = re.compile(r"\bvoice mode\b|\bchat mode off\b", re.I)

    def handle_local_command(self, text: str) -> bool:
        if self._PRIVACY_OFF.search(text):
            self.set_privacy(False)
            self.say("Privacy mode off. File, clipboard, screen and camera tools are available again.")
        elif self._PRIVACY_ON.search(text):
            self.set_privacy(True)
            self.say("Privacy mode on. File, clipboard, screen and camera tools are disabled.")
        elif self._FORGET.search(text):
            n = self.store.count() if self.store else 0
            what = f"our conversation history and the {n} thing{'s' if n != 1 else ''} I remember about you" if n else "our conversation history"
            if self.registry.ctx.confirm(f"This wipes {what}. Are you sure?"):
                self.memory.clear()
                if self.store:
                    self.store.clear()
                self.say("Done. Everything is wiped." if n else "Done. Conversation history wiped.")
            else:
                self.say("Okay, I've left everything as it was.")
        elif self._CHAT_OFF.search(text) and not self.text_mode:
            self.set_chat_mode(False)
            self.say("Voice mode on. I'm listening for my name.")
        elif self._CHAT_ON.search(text):
            self.set_chat_mode(True)
            self.say("Chat mode on. The microphone is paused; type to me.")
        else:
            return False
        return True

    # ---------- one request ----------
    def respond(self, user_text: str) -> None:
        if self.handle_local_command(user_text):
            return
        self._interrupt.clear()
        self._set_state("thinking")
        chunker = SentenceChunker()
        gen = self.brain.stream_reply(user_text)
        try:
            for delta in gen:
                if self._interrupt.is_set():
                    gen.close()  # keeps what was said so far in memory
                    break
                self.ui.assistant_delta(delta)
                for sentence in chunker.feed(delta):
                    if self.speaker:
                        self.speaker.say(sentence)
            tail = chunker.flush()
            if tail and self.speaker and not self._interrupt.is_set():
                self.speaker.say(tail)
            self.ui.assistant_end()
        except BrainError as e:
            self.ui.assistant_end()
            self.say(str(e))
        if self.speaker:
            self.speaker.wait()
        self._set_state("idle")

    # ---------- main loop ----------
    def run(self) -> None:
        try:
            self.say(f"Zeno online. How can I help, {self.name}?")
            while not self._quit.is_set():
                req = self._next_request()
                if req is None:
                    break
                req = req.strip()
                if not req:
                    continue
                if QUIT_RE.match(req):
                    break
                self.ui.user(req, "typed" if self._last_was_typed else "voice")
                self.respond(req)
        except KeyboardInterrupt:
            pass
        finally:
            self.close()
            self.ui.closing()

    _last_was_typed = False

    def _next_request(self) -> str | None:
        """Next request text; '' = nothing yet; None = quit."""
        try:
            item = self._typed.get_nowait()
            self._last_was_typed = True
            return item
        except queue.Empty:
            pass
        if self._quit.is_set():
            return None
        self._last_was_typed = False
        if self.chat_mode or not self.mic:
            self._set_state("idle")
            self._input_ready.set()
            try:
                item = self._typed.get(timeout=0.5)
                self._last_was_typed = True
                return item
            except queue.Empty:
                return ""
        return self._voice_request()

    def _voice_request(self) -> str:
        self._set_state("idle")
        self._wake_stop.clear()
        if not self._typed.empty() or self.chat_mode or self._quit.is_set():
            return ""  # something arrived while we were setting up
        request = ""
        if self.wake:
            request = self.wake.wait_for_wake(self._wake_stop)
            if request is None:
                return ""  # interrupted by typed input / mode change / quit
        if len(request.split()) < 2:  # just "Zeno" (or a stray word): ask for the request
            if self.speaker:
                self.say(f"Yes, {self.name}?")
            self._set_state("listening")
            audio = self.mic.utterance(
                start_timeout=float(self.cfg.get("audio.listen_timeout_seconds", 7)),
                max_seconds=float(self.cfg.get("audio.max_utterance_seconds", 20)),
                silence_seconds=float(self.cfg.get("audio.silence_seconds", 0.9)),
                stop=self._wake_stop,
            )
            if audio is None:
                return ""
            self._set_state("thinking")
            request = self.stt.transcribe(audio)
        return request
