import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.assistant import Zeno
from core.config import Config
from core.events import UI
from tests.test_phase1 import FakeClient


class RecUI(UI):
    def __init__(self):
        self.events = []

    def state(self, s): self.events.append(("state", s))
    def user(self, text, source="voice"): self.events.append(("user", text, source))
    def assistant_delta(self, text): self.events.append(("delta", text))
    def assistant_end(self): self.events.append(("end",))
    def assistant_message(self, text): self.events.append(("msg", text))
    def privacy(self, on): self.events.append(("privacy", on))
    def chat_mode(self, on): self.events.append(("chat", on))
    def closing(self): self.events.append(("closing",))

    def kinds(self, k): return [e for e in self.events if e[0] == k]


def make_zeno(tmp, client):
    cfg = Config({
        "user": {"name": "Harshit"},
        "files": {"workspace": str(Path(tmp) / "ws"), "allowed_folders": [str(Path(tmp) / "ws")]},
        "data": {"reminders": str(Path(tmp) / "r.json"), "memory_db": str(Path(tmp) / "zeno.db")},
        "privacy": {"audit_log": str(Path(tmp) / "audit.jsonl")},
    })
    ui = RecUI()
    return Zeno(cfg, ui=ui, text_mode=True, mute=True, client=client), ui


def wait_for(cond, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, client=None):
        z, ui = make_zeno(self.tmp.name, client or FakeClient(["Hello ", "there."]))
        t = threading.Thread(target=z.run, daemon=True)
        t.start()
        self.assertTrue(wait_for(lambda: ui.kinds("msg")))  # greeting
        return z, ui, t

    def test_typed_request_streams_and_quit(self):
        z, ui, t = self.start()
        z.submit_text("hi")
        self.assertTrue(wait_for(lambda: ui.kinds("end")))
        self.assertIn(("user", "hi", "typed"), ui.events)
        self.assertEqual("".join(e[1] for e in ui.kinds("delta")), "Hello there.")
        z.submit_text("goodbye")
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertTrue(ui.kinds("closing"))

    def test_privacy_and_chat_voice_commands_are_local(self):
        client = FakeClient(["x."])
        z, ui, t = self.start(client)
        z.submit_text("turn on privacy mode")
        self.assertTrue(wait_for(lambda: ("privacy", True) in ui.events))
        self.assertTrue(z.privacy.enabled)
        z.submit_text("disable privacy mode")
        self.assertTrue(wait_for(lambda: ("privacy", False) in ui.events))
        self.assertEqual(client.calls, [])  # never reached the model
        z.shutdown()
        t.join(3)

    def test_set_chat_mode_notifies_ui(self):
        z, ui, t = self.start()
        z.set_chat_mode(True)
        self.assertIn(("chat", True), ui.events)
        z.shutdown()
        t.join(3)

    def test_forget_requires_confirmation(self):
        z, ui, t = self.start()
        z.memory.begin_turn("remember this")
        z.memory.complete_turn("ok")
        z.submit_text("forget everything")
        self.assertTrue(wait_for(lambda: ("msg", "This wipes our conversation history. Are you sure?") in ui.events))
        z.submit_text("no")
        self.assertTrue(wait_for(lambda: any("left everything" in e[1] for e in ui.kinds("msg"))))
        self.assertTrue(z.memory.messages())
        z.submit_text("forget everything")
        self.assertTrue(wait_for(lambda: len(ui.kinds("msg")) >= 4))
        z.submit_text("yes")
        self.assertTrue(wait_for(lambda: not z.memory.messages()))
        z.shutdown()
        t.join(3)

    def test_interrupt_stops_reply(self):
        class Slow:
            def __init__(self):
                self.messages = self

            def stream(self, **kw):
                class S:
                    text_stream = (d for d in ["One. ", "Two. ", "Three. ", "Four. "])
                    def __enter__(s): return s
                    def __exit__(s, *a): return False
                return S()

        z, ui, t = self.start(Slow())
        z.interrupt()  # flag is cleared at the start of each reply, so interrupt mid-stream instead:
        orig = z.ui.assistant_delta

        def hook(text):
            orig(text)
            if text.startswith("One"):
                z.interrupt()

        z.ui.assistant_delta = hook
        z.submit_text("count")
        self.assertTrue(wait_for(lambda: ui.kinds("end")))
        spoken = "".join(e[1] for e in ui.kinds("delta"))
        self.assertIn("One.", spoken)
        self.assertNotIn("Four.", spoken)
        z.shutdown()
        t.join(3)


