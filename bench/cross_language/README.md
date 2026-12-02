# Runtime and Compilation Comparison

This directory contains the benchmark programs, runner, and report generator (`render.py`). To generate local results (`results-local.json`, `encoding-local.json`, and `report-local.html`) offline once dependencies are fetched, follow the reproduction instructions below.

## Measurement from November 24, 2026

Apple M3, macOS ARM64. Recorded 1,050 processes and passed 56 pre-flight validation checks. Both Wysna SDKs were measured in the same round.

- **JSON with 10,000 records.** 186.08 -> 16.25 ms. Median peak RSS reduced from 5.05 to 4.80 MiB.
- **Edited CLI rebuild.** 366.90 -> 137.42 ms.
- **Unescaped Unicode serialization.** 6.02 -> 2.56 ms compared against the PR #189 SDK.
- **CLI startup and binary size.** 1.91 -> 2.01 ms. Release binary from 67.5 to 88.3 KiB.
- **Large rollback.** 9.07 -> 9.43 ms. Go and Rust recorded 5.11 and 4.13 ms.
- **Java.** 24.43 ms JVM startup, 67.76 ms on large JSON, and 41.98 ms on large rollback.

The scripts `run.py`, `encode.py`, and `render.py` reproduce `results-local.json`, `encoding-local.json`, and `report-local.html` locally.

## Reproduction

On macOS ARM64 this compares C (`clang -O3`), two native Wysna SDKs, Go, Rust, Python, JavaScript, Java, and (optionally) ZeroLang (`zero 0.3.4`). To repeat the protocol, install Python 3.11+, Node.js, a JDK, Go, Rust with Cargo, `clang`, and the Wysna SDK. Match the tool versions recorded in the report for comparable conditions.

ZeroLang is auto-detected via `--zero` (`PATH` or `~/.zero/bin/zero`) and can be explicitly skipped with `--no-zero`. C (`clang -O3 -std=c99 -lm`) is detected via `--cc` and can be skipped with `--no-c`. By strict equivalence, `zero v0.3.4` is measured on `startup`, `sieve` (`100,000 × 20`), `base64` (`16 KiB × 40`), edited CLI rebuild, binary size, and JSON diagnostics (`zero check --json`), whereas workloads using `f64` (`nbody`, `mandelbrot`, `matmul`) or dynamic memory (`binary_trees`, `storage`, `csv_agg`, `json`, `ledger`) are recorded under `unsupported_workloads` (`BLD004` without `f64` or `GeneralAlloc`/`PageAlloc`, `MEM003` 128 KiB per frame limit).

Use `--workloads` (`all`, `core`, `extended`, or a comma-separated list like `--workloads=startup,sieve,base64`) to run partial or full campaigns. On Linux, `./bench/cross_language/perf_linux.sh <binary> [args...]` wraps `perf stat` to capture cycles, IPC, cache misses, and branch mispredictions without touching source code.

All workloads print a deterministic checksum verified by `assert_output()` before recording timings (preventing Dead Code Elimination in LLVM/GCC/Go/JIT) and summarize `p50_ms`, `p95_ms`, `stddev_ms`, and `p50_rss_bytes`.

Java requires [Jackson Core 2.21.5](https://repo.maven.apache.org/maven2/com/fasterxml/jackson/core/jackson-core/2.21.5/jackson-core-2.21.5.jar). The runner validates its SHA-256 checksum and uses the local JAR. The package occupies space separately from `.class` files and is loaded only in the JSON benchmark.

Run from the repository root:

```sh
cargo fetch --locked --manifest-path bench/cross_language/cases/rust/json/Cargo.toml
python3 bench/cross_language/run.py \
  --wysna /path/to/new-sdk/bin/wysna \
  --baseline-wysna /path/to/sdk-0.9.0/bin/wysna \
  --jackson /path/to/jackson-core-2.21.5.jar \
  --output bench/cross_language/results-local.json
python3 bench/cross_language/render.py bench/cross_language/results-local.json \
  --output bench/cross_language/report-local.html
```

`--baseline-wysna` adds the previous SDK to the same measurement round. `--go`, `--rustc`, `--cargo`, `--node`, `--java`, and `--javac` accept explicit paths. `--cargo-home` selects an isolated Cargo cache. The runner compiles Rust offline once dependencies are fetched. Every run verifies stdout and exit status before recording metrics.

## What Is Measured

- **Startup.** Launches a process, prints `ready`, and exits.
- **JSON.** Reads the same array of 1,000 or 10,000 objects and returns the count of accepted and rejected records plus the sum of accepted units. Each object has two integers and one boolean.
- **Rollback.** Commits one in-memory batch and rejects another of equal size containing a duplicate at the end. Both sizes total 2,000 and 40,000 attempted operations.
- **Compilation.** Records one cold build of the JSON program and five rebuilds of the minimal CLI after editing a literal. Measures `javac` for Java, `py_compile` for Python, and `node --check` for JavaScript.

Runtime latency includes fresh process startup and standard output. Java is measured as a fresh JVM CLI process. Rust, Go, and Wysna are measured as fresh native processes. The runner executes variants serially in a rotated order and records peak process resident memory (RSS). A cold build is included as descriptive telemetry.

Benchmark fixtures are synthetic and regenerated from the same source. Measurements reflect the hardware and profile reported. Negative tests verify truncated JSON, type errors, and invalid batch sizes. Wysna conformance tests preserve input, node, and depth limits, Unicode handling, and integer overflow checks.

The comparison runs with zero LLM model calls.

## JSON Serialization

The serialization experiment compares the PR #189 SDK against the string-span escape optimization. It uses two Unicode inputs, one with scattered escape sequences. Exact stdout matching is verified and samples are saved to `encoding.json`.

```sh
python3 bench/cross_language/encode.py \
  --reference /path/to/sdk-pr189/bin/wysna \
  --candidate /path/to/new-sdk/bin/wysna \
  --output bench/cross_language/encoding-local.json
python3 bench/cross_language/render.py bench/cross_language/results-local.json \
  --encoding bench/cross_language/encoding-local.json \
  --output bench/cross_language/report-local.html
```

To measure SDK file reading, decoding, and aggregation per stage, run
`python3 bench/cross_language/json_stages.py --wysna /path/to/sdk/bin/wysna --output json-stages-local.json`.
