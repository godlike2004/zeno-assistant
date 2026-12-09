"""Yes/no confirmation by voice or console. Anything unclear counts as NO."""
from __future__ import annotations

import re
from typing import Callable

_NO = re.compile(r"\b(no|nope|nah|don'?t|do not|stop|cancel|negative|never)\b", re.I)
_YES = re.compile(r"\b(yes|yeah|yep|yup|sure|confirm(ed)?|go ahead|do it|affirmative|proceed|okay|ok)\b", re.I)


def parse_yes_no(text: str) -> bool:
    if not text or _NO.search(text):
        return False
    return bool(_YES.search(text))


class Confirmer:
    """ask_fn(question) -> the user's raw answer text ('' if none)."""

    def __init__(self, ask_fn: Callable[[str], str]):
        self.ask_fn = ask_fn

    def __call__(self, question: str) -> bool:
        try:
            return parse_yes_no(self.ask_fn(question))
        except (EOFError, KeyboardInterrupt):
            return False
