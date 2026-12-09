"""Play music/YouTube and control media playback."""
from __future__ import annotations

import ctypes
import re
import sys
import urllib.parse
import webbrowser

from tools.registry import Tool, ToolContext, ToolRegistry
from tools.web import http_get

_MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}


def play_youtube(ctx: ToolContext, query: str) -> str:
    """Open the top YouTube result for a song/video in the browser (falls back to the search page)."""
    q = urllib.parse.quote(query.strip())
    search = f"https://www.youtube.com/results?search_query={q}"
    try:
        html = http_get(search, max_bytes=4_000_000)[0].decode("utf-8", errors="replace")
        m = re.search(r'"videoId":"([\w-]{11})"', html)
    except ValueError:
        m = None
    url = f"https://www.youtube.com/watch?v={m.group(1)}" if m else search
    webbrowser.open(url)
    return f"Opened YouTube for '{query}'." if m else f"Opened YouTube search results for '{query}'."


def media_control(ctx: ToolContext, action: str) -> str:
    if action not in _MEDIA_KEYS:
        raise ValueError(f"Action must be one of {', '.join(_MEDIA_KEYS)}.")
    if sys.platform != "win32":
        raise RuntimeError("Media keys are only supported on Windows.")
    vk = _MEDIA_KEYS[action]
    u = ctypes.windll.user32
    u.keybd_event(vk, 0, 0, 0)
    u.keybd_event(vk, 0, 2, 0)  # key up
    return f"Sent {action.replace('_', '/')}."


def register(reg: ToolRegistry) -> None:
    reg.register(Tool(
        "play_youtube", "Play a song, music or video by opening it on YouTube. Use for any 'play ...' request.",
        {"query": {"type": "string", "description": "Song/artist/video to play"}}, ["query"],
        play_youtube, side_effect=True,
    ))
    reg.register(Tool(
        "media_control", "Control whatever media is playing: play_pause, next, previous, stop.",
        {"action": {"type": "string", "enum": list(_MEDIA_KEYS)}}, ["action"], media_control, side_effect=True,
    ))
