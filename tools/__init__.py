"""Tool registration. Each module exposes register(registry)."""
from __future__ import annotations

from tools.registry import ToolContext, ToolRegistry


def build_registry(ctx: ToolContext) -> ToolRegistry:
    from tools import apps, comms, files, media, memory_tools, productivity, system, vision, web

    reg = ToolRegistry(ctx)
    for module in (apps, web, system, media, productivity, files, comms, memory_tools, vision):
        module.register(reg)
    return reg
