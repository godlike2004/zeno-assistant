"""`python main.py --check`: a quick health report. Makes no model calls and sends nothing anywhere
(it only asks the local Ollama server which models it has)."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import urllib.request

from core.config import Config

OK, WARN, FAIL = "ok  ", "warn", "FAIL"

# (module, pip name, required?)
DEPS = [
    ("yaml", "pyyaml", True), ("dotenv", "python-dotenv", True), ("numpy", "numpy", True),
    ("sounddevice", "sounddevice", True), ("faster_whisper", "faster-whisper", True),
    ("edge_tts", "edge-tts", False), ("pyttsx3", "pyttsx3", False), ("PyQt6", "PyQt6", False),
    ("psutil", "psutil", False), ("ddgs", "ddgs", False), ("pycaw", "pycaw", False),
    ("PIL", "pillow", False), ("anthropic", "anthropic", False), ("cv2", "opencv-python-headless (camera only)", False),
]


def _ollama_models(host: str) -> list[str] | None:
    try:
        with urllib.request.urlopen(host.rstrip("/") + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        return None


def run_checks(cfg: Config) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    v = sys.version_info
    out.append((OK if v >= (3, 11) else FAIL, f"Python {v.major}.{v.minor}.{v.micro} (3.11+ needed)"))

    for mod, pip, required in DEPS:
        if importlib.util.find_spec(mod) is None:
            out.append((FAIL if required else WARN, f"{pip} is not installed"))

    provider = str(cfg.get("brain.provider", "claude")).lower()
    if provider == "ollama":
        host = cfg.get("ollama.host", "http://127.0.0.1:11434")
        models = _ollama_models(host)
        want = cfg.get("ollama.model", "llama3.1:8b")
        if models is None:
            out.append((FAIL, f"Ollama isn't reachable at {host} (start it, or switch brain.provider to claude)"))
        elif not any(m == want or m.split(":")[0] == want for m in models):
            out.append((FAIL, f"Ollama model '{want}' isn't installed: ollama pull {want}"))
        else:
            out.append((OK, f"Ollama is running with {want}"))
            vm = cfg.get("vision.ollama_model", "llava:7b")
            if cfg.get("vision.enabled", True) and vm not in models:
                out.append((WARN, f"No local vision model ('{vm}'): screen/camera looking is off until: ollama pull {vm}"))
    else:
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        out.append((OK, "ANTHROPIC_API_KEY is set") if key and key != "your-key-here"
                   else (FAIL, "ANTHROPIC_API_KEY is missing: copy .env.example to .env and add your key"))

    if sys.platform == "win32":
        from core.audio import mic_permission_denied

        denied = mic_permission_denied()
        out.append((WARN, "Windows blocks the microphone: " + "; ".join(denied)) if denied else (OK, "Microphone permission looks fine"))
    try:
        import sounddevice as sd

        if not any(d["max_input_channels"] > 0 for d in sd.query_devices()):
            out.append((FAIL, "No microphone found"))
    except Exception:
        pass

    ws = cfg.path("files.workspace", "zeno_workspace")
    try:
        ws.mkdir(parents=True, exist_ok=True)
        probe = ws / ".write_test"
        probe.write_text("x")
        probe.unlink()
        out.append((OK, f"Workspace folder is writable: {ws}"))
    except OSError as e:
        out.append((FAIL, f"Workspace folder isn't writable ({ws}): {e}"))

    if not str(cfg.get("location.city", "")).strip():
        out.append((WARN, "location.city isn't set: say 'remember my home city is ...' or edit config.yaml"))
    return out


def print_report(cfg: Config) -> int:
    results = run_checks(cfg)
    for level, msg in results:
        print(f"[{level}] {msg}")
    failed = sum(1 for lvl, _ in results if lvl == FAIL)
    print("\nAll good." if not failed and all(lvl == OK for lvl, _ in results) else f"\n{failed} problem(s) to fix." if failed else "\nReady, with notes above.")
    return 1 if failed else 0
