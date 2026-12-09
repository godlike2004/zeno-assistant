"""Open/close whitelisted apps and open websites. No arbitrary command execution."""
from __future__ import annotations

import os
import re
import subprocess
import webbrowser
from difflib import get_close_matches
from urllib.parse import urlparse

from tools.registry import Tool, ToolContext, ToolRegistry

# Never closable even if someone adds them to the whitelist (would kill the desktop shell).
_NEVER_CLOSE = {"explorer.exe"}

_DEFAULT_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
}
_DEFAULT_SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "maps": "https://maps.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "wikipedia": "https://www.wikipedia.org",
}


def _apps(ctx: ToolContext) -> dict[str, str]:
    cfg = ctx.cfg.get("apps.allowed", None) or _DEFAULT_APPS
    return {str(k).lower(): str(v) for k, v in cfg.items()}


def _sites(ctx: ToolContext) -> dict[str, str]:
    cfg = ctx.cfg.get("websites.shortcuts", None) or _DEFAULT_SITES
    return {str(k).lower(): str(v) for k, v in cfg.items()}


def _match_app(ctx: ToolContext, name: str) -> tuple[str, str]:
    apps = _apps(ctx)
    key = re.sub(r"^(the|my)\s+", "", name.strip().lower())
    if key not in apps:
        close = get_close_matches(key, apps.keys(), n=1, cutoff=0.8)
        if not close:
            raise ValueError(f"'{name}' is not on my allowed apps list. Allowed: {', '.join(sorted(apps))}.")
        key = close[0]
    return key, apps[key]


def open_app(ctx: ToolContext, name: str) -> str:
    key, exe = _match_app(ctx, name)
    os.startfile(exe)  # ShellExecute: resolves registered apps; takes no arguments
    return f"Opened {key}."


def close_app(ctx: ToolContext, name: str) -> str:
    key, exe = _match_app(ctx, name)
    if exe.lower() in _NEVER_CLOSE:
        raise ValueError(f"I won't close {key}.")
    r = subprocess.run(["taskkill", "/IM", exe], capture_output=True, text=True, timeout=10)  # graceful, no /F
    return f"Asked {key} to close." if r.returncode == 0 else f"{key} doesn't seem to be running."


def _resolve_site(ctx: ToolContext, site: str) -> tuple[str, bool]:
    """Return (url, trusted). Trusted = one of the configured shortcuts."""
    sites = _sites(ctx)
    s = site.strip()
    if s.lower() in sites:
        return sites[s.lower()], True
    if re.match(r"^[a-z][a-z0-9+.\-]*:(?!\d|//)", s, re.I):  # javascript:, mailto:, data: ... (not host:port)
        raise ValueError("Only normal web addresses (http/https) can be opened.")
    if "://" not in s:
        s = "https://" + s
    u = urlparse(s)
    if u.scheme not in ("http", "https") or not u.hostname or "." not in u.hostname or re.search(r"\s", s):
        raise ValueError("Only normal web addresses (http/https) can be opened.")
    host = u.hostname.lower()
    trusted = any(urlparse(v).hostname == host for v in sites.values()) and u.scheme == "https"
    return s, trusted


def open_website(ctx: ToolContext, site: str) -> str:
    url, _ = _resolve_site(ctx, site)
    webbrowser.open(url)
    return f"Opened {urlparse(url).hostname}."


def _confirm_site(ctx: ToolContext):
    def q(args: dict) -> str | None:
        try:
            url, trusted = _resolve_site(ctx, str(args.get("site", "")))
        except ValueError:
            return None  # the tool itself will report the error
        return None if trusted else f"Open {urlparse(url).hostname} in your browser?"

    return q


def register(reg: ToolRegistry) -> None:
    ctx = reg.ctx
    names = ", ".join(sorted(_apps(ctx)))
    reg.register(Tool(
        "open_app", f"Open an application from the user's allowed list: {names}.",
        {"name": {"type": "string", "description": "App name, e.g. 'notepad'"}}, ["name"],
        open_app, side_effect=True,
    ))
    reg.register(Tool(
        "close_app", "Close an allowed application (asks the user to confirm first).",
        {"name": {"type": "string"}}, ["name"], close_app,
        confirm=lambda a: f"Close {a.get('name')}? Unsaved work in it could be lost.", side_effect=True,
    ))
    reg.register(Tool(
        "open_website", "Open a website in the browser. Accepts a shortcut name (youtube, gmail, github...) or a URL.",
        {"site": {"type": "string", "description": "Shortcut name or https URL"}}, ["site"],
        open_website, confirm=_confirm_site(ctx), side_effect=True,
    ))
