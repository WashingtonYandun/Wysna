"""Tests for P1 standard library modules: std/math, std/encoding, std/rand."""
import os
from pathlib import Path
import re
import tempfile

from compiler.Bootstrap import ensure_selfhost_compiler_binary
from compiler.CompilerService import CompilerService
from tests.engine_harness import compare, run_engine

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('interpreter', 'ast', 'hir', 'selfhost')


def test_math_encoding_rand_across_four_engines():
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    source = (ROOT / 'tests/stdlib/math_encoding_rand.wysna').read_text(encoding='utf-8')
    expected = (ROOT / 'tests/stdlib/math_encoding_rand.expected').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as directory:
        results = [
            run_engine(
                engine, source, 'math-encoding-rand', selfhost_bin, directory,
                sanitize=os.environ.get('WYSNA_SANITIZE') == '1',
            )
            for engine in ENGINES
        ]
        ok, detail = compare(results, expected)
        assert ok, detail


def test_math_is_pure_with_zero_extra_capabilities():
    service = CompilerService()
    checked = service.check(
        'import "std/math" as math\n'
        'print(math.sqrt(math.hypot(3.0, 4.0)) + math.sin(math.PI))\n',
        '<math-cap>',
    )
    report = service.explain(checked)
    assert report['program']['capabilities'] == ['stdio']


def test_rand_csprng_and_uuid_v4_across_engines():
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    source = (
        'import "std/rand" as rand\n'
        'let u1 = rand.uuid_v4() else err { "" }\n'
        'let u2 = rand.uuid_v4() else err { "" }\n'
        'let n = rand.secure_int_range(10, 20) else err { -1 }\n'
        'let raw = rand.secure_bytes(16) else err { [] }\n'
        'print(u1)\n'
        'print(u2)\n'
        'print(u1 != u2)\n'
        'print(n >= 10 and n < 20)\n'
        'print(len(raw))\n'
    )
    uuid_re = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')
    with tempfile.TemporaryDirectory() as directory:
        for engine in ENGINES:
            res = run_engine(engine, source, 'rand-csprng', selfhost_bin, directory)
            assert res.compile_ok and res.exit_code == 0, (engine, res)
            lines = res.stdout.strip().splitlines()
            assert len(lines) == 5, (engine, lines)
            assert uuid_re.match(lines[0]), (engine, lines[0])
            assert uuid_re.match(lines[1]), (engine, lines[1])
            assert lines[2:] == ['true', 'true', '16'], (engine, lines)
