# mcp-token-optimizer — Design Document

**Status:** v0.1.1 implemented; v2 items open (see section 11) · **Author:** Justin Newcom (j-newcom) · **Date:** 2026-09-11 **Origin:** Suggested by Justin Muller (Principal Applied AI Architect) during PR #84 review — "an MCP optimizer focused on token minimization, because a lot of customers who jumped on the MCP bandwagon early are now stuck with bloated MCP servers that consume context windows."

---

## 1. Problem

Every MCP server advertises its capabilities through a `tools/list` response — each tool carries a `name`, `description`, and `inputSchema` (JSON Schema). An agent must load **all** of this into its context window *before doing any work*. In practice:

- A verbose server with 15–30 tools can spend **10,000–40,000+ tokens** purely on tool definitions.
- Load several servers at once and the tool boilerplate alone can consume a large fraction of the context window.
- The bloat is usually **accidental**: copy-pasted description boilerplate, over-long prose, redundant schema fragments, unused optional fields, and tools that are rarely (or never) called.

As the industry shifts toward context engineering, teams need a way to **measure** this footprint and **shrink it safely** — without breaking the agent's ability to discover and call the right tool.

## 2. Goals / Non-Goals

### Goals

- **Measure** the token footprint of an MCP server's `tools/list` payload — total and per-tool.
- **Diagnose** the specific sources of bloat (which tools, which fields).
- **Optimize** the payload with safe, reversible transformations, reporting before/after token counts and % saved.
- **Stay honest**: non-destructive by default — emit an optimized copy + a diff/report, never silently mutate the source.
- **House style**: zero runtime dependencies (stdlib only), MIT, CI on Python 3.9–3.12, `uv`-friendly, runnable example + tests. Consistent with `mcp-enterprise-patterns` and `mcp-client-testing`.

### Non-Goals

- Not a live MCP proxy/gateway — it operates on `tools/list` JSON (from a file, or captured output), not a running server connection.
- Not a tokenizer library — token counts are **heuristic estimates** (see §5), good for relative comparison and savings measurement, not billing-exact.
- Does not rewrite server *code* — it optimizes the **advertised tool definitions**.

## 3. Portfolio Fit

```
mcp-enterprise-patterns  →  build MCP servers well (config, errors, validation, observability)
mcp-client-testing       →  test that servers behave correctly
mcp-token-optimizer      →  make server tool definitions lean  ← THIS REPO

```

Would be Justin's 12th public repo under `j-newcom`.

## 4. Core Concepts

| Term | Meaning |
| --- | --- |
| **Tool footprint** | Estimated tokens for one tool's full JSON (name + description + schema). |
| **Server footprint** | Sum of all tool footprints + envelope overhead. |
| **Finding** | A specific, named bloat source (e.g. "description exceeds 300 chars", "boilerplate repeated across 8 tools"). |
| **Optimization** | A safe transform that reduces tokens (e.g. trim trailing boilerplate, collapse whitespace, drop empty schema keys). |
| **Savings** | `before_tokens - after_tokens`, absolute and %. |

## 5. Token Estimation (heuristic, zero-dep)

A blended estimator that approximates common BPE tokenizers without external libraries:

- Base: `len(text) / 4.0` (the well-known ~4 chars/token heuristic for English/JSON).
- Adjustment: blend with a word/punctuation count so structure-heavy JSON (lots of braces, quotes, colons) isn't under-counted.
- Calibrated against typical `cl100k`/Claude ratios so estimates land within a reasonable band for *relative* comparison.

> **Rationale:** the tool's value is measuring **relative** bloat and **before/after** deltas. A heuristic is model-agnostic and dependency-free. An optional `[exact]` extra could later add `tiktoken` for exact OpenAI counts — deferred, not in v1.

## 6. Bloat Findings (what it detects)

| Finding | Heuristic |
| --- | --- |
| `long_description` | Description longer than N chars (default 300) or M sentences. |
| `boilerplate_repetition` | The same sentence/phrase repeated across ≥ K tools (e.g. "Use this tool to..."). |
| `verbose_schema` | Schema contains redundant/empty keys (`"default": null`, empty `description`, restated type info). |
| `redundant_name_in_description` | Description merely restates the tool name with no added signal. |
| `unused_tool` (optional) | When a usage log is provided, tools never called in the window. |
| `deep_nesting` | Schema nesting beyond a sensible depth that inflates tokens with little agent benefit. |

