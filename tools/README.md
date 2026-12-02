# Maintainer Scripts & Automation Index (`tools/`)

All scripts under `tools/` are actively used by CI workflows (`.github/workflows/`), conformance/packaging tests (`tests/`), `Makefile`, `src/`, or official examples. Keep scripts at top level to preserve CI and test import paths.

## Build, Bootstrap & Codegen

| Script | Purpose | Primary Callers |
| :--- | :--- | :--- |
| `bundle_selfhost.py` | Bundle `selfhost/src/` into `selfhost/compiler.wysna` and verify sync (`--check`) | CI, `Bootstrap.py`, contributors |
| `build_selfhost_dev.py` | Fast incremental split-unit dev rebuilds (`project`, `mcp`, `driver`, `compiler-core`) | `NativeDelegation.py`, unit tests |
| `bootstrap_from_native.sh` | Rebuild self-hosted compiler from an existing Native SDK and verify 3-stage equality | `docs/NATIVE_SDK.md` |
| `generate_agent_contract.py` | Sync `src/common/agent_contract.json` metadata into `Version.py` and `selfhost/` | `bundle_selfhost.py`, CI |
| `gen_unicode_tables.py` | Generate `runtime/wysna_unicode_tables.h` UAX #15 tables | `test_unicode_normalization.py` |
| `split_c_tu.py` | Split monolithic MIR-emitted C99 source into balanced translation units | `package_native.py`, unit tests |
| `install_dev.sh` | Install local `wysna` CLI wrapper into `$BINDIR` | `Makefile` (`install`) |

## Conformance & CI

| Script | Purpose | Primary Callers |
| :--- | :--- | :--- |
| `ci_conformance.py` | Run full differential conformance and 3-stage bootstrap fixed-point verification | `.github/workflows/ci.yml` |
| `run_ci_parallel.py` | Sharded parallel `pytest` runner across CI matrix workers | `.github/workflows/ci.yml` |
| `run_isolated.py` | Execute commands in read-only isolated Docker containers with resource limits | `validate_linux_container.py` |

## Packaging & Release

| Script | Purpose | Primary Callers |
| :--- | :--- | :--- |
| `package_native.py` | Assemble standalone Python-free Native SDK (`native-core-v1`) | CI, `docs/NATIVE_SDK.md` |
| `package_distribution.py` | Package relocatable Seed distributions | `.github/workflows/ci.yml` |
| `package_installers.py` | Build native OS installers (`.pkg`, `.deb`, `.rpm`, `.exe`) | `.github/workflows/ci.yml` |
| `package_components.py` | Archive and verify bounded distribution components | Unit tests |
| `package_windows.py` | Assemble offline Windows distribution from wheel and runtimes | `package_distribution.py` |
| `package_vscode.py` | Build deterministic `.vsix` extension archive from `editors/vscode-wysna/` | `.github/workflows/publish-release.yml` |
| `package_measurement_pilot.py` | Package standalone FFI/SQLite measurement pilot bundle | CI, unit tests |
| `package_llvm_sdk.py` | Assemble Seed LLVM SDK package | `.github/workflows/llvm-qualification.yml` |
| `compute_release.py` | Compute release version, changelog notes, and tag metadata | `.github/workflows/prepare-release.yml` |
| `generate_package_managers.py` | Generate Homebrew / Scoop manifests from release assets | `.github/workflows/publish-release.yml` |
| `prepare_release_assets.py` | Normalize and checksum release assets and `SHA256SUMS.txt` | `.github/workflows/publish-release.yml` |

## Validation & Qualification

| Script | Purpose | Primary Callers |
| :--- | :--- | :--- |
| `validate_native_sdk.py` | Validate standalone Native SDK CLI, project workflows, and tooling parity | `.github/workflows/ci.yml` |
| `validate_native_wasi.py` | Validate Native SDK `--target=wasi` builds and execution | `.github/workflows/ci.yml` |
| `validate_distribution.py` | Verify packaged Seed distribution integrity and checksums | Lifecycle validators |
| `validate_installed_application.py` | End-to-end validation of packaged sample apps (`examples/automation-sync`) | Lifecycle validators |
| `validate_launch_projects.py` | Smoke-test flagship examples (`audit-ops`, `automation-sync`, `shared-browser-app`) | `.github/workflows/ci.yml` |
| `validate_linux_container.py` | Validate isolated Linux container SDK execution | `.github/workflows/ci.yml` |
| `validate_unix_lifecycle.py` | End-to-end macOS/Linux installer and lifecycle check | `.github/workflows/ci.yml` |
| `validate_windows_install.py` | Verify Windows archive extraction and CLI invocation | `validate_windows_lifecycle.ps1` |
| `validate_windows_lifecycle.ps1` | End-to-end Windows installer and lifecycle check | `.github/workflows/ci.yml` |
| `validate_wheel.py` | Verify built Python Seed wheel installation and execution | `.github/workflows/ci.yml` |
| `validate_sqlite_ffi.py` | Validate SQLite C FFI compilation and cleanup | `.github/workflows/ci.yml` |
| `validate_sqlite_import.py` | Validate multi-step HTTP-to-SQLite import pipeline | `.github/workflows/ci.yml` |
| `validate_ops_workflow.py` | Validate Seed vs Native SDK parity on `examples/audit-ops` ingestion | `examples/audit-ops/README.md` |
| `validate_llvm_install.py` | Verify pinned LLVM toolchain availability for Seed LLVM backend | `.github/workflows/ci.yml` |
| `validate_llvm_sdk.py` | Validate packaged Seed LLVM SDK | `.github/workflows/llvm-qualification.yml` |
| `qualify_llvm.py` | Qualification suite for frozen `--backend=llvm-experimental` | `.github/workflows/llvm-qualification.yml` |

## Benchmarks, Measurements & Showcase

| Script | Purpose | Primary Callers |
| :--- | :--- | :--- |
| `demo_audit_ops.sh` | 1-command `examples/audit-ops` showcase (`safety_facts`, `W5006`, `project test`, build, schema) | `Makefile` (`make demo`), `README.md` |
| `benchmark_llvm.py` | Compare LLVM vs C99 native compile/run performance | `.github/workflows/llvm-qualification.yml` |
| `measure_process.py` | High-resolution subprocess wall time and Max RSS measurement helper | `validate_sqlite_import.py`, `docs/FFI_VALIDATION.md` |
| `measure_service.py` | Service/loopback throughput and latency benchmark harness | `.github/workflows/ci.yml`, `service-performance.yml` |
| `measure_tokenizer.py` | Lexer scaling measurements on geometric UTF-8 source sizes | `docs/FFI_VALIDATION.md` |
| `measurement_ingest.py` | Build and run persistent SQLite measurement importer | `docs/FFI_VALIDATION.md` |
