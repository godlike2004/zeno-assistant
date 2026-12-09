"""ZENO entry point.

    python main.py            HUD + voice (say "Zeno" / "Hey Zeno")
    python main.py --no-ui    voice in the terminal
    python main.py --text     type in the terminal (no microphone)
"""
from __future__ import annotations

import argparse
import sys
import threading

from dotenv import load_dotenv

import logging

from core.config import ROOT, Config, ConfigError, setup_logging


def run_console(cfg: Config, text: bool, mute: bool) -> int:
    from core.assistant import Zeno
    from ui.console import ConsoleUI

    zeno = Zeno(cfg, ui=ConsoleUI(cfg.get("user.name", "there"), voice=not text), text_mode=text, mute=mute, console_input=text)
    zeno.run()
    return 0


def run_hud(cfg: Config, mute: bool) -> int:
    from PyQt6.QtWidgets import QApplication

    from core.assistant import Zeno
    from ui.hud import HudBridge, HudWindow

    app = QApplication(sys.argv)
    app.setApplicationName("ZENO")
    app.setQuitOnLastWindowClosed(False)  # lives in the tray when the window is closed
    bridge = HudBridge()
    zeno = Zeno(cfg, ui=bridge, mute=mute)
    win = HudWindow(zeno, bridge, cfg.get("user.name", "there"))
    win.show()
    worker = threading.Thread(target=zeno.run, daemon=True, name="zeno")
    worker.start()
    code = app.exec()
    zeno.shutdown()
    worker.join(3)
    return code


def main() -> int:
    ap = argparse.ArgumentParser(description="ZENO desktop assistant")
    ap.add_argument("--text", action="store_true", help="type in the terminal instead of using the microphone")
    ap.add_argument("--no-ui", action="store_true", help="terminal only, no HUD window")
    ap.add_argument("--no-tts", action="store_true", help="do not speak replies")
    ap.add_argument("--config", help="path to config.yaml")
    ap.add_argument("--check", action="store_true", help="check the setup (dependencies, model, mic) and exit")
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    try:
        cfg = Config.load(args.config)
    except ConfigError as e:
        print(f"Config problem: {e}", file=sys.stderr)
        return 2
    if args.check:
        from core.doctor import print_report

        return print_report(cfg)
    try:
        setup_logging(cfg)
    except OSError as e:
        print(f"Can't write logs ({e}); continuing without a log file.", file=sys.stderr)
    try:
        if args.text or args.no_ui:
            return run_console(cfg, args.text, args.no_tts)
        try:
            return run_hud(cfg, args.no_tts)
        except ImportError as e:
            if "PyQt6" not in str(e) and "psutil" not in str(e):
                raise
            print(f"HUD needs PyQt6 and psutil ({e.name}); falling back to the terminal.", file=sys.stderr)
            return run_console(cfg, False, args.no_tts)
    except ImportError as e:
        print(f"Missing dependency: {e.name}. Run: pip install -r requirements.txt", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    except Exception:
        logging.getLogger("zeno").exception("fatal error")
        print("Zeno hit an unexpected error and had to stop. Details are in logs/zeno.log (no keys or audio are logged).",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
