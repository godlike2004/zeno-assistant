"""Volume, brightness and screenshots."""
from __future__ import annotations

import ctypes
import sys
from datetime import datetime

from tools.registry import Tool, ToolContext, ToolRegistry

_VK = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}


def _endpoint():
    """pycaw master-volume endpoint (handles both old and new pycaw APIs)."""
    from pycaw.pycaw import AudioUtilities

    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):
        return dev.EndpointVolume
    from comtypes import CLSCTX_ALL
    from ctypes import POINTER, cast
    from pycaw.pycaw import IAudioEndpointVolume

    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def _press(vk: int, times: int = 1) -> None:
    u = ctypes.windll.user32
    for _ in range(times):
        u.keybd_event(vk, 0, 0, 0)
        u.keybd_event(vk, 0, 2, 0)


def volume(ctx: ToolContext, action: str, level: int = 0) -> str:
    """action: get | set | up | down | mute | unmute"""
    if sys.platform != "win32":
        raise RuntimeError("Volume control is only supported on Windows.")
    try:
        ep = _endpoint()
    except Exception:
        ep = None  # pycaw missing: fall back to media keys (2% per press)
    if ep is None:
        if action in ("up", "down"):
            _press(_VK[action], 5)
            return f"Volume {action} (approximate)."
        if action in ("mute", "unmute"):
            _press(_VK["mute"])
            return "Toggled mute."
        raise RuntimeError("Exact volume needs pycaw (pip install pycaw).")
    cur = round(ep.GetMasterVolumeLevelScalar() * 100)
    if action == "get":
        return f"Volume is {cur}%{' (muted)' if ep.GetMute() else ''}."
    if action == "mute" or action == "unmute":
        ep.SetMute(1 if action == "mute" else 0, None)
        return "Muted." if action == "mute" else "Unmuted."
    if action == "up":
        level = cur + 10
    elif action == "down":
        level = cur - 10
    elif action != "set":
        raise ValueError("action must be get, set, up, down, mute or unmute.")
    level = max(0, min(100, int(level)))
    ep.SetMasterVolumeLevelScalar(level / 100, None)
    return f"Volume set to {level}%."


def brightness(ctx: ToolContext, action: str, level: int = 0) -> str:
    """action: get | set | up | down"""
    try:
        import screen_brightness_control as sbc
    except ImportError as e:
        raise RuntimeError("Brightness control needs screen-brightness-control (pip install screen-brightness-control).") from e
    cur = sbc.get_brightness()
    cur = int(cur[0] if isinstance(cur, list) else cur)
    if action == "get":
        return f"Brightness is {cur}%."
    if action == "up":
        level = cur + 15
    elif action == "down":
        level = cur - 15
    elif action != "set":
        raise ValueError("action must be get, set, up or down.")
    level = max(0, min(100, int(level)))
    sbc.set_brightness(level)
    return f"Brightness set to {level}%."


def screenshot(ctx: ToolContext, **_) -> str:
    """Save a screenshot into the workspace. The image is NOT sent to the model (vision mode is separate)."""
    from PIL import ImageGrab

    out_dir = ctx.workspace / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"zeno_{datetime.now():%Y%m%d_%H%M%S}.png"
    ctx.indicate("screen", True)
    try:
        ImageGrab.grab(all_screens=True).save(path)
    finally:
        ctx.indicate("screen", False)
    return f"Screenshot saved as screenshots/{path.name} in the workspace."


def register(reg: ToolRegistry) -> None:
    act = {"type": "string", "enum": ["get", "set", "up", "down", "mute", "unmute"]}
    reg.register(Tool(
        "volume", "Get or change the system volume (set a level 0-100, up, down, mute, unmute).",
        {"action": act, "level": {"type": "integer", "description": "0-100, only for 'set'"}}, ["action"],
        volume, side_effect=True,
    ))
    reg.register(Tool(
        "brightness", "Get or change screen brightness (set a level 0-100, up, down).",
        {"action": {"type": "string", "enum": ["get", "set", "up", "down"]},
         "level": {"type": "integer", "description": "0-100, only for 'set'"}}, ["action"],
        brightness, side_effect=True,
    ))
    reg.register(Tool(
        "take_screenshot", "Take a screenshot and save it in the workspace folder (only when the user asks).",
        {}, [], screenshot, sensitive=True, side_effect=True,
    ))
