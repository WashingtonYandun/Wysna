"""Tests for P2 standard library modules: fs, path, text extensions, collections, cli."""
import os
from pathlib import Path
import tempfile

from compiler.Bootstrap import ensure_selfhost_compiler_binary
from tests.engine_harness import compare, run_engine

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('interpreter', 'ast', 'hir', 'selfhost')


def test_collections_cli_text_path_across_four_engines():
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    source = (ROOT / 'tests/stdlib/collections_cli_text_path.wysna').read_text(encoding='utf-8')
    expected = (ROOT / 'tests/stdlib/collections_cli_text_path.expected').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as directory:
        results = [
            run_engine(
                engine, source, 'p2-collections-cli', selfhost_bin, directory,
                sanitize=os.environ.get('WYSNA_SANITIZE') == '1',
            )
            for engine in ENGINES
        ]
        ok, detail = compare(results, expected)
        assert ok, detail


def test_fs_mkdir_all_copy_walk_dir_read_lines_temp_dir():
    import json
    selfhost_bin = ensure_selfhost_compiler_binary(str(ROOT))
    with tempfile.TemporaryDirectory() as sandbox:
        base = Path(sandbox) / 'nested' / 'dir'
        copy_dst = Path(sandbox) / 'copied.txt'
        source = (
            'import "std/fs" as fs\n'
            'import "std/io" as io\n'
            f'fs.mkdir_all({json.dumps(str(base))}) else err {{ exit(1) }}\n'
            f'io.write_text({json.dumps(str(base / "a.txt"))}, "alpha\\r\\nbeta\\n") else err {{ exit(1) }}\n'
            f'let copied = fs.copy({json.dumps(str(base / "a.txt"))}, {json.dumps(str(copy_dst))}) else err {{ -1 }}\n'
            f'let lines = fs.read_lines({json.dumps(str(copy_dst))}) else err {{ [] }}\n'
            f'let walked = fs.walk_dir({json.dumps(str(Path(sandbox) / "nested"))}) else err {{ [] }}\n'
            'print(len(fs.temp_dir()) > 0, copied, lines, len(walked))\n'
        )
        for engine in ('interpreter', 'selfhost'):
            res = run_engine(engine, source, f'fs-ext-{engine}', selfhost_bin, sandbox)
            assert res.compile_ok and res.exit_code == 0, (engine, res)
            assert res.stdout.strip() == 'true 12 ["alpha", "beta"] 2', (engine, res.stdout)
