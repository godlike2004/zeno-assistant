"""Notes, reminders and timers."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from tools.registry import Tool, ToolContext, ToolRegistry

log = logging.getLogger(__name__)


class Scheduler:
    """Timers and reminders. Persisted to a local JSON file so reminders survive restarts."""

    def __init__(self, path: Path, notify: Callable[[str], None]):
        self.path = Path(path)
        self.notify = notify
        self._lock = threading.Lock()
        self._items: list[dict] = []
        self._next_id = 1
        self._stop = threading.Event()
        self._load()
        threading.Thread(target=self._loop, daemon=True, name="scheduler").start()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._items = data.get("items", [])
            self._next_id = max([i["id"] for i in self._items] + [0]) + 1
        except (OSError, ValueError, KeyError):
            self._items = []

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"items": self._items}), encoding="utf-8")
        except OSError:
            log.exception("could not save reminders")

    def add(self, due_ts: float, message: str, kind: str) -> int:
        with self._lock:
            item = {"id": self._next_id, "due": due_ts, "message": message, "kind": kind}
            self._next_id += 1
            self._items.append(item)
            self._save()
        return item["id"]

    def cancel(self, item_id: int) -> bool:
        with self._lock:
            n = len(self._items)
            self._items = [i for i in self._items if i["id"] != item_id]
            self._save()
            return len(self._items) < n

    def pending(self) -> list[dict]:
        with self._lock:
            return sorted(self._items, key=lambda i: i["due"])

    def _loop(self) -> None:
        while not self._stop.wait(1.0):
            now = time.time()
            with self._lock:
                due = [i for i in self._items if i["due"] <= now]
                if due:
                    self._items = [i for i in self._items if i["due"] > now]
                    self._save()
            for i in due:
                late = " (this one was missed while I was off)" if now - i["due"] > 120 else ""
                try:
                    self.notify(f"{'Timer' if i['kind'] == 'timer' else 'Reminder'}: {i['message']}{late}")
                except Exception:
                    log.exception("notify failed")

    def stop(self) -> None:
        self._stop.set()


def _fmt_delta(seconds: float) -> str:
    s = int(max(0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return " ".join(p for p in (f"{h}h" if h else "", f"{m}m" if m else "", f"{sec}s" if sec and not h else "") if p) or "0s"


def set_timer(ctx: ToolContext, seconds: int, label: str = "Time is up") -> str:
    seconds = int(seconds)
    if not 1 <= seconds <= 86400:
        raise ValueError("Timers must be between 1 second and 24 hours.")
    tid = ctx.scheduler.add(time.time() + seconds, label, "timer")
    return f"Timer #{tid} set for {_fmt_delta(seconds)}."


def set_reminder(ctx: ToolContext, message: str, in_minutes: float = 0, at: str = "") -> str:
    """Either in_minutes, or `at` as local ISO time (YYYY-MM-DDTHH:MM)."""
    if at:
        try:
            due = datetime.fromisoformat(at).timestamp()
        except ValueError as e:
            raise ValueError("'at' must look like 2026-12-09T18:30.") from e
    elif in_minutes:
        due = time.time() + float(in_minutes) * 60
    else:
        raise ValueError("Give either in_minutes or at.")
    if due <= time.time():
        raise ValueError("That time is already in the past.")
    rid = ctx.scheduler.add(due, message, "reminder")
    return f"Reminder #{rid} set for {datetime.fromtimestamp(due):%A %H:%M}: {message}"


def list_reminders(ctx: ToolContext, **_) -> str:
    items = ctx.scheduler.pending()
    if not items:
        return "No active timers or reminders."
    now = time.time()
    return "\n".join(f"#{i['id']} {i['kind']} in {_fmt_delta(i['due'] - now)}: {i['message']}" for i in items)


def cancel_reminder(ctx: ToolContext, id: int) -> str:
    return f"Cancelled #{id}." if ctx.scheduler.cancel(int(id)) else f"No timer or reminder #{id}."


def take_note(ctx: ToolContext, text: str) -> str:
    path = ctx.workspace / "notes.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"- [{datetime.now():%Y-%m-%d %H:%M}] {text.strip()}\n")
    return "Noted."


def read_notes(ctx: ToolContext, **_) -> str:
    path = ctx.workspace / "notes.md"
    if not path.exists():
        return "There are no notes yet."
    return "\n".join(path.read_text(encoding="utf-8").splitlines()[-30:])


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool("set_timer", "Start a countdown timer.", {"seconds": {"type": "integer"}, "label": S}, ["seconds"], set_timer))
    reg.register(Tool(
        "set_reminder", "Set a reminder, either in N minutes or at a specific local time. Use the current time from the system prompt to compute 'at'.",
        {"message": S, "in_minutes": {"type": "number"}, "at": {"type": "string", "description": "Local ISO time e.g. 2026-12-09T18:30"}},
        ["message"], set_reminder))
    reg.register(Tool("list_reminders", "List active timers and reminders.", {}, [], list_reminders))
    reg.register(Tool("cancel_reminder", "Cancel a timer or reminder by its number.", {"id": {"type": "integer"}}, ["id"], cancel_reminder))
    reg.register(Tool("take_note", "Save a note for the user.", {"text": S}, ["text"], take_note))
    reg.register(Tool("read_notes", "Read the user's most recent notes.", {}, [], read_notes, sensitive=True, untrusted="notes", audit_kind="file"))
