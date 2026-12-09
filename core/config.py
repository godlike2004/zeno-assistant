"""Config loading and logging setup."""
from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """config.yaml is missing or invalid (message is safe to show the user)."""


class Config:
    """Read-only wrapper over config.yaml with dotted-key access."""

    def __init__(self, data: dict | None = None):
        self._data = data or {}

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        p = Path(path) if path else ROOT / "config.yaml"
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except FileNotFoundError as e:
            raise ConfigError(f"Config file not found: {p}") from e
        except yaml.YAMLError as e:
            raise ConfigError(f"{p.name} isn't valid YAML: {e}") from e
        if not isinstance(data, dict):
            raise ConfigError(f"{p.name} must contain key: value settings at the top level.")
        return cls(data)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return default if node is None else node

    def path(self, dotted: str, default: str) -> Path:
        """Resolve a configured path relative to the project root."""
        p = Path(self.get(dotted, default))
        return p if p.is_absolute() else ROOT / p


_KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")


def redact(text: str) -> str:
    """Scrub API-key-looking strings and the real key from `.env`, if loaded."""
    text = _KEY_PATTERN.sub("[REDACTED]", text)
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if len(key) >= 8:
        text = text.replace(key, "[REDACTED]")
    return text


class _RedactingFormatter(logging.Formatter):
    """Redacts the final line, including formatted tracebacks, so no key can reach the log file."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging(cfg: Config) -> None:
    log_path = cfg.path("logging.file", "logs/zeno.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(_RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, str(cfg.get("logging.level", "INFO")).upper(), logging.INFO))
    for noisy in ("httpx", "httpcore", "urllib3", "faster_whisper", "comtypes"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
