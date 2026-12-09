"""Tool registry: the single choke point every tool call passes through.

Enforces, for every call and regardless of what the model asks for:
  * privacy mode (sensitive tools are refused),
  * confirmation for risky actions,
  * taint tracking: once untrusted content (web/file/clipboard) entered this turn,
    any side-effect tool needs confirmation,
  * audit logging of what is returned to the model (type and size only),
  * wrapping of untrusted output as data.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.audit import AuditLog
from core.config import Config
from core.privacy import PrivacyError, PrivacyState, wrap_untrusted

log = logging.getLogger(__name__)

MAX_RESULT_CHARS = 8000


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    required: list[str]
    fn: Callable[..., str]                              # fn(ctx, **args) -> str
    confirm: Callable[[dict], str | None] | None = None  # returns a question when confirmation is needed
    sensitive: bool = False                             # blocked by privacy mode (files, clipboard, screen)
    side_effect: bool = False                           # changes the world (open/close/send/play)
    untrusted: str | None = None                        # source label: output is wrapped and taints the turn
    audit_kind: str = "tool_result"


@dataclass
class ToolContext:
    cfg: Config
    privacy: PrivacyState
    audit: AuditLog
    workspace: Path
    confirm: Callable[[str], bool] = lambda q: False   # default-deny
    notify: Callable[[str], None] = print
    indicate: Callable[[str, bool], None] = lambda kind, on: None  # HUD: screen/camera/mic in use
    scheduler: Any = None
    store: Any = None   # core.store.MemoryStore (persistent facts)
    vision: Any = None  # core.vision.VisionClient
    policy: Any = None  # PathPolicy, set by tools.files
    audit_dest: str = "claude_api"
    tainted: bool = False


class ToolRegistry:
    def __init__(self, ctx: ToolContext):
        self.ctx = ctx
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def specs_claude(self) -> list[dict]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": {"type": "object", "properties": t.properties, "required": t.required},
            }
            for t in self.tools.values()
        ]

    def specs_ollama(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": {"type": "object", "properties": t.properties, "required": t.required},
                },
            }
            for t in self.tools.values()
        ]

    def new_turn(self) -> None:
        self.ctx.tainted = False

    def execute(self, name: str, args: dict | None) -> str:
        args = args if isinstance(args, dict) else {}
        tool = self.tools.get(name)
        if tool is None:
            return self._finish(Tool(name, "", {}, [], lambda c: ""), f"Error: unknown tool '{name}'.")
        try:
            if tool.sensitive:
                self.ctx.privacy.guard(tool.name)
            question = tool.confirm(args) if tool.confirm else None
            if question is None and tool.side_effect and self.ctx.tainted:
                question = (
                    f"Content from the web, a file or the clipboard was read in this request. "
                    f"Do you still want me to run '{tool.name}' with {_short(args)}?"
                )
            if question is not None and not self.ctx.confirm(question):
                log.info("tool %s declined by user", tool.name)
                return self._finish(tool, "The user declined this action. Do not retry it.")
            result = str(tool.fn(self.ctx, **args))
        except PrivacyError as e:
            return self._finish(tool, f"Blocked: {e}")
        except TypeError as e:
            log.warning("bad arguments for %s: %s", name, e)
            return self._finish(tool, f"Error: invalid arguments for {name}.")
        except (ValueError, RuntimeError) as e:  # expected, user-facing problems
            log.info("tool %s: %s", name, e)
            return self._finish(tool, f"Error: {e}")
        except Exception as e:
            log.exception("tool %s failed", name)
            return self._finish(tool, f"Error: {e}")
        if len(result) > MAX_RESULT_CHARS:
            result = result[:MAX_RESULT_CHARS] + "\n[truncated]"
        if tool.untrusted:
            self.ctx.tainted = True
            result = wrap_untrusted(tool.untrusted, result)
        return self._finish(tool, result)

    def _finish(self, tool: Tool, result: str) -> str:
        # Everything returned here is sent to the model: record type and size, never content.
        self.ctx.audit.record(tool.audit_kind, len(result), destination=self.ctx.audit_dest, note=tool.name)
        return result


def _short(args: dict) -> str:
    s = ", ".join(f"{k}={v!r}" for k, v in args.items())
    return s if len(s) <= 120 else s[:117] + "..."
