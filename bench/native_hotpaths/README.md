# Native SDK Performance

Measured on November 24, 2026 on an Apple M3 running macOS 26.6.2 ARM64. Compares reference SDK `177954c` (matching `main` at `5aa0ac7`) against candidate `05de9ac`.

## Results

- **Stable sort of 16,384 integers.** Median latency dropped from 21.47 to 13.45 ms. The runtime recorded 49,151 allocated objects on the reference build and 16,385 on the candidate.
- **Rollback of 40,000 operations.** Median latency dropped from 9.11 to 7.29 ms. ARC retains dropped from 480,016 to 200,014. The rollback result matched and leak detection reported zero live objects at exit.
- **Dictionary of 50,000 integers with 120,000 lookups.** Median latency dropped from 7.58 to 7.11 ms. Workload includes both hits and misses.
- **Compiler with a 4,096-element literal.** `check` dropped from 151.85 to 128.00 ms and `emit-c` dropped from 177.05 to 149.73 ms. Both SDKs emitted the exact same 287,667 bytes of C for that input.
- **Minimal CLI startup.** Median latency remained 1.72 vs 1.70 ms. Binary size moved from 90,376 to 90,392 bytes.

Numbers apply strictly to these programs and environment. Generate full samples, p95, binary sizes, SHA digests, and memory counters locally with `python3 bench/native_hotpaths/run.py`.

## Reproduction

Build each SDK from its corresponding commit using `tools/package_native.py` and its pinned components. Use the rollback program from the [cross-language benchmark](https://github.com/WashingtonYandun/Wysna/tree/5882f7a7e4670790ef247283f90b4bb45d78051d/bench/cross_language/cases/wysna/ledger). Run from the repository root with Python 3.10+.

```sh
python3 bench/native_hotpaths/run.py \
  --reference /path/to/reference-sdk/bin/wysna \
  --candidate /path/to/candidate-sdk/bin/wysna \
  --ledger /path/to/ledger/main.wysna \
  --output bench/native_hotpaths/results-local.json
```

Each row reflects 30 measurements per SDK after three warmups in alternating order. Timings include process launch and stdout output. Every run verifies exit code and expected output. One additional run per program records ARC counters with memory leak checking enabled. The runner uses synthetic inputs and zero model calls.
