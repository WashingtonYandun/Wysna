"""Tests for ZeroLang ai_eval adapter and cross_language ZeroLang integration."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for candidate in (str(REPO_ROOT), str(SRC_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from bench.ai_eval.models import Task, TaskTestCase
from bench.ai_eval.providers import MockProvider
from bench.ai_eval.zerolang_harness import ZeroLangEvaluationHarness, find_zero_binary

ZERO_BIN = find_zero_binary()


def _load_cross_language_render():
    path = REPO_ROOT / "bench" / "cross_language" / "render.py"
    spec = importlib.util.spec_from_file_location("bench_cross_language_render", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_zerolang_code_block_extraction_and_path_confinement(tmp_path):
    harness = ZeroLangEvaluationHarness(repo_root=str(REPO_ROOT), max_repair_cycles=0)
    multi = harness.extract_code_blocks(
        "### src/helper.0\n```zero\npub fn one() -> i32 { return 1 }\n```\n"
        "### src/main.0\n```zero\nuse helper\npub fn main(world: World) -> Void raises {}\n```\n"
    )
    assert set(multi) == {"src/helper.0", "src/main.0"}
    assert harness.extract_code_blocks("```zero\npub fn main() -> Void {}\n```") == {
        "src/main.0": "pub fn main() -> Void {}\n"
    }

    outside = tmp_path / "pwn.0"
    task = Task(
        id="ZERO-ESCAPE",
        domain="cli_scripting",
        title="Path Escape",
        status="supported",
        entrypoint="src/main.0",
        instruction="Stay confined to workspace.",
        test_cases=[TaskTestCase(name="ok", expected_stdout="ok\n", expected_exit=0)],
    )
    res = harness.evaluate_task(
        task,
        MockProvider({"ZERO-ESCAPE": [f"### ../pwn.0\n```zero\npub fn main() -> Void {{}}\n```\n### {outside.as_posix()}\n```zero\npub fn main() -> Void {{}}\n```"]}),
    )
    assert res.status == "fail"
    assert res.final_error_category == "unsafe_path"
    assert not outside.exists()


def test_zerolang_error_classification_and_cross_language_render():
    harness = ZeroLangEvaluationHarness(repo_root=str(REPO_ROOT))
    assert harness.classify_error("", [{"code": "PAR100", "message": "syntax"}]) == "syntax"
    assert harness.classify_error("", [{"code": "TYP002", "message": "mismatch"}]) == "type"
    assert harness.classify_error("", [{"code": "NAM003", "message": "unknown"}]) == "api_hallucination"

    render_mod = _load_cross_language_render()
    synthetic = {
        "hardware": "Apple M3",
        "os": "macOS",
        "versions": {"wysna": "Wysna 1.1.0", "zerolang": "zero 0.3.4"},
        "wysna_sdks": {"wysna": {"source_commit": "abc123"}},
        "java_dependency": {"bytes": 1024},
        "protocol": {"samples": 30, "build_samples": 5, "warmups": 3, "order_seed": 1},
        "validation_checks": {"wysna": 8, "zerolang": 1},
        "runtime": {
            "startup": {
                "wysna": {"n": 30, "p50_ms": 2.3, "p95_ms": 2.7, "p50_rss_bytes": 1600000},
                "zerolang": {"n": 30, "p50_ms": 1.8, "p95_ms": 2.1, "p50_rss_bytes": 1200000},
            },
            "json_1000": {"wysna": {"n": 30, "p50_ms": 2.8, "p95_ms": 3.2, "p50_rss_bytes": 2200000}},
            "json_10000": {"wysna": {"n": 30, "p50_ms": 6.1, "p95_ms": 6.5, "p50_rss_bytes": 5300000}},
            "ledger_1000": {"wysna": {"n": 30, "p50_ms": 2.5, "p95_ms": 2.9, "p50_rss_bytes": 2000000}},
            "ledger_20000": {"wysna": {"n": 30, "p50_ms": 5.1, "p95_ms": 5.5, "p50_rss_bytes": 5900000}},
        },
        "edited_cli": {
            "wysna": {"kind": "release_rebuild", "p50_ms": 101.0},
            "zerolang": {"kind": "release_rebuild", "p50_ms": 20.0},
        },
        "cold_json_build_ms": {"wysna": 1640.0},
        "java_class_bytes": {"startup": 400, "json": 5000, "ledger": 5000},
        "binary_bytes": {
            "wysna": {"startup": 90000, "json": 160000, "ledger": 130000},
            "zerolang": {"startup": 16588},
        },
        "unsupported_workloads": {"zerolang": {"json": "BLD004 no heap"}},
    }
    html = render_mod.render(synthetic, "data.json")
    assert "ZeroLang" in html
    assert "no soportado" in html
    assert "BLD004 no heap" in html

    help_proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "bench" / "cross_language" / "run.py"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--zero" in help_proc.stdout
    assert "--no-zero" in help_proc.stdout


@pytest.mark.skipif(not ZERO_BIN, reason="zero binary not installed")
def test_zerolang_harness_live_pass_and_type_error():
    harness = ZeroLangEvaluationHarness(repo_root=str(REPO_ROOT), zero_bin=ZERO_BIN, max_repair_cycles=0)
    task = Task(
        id="ZERO-LIVE-OK",
        domain="cli_scripting",
        title="Echo Ready",
        status="supported",
        entrypoint="src/main.0",
        instruction="Write a ZeroLang CLI printing ready.",
        test_cases=[TaskTestCase(name="basic", expected_stdout="ready\n", expected_exit=0)],
    )
    ok_res = harness.evaluate_task(
        task,
        MockProvider({"ZERO-LIVE-OK": ['```zero\npub fn main(world: World) -> Void raises {\n    check world.out.write("ready\\n")\n}\n```']}),
    )
    assert ok_res.status == "pass"
    assert ok_res.pass_at_attempt == 1
    assert ok_res.raw_pass_at_1 is True
    assert sum(ok_res.attempts[0].prompt_breakdown.values()) == ok_res.attempts[0].prompt_tokens

    bad_task = Task(
        id="ZERO-LIVE-TYPEERR",
        domain="cli_scripting",
        title="Bad Type",
        status="supported",
        entrypoint="src/main.0",
        instruction="Print value.",
        test_cases=[TaskTestCase(name="basic", expected_stdout="x\n", expected_exit=0)],
    )
    err_res = harness.evaluate_task(
        bad_task,
        MockProvider({"ZERO-LIVE-TYPEERR": ['```zero\npub fn main(world: World) -> Void raises {\n    let x: i64 = "wrong"\n    check world.out.write("x\\n")\n}\n```']}),
    )
    assert err_res.status == "fail"
    assert err_res.final_error_category == "type"
    assert any(d.get("code") == "TYP002" for d in err_res.attempts[0].check_diagnostics)
