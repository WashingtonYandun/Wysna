"""Tests for bench/agent_scale ZeroLang adapter condition C_zerolang."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for candidate in (str(REPO_ROOT), str(SRC_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from bench.agent_scale.agent import build_registry, run_agent_on_workspace
from bench.agent_scale.run import ScaleMockProvider
from bench.agent_scale.zerolang_adapter import (
    find_zero_binary,
    generate_zerolang_smoke_project,
    verify_zerolang_smoke_oracle,
)

ZERO_BIN = find_zero_binary()


def test_c_zerolang_registry_and_mock_loop_telemetry(tmp_path):
    reg = build_registry("C_zerolang", repo_root=REPO_ROOT, zero_bin=ZERO_BIN)
    for tool_name in ("list_dir", "read_file", "grep", "write_file", "apply_edit", "done",
                      "zero_query", "zero_view", "zero_patch", "zero_check", "zero_test", "zero_skills"):
        assert tool_name in reg.names()

    out, _, done = reg.execute(tmp_path, "zero_view", {"outline": "../escape.0"}, 4096)
    assert "ToolError" in out
    assert not done

    res = run_agent_on_workspace(
        tmp_path,
        "ZERO-MOCK",
        "Inspect and update pricing.",
        "C_zerolang",
        ScaleMockProvider(),
        max_turns=4,
        repo_root=REPO_ROOT,
        zero_bin=ZERO_BIN,
    )
    assert res["condition"] == "C_zerolang"
    assert res["finished_reason"] == "done"
    assert res["turns"] == 2
    assert len(res["turn_records"]) == 2


@pytest.mark.skipif(not ZERO_BIN, reason="zero binary not installed")
def test_c_zerolang_live_tools_patch_and_oracle_transition(tmp_path):
    ws = tmp_path / "zero_ws"
    meta = generate_zerolang_smoke_project(ws, zero_bin=ZERO_BIN)
    assert meta["ok"] is True

    ok_before, _ = verify_zerolang_smoke_oracle(ws, zero_bin=ZERO_BIN)
    assert not ok_before

    reg = build_registry("C_zerolang", repo_root=REPO_ROOT, zero_bin=ZERO_BIN)
    skills_out, _, _ = reg.execute(ws, "zero_skills", {"name": "language"}, 8192)
    assert skills_out.startswith("exit=0")

    query_out, _, _ = reg.execute(ws, "zero_query", {"fn": "tier_two_discount"}, 8192)
    assert query_out.startswith("exit=0")
    assert "tier_two_discount" in query_out

    view_out, _, _ = reg.execute(ws, "zero_view", {"fn": "tier_two_discount"}, 8192)
    assert "85 / 100" in view_out

    patch_out, _, _ = reg.execute(
        ws,
        "zero_patch",
        {"replace_in_fn": "tier_two_discount", "old": "subtotal_cents * 85 / 100", "new": "subtotal_cents * 75 / 100"},
        8192,
    )
    assert patch_out.startswith("exit=0")

    chk_out, _, _ = reg.execute(ws, "zero_check", {}, 8192)
    assert chk_out.startswith("exit=0")

    tst_out, _, _ = reg.execute(ws, "zero_test", {}, 8192)
    assert tst_out.startswith("exit=0")

    ok_after, details = verify_zerolang_smoke_oracle(ws, zero_bin=ZERO_BIN)
    assert ok_after, details
