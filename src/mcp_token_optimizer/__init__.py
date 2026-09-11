"""MCP Token Optimizer — measure and shrink the token footprint of MCP tool definitions.

Public API:
- estimate_tokens(obj)      : heuristic token count for a string or JSON-able object
- measure_server(tools)     : ServerFootprint — total + per-tool token estimates
- diagnose(tools)           : list[Finding] — named bloat sources
- optimize(tools, options)  : OptimizationResult — leaner tools + savings + report

Zero runtime dependencies (standard library only). Heuristic token estimates are
model-agnostic and intended for relative comparison and before/after savings, not
billing-exact counts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .findings import Finding, diagnose
from .optimizers import OptimizeOptions, optimize

__all__ = [
    "estimate_tokens",
    "measure_server",
    "ToolFootprint",
    "ServerFootprint",
    "Finding",
    "diagnose",
    "OptimizeOptions",
    "optimize",
    "OptimizationResult",
]


# =============================================================================
# TOKEN ESTIMATION (heuristic, zero-dependency)
# =============================================================================

def estimate_tokens(obj: Any) -> int:
    """Estimate the token count of a string or JSON-able object.

    Blends the ~4-chars-per-token heuristic with a structural token count so
    that punctuation-heavy JSON (braces, quotes, colons) is not undercounted.
    Model-agnostic — use for relative comparison and before/after deltas, not
    billing-exact counts.
    """
    if not isinstance(obj, str):
        text = json.dumps(obj, ensure_ascii=False)
    else:
        text = obj

    if not text:
        return 0

    # Component 1: classic characters/4 heuristic.
    char_estimate = len(text) / 4.0

    # Component 2: structural token count — words plus standalone punctuation,
    # which BPE tokenizers tend to split on.
    word_count = 0
    in_word = False
    punct_count = 0
    for ch in text:
        if ch.isalnum() or ch == "_":
            if not in_word:
                word_count += 1
                in_word = True
        else:
            in_word = False
            if not ch.isspace():
                punct_count += 1

    structural_estimate = word_count + 0.5 * punct_count

    # Blend the two; weights tuned to land near typical cl100k / Claude ratios.
    blended = 0.5 * char_estimate + 0.5 * structural_estimate
    return max(1, round(blended))


# =============================================================================
# MEASUREMENT
# =============================================================================

@dataclass
class ToolFootprint:
    """Token footprint of a single tool definition."""

    name: str
    total_tokens: int
    name_tokens: int
    description_tokens: int
    schema_tokens: int


@dataclass
class ServerFootprint:
    """Token footprint of a full tools/list payload."""

    total_tokens: int
    tool_count: int
    tools: list[ToolFootprint] = field(default_factory=list)

    def largest(self, n: int = 5) -> list[ToolFootprint]:
        """The n tools with the biggest footprint (descending)."""
        return sorted(self.tools, key=lambda t: t.total_tokens, reverse=True)[:n]


def _tool_name(tool: dict) -> str:
    return tool.get("name") or tool.get("function", {}).get("name", "<unnamed>")


def _tool_description(tool: dict) -> str:
    if "description" in tool:
        return tool.get("description") or ""
    return tool.get("function", {}).get("description", "") or ""


def _tool_schema(tool: dict) -> dict:
    for key in ("inputSchema", "input_schema", "parameters"):
        if key in tool:
            return tool.get(key) or {}
        fn = tool.get("function", {})
        if key in fn:
            return fn.get(key) or {}
    return {}


def measure_server(tools: list[dict]) -> ServerFootprint:
    """Measure the token footprint of a tools/list payload (list of tool dicts)."""
    footprints: list[ToolFootprint] = []
    for tool in tools:
        name = _tool_name(tool)
        desc = _tool_description(tool)
        schema = _tool_schema(tool)
        name_tok = estimate_tokens(name)
        desc_tok = estimate_tokens(desc)
        schema_tok = estimate_tokens(schema) if schema else 0
        # Whole-tool estimate (captures envelope/keys), floored at the sum of parts.
        whole = estimate_tokens(tool)
        total = max(whole, name_tok + desc_tok + schema_tok)
        footprints.append(
            ToolFootprint(
                name=name,
                total_tokens=total,
                name_tokens=name_tok,
                description_tokens=desc_tok,
                schema_tokens=schema_tok,
            )
        )
    total_tokens = sum(f.total_tokens for f in footprints)
    return ServerFootprint(total_tokens=total_tokens, tool_count=len(footprints), tools=footprints)


@dataclass
class OptimizationResult:
    """Result of optimizing a tools/list payload."""

    tools: list[dict]
    before_tokens: int
    after_tokens: int
    findings: list[Finding] = field(default_factory=list)
    applied: list[str] = field(default_factory=list)

    @property
    def saved_tokens(self) -> int:
        return self.before_tokens - self.after_tokens

    @property
    def saved_pct(self) -> float:
        if self.before_tokens == 0:
            return 0.0
        return 100.0 * self.saved_tokens / self.before_tokens