try:
    from PyQt6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class HudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        from ui.hud import HudBridge, HudWindow

        class Ctl:
            chat_mode = False

            def __init__(s): s.log = []
            def interrupt(s): s.log.append("interrupt")
            def set_chat_mode(s, on): s.log.append(("chat", on))
            def set_privacy(s, on): s.log.append(("privacy", on))
            def submit_text(s, t): s.log.append(("text", t))
            def shutdown(s): s.log.append("shutdown")

        ctl, bridge = Ctl(), HudBridge()
        return ctl, bridge, HudWindow(ctl, bridge, "Harshit")

    def test_transcript_streaming_and_state(self):
        ctl, b, w = self.make()
        b.user("hello", "voice")
        b.assistant_delta("Hi ")
        b.assistant_delta("Harshit.")
        b.assistant_end()
        b.assistant_message("Second message")
        b.state("speaking")
        self.app.processEvents()
        text = w.transcript.toPlainText()
        self.assertIn("hello", text)
        self.assertIn("Hi Harshit.", text)
        self.assertIn("Second message", text)
        self.assertEqual(w.status.text(), "SPEAKING")
        self.assertEqual(w.core.state, "speaking")

    def test_html_is_escaped(self):
        ctl, b, w = self.make()
        b.assistant_message("<script>alert(1)</script><b>x</b>")
        self.app.processEvents()
        self.assertIn("<script>", w.transcript.toPlainText())
        self.assertNotIn("<script>", w.transcript.toHtml().replace("&lt;script&gt;", ""))

    def test_indicators_and_privacy(self):
        ctl, b, w = self.make()
        b.indicator("screen", True)
        b.indicator("camera", True)
        b.privacy(True)
        self.app.processEvents()
        self.assertTrue(w.chips["screen"].property("active"))
        self.assertTrue(w.chips["camera"].property("active"))
        self.assertTrue(w.chips["privacy"].property("active"))
        self.assertTrue(w.btn_privacy.isChecked())
        b.indicator("screen", False)
        self.assertFalse(w.chips["screen"].property("active"))
        self.assertEqual(ctl.log, [])  # UI-driven sync must not echo back as commands

    def test_buttons_call_controller(self):
        ctl, b, w = self.make()
        w.btn_stop.click()
        w.btn_privacy.click()
        w.btn_chat.click()
        w.chat_input.setText("  hello  ")
        w.btn_send.click()
        self.assertEqual(ctl.log, ["interrupt", ("privacy", True), ("chat", True), ("text", "hello")])
        self.assertEqual(w.chat_input.text(), "")

    def test_chat_bar_visibility(self):
        ctl, b, w = self.make()
        self.assertTrue(w.chat_bar.isHidden())
        b.chat_mode(True)
        self.app.processEvents()
        self.assertFalse(w.chat_bar.isHidden())
        b.chat_mode(False)
        self.app.processEvents()
        self.assertTrue(w.chat_bar.isHidden())

    def test_core_reacts_to_level(self):
        ctl, b, w = self.make()
        w.core.set_state("listening")
        for _ in range(10):
            w.core.set_level(0.9)
            w.core._tick()
        loud = w.core._ls
        for _ in range(40):
            w.core._tick()
        self.assertGreater(loud, 0.4)
        self.assertLess(w.core._ls, 0.05)  # settles back down


if __name__ == "__main__":
    unittest.main()
