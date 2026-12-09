"""Read files (whitelisted folders only) and the clipboard (only when the user asks).

Everything returned is untrusted data, logged to the audit log by size, and blocked by privacy mode.
"""
from __future__ import annotations

from core.safepaths import PathDenied, PathPolicy
from tools.registry import Tool, ToolContext, ToolRegistry

_TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log", ".py", ".js", ".ts", ".html", ".css", ".yaml", ".yml", ".ini", ".xml", ".toml"}


def policy_from_config(ctx: ToolContext) -> PathPolicy:
    dirs = ctx.cfg.get("files.allowed_folders", None)
    if not dirs:
        return PathPolicy([ctx.workspace])
    from core.config import ROOT
    from pathlib import Path

    out = []
    for d in dirs:
        p = Path(str(d)).expanduser()
        out.append(p if p.is_absolute() else ROOT / p)
    return PathPolicy(out)


def list_files(ctx: ToolContext, folder: str = "") -> str:
    pol: PathPolicy = ctx.policy
    try:
        base = pol.resolve(folder) if folder else pol.base
    except PathDenied as e:
        return f"Denied: {e}"
    if not base.is_dir():
        return "That folder doesn't exist."
    names = []
    for p in sorted(base.iterdir()):
        try:
            pol.resolve(str(p))
        except PathDenied:
            continue  # hide blocked entries entirely
        names.append(p.name + ("/" if p.is_dir() else ""))
    return "\n".join(names[:100]) or "The folder is empty."


def read_file(ctx: ToolContext, path: str) -> str:
    pol: PathPolicy = ctx.policy
    try:
        real = pol.resolve(path)
    except PathDenied as e:
        return f"Denied: {e}"
    if not real.is_file():
        return "That file doesn't exist."
    if real.suffix.lower() not in _TEXT_SUFFIXES:
        return f"I can only read text files ({', '.join(sorted(_TEXT_SUFFIXES))})."
    limit = int(ctx.cfg.get("files.max_chars", 20000))
    if real.stat().st_size > 2_000_000:
        return "That file is too large to read."
    try:
        text = real.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "That file isn't valid UTF-8 text."
    note = f"\n[truncated to {limit} characters]" if len(text) > limit else ""
    return text[:limit] + note


def read_clipboard(ctx: ToolContext, **_) -> str:
    import pyperclip

    text = pyperclip.paste()
    if not text.strip():
        return "The clipboard is empty or doesn't contain text."
    limit = int(ctx.cfg.get("files.max_chars", 20000))
    return text[:limit]


def register(reg: ToolRegistry) -> None:
    ctx = reg.ctx
    ctx.policy = policy_from_config(ctx)
    S = {"type": "string"}
    reg.register(Tool("list_files", "List files in the user's allowed workspace folder (or a subfolder).",
                      {"folder": S}, [], list_files, sensitive=True, audit_kind="file"))
    reg.register(Tool("read_file", "Read a text file from the allowed workspace folder so it can be summarized or answered about. Path is relative to the workspace.",
                      {"path": S}, ["path"], read_file, sensitive=True, untrusted="file", audit_kind="file"))
    reg.register(Tool("read_clipboard", "Read the text currently on the clipboard. Only when the user explicitly asks.",
                      {}, [], read_clipboard, sensitive=True, untrusted="clipboard", audit_kind="clipboard"))
