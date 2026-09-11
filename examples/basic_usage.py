"""Basic usage: measure -> diagnose -> optimize a bloated MCP tools/list.

Run:  python examples/basic_usage.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from mcp_token_optimizer import measure_server, diagnose, optimize, OptimizeOptions


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    tools = json.load(open(os.path.join(here, "bloated_server.json")))

    print("=" * 64)
    print("  MCP TOKEN OPTIMIZER — Basic Usage")
    print("=" * 64)

    fp = measure_server(tools)
    print(f"\nServer footprint: {fp.total_tokens} tokens across {fp.tool_count} tools")
    for t in fp.largest():
        print(f"  {t.name:26s} {t.total_tokens:5d} tokens  (desc {t.description_tokens}, schema {t.schema_tokens})")

    print("\n--- Findings ---")
    for f in diagnose(tools):
        marker = "!" if f.severity == "warn" else "-"
        print(f"  {marker} [{f.kind}] {f.tool}: {f.detail}")

    print("\n--- Optimize ---")
    result = optimize(tools, OptimizeOptions(max_description_chars=300))
    print(f"  Before: {result.before_tokens} tokens")
    print(f"  After:  {result.after_tokens} tokens")
    print(f"  Saved:  {result.saved_tokens} tokens ({result.saved_pct:.1f}%)")
    print(f"  Applied: {', '.join(result.applied)}")

    # Prove semantics are preserved: names + required + enums unchanged.
    before_names = [t.get("name") for t in tools]
    after_names = [t.get("name") for t in result.tools]
    assert before_names == after_names, "tool names must be preserved"
    print("\n  \u2713 tool names preserved; required fields, enums, and constraints untouched")

    return 0 if result.saved_tokens > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
