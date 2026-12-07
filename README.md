# mcp-token-optimizer

Measure and shrink the **token footprint of MCP tool definitions** — safely, with zero runtime dependencies.

Every MCP server advertises its tools through a `tools/list` response (name + description + JSON Schema per tool). An agent must load **all** of that into its context window before doing any work. Verbose servers can burn tens of thousands of tokens on tool boilerplate alone — and loading several servers compounds it. This tool measures that footprint, diagnoses where the bloat is, and produces a leaner payload **without changing what any tool does**.

Part of a three-repo MCP toolkit:
[mcp-enterprise-patterns](https://github.com/j-newcom/mcp-enterprise-patterns) (build servers well) → [mcp-client-testing](https://github.com/j-newcom/mcp-client-testing) (test them) → **mcp-token-optimizer** (make them lean).

## Why This Exists

MCP bloat is usually accidental — copy-pasted description boilerplate, over-long prose, `"default": null` and empty-string schema keys, deeply nested schemas. The cost is real: tokens spent on tool definitions are tokens unavailable for the actual task. As teams shift toward context engineering, trimming this footprint is low-hanging fruit.

## Quick Start

```bash
pip install -e ".[dev]"

# Measure the footprint, per tool
mcp-token-optimizer measure examples/bloated_server.json

# See where the bloat is
mcp-token-optimizer diagnose examples/bloated_server.json

# Produce a leaner payload and report savings
mcp-token-optimizer optimize examples/bloated_server.json --out tools.optimized.json

# Or rewrite a file in place. The original is saved as my_tools.json.bak
mcp-token-optimizer optimize my_tools.json --in-place
```

Or from Python:

```python
from mcp_token_optimizer import measure_server, diagnose, optimize, OptimizeOptions

tools = [...]  # a tools/list payload (list of tool dicts)

footprint = measure_server(tools)
print(footprint.total_tokens, "tokens across", footprint.tool_count, "tools")

for finding in diagnose(tools):
    print(finding.kind, finding.tool, finding.detail)

result = optimize(tools, OptimizeOptions(max_description_chars=300))
print(f"Saved {result.saved_tokens} tokens ({result.saved_pct:.1f}%)")
optimized_tools = result.tools   # a new list; the source is never mutated
```

On the bundled synthetic `bloated_server.json`, the optimizer achieves a **~42% token reduction** with zero semantic changes.

## What It Detects

| Finding | Meaning |
|---------|---------|
| `long_description` | Description longer than the threshold (default 300 chars) — the first sentence usually carries the signal |
| `boilerplate_repetition` | The same phrasing repeated across many tools' descriptions |
| `verbose_schema` | Redundant/empty schema keys (`"default": null`, empty descriptions) |
| `redundant_name_in_description` | Description just restates the tool name |
| `deep_nesting` | Schema nested deeper than needed |

## What It Optimizes (safely)

- **Trim descriptions** to a sentence boundary at the configured limit
- **Collapse whitespace** in descriptions
- **Prune redundant schema keys** (`default: null`, empty descriptions)

Description **rewriting** (beyond trimming) is intentionally *report-only* in v1 — it could change tool-selection behavior, so it's surfaced as a finding rather than applied automatically.

## Safety Guarantees

The optimizer **never** changes what a tool does. It will not:

- alter or remove tool **names** (agents match on them)
- remove **required** fields, **enums**, **types**, or value **constraints** (`minimum`/`maximum`/`format`)
- mutate your source payload — it returns a new list; write it out explicitly with `--out`, or use `--in-place`, which saves the original as `FILE.bak` first

These guarantees are enforced by the test suite.

## Design

- **Zero runtime dependencies** — standard library only (pytest is dev-only).
- **Heuristic token estimation** — model-agnostic, for relative comparison and before/after deltas (not billing-exact). An exact-count backend (`tiktoken`) may be added later as an optional extra.
- **Non-destructive by default** — suggests and reports; you decide what to write.

See [DESIGN.md](DESIGN.md) for the full design rationale.

## Development

```bash
pip install -e ".[dev]"
pytest -v
python examples/basic_usage.py
```

## Roadmap

- **v2:** usage-log-driven detection of unused tools (`--drop-unused`), optional `tiktoken` exact-count backend, description rewriting behind a flag, enabled only after a tool-selection accuracy check passes.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
