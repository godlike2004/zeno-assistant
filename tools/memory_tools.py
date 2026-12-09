"""Tools for the persistent memory (facts and preferences) and the daily briefing."""
from __future__ import annotations

import logging
import time
from datetime import datetime

from tools import productivity, web
from tools.registry import Tool, ToolContext, ToolRegistry

log = logging.getLogger(__name__)


def _store(ctx: ToolContext):
    if ctx.store is None:
        raise RuntimeError("Persistent memory is switched off.")
    return ctx.store


def remember(ctx: ToolContext, topic: str, fact: str) -> str:
    key = _store(ctx).remember(topic, fact)
    return f"Saved to memory: {key} = {fact.strip()}. (Tell the user you will remember it.)"


def forget_fact(ctx: ToolContext, topic: str) -> str:
    return "Forgotten." if _store(ctx).forget(topic) else f"I had nothing stored under '{topic}'."


def list_memories(ctx: ToolContext, **_) -> str:
    return _store(ctx).prompt_block() or "I don't have anything stored yet."


def daily_briefing(ctx: ToolContext, **_) -> str:
    """Date, weather, headlines, pending reminders and recent notes, gathered locally and in one go."""
    parts = [f"Date and time: {datetime.now():%A, %d %B %Y, %H:%M}."]

    if web.default_city(ctx):
        try:
            parts.append("Weather: " + web.get_weather(ctx))
        except Exception as e:
            log.info("briefing weather failed: %s", e)
            parts.append("Weather: unavailable right now.")
    else:
        parts.append("Weather: no home city is set (the user can say 'remember my city is ...' or edit config.yaml).")

    try:
        parts.append("Top headlines:\n" + "\n".join(web.get_news(ctx).splitlines()[:4]))
    except Exception as e:
        log.info("briefing news failed: %s", e)
        parts.append("Headlines: unavailable right now.")

    if ctx.scheduler:
        items = ctx.scheduler.pending()
        if items:
            now = time.time()
            parts.append("Upcoming reminders and timers:\n" + "\n".join(
                f"- {i['kind']} in {productivity._fmt_delta(i['due'] - now)}: {i['message']}" for i in items[:5]))
        else:
            parts.append("Upcoming reminders and timers: none.")

    notes = ctx.workspace / "notes.md"
    if notes.exists():
        recent = notes.read_text(encoding="utf-8").splitlines()[-3:]
        if recent:
            parts.append("Most recent notes:\n" + "\n".join(recent))

    return "\n\n".join(parts)


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool(
        "remember",
        "Save a lasting fact or preference about the user (e.g. topic 'favourite music', fact 'lo-fi'). "
        "Only when the user asks you to remember something or states a lasting preference. Never store secrets.",
        {"topic": {"type": "string", "description": "Short label, e.g. 'home city'"},
         "fact": {"type": "string", "description": "The value to remember"}},
        ["topic", "fact"], remember, side_effect=True,
    ))
    reg.register(Tool("forget_fact", "Delete one remembered fact by its topic.", {"topic": S}, ["topic"], forget_fact, side_effect=True))
    reg.register(Tool("list_memories", "List everything remembered about the user.", {}, [], list_memories))
    reg.register(Tool(
        "daily_briefing",
        "Gather the user's morning briefing: date, weather, headlines, reminders and notes. Use for 'daily briefing', "
        "'brief me', 'good morning' or 'what's my day look like'.",
        {}, [], daily_briefing, untrusted="briefing",
    ))
