# audit-ops (Operations Telemetry Audit CLI)

`audit-ops` is an operational telemetry scoring and JSON/SQLite audit service/CLI written in pure Wysna and built/tested using the Python-free native SDK (`native-core-v1`).

## Features Exercised

- Strict `wysna.toml` v1 project layout (`[package]`, `[toolchain]`, `[sources]`, multi-target `[targets.app]` + `[targets.sqlite-audit]`, and `[[tests]]`).
- Cross-module project imports (`import "audit.wysna"` resolved via `[sources] root = "src"` in both `src/` and `tests/`).
- Standard library JSON parsing & serialization (`std/json`).
- Design-by-Contract (`requires` / `ensures`) exported to Draft 2020-12 tool schemas (`wysna schema`).
- Optional SQLite C FFI persistence (`native/ops_sqlite.c` linked with `--library sqlite3`).

## Quick Showcase

Run the end-to-end 1-command showcase (`safety_facts`, fail-closed `W5006` capability gating, project check & tests, native build `--demo`, and contract schemas):

```sh
./tools/demo_audit_ops.sh
# or: make demo
# or against a Native SDK binary: ./tools/demo_audit_ops.sh --wysna /path/to/bin/wysna
```

## Usage (Standalone Native SDK — Zero Python)

```sh
wysna check --output-format=json-v1 examples/audit-ops/src/main.wysna
wysna check --deny=filesystem.read --output-format=json-v1 examples/audit-ops/src/main.wysna
wysna project check --manifest examples/audit-ops/wysna.toml --output-format=json-v1
wysna project test --manifest examples/audit-ops/wysna.toml
wysna project build --manifest examples/audit-ops/wysna.toml -o /tmp/audit-ops --profile release
wysna project run --manifest examples/audit-ops/wysna.toml -- --demo
wysna api --manifest examples/audit-ops/wysna.toml --output-format=json-v1
wysna schema examples/audit-ops/src/audit.wysna --output-format=json-v1

# SQLite FFI target (requires sqlite3 development headers):
wysna project run --manifest examples/audit-ops/wysna.toml \
  --target sqlite-audit \
  --include-dir examples/audit-ops/native \
  --link examples/audit-ops/native/ops_sqlite.c \
  --library sqlite3
```

## File ingestion with persisted report

The `ingest` target reads a JSON batch, validates every event, computes the summary, and writes the report only after validating the entire batch:

```sh
wysna project build --manifest examples/audit-ops/wysna.toml --target ingest -o /tmp/wysna-ingest
/tmp/wysna-ingest events.json report.json
```

Exit codes: `0` success, `1` invalid JSON/domain payload, `2` invalid arguments or unreadable input, `3` failed writing report. Invalid batches preserve any existing report file. Final persistence uses `write_file`; atomic replacement across disk or process failures during the write is not guaranteed.

End-to-end parity with Seed and an installed SDK is verified without external services:

```sh
python3 tools/validate_ops_workflow.py --sdk /path/to/wysna-native --report /tmp/ops-workflow.json
```

The SDK compiles and runs the workflow under an isolated PATH. Python only drives the validator and Seed comparison harness; it is not part of the Native SDK.
