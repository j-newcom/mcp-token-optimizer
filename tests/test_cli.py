"""Tests for the mcp-token-optimizer command line."""

import json
import os

import pytest

from mcp_token_optimizer.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
BLOATED = os.path.join(HERE, "..", "examples", "bloated_server.json")


def _tools():
    with open(BLOATED, encoding="utf-8") as f:
        return json.load(f)


def _lean():
    return [{"name": "ping", "description": "Check that the server responds.",
             "inputSchema": {"type": "object", "properties": {}}}]


def _path(tmp_path, name):
    return os.path.join(str(tmp_path), name)


def _write(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return path


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _desc_chars(tools):
    return sum(len(t["description"]) for t in tools)


def test_measure_reports_total(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    assert main(["measure", src]) == 0
    out = capsys.readouterr().out
    assert "Server footprint:" in out
    assert "get_inventory_levels" in out


def test_diagnose_lists_findings(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    assert main(["diagnose", src]) == 0
    assert "long_description" in capsys.readouterr().out


def test_diagnose_clean_payload(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _lean())
    assert main(["diagnose", src]) == 0
    assert "No bloat findings" in capsys.readouterr().out


def test_optimize_without_target_writes_nothing(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    before = _read(src)
    assert main(["optimize", src]) == 0
    out = capsys.readouterr().out
    assert "Saved:" in out
    assert "--out PATH or --in-place" in out
    assert _read(src) == before
    assert not os.path.exists(src + ".bak")


def test_optimize_out_writes_a_new_file_and_keeps_the_source(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    dest = _path(tmp_path, "lean.json")
    before = _read(src)
    assert main(["optimize", src, "--out", dest]) == 0
    assert _read(src) == before
    lean = json.loads(_read(dest))
    assert [t["name"] for t in lean] == [t["name"] for t in _tools()]
    assert _desc_chars(lean) < _desc_chars(_tools())


def test_optimize_out_keeps_the_envelope(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), {"tools": _tools(), "nextCursor": "abc"})
    dest = _path(tmp_path, "lean.json")
    assert main(["optimize", src, "--out", dest]) == 0
    lean = json.loads(_read(dest))
    assert lean["nextCursor"] == "abc"
    assert len(lean["tools"]) == len(_tools())


def test_in_place_rewrites_the_file_and_saves_a_backup(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    before = _read(src)
    assert main(["optimize", src, "--in-place"]) == 0
    assert _read(src + ".bak") == before
    lean = json.loads(_read(src))
    assert [t["name"] for t in lean] == [t["name"] for t in _tools()]
    assert _desc_chars(lean) < _desc_chars(_tools())
    assert ".bak" in capsys.readouterr().out


def test_in_place_keeps_the_envelope(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), {"tools": _tools(), "nextCursor": "abc"})
    assert main(["optimize", src, "--in-place"]) == 0
    lean = json.loads(_read(src))
    assert lean["nextCursor"] == "abc"
    assert _desc_chars(lean["tools"]) < _desc_chars(_tools())


def test_in_place_refuses_to_overwrite_a_backup(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    bak = src + ".bak"
    with open(bak, "w", encoding="utf-8") as f:
        f.write("keep me")
    before = _read(src)
    assert main(["optimize", src, "--in-place"]) == 1
    assert _read(src) == before
    assert _read(bak) == "keep me"
    assert "already exists" in capsys.readouterr().err


def test_in_place_skips_a_file_with_nothing_to_save(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _lean())
    before = _read(src)
    assert main(["optimize", src, "--in-place"]) == 0
    assert _read(src) == before
    assert not os.path.exists(src + ".bak")
    assert "Nothing to save" in capsys.readouterr().out


def test_out_and_in_place_cannot_be_combined(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    dest = _path(tmp_path, "lean.json")
    with pytest.raises(SystemExit) as exc:
        main(["optimize", src, "--in-place", "--out", dest])
    assert exc.value.code == 2


def test_missing_file_is_an_error(tmp_path, capsys):
    assert main(["measure", _path(tmp_path, "nope.json")]) == 1
    assert "error:" in capsys.readouterr().err


def test_invalid_json_is_an_error(tmp_path, capsys):
    bad = _path(tmp_path, "bad.json")
    with open(bad, "w", encoding="utf-8") as f:
        f.write("{not json")
    assert main(["diagnose", bad]) == 1
    assert "error:" in capsys.readouterr().err


def test_max_desc_limits_description_length(tmp_path, capsys):
    src = _write(_path(tmp_path, "tools.json"), _tools())
    dest = _path(tmp_path, "lean.json")
    assert main(["optimize", src, "--out", dest, "--max-desc", "80"]) == 0
    for tool in json.loads(_read(dest)):
        assert len(tool["description"]) <= 81
