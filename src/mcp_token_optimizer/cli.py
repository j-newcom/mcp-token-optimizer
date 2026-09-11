"""Command-line interface for mcp-token-optimizer.

Usage:
    mcp-token-optimizer measure  tools.json
    mcp-token-optimizer diagnose tools.json
    mcp-token-optimizer optimize tools.json --out tools.optimized.json --max-desc 300

Accepts either a bare JSON array of tools, or a {"tools": [...]} envelope.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import measure_server, optimize, OptimizeOptions
from .findings import diagnose


def _load_tools(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "tools" in data:
        return data["tools"]
    if isinstance(data, list):
        return data
    raise ValueError("Expected a JSON array of tools or a {\"tools\": [...]} object")


def _cmd_measure(args) -> int:
    tools = _load_tools(args.file)
    fp = measure_server(tools)
    print(f"Server footprint: {fp.total_tokens} tokens across {fp.tool_count} tools\n")
    print(f"{'TOOL':40s} {'TOTAL':>7} {'NAME':>6} {'DESC':>6} {'SCHEMA':>7}")
    print("-" * 70)
    for t in sorted(fp.tools, key=lambda x: x.total_tokens, reverse=True):
        print(f"{t.name[:40]:40s} {t.total_tokens:7d} {t.name_tokens:6d} "
              f"{t.description_tokens:6d} {t.schema_tokens:7d}")
    return 0


def _cmd_diagnose(args) -> int:
    tools = _load_tools(args.file)
    findings = diagnose(tools)
    if not findings:
        print("No bloat findings. \U0001f44d")
        return 0
    print(f"{len(findings)} finding(s):\n")
    for f in findings:
        marker = "!" if f.severity == "warn" else "-"
        print(f"  {marker} [{f.kind}] {f.tool}: {f.detail}")
    return 0


def _cmd_optimize(args) -> int:
    tools = _load_tools(args.file)
    result = optimize(tools, OptimizeOptions(max_description_chars=args.max_desc))
    print(f"Before: {result.before_tokens} tokens")
    print(f"After:  {result.after_tokens} tokens")
    print(f"Saved:  {result.saved_tokens} tokens ({result.saved_pct:.1f}%)")
    print(f"Applied: {', '.join(result.applied) if result.applied else 'nothing'}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result.tools, f, indent=2, ensure_ascii=False)
        print(f"\nOptimized tools written to {args.out}")
    else:
        print("\n(use --out PATH to write the optimized payload)")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mcp-token-optimizer",
                                     description="Measure and shrink MCP tool-definition token bloat.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_measure = sub.add_parser("measure", help="Report the token footprint per tool.")
    p_measure.add_argument("file", help="Path to a tools/list JSON file.")
    p_measure.set_defaults(func=_cmd_measure)

    p_diag = sub.add_parser("diagnose", help="List bloat findings.")
    p_diag.add_argument("file", help="Path to a tools/list JSON file.")
    p_diag.set_defaults(func=_cmd_diagnose)

    p_opt = sub.add_parser("optimize", help="Produce a leaner tools/list and report savings.")
    p_opt.add_argument("file", help="Path to a tools/list JSON file.")
    p_opt.add_argument("--out", help="Write the optimized payload to this path.")
    p_opt.add_argument("--max-desc", type=int, default=300, help="Max description chars (default 300).")
    p_opt.set_defaults(func=_cmd_optimize)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
