"""Tests for P3 standard library module: std/regex (Thompson NFA)."""
import os
from pathlib import Path
import tempfile
import time

from compiler.Bootstrap import ensure_selfhost_compiler_binary
from tests.engine_harness import compare, run_engine

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('interpreter', 'ast', 'hir', 'selfhost')


def test_regex_across_four_engines():
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    source = (ROOT / 'tests/stdlib/regex.wysna').read_text(encoding='utf-8')
    expected = (ROOT / 'tests/stdlib/regex.expected').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as directory:
        results = [
            run_engine(
                engine, source, 'p3-regex', selfhost_bin, directory,
                sanitize=os.environ.get('WYSNA_SANITIZE') == '1',
            )
            for engine in ENGINES
        ]
        ok, detail = compare(results, expected)
        assert ok, detail


def test_regex_redos_resistant_linear_time():
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    source = (
        'import "std/regex" as re\n'
        'let evil = "(a+)+b"\n'
        'let s = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"\n'
        'print(re.is_match(evil, s) else err { true })\n'
    )
    with tempfile.TemporaryDirectory() as directory:
        t0 = time.monotonic()
        res = run_engine('selfhost', source, 'regex-redos', selfhost_bin, directory)
        elapsed = time.monotonic() - t0
        assert res.compile_ok and res.exit_code == 0, res
        assert res.stdout.strip() == 'false'
        assert elapsed < 10.0
