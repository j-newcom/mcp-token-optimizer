"""Tests for mcp_token_optimizer: estimator, measurement, findings, safety, savings."""

import json
import os

import pytest

from mcp_token_optimizer import (
    estimate_tokens,
    measure_server,
    diagnose,
    optimize,
    OptimizeOptions,
)


@pytest.fixture
def bloated():
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "..", "examples", "bloated_server.json")
    with open(path) as f:
        return json.load(f)


class TestEstimator:
    def test_empty_is_zero(self):
        assert estimate_tokens("") == 0

    def test_monotonic(self):
        short = estimate_tokens("hello world")
        long = estimate_tokens("hello world " * 50)
        assert long > short

    def test_accepts_dict(self):
        assert estimate_tokens({"a": "b", "c": [1, 2, 3]}) > 0

    def test_reasonable_ratio(self):
        # ~250 chars of English should land in a sane token band (not wildly off).
        text = "the quick brown fox jumps over the lazy dog. " * 5
        est = estimate_tokens(text)
        assert 0.15 * len(text) <= est <= 0.45 * len(text)


class TestMeasure:
    def test_totals_sum(self, bloated):
        fp = measure_server(bloated)
        assert fp.tool_count == len(bloated)
        assert fp.total_tokens == sum(t.total_tokens for t in fp.tools)

    def test_largest_sorted(self, bloated):
        fp = measure_server(bloated)
        largest = fp.largest(2)
        assert len(largest) == 2
        assert largest[0].total_tokens >= largest[1].total_tokens


class TestFindings:
    def test_detects_long_descriptions(self, bloated):
        kinds = {f.kind for f in diagnose(bloated)}
        assert "long_description" in kinds

    def test_detects_boilerplate(self, bloated):
        kinds = {f.kind for f in diagnose(bloated)}
        assert "boilerplate_repetition" in kinds

    def test_detects_verbose_schema(self, bloated):
        # default=null and empty descriptions are present in the fixture
        kinds = {f.kind for f in diagnose(bloated)}
        assert "verbose_schema" in kinds


class TestOptimizeSavings:
    def test_saves_tokens(self, bloated):
        result = optimize(bloated)
        assert result.saved_tokens > 0
        assert result.after_tokens < result.before_tokens

    def test_meaningful_reduction(self, bloated):
        # Success criterion: >= 30% reduction on the bloated fixture.
        result = optimize(bloated)
        assert result.saved_pct >= 30.0

    def test_source_not_mutated(self, bloated):
        before = json.dumps(bloated)
        optimize(bloated)
        assert json.dumps(bloated) == before, "source payload must not be mutated"


class TestOptimizeSafety:
    """The optimizer must never change tool semantics."""

    def test_names_preserved(self, bloated):
        result = optimize(bloated)
        assert [t["name"] for t in result.tools] == [t["name"] for t in bloated]

    def test_required_preserved(self, bloated):
        result = optimize(bloated)
        for orig, new in zip(bloated, result.tools):
            assert orig["inputSchema"].get("required") == new["inputSchema"].get("required")

    def test_enums_preserved(self, bloated):
        result = optimize(bloated)
        for orig, new in zip(bloated, result.tools):
            for fname, spec in orig["inputSchema"].get("properties", {}).items():
                if "enum" in spec:
                    assert new["inputSchema"]["properties"][fname].get("enum") == spec["enum"]

    def test_constraints_preserved(self, bloated):
        result = optimize(bloated)
        for orig, new in zip(bloated, result.tools):
            for fname, spec in orig["inputSchema"].get("properties", {}).items():
                for key in ("minimum", "maximum", "type", "format"):
                    if key in spec:
                        assert new["inputSchema"]["properties"][fname].get(key) == spec[key]

    def test_additional_properties_preserved(self, bloated):
        result = optimize(bloated)
        for orig, new in zip(bloated, result.tools):
            assert orig["inputSchema"].get("additionalProperties") == new["inputSchema"].get("additionalProperties")
