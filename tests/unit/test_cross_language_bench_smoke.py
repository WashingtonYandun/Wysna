"""Offline smoke tests for the extended cross-language benchmark runner and HTML renderer."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / 'bench/cross_language'


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runner_workloads_summarize_and_fixtures():
    run_mod = _load_module('cross_lang_run', BENCH_DIR / 'run.py')

    assert run_mod.resolve_selected_workloads('core') == run_mod.CORE_WORKLOADS
    assert run_mod.resolve_selected_workloads('all') == run_mod.ALL_WORKLOADS
    assert run_mod.resolve_selected_workloads('sieve,base64') == ('sieve', 'base64')
    assert run_mod.supported_suites('zerolang', run_mod.ALL_WORKLOADS) == ('startup', 'sieve', 'base64')
    assert 'nbody' in run_mod.supported_suites('c', run_mod.ALL_WORKLOADS)
    assert 'json' not in run_mod.supported_suites('c', run_mod.ALL_WORKLOADS)

    summary = run_mod.summarize([
        {'ms': 10.0, 'rss': 1024},
        {'ms': 12.0, 'rss': 2048},
        {'ms': 14.0, 'rss': 4096},
    ])
    assert summary['n'] == 3
    assert summary['p50_ms'] == 12.0
    assert summary['stddev_ms'] > 0.0
    assert summary['p50_rss_bytes'] == 2048

    with tempfile.TemporaryDirectory() as tmp:
        fx = run_mod.fixture_set(Path(tmp), ('startup', 'sieve', 'binary_trees', 'storage', 'base64', 'csv_agg'))
        assert fx['startup']['expected'] == 'ready'
        assert fx['sieve_100k_x20']['expected'] == '9592 454396537'
        assert fx['binary_trees_14']['expected'] == '32767 3123888'
        assert fx['storage_7']['expected'] == '109225'
        assert fx['base64_16k_x40']['expected'] == '873920 83558400'
        assert (Path(tmp) / 'payload-25000.csv').is_file()
        assert fx['csv_agg_25000']['expected'].startswith('18948 ')


def test_renderer_supports_c_zerolang_stddev_and_partial_workloads():
    render_mod = _load_module('cross_lang_render', BENCH_DIR / 'render.py')
    payload = {
        'hardware': 'Test Host',
        'os': 'Test OS',
        'versions': {'c': 'clang 21', 'wysna': 'Wysna 1.1.0', 'zerolang': 'zero 0.3.4'},
        'wysna_sdks': {'wysna': {'source_commit': '0cdd0d5'}},
        'java_dependency': {'bytes': 102400},
        'protocol': {'samples': 15, 'build_samples': 5, 'warmups': 3, 'order_seed': 31973},
        'validation_checks': {'c': 9, 'wysna': 13, 'zerolang': 3},
        'runtime': {
            'sieve_100k_x20': {
                'c': {'p50_ms': 4.7, 'p95_ms': 7.4, 'stddev_ms': 1.4, 'p50_rss_bytes': 1800000, 'n': 15},
                'wysna': {'p50_ms': 11.1, 'p95_ms': 13.3, 'stddev_ms': 0.8, 'p50_rss_bytes': 2600000, 'n': 15},
                'zerolang': {'p50_ms': 22.0, 'p95_ms': 24.0, 'stddev_ms': 1.1, 'p50_rss_bytes': 1750000, 'n': 15},
            },
        },
        'cold_json_build_ms': {},
        'edited_cli': {
            'c': {'kind': 'release_rebuild', 'p50_ms': 51.9},
            'wysna': {'kind': 'release_rebuild', 'p50_ms': 107.3},
            'zerolang': {'kind': 'release_rebuild', 'p50_ms': 24.8},
        },
        'java_class_bytes': {},
        'binary_bytes': {
            'c': {'sieve': 33500},
            'wysna': {'sieve': 92100},
            'zerolang': {'sieve': 53700},
        },
        'unsupported_workloads': {'zerolang': {'nbody': 'BLD004 f64 unsupported'}},
    }
    html = render_mod.render(payload, 'results.json')
    assert 'C (clang -O3)' in html
    assert 'ZeroLang' in html
    assert '±' in html
    assert 'BLD004 f64 unsupported' in html


def test_perf_linux_helper_syntax():
    script = BENCH_DIR / 'perf_linux.sh'
    assert script.is_file()
    res = subprocess.run(['bash', '-n', str(script)], capture_output=True, text=True, check=True)
    assert res.returncode == 0
