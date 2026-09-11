"""Safe, reversible optimizations for MCP tool definitions.

Every transform is conservative: it reduces tokens WITHOUT changing tool
semantics. The following are never altered:
- tool names (agents match on them)
- required fields, enums, types, and value constraints (minimum/maximum/format)

Description *rewriting* is intentionally NOT performed in v1 (it could change
tool-selection behavior); only trimming and whitespace normalization are applied.
Rewriting suggestions surface as findings instead.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass


@dataclass
class OptimizeOptions:
    """Toggles for the optimization pass."""

    max_description_chars: int = 300
    trim_descriptions: bool = True
    collapse_whitespace: bool = True
    prune_redundant_schema_keys: bool = True


def _description_key(tool: dict) -> tuple:
    """Return (container, key) for the tool's description, or (None, None)."""
    if "description" in tool:
        return (tool, "description")
    fn = tool.get("function")
    if isinstance(fn, dict) and "description" in fn:
        return (fn, "description")
    return (None, None)


def _schema_of(tool: dict) -> dict:
    for key in ("inputSchema", "input_schema", "parameters"):
        if key in tool and isinstance(tool[key], dict):
            return tool[key]
        fn = tool.get("function", {})
        if isinstance(fn, dict) and key in fn and isinstance(fn[key], dict):
            return fn[key]
    return {}


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _trim_to_sentence(text: str, limit: int) -> str:
    """Trim text to <= limit chars, preferring a sentence boundary."""
    if len(text) <= limit:
        return text
    window = text[:limit]
    # Prefer the last sentence terminator within the window.
    m = list(re.finditer(r"[.!?](?:\s|$)", window))
    if m:
        return window[: m[-1].end()].strip()
    # Otherwise cut on the last word boundary.
    cut = window.rsplit(" ", 1)[0].strip()
    return (cut + "\u2026") if cut else window.strip()


def optimize(tools, options: OptimizeOptions | None = None):
    """Return an OptimizationResult with a leaner copy of the tools payload.

    The source list is never mutated; a deep copy is transformed and returned.
    """
    from . import estimate_tokens, measure_server, OptimizationResult
    from .findings import diagnose

    options = options or OptimizeOptions()
    before = measure_server(tools).total_tokens
    findings = diagnose(tools)

    new_tools = copy.deepcopy(tools)
    applied: list[str] = []

    for tool in new_tools:
        # --- description transforms ---
        container, key = _description_key(tool)
        if container is not None:
            desc = container[key] or ""
            original = desc
            if options.collapse_whitespace:
                desc = _collapse_ws(desc)
            if options.trim_descriptions:
                desc = _trim_to_sentence(desc, options.max_description_chars)
            if desc != original:
                container[key] = desc
                if "trim_descriptions" not in applied and len(desc) < len(original):
                    applied.append("trim_descriptions")
                if "collapse_whitespace" not in applied:
                    applied.append("collapse_whitespace")

        # --- schema key pruning (safe keys only) ---
        if options.prune_redundant_schema_keys:
            schema = _schema_of(tool)
            props = schema.get("properties")
            if isinstance(props, dict):
                for spec in props.values():
                    if not isinstance(spec, dict):
                        continue
                    # Drop default=null (no semantic effect).
                    if "default" in spec and spec["default"] is None:
                        del spec["default"]
                        if "prune_redundant_schema_keys" not in applied:
                            applied.append("prune_redundant_schema_keys")
                    # Drop empty description strings.
                    if "description" in spec and not str(spec["description"]).strip():
                        del spec["description"]
                        if "prune_redundant_schema_keys" not in applied:
                            applied.append("prune_redundant_schema_keys")

    after = measure_server(new_tools).total_tokens
    return OptimizationResult(
        tools=new_tools,
        before_tokens=before,
        after_tokens=after,
        findings=findings,
        applied=applied,
    )
