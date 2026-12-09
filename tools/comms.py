"""Draft emails and WhatsApp messages.

Zeno never sends anything itself. After you confirm, the draft is opened pre-filled in your mail
app / WhatsApp, and YOU press Send there.
"""
from __future__ import annotations

import re
import urllib.parse
import webbrowser

from tools.registry import Tool, ToolContext, ToolRegistry

_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def _clip(s: str, n: int = 200) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 3] + "..."


def draft_email(ctx: ToolContext, to: str, subject: str, body: str) -> str:
    if not _EMAIL.match(to.strip()):
        raise ValueError("That doesn't look like a valid email address.")
    url = "mailto:%s?subject=%s&body=%s" % (
        urllib.parse.quote(to.strip()), urllib.parse.quote(subject), urllib.parse.quote(body),
    )
    if len(url) > 1900:
        raise ValueError("That email is too long to open as a draft. Shorten it.")
    webbrowser.open(url)
    return "The draft is open in the mail app. Nothing has been sent; the user must press Send."


def draft_whatsapp(ctx: ToolContext, phone: str, message: str) -> str:
    digits = re.sub(r"[\s\-()]", "", phone)
    if not re.fullmatch(r"\+?\d{8,15}", digits):
        raise ValueError("I need the phone number with country code, like +919876543210.")
    webbrowser.open(f"https://wa.me/{digits.lstrip('+')}?text={urllib.parse.quote(message)}")
    return "The WhatsApp draft is open. Nothing has been sent; the user must press Send."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool(
        "draft_email", "Draft an email. Opens it pre-filled in the user's mail app after they confirm; it is never sent automatically.",
        {"to": S, "subject": S, "body": S}, ["to", "subject", "body"], draft_email,
        confirm=lambda a: f"Open an email draft to {a.get('to')} with subject '{_clip(a.get('subject',''), 60)}' saying: {_clip(a.get('body',''))}. Go ahead?",
        side_effect=True,
    ))
    reg.register(Tool(
        "draft_whatsapp", "Draft a WhatsApp message. Opens it pre-filled after the user confirms; it is never sent automatically.",
        {"phone": {"type": "string", "description": "Number with country code"}, "message": S}, ["phone", "message"], draft_whatsapp,
        confirm=lambda a: f"Open a WhatsApp draft to {a.get('phone')} saying: {_clip(a.get('message',''))}. Go ahead?",
        side_effect=True,
    ))
