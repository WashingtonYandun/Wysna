"""Preserve CI coverage while assigning contracts and conformance separate budgets."""
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_MODULES = (
    'test_ci_harness', 'test_execution_context', 'test_hir_return_paths',
    'test_f03_error_unions', 'test_compilation_session', 'test_compiler_service',
    'test_effect_analysis', 'test_architecture_contract', 'test_native_toolchain', 'test_expansion_contracts',
    'test_audit_remediation', 'test_mir', 'test_selfhost_mir', 'test_dictionary_key_parity', 'test_native_mir_pipeline',
    'test_selfhost_compilation_context', 'test_distribution_contract', 'test_installers',
    'test_audit_findings', 'test_standard_toolkit', 'test_http_client',
    'test_language_server',
)
MATRIX = {'ubuntu-latest,clang', 'ubuntu-latest,gcc', 'macos-latest,clang'}


def test_ci_workflow_contracts():
    source = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
    assert 'group: ${{ github.workflow }}-${{ github.ref }}' in source
    assert 'cancel-in-progress: true' in source
    expected_branches = {
        'push': {'main'},
        'pull_request': {'main', 'develop'},
    }
    for event, expected in expected_branches.items():
        trigger = re.search(r'^  ' + event + r':\n    branches: \[([^\]]+)\]',
                            source, re.MULTILINE)
        assert trigger, event + ' branch filters must declare the integration path'
        branches = {branch.strip().strip('"') for branch in trigger.group(1).split(',')}
        assert branches == expected, (event, branches)
    body = source.split('\njobs:\n', 1)[1]
    headings = list(re.finditer(r'^  ([a-z][a-z0-9-]*):\n', body, re.MULTILINE))
    jobs = {heading.group(1): body[heading.end():headings[index + 1].start()
                                  if index + 1 < len(headings) else len(body)]
            for index, heading in enumerate(headings)}
    service_campaign = jobs['service-load-campaign']
    assert 'timeout-minutes: 15' in service_campaign
    assert '--warmup-seconds 15 --duration-seconds 120' in service_campaign
    assert '--repetitions 3' in service_campaign
    assert '--minimum-latency-samples 1000' in service_campaign
    assert "pip install --retries 10 --timeout 30 'aiohttp>=3.14.5,<4'" in service_campaign
    assert 'cache: pip' in service_campaign and 'cache-dependency-path: pyproject.toml' in service_campaign
    assert 'pip install -e' not in service_campaign
    performance_source = (ROOT / '.github/workflows/service-performance.yml').read_text(encoding='utf-8')
    assert 'workflow_dispatch:' in performance_source and 'schedule:' in performance_source
    assert 'tags:' in performance_source and '- "v*"' in performance_source
    assert '--warmup-seconds 60 --duration-seconds 600' in performance_source
    assert '--repetitions 3' in performance_source
    assert "pip install --retries 10 --timeout 30 'aiohttp>=3.14.5,<4'" in performance_source
    assert 'cache: pip' in performance_source and 'cache-dependency-path: pyproject.toml' in performance_source
    llvm = jobs['llvm-smoke']
    assert 'os: [ubuntu-latest, macos-latest]' in llvm
    assert 'fail-fast: false' in llvm
    assert 'runs-on: ${{ matrix.os }}' in llvm
    assert "if: runner.os == 'Linux'" in llvm
    assert 'needs: wheel-build' in llvm
    assert 'python -m tests.unit.test_llvm_backend -v' in llvm
    assert 'python tools/validate_llvm_install.py' in llvm
    assert '${wheel}[llvm]' in llvm
    assert 'qualify_llvm.py' not in llvm
    full_llvm_source = (ROOT / '.github/workflows/llvm-qualification.yml').read_text(encoding='utf-8')
    assert 'schedule:' in full_llvm_source and '- cron: "0 8 * * 3"' in full_llvm_source
    assert 'workflow_dispatch:' in full_llvm_source
    assert 'tags:' in full_llvm_source and '- "v*"' in full_llvm_source
    full_body = full_llvm_source.split('\njobs:\n', 1)[1]
    full_headings = list(re.finditer(r'^  ([a-z][a-z0-9-]*):\n', full_body, re.MULTILINE))
    full_jobs = {heading.group(1): full_body[heading.end():full_headings[index + 1].start()
                                              if index + 1 < len(full_headings) else len(full_body)]
                 for index, heading in enumerate(full_headings)}
    full_llvm = full_jobs['llvm-experimental']
    assert 'os: [ubuntu-latest, macos-latest]' in full_llvm
    assert 'python -m tests.unit.test_llvm_backend -v' in full_llvm
    assert 'python tools/validate_llvm_install.py' in full_llvm
    assert '${wheel}[llvm]' in full_llvm
    assert '--sanitize --output .wysna_cache/llvm-sanitized' in full_llvm
    sdk_build, sdk_consumer = full_jobs['llvm-sdk-build'], full_jobs['installed-llvm-sdk']
    assert 'package_llvm_sdk.py' in sdk_build and 'benchmark_llvm.py' not in sdk_build
    comparison = full_jobs['llvm-comparison']
    assert 'needs: llvm-sdk-build' in comparison and 'profile: [dev, release, size]' in comparison
    assert 'benchmark_llvm.py' in comparison and '--profiles ${{ matrix.profile }}' in comparison
    assert 'llvm-sdk-qualification-${{ matrix.os }}' in comparison
    assert 'qualify_llvm.py' in sdk_build and '--source-commit "$GITHUB_SHA"' in sdk_build
    assert 'actions/checkout' not in sdk_consumer
    assert 'needs: llvm-sdk-build' in sdk_consumer and 'validate_llvm_sdk.py' in sdk_consumer
    native_build, native_consumer = jobs['native-sdk-build'], jobs['installed-native-sdk']
    assert 'cp -R tests/fixtures/language_combinations dist/native/language_combinations' in native_build
    assert 'dist/native/language_combinations/' in native_build
    assert '--language-fixtures native-artifact/language_combinations' in native_consumer
    for job in (native_build, native_consumer):
        assert 'os: [ubuntu-latest, macos-latest, windows-latest]' in job
        assert 'fail-fast: false' in job
        assert 'actions/upload-artifact@v4' in job
    assert 'package_native.py' in native_build and '--source-commit "$GITHUB_SHA"' in native_build
    assert 'actions/checkout' not in native_consumer
    assert 'needs: native-sdk-build' in native_consumer
    assert '--strict-source --compiler-source' in native_consumer
    assert 'validate_native_sdk.py' in native_consumer
    assert 'compiler-contracts' in jobs, 'Compiler contracts need their own execution budget'
    product = jobs['product-contracts']
    assert 'os: [ubuntu-latest, macos-latest, windows-latest]' in product
    for module in ('test_repl_session.py', 'test_project_scaffold.py',
                   'test_human_diagnostics.py', 'test_tool_result.py',
                   'test_capability_policy.py', 'test_target_profiles.py',
                   'test_ci_parallel.py'):
        assert module in product
    native_diagnostics = jobs['native-diagnostics']
    assert 'os: [ubuntu-latest, macos-latest, windows-latest]' in native_diagnostics
    assert 'test_selfhost_diagnostics.py' in native_diagnostics
    assert 'tools/run_ci_parallel.py --mode pytest' in native_diagnostics
    sdk_group = re.search(r'--group (\S+)', native_diagnostics)
    assert sdk_group, 'Tests sharing the dev SDK need a single worker'
    contracts, conformance = jobs['compiler-contracts'], jobs['conformance']
    runtime = jobs['runtime-conformance']
    integration = jobs['integration-conformance']
    assert 'PYTHONUNBUFFERED: "1"' in source
    assert 'timeout-minutes: 35' in runtime
    for job in (contracts, integration):
        rows = re.findall(r'- \{os: ([\w-]+), cc: ([\w-]+)\}', job)
        assert {os_name + ',' + compiler for os_name, compiler in rows} == MATRIX
        assert len(rows) == len(MATRIX)
        assert 'timeout-minutes: 30' in job
        assert 'fail-fast: false' in job
        assert 'CC: ${{ matrix.cc }}' in job
        assert "pip install --retries 10 --timeout 30 'pycurl>=7.48,<8' 'aiohttp>=3.14.5,<4'" in job
        assert 'cache: pip' in job and 'cache-dependency-path: pyproject.toml' in job
        assert 'pip install -e' not in job
        assert 'actions/upload-artifact@v4' in job
    assert 'tools/run_ci_parallel.py --mode module' in contracts
    bootstrap = jobs['bootstrap']
    bootstrap_rows = re.findall(r'- \{os: ([\w-]+), cc: ([\w-]+)\}', bootstrap)
    assert {os_name + ',' + compiler for os_name, compiler in bootstrap_rows} == MATRIX | {'windows-latest,clang'}
    assert 'ensure_selfhost_compiler_binary' in bootstrap
    assert 'tools/run_ci_parallel.py --mode module --jobs 2' in jobs['sanitizers']
    assert 'shard: [corpus, units]' in jobs['sanitizers']
    modules = re.findall(r'\btests\.unit\.(\w+)\b', contracts)
    assert sorted(modules) == sorted(CONTRACT_MODULES), modules
    assert not re.search(r'python3 -m tests\.unit\.test_ci_harness', conformance)
    for command in (
        "python3 tools/ci_conformance.py --profile=${{ inputs.profile || 'release' }}",
        './wysna test --differential 20', './wysna test --fuzz 100',
        'python3 -m tests.unit.test_service_pilot',
        'python3 -m tests.unit.test_service_measurement',
        'python3 -m tests.unit.test_browser_library',
        'python3 tools/validate_sqlite_ffi.py --sanitize',
        'python3 tools/validate_sqlite_import.py --sanitize --rows 1000 --samples 1',
    ):
        assert command in integration, command
    full_suite = './wysna test 2>&1 | tee .wysna_cache/ci-artifacts/conformance.log'
    assert full_suite in runtime and full_suite not in integration
    for dependent in (contracts, runtime, integration, jobs['sanitizers'], native_diagnostics, native_build, jobs['windows-toolchain']):
        assert re.search(r'^    needs: bootstrap$', dependent, re.MULTILINE), 'Jobs must depend strictly on bootstrap, not each other'
    assert 'WYSNA_REUSE_BOOTSTRAP: "1"' in runtime and 'WYSNA_CI_SPLIT_CONFORMANCE: "1"' in runtime
    assert 'actions/checkout' not in conformance
    assert 'runs-on: ubuntu-latest' in conformance
    assert 'timeout-minutes: 5' in conformance
    rows = re.findall(r'- \{os: ([\w-]+), cc: ([\w-]+)\}', conformance)
    assert {os_name + ',' + compiler for os_name, compiler in rows} == MATRIX
    assert len(rows) == len(MATRIX)
    assert 'name: Conformance (${{ matrix.os }}, ${{ matrix.cc }})' in conformance
    assert re.search(r'^    needs: \[compiler-contracts, runtime-conformance, integration-conformance, llvm-smoke, seed-installers, windows-installer\]$', conformance, re.MULTILINE)
    assert 'package_distribution.py' in jobs['seed-installers']
    assert 'validate_unix_lifecycle.py' in jobs['seed-installers']
    assert 'fedora:44' in jobs['seed-installers']
    assert 'package_distribution.py' in jobs['windows-installer']
    assert '-UpgradeFrom' in jobs['windows-installer']
    assert 'path: .wysna_cache/installation-wheel' in jobs['installed-wheel']
    assert 'python .wysna_cache/installation-wheel/validate_wheel.py --wheel .wysna_cache/installation-wheel/*.whl' in jobs['installed-wheel']
    assert 'Install Wysna from the checkout' not in jobs['browser-library']
    assert 'pip install -e' not in jobs['browser-library']
    assert 'python3 -m tests.unit.test_browser_smoke' in jobs['browser-library']
    assert 'python -m pip install --retries 10 --timeout 30 wasmtime==50.0.1' in jobs['wasi-command']
    assert re.search(r'^    if: always\(\)$', conformance, re.MULTILINE)
    match = re.search(r'- name: Require compiler, runtime, integration and LLVM smoke success\n[\s\S]*?        run: \|\n'
                      r'((?:          [^\n]*\n)+)', conformance)
    assert match, 'Required conformance statuses must reject failed or skipped contracts'
    script = '\n'.join(line[10:] for line in match.group(1).splitlines())
    variables = ('CONTRACT_RESULT','RUNTIME_RESULT','INTEGRATION_RESULT','LLVM_SMOKE_RESULT',
                 'SEED_INSTALLER_RESULT','WINDOWS_INSTALLER_RESULT')
    # Exercise every required gate failing independently, including absent results.
    # A Cartesian product repeats the same conjunction thousands of times.
    cases = [('success',) * len(variables)]
    for index in range(len(variables)):
        for status in ('failure','cancelled','skipped',''):
            row = ['success'] * len(variables)
            row[index] = status
            cases.append(tuple(row))
    for results in cases:
        result = subprocess.run(
            ['bash', '-c', script], capture_output=True, text=True,
            env=dict(os.environ, **dict(zip(variables,results))), timeout=10)
        assert (result.returncode == 0) == all(status == 'success' for status in results), (results, result)

    from common.Version import WYSNA_VERSION
    auto_tag = (ROOT / '.github/workflows/auto-tag-release.yml').read_text(encoding='utf-8')
    assert "workflow_run.event == 'push' && github.event.workflow_run.head_branch == 'main'" in auto_tag
    publish_release = (ROOT / '.github/workflows/publish-release.yml').read_text(encoding='utf-8')
    assert '- "v*.*.*"' in publish_release
    assert "if: github.ref_name != 'v0.5.0'" in publish_release
    assert 'WYSNA_VERSION' in publish_release
    assert 'origin/main' in publish_release
    assert 'tools/prepare_release_assets.py' in publish_release
    assert 'tools/package_vscode.py' in publish_release
    assert 'tools/generate_package_managers.py' in publish_release
    assert '--verify-tag' in publish_release
    assert 'recovery_ci_run_id:' in publish_release
    assert '.event == "push" and .head_branch == "main"' in publish_release
    assert '.event == "workflow_dispatch"' in publish_release
    assert '.head_branch == $tag and .status == "completed" and .conclusion == "success"' in publish_release
    assert '.profile == "release" and .provenance.sha == $sha and .source_unchanged == true' in publish_release
    assert 'ubuntu-latest-clang ubuntu-latest-gcc macos-latest-clang' in publish_release
    assert publish_release.index('Require complete release conformance for recovery') < publish_release.index(
        'Download the accepted Windows installer artifacts'
    )
    release_notes = ROOT / f'docs/release-notes/v{WYSNA_VERSION}.md'
    assert release_notes.is_file(), f'Missing release notes template for {WYSNA_VERSION}: {release_notes}'
    notes_text = release_notes.read_text(encoding='utf-8')
    assert '{{SOURCE_COMMIT}}' in notes_text and '{{CI_RUN_ID}}' in notes_text
    assert notes_text.replace('{{SOURCE_COMMIT}}', '').replace('{{CI_RUN_ID}}', '').count('{{') == 0




if __name__ == '__main__':
    test_ci_workflow_contracts()
    print('CI workflow: coverage, matrices, budgets and failure propagation contracts passed')