## 7. Optimizations (safe transforms)

Applied conservatively; each reports its own savings and can be toggled:

1. **Trim descriptions** — cap at N chars on a sentence boundary; strip boilerplate prefixes/suffixes. Preserve the first, most informative sentence.
2. **Collapse whitespace** — normalize runs of spaces/newlines in descriptions.
3. **Prune empty/redundant schema keys** — drop `"default": null`, empty `"description": ""`, `additionalProperties` restatements that match the default.
4. **De-duplicate boilerplate** — factor repeated phrasing (report-only in v1; auto-rewrite behind a flag).
5. **Optional: drop unused tools** — only when a usage log is supplied and `--drop-unused` is set.

**Safety guardrails**

- Never removes a `required` field, an `enum`, a type, or a constraint (`minimum`/`maximum`/`format`) — anything that changes tool *semantics* is off-limits.
- Never touches tool `name`s (agents match on them).
- Output is a new file + a report; source is untouched unless `--in-place` is explicitly passed. With `--in-place` the original is saved as `FILE.bak`, and the command refuses to run if that backup already exists.

## 8. Public API (sketch)

```python
from mcp_token_optimizer import (
    estimate_tokens,        # (text|dict) -> int
    measure_server,         # tools_list -> ServerFootprint (total + per-tool)
    diagnose,               # tools_list -> list[Finding]
    optimize,               # tools_list, options -> OptimizationResult (new list + savings + report)
)

```

CLI:

```bash
mcp-token-optimizer measure  tools.json
mcp-token-optimizer diagnose tools.json
mcp-token-optimizer optimize tools.json --out tools.optimized.json --max-desc 300
mcp-token-optimizer optimize tools.json --in-place   # saves tools.json.bak first

```

## 9. Repo Layout

```
mcp-token-optimizer/
├── README.md
├── LICENSE                      # MIT
├── pyproject.toml               # stdlib-only; hatchling; py>=3.9
├── .gitignore
├── .github/workflows/ci.yml     # matrix 3.9–3.12: pytest + run example
├── src/mcp_token_optimizer/
│   ├── __init__.py              # estimate_tokens, measure_server, diagnose, optimize, dataclasses
│   ├── findings.py              # bloat-detection rules
│   ├── optimizers.py            # safe transforms
│   └── cli.py                   # argparse CLI (measure/diagnose/optimize)
├── examples/
│   ├── bloated_server.json      # synthetic over-verbose tools/list
│   └── basic_usage.py           # measure → diagnose → optimize, prints savings
└── tests/
    ├── conftest.py
    ├── test_cli.py              # CLI behavior, including --out and --in-place
    └── test_optimizer.py        # estimator sanity, findings, safety guarantees, savings > 0

```

## 10. Success Criteria (v1)

- On the synthetic `bloated_server.json`, `optimize` achieves a **meaningful token reduction** (target ≥ 30%) with **zero semantic changes** (all names, required fields, enums, constraints preserved — asserted in tests).
- `measure` per-tool numbers sum to the server total.
- Safety tests prove no `required`/`enum`/type/constraint is ever dropped.
- CI green on 3.9–3.12; example runs standalone; zero runtime deps.

## 11. Open Questions and Decisions

Confirmed Sep 11, 2026: (1) rewriting stays report-only and auto-trim is on; (2) unused-tool detection is deferred to v2; (3) the name stays `mcp-token-optimizer`; (4) the license is MIT. Still open for v2: a tool-selection accuracy check that must pass before any rewriting is applied.

Original questions:

1. **Scope of auto-rewrite:** should description **rewriting** (beyond trimming) be in v1, or report-only? Rewriting risks changing tool-selection behavior — I lean report-only for v1, auto-trim on.
2. **Unused-tool detection:** include the optional usage-log input in v1, or defer to v2?
3. **Repo name:** `mcp-token-optimizer` (clear) vs. `mcp-context-optimizer` (broader framing Muller used — "consuming context windows"). I lean `mcp-token-optimizer`.
4. **License:** MIT (matches `mcp-client-testing`) — confirm, vs Apache-2.0 like some of your others.

