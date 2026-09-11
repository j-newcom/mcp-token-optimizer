"""Bloat-detection rules for MCP tool definitions.

Each rule inspects a tools/list payload and returns Finding objects describing
specific, named sources of token bloat. Findings are advisory — they explain
where tokens are going and which optimizations would help.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Finding:
    """A specific, named source of token bloat."""

    kind: str            # e.g. "long_description"
    tool: str            # tool name the finding applies to ("*" = whole server)
    detail: str          # human-readable explanation
    severity: str = "info"  # "info" | "warn"


# Tunable thresholds (kept simple and explicit).
LONG_DESCRIPTION_CHARS = 300
BOILERPLATE_MIN_TOOLS = 3          # phrase must repeat across >= this many tools
BOILERPLATE_MIN_WORDS = 4          # ignore trivially short shared phrases
DEEP_NESTING_LEVELS = 4


def _name(tool: dict) -> str:
    return tool.get("name") or tool.get("function", {}).get("name", "<unnamed>")


def _description(tool: dict) -> str:
    if "description" in tool:
        return tool.get("description") or ""
    return tool.get("function", {}).get("description", "") or ""


def _schema(tool: dict) -> dict:
    for key in ("inputSchema", "input_schema", "parameters"):
        if key in tool:
            return tool.get(key) or {}
        fn = tool.get("function", {})
        if key in fn:
            return fn.get(key) or {}
    return {}


def _first_sentence(text: str) -> str:
    m = re.search(r"[.!?]", text)
    return text[: m.start() + 1] if m else text


def check_long_descriptions(tools: list[dict]) -> list[Finding]:
    out = []
    for tool in tools:
        desc = _description(tool)
        if len(desc) > LONG_DESCRIPTION_CHARS:
            out.append(Finding(
                kind="long_description",
                tool=_name(tool),
                detail=f"description is {len(desc)} chars (> {LONG_DESCRIPTION_CHARS}); "
                       f"first sentence carries most of the signal",
                severity="warn",
            ))
    return out


def check_boilerplate_repetition(tools: list[dict]) -> list[Finding]:
    # Count sentences shared verbatim across multiple tool descriptions.
    sentence_tools: dict[str, set] = {}
    for tool in tools:
        desc = _description(tool)
        for raw in re.split(r"(?<=[.!?])\s+", desc):
            sentence = raw.strip()
            if len(sentence.split()) < BOILERPLATE_MIN_WORDS:
                continue
            sentence_tools.setdefault(sentence, set()).add(_name(tool))
    out = []
    for sentence, names in sentence_tools.items():
        if len(names) >= BOILERPLATE_MIN_TOOLS:
            preview = sentence[:60] + ("..." if len(sentence) > 60 else "")
            out.append(Finding(
                kind="boilerplate_repetition",
                tool="*",
                detail=f'phrase repeated across {len(names)} tools: "{preview}"',
                severity="warn",
            ))
    return out


def check_verbose_schema(tools: list[dict]) -> list[Finding]:
    out = []
    for tool in tools:
        schema = _schema(tool)
        redundant = []
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for field_name, spec in props.items():
                if not isinstance(spec, dict):
                    continue
                if "default" in spec and spec["default"] is None:
                    redundant.append(f"{field_name}.default=null")
                if "description" in spec and not str(spec["description"]).strip():
                    redundant.append(f"{field_name}.description=empty")
        if redundant:
            out.append(Finding(
                kind="verbose_schema",
                tool=_name(tool),
                detail="redundant schema keys: " + ", ".join(redundant),
                severity="info",
            ))
    return out


def check_redundant_name_in_description(tools: list[dict]) -> list[Finding]:
    out = []
    for tool in tools:
        name = _name(tool)
        desc = _description(tool).strip().lower()
        readable = name.replace("_", " ").replace("-", " ").lower()
        if desc and (desc == name.lower() or desc == readable):
            out.append(Finding(
                kind="redundant_name_in_description",
                tool=name,
                detail="description only restates the tool name; adds no selection signal",
                severity="info",
            ))
    return out


def _max_depth(obj, level: int = 0) -> int:
    if isinstance(obj, dict):
        return max([level] + [_max_depth(v, level + 1) for v in obj.values()])
    if isinstance(obj, list):
        return max([level] + [_max_depth(v, level + 1) for v in obj])
    return level


def check_deep_nesting(tools: list[dict]) -> list[Finding]:
    out = []
    for tool in tools:
        depth = _max_depth(_schema(tool))
        if depth > DEEP_NESTING_LEVELS:
            out.append(Finding(
                kind="deep_nesting",
                tool=_name(tool),
                detail=f"schema nests {depth} levels deep (> {DEEP_NESTING_LEVELS})",
                severity="info",
            ))
    return out


ALL_CHECKS = [
    check_long_descriptions,
    check_boilerplate_repetition,
    check_verbose_schema,
    check_redundant_name_in_description,
    check_deep_nesting,
]


def diagnose(tools: list[dict]) -> list[Finding]:
    """Run all bloat-detection rules and return the combined findings."""
    findings: list[Finding] = []
    for check in ALL_CHECKS:
        findings.extend(check(tools))
    return findings
