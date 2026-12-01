# Wysna Benchmarks (v1.1.0)

This document records empirical performance, binary footprint, toolchain diagnostic latency, and live AI coding evaluations for **Wysna 1.1.0 (`native-core-v1`, `-O2`)** at commit `c20a640`.

---

## 1. Test Environment & Toolchains

- **Hardware / OS:** Apple M3 (`Mac15,12`, 8 CPUs, 8 GiB RAM) · macOS `27.2.1` (`26B131`)
- **Wysna:** `Wysna 1.1.0 native SDK` (`c20a6402d9777d3d56f63baa2cd2c19689385cfe`, `-O2`, clean tree)
- **Rust:** `rustc 1.100.0 (0ef1bc386 2026-11-09) (Homebrew)`
- **Go:** `go version go1.27.4 darwin/arm64`
- **Python:** `Python 3.14.7`
- **JavaScript:** Node `v26.8.2`
- **Java:** `openjdk 25.0.4.1 2026-08-18 LTS` (`jackson-core-2.21.5.jar` for JSON)
- **Live AI Provider:** Anthropic `claude-haiku-5-5` (zero mocks)

---

## 2. Six-Language Runtime & Memory (30 samples)

Measured as fresh OS processes in rotated serial order (`bench/cross_language/run.py`):

| Benchmark | Wysna | Rust | Go | Python | Node JS | Java (HotSpot) |
|---|---|---|---|---|---|---|
| `startup` | **2.394 ms** (p95 `2.777`, **1.6 MiB**) | 2.859 ms (p95 `3.056`, 1.7 MiB) | 3.409 ms (p95 `3.821`, 4.0 MiB) | 17.365 ms (p95 `18.161`, 14.0 MiB) | 28.167 ms (p95 `30.164`, 51.5 MiB) | 20.340 ms (p95 `21.252`, 39.4 MiB) |
| `ledger_1000` | **2.542 ms** (p95 `2.967`, **2.0 MiB**) | 2.682 ms (p95 `2.978`, 2.0 MiB) | 3.572 ms (p95 `3.720`, 4.5 MiB) | 17.849 ms (p95 `18.456`, 14.3 MiB) | 29.249 ms (p95 `30.847`, 53.8 MiB) | 27.157 ms (p95 `28.125`, 41.5 MiB) |
| `json_1000` | 2.884 ms (p95 `3.310`, 2.2 MiB) | **2.579 ms** (p95 `2.805`, **2.0 MiB**) | 3.890 ms (p95 `4.119`, 5.0 MiB) | 22.376 ms (p95 `22.943`, 16.1 MiB) | 29.301 ms (p95 `30.814`, 52.3 MiB) | 58.173 ms (p95 `59.119`, 51.6 MiB) |
| `ledger_20000` | 5.150 ms (p95 `5.493`, 5.9 MiB) | **4.711 ms** (p95 `4.994`, **3.9 MiB**) | 5.665 ms (p95 `5.988`, 8.7 MiB) | 22.989 ms (p95 `23.750`, 20.1 MiB) | 35.972 ms (p95 `37.032`, 68.8 MiB) | 38.785 ms (p95 `39.721`, 49.1 MiB) |
| `json_10000` | 6.172 ms (p95 `6.495`, 5.3 MiB) | **3.699 ms** (p95 `3.981`, **2.5 MiB**) | 6.958 ms (p95 `7.317`, 6.4 MiB) | 26.548 ms (p95 `27.825`, 18.9 MiB) | 30.516 ms (p95 `32.330`, 58.6 MiB) | 67.064 ms (p95 `71.344`, 55.7 MiB) |

### Binary Size, Build Latency & Static JSON Diagnostics

| Metric | Wysna | Rust | Go | Python | Node JS | Java |
|---|---|---|---|---|---|---|
| Binary size (`startup` / `json` / `ledger`) | **90.6 KB** / **165.8 KB** / **130.2 KB** | 435.8 KB / 538.4 KB / 456.9 KB | 2.43 MB / 3.78 MB / 2.43 MB | N/A | N/A | `.class` (407 B / 5.5 KB / 5.9 KB) |
| Cold `json` release build | 1,641.38 ms | 3,763.50 ms | 2,559.82 ms | N/A | N/A | **435.25 ms** (bytecode) |
| Edited CLI rebuild/check p50 (5 samples) | **101.15 ms** (min `93.15 ms`, 61.9 MB RSS) | 114.10 ms (89.6 MB RSS) | 103.29 ms (68.2 MB RSS) | 35.13 ms (`py_compile`, 20.9 MB) | 27.83 ms (`--check`, 52.8 MB) | 214.34 ms (91.1 MB RSS) |
| JSON type diagnostic (`let value: int = "wrong"`) | **18.636 ms** (`check --output-format=json-v1`, **4.15 MB** RSS, exit `1`) | 50.844 ms (`--emit=metadata --error-format=json`, 82.49 MB, exit `1`) | 39.009 ms (`go build -json`, 24.31 MB, exit `1`) | 36.262 ms (`py_compile`, 20.92 MB, exit `0`, syntax-only) | 28.603 ms (`--check`, 52.48 MB, exit `0`, syntax-only) | 203.456 ms (`javac -XDrawDiagnostics`, 90.78 MB, exit `1`) |

### 2.1 Seven-Language Snapshot Including ZeroLang `v0.3.4` (2026-12-01, Strict Equivalence)

Measured on the same Apple M3 host (`macOS 27.2.1` ARM64, `30` runtime / `5` build samples, rotated serial order) adding `zero 0.3.4 (build 5b3a90a)` (`--zero`, Mach-O `--profile release-fast`) via `bench/cross_language/run.py`:

| Metric | **Wysna 1.1.0** | **ZeroLang 0.3.4** | Rust `1.100.0` | Go `1.27.4` | Python `3.14.7` | Node `26.8.2` | Java `25.0.4` |
|---|---|---|---|---|---|---|---|
| `startup` p50 (`p95`, RSS) | `2.209 ms` (`2.667`, `1.62 MiB`) | **`2.008 ms`** (`2.332`, **`1.59 MiB`**) | `2.731 ms` (`3.009`, `1.77 MiB`) | `3.155 ms` (`3.309`, `4.05 MiB`) | `16.754 ms` (`17.635`, `14.08 MiB`) | `27.505 ms` (`28.750`, `51.55 MiB`) | `19.593 ms` (`20.442`, `39.40 MiB`) |
| `startup` binary size | `88.5 KiB` (`90,648 B`) | **`16.2 KiB`** (`16,632 B`) | `425.6 KiB` | `2.32 MiB` | N/A | N/A | `407 B` (`.class`) |
| Edited CLI rebuild/check p50 | `117.08 ms` | **`26.91 ms`** | `117.35 ms` | `113.83 ms` | `34.57 ms` (syntax) | `27.36 ms` (syntax) | `198.39 ms` (`javac`) |
| JSON type diagnostic (`check`) | `16.24 ms` (`exit=1`) | **`8.40 ms`** (`exit=1`) | `311.58 ms` (`exit=1`) | `160.75 ms` (`exit=1`) | `39.89 ms` (`exit=0`) | `31.83 ms` (`exit=0`) | `204.23 ms` (`exit=1`) |
| `json_1000` / `json_10000` | `2.720 ms` / `6.028 ms` | `unsupported` | **`2.507 ms` / `3.499 ms`** | `3.800 ms` / `6.671 ms` | `21.638 ms` / `26.046 ms` | `28.530 ms` / `30.390 ms` | `56.468 ms` / `65.277 ms` |
| `ledger_1000` / `ledger_20000` | **`2.428 ms`** / `4.929 ms` | `unsupported` | `2.466 ms` / **`4.476 ms`** | `3.438 ms` / `5.397 ms` | `17.427 ms` / `22.465 ms` | `28.813 ms` / `35.830 ms` | `26.699 ms` / `37.853 ms` |

- **Strict-equivalence limits verified in `zero 0.3.4` (`unsupported` for `json` & `ledger`):** `BLD004` rejects `GeneralAlloc`, `PageAlloc`, and `NullAlloc` on both direct Mach-O and `--backend llvm` (`FixedBufAlloc` only), `MEM003` caps stack locals at `128 KiB` per function, `std.collections` has no `HashMap`/`Dict`, `std.json` provides no `JsonDoc` traversal or signed `i32` helper, and `Void` `main` cannot return process exit code `2` on invalid inputs (`main() -> i32` fails `BLD004`).

### 2.2 Syntactic Token Density (`bench/ai_eval/token_audit.py`)

Measured on `fallible_config_pipeline` (all implementations verified with their toolchain/checker):

| Language | Characters | Lines | BPE Tokens (approx.) | Ratio vs. Wysna |
|---|---:|---:|---:|---:|
| **Wysna** | `301` | `10` | **`82`** | `1.000×` |
| TypeScript | `399` | `16` | `108` | `1.317×` |
| Python | `438` | `17` | `110` | `1.341×` |
| Go | `463` | `27` | `113` | `1.378×` |
| Rust | `421` | `18` | `132` | `1.610×` |
| **ZeroLang `0.3.4`** | `569` | `23` | **`172`** | **`2.098×`** |

---

## 3. `wysna run` Cold vs Warm `run-cache` (Single-File & Multi-File)

Compares cold compilation + execution against the warm median of 5 consecutive runs with transitive local-import hashing:

| Workload | Runner | Cold (ms) | Warm Median (ms) | Notes |
|---|---|---|---|---|
| `startup` (single-file) | `wysna run --profile=release` | 216.70 | **16.68** | Native binary cache |
| `startup` (single-file) | `wysna run --profile=dev` | 3,583.21 | **18.99** | Dev binary cache |
| `startup` (single-file) | `go run` | 2,036.20 | 46.78 | Go build cache |
| `startup` (single-file) | `python3` / `node` | 16.35 / 33.70 | 16.28 / 28.39 | Interpreters / JIT |
| `ledger` (`main.wysna` + `ledger.wysna`) | `wysna run --profile=release` | 368.48 | **18.61** | Transitive `run-cache` (`2` entries); invalidates on imported edit |
| `ledger` (`main.wysna` + `ledger.wysna`) | `wysna run --profile=dev` | 3,688.03 | **18.84** | Transitive `run-cache` |
| `ledger` (`main.wysna` + `ledger.wysna`) | `go run` | 227.23 | 46.84 | `2.52x` slower warm than `wysna` |
| `ledger` (`main.wysna` + `ledger.wysna`) | `python3` / `node` | 17.58 / 29.08 | 16.26 / 29.57 | Interpreters / JIT |

---

## 4. Wysna AI Evaluation Evolution (30-Task Corpus, `claude-haiku-5-5`)

Protocol: `bench/ai_eval/run_eval.py --provider=anthropic --model=claude-haiku-5-5 --max-repair-cycles=3` (up to 4 total attempts: initial generation + 3 diagnostic repair turns).

| Metric | Baseline (`a9d4783`) | After Diagnostics & Fix Improvements (`c20a640`) | Delta |
|---|---|---|---|
| **Resolved (`<= 4` attempts)** | 27 / 30 (`90.0%`) | **30 / 30 (`100.0%`)** | **+3 tasks (+10.0 pp)** |
| **pass@1** | 13 / 30 (`43.3%`) | **16 / 30 (`53.3%`)** | **+3 (+10.0 pp)** |
| **pass@3** | 25 / 30 (`83.3%`) | **28 / 30 (`93.3%`)** | **+3 (+10.0 pp)** |
| **Total model turns (avg)** | 59 (`1.97`) | **50 (`1.67`)** | **-9 (-15.3%)** |
| **Average wall latency** | 11,492.66 ms | **9,075.07 ms** | **-2,417.59 ms (-21.0%)** |
| **Average provider latency** | 10,927.96 ms | **8,654.72 ms** | **-2,273.24 ms (-20.8%)** |
| **Total tokens** | 228,142 (`154,207` p / `73,935` c) | **202,682 (`143,911` p / `58,771` c)** | **-25,460 (-11.2%)** |

Per-domain progression (`pass@1` / `pass@3` / `resolved`):
- `cli_scripting` (12): `5 -> 8` `pass@1`, `12/12` `pass@3`, `12/12` `resolved`
- `data_files` (8): `3 -> 3` `pass@1`, `6 -> 7` `pass@3`, `7/8 -> 8/8` `resolved`
- `multi_module` (6): `4 -> 4` `pass@1`, `4 -> 6` `pass@3`, `4/6 -> 6/6` `resolved`
- `system_sqlite` (4): `1/3/4 -> 1/3/4`

---

## 5. Cross-Language AI Authoring Snapshot (8 Tasks `XL-01`..`XL-08`, `claude-haiku-5-5`)

| Language | pass@1 | Resolved | Total Turns | Total Tokens (`prompt / completion`) | Total LLM | Total Compile | Total Exec | Median LOC (bytes) |
|---|---|---|---|---|---|---|---|---|
| **Python** | **8 / 8** | **8 / 8** | 8 | 5,519 (`1,863 / 3,656`) | 17,589.46 ms | 342.02 ms | 172.85 ms | 19.0 (`528.0 B`) |
| **Go** | **8 / 8** | **8 / 8** | 8 | 6,878 (`1,880 / 4,998`) | 22,153.39 ms | 1,801.03 ms | 1,252.30 ms | 24.0 (`569.5 B`) |
| **Wysna** | 7 / 8 | 7 / 8 | 11 | 45,550 (`31,709 / 13,841`) | 60,144.65 ms | **1,468.69 ms** | **857.05 ms** | 28 (`856 B`) |
| **Rust** | 7 / 8 | 7 / 8 | 11 | 34,379 (`12,735 / 21,644`) | 78,918.31 ms | 2,317.48 ms | 1,010.83 ms | 18 (`541 B`) |

### Methodology & Honest Caveats
1. **Prompt-token asymmetry (partly unattributed):** Go and Python are in LLM pretraining weights, so minimal instructions suffice (`1,863`–`1,880` prompt tokens across 8 tasks, about 233 per turn). Wysna averaged about 2,882 prompt tokens per turn (`31,709` over 11 turns) and Rust about 1,158 (`12,735` over 11 turns). Wysna's `SYSTEM_PROMPT` (`bench/ai_eval/harness.py`) is about 803 tokens (3,215 characters / 4, an estimate), which explains roughly 28% of Wysna's prompt. The remainder (task text, fixtures, and the repair history that resends earlier code and diagnostics) has not been attributed per source in this run; per-turn attribution is being added to the harness.
2. **Stdlib scope & `XL-07` failure analysis:** `XL-07` required parsing and filtering JSON arrays without external package managers. Go and Python passed `8/8` via built-in stdlib JSON. Rust (`7/8`) lacks JSON in `std`, so the model wrote a recursive-descent parser from scratch and hit the 4,096 output-token limit (`unclosed delimiter`). Wysna (`7/8`) passed `XL-01`..`XL-06` and `XL-08` on `pass@1`, compiling faster than `rustc` (`1,468.69 ms` vs `2,317.48 ms`), and failed `XL-07` due to unqualified `JsonError` after `import "std/json" as json` and applying `??` to `str ! JsonError`. Those findings directly drove the `W1001`/`W2006` diagnostic, autofix, and prompt updates following `c20a640`.
3. **Hardware scope:** Results reflect Apple M3 (`8 GiB` RAM, macOS) with synthetic benchmark fixtures and clean-process latency; long-running server steady-state throughput differs from CLI startup-inclusive timings.

---

## 5.1 Eight-Language Extended Suite (AWFY + CLBG + LangArena, 2026-12-01, 0 AI Tokens)

Following Phase A (`stdlib` P1 + P2 + P3 merged at `0cdd0d5`), an expanded cross-language performance campaign was run on the same Apple M3 host (`15` recorded runs + `3` warmups per workload, `5` build samples, `0` AI tokens spent) adding **C (`clang -O3`)** as the native ceiling, **`stddev_ms`**, and 8 checksum-verified algorithmic/memory/parsing workloads (`mandelbrot_401`, `sieve_100k_x20`, `matmul_128`, `nbody_500k`, `binary_trees_14`, `storage_7`, `base64_16k_x40`, `csv_agg_25000`) alongside `startup`, `json`, and `ledger`.

### Runtime Matrix (`p50_ms` across 15 runs, deterministic checksums verified)

| Workload | C (`clang -O3`) | Wysna Native (`-O2`) | ZeroLang `v0.3.4` | Rust (`opt-level=3`) | Go | Python `3.14` | Node `v26.8` | Java `25` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` | `2.318` | `2.664` | `2.696` | `2.624` | `3.617` | `19.667` | `31.927` | `24.312` |
| `json_1000` | — | `2.760` | — | `2.892` | `4.019` | `24.107` | `30.893` | `62.213` |
| `json_10000` | — | `7.067` | — | `4.006` | `7.411` | `31.482` | `35.218` | `93.713` |
| `ledger_1000` | — | `3.074` | — | `3.129` | `4.002` | `20.109` | `32.693` | `32.299` |
| `ledger_20000` | — | `5.850` | — | `5.381` | `7.014` | `26.755` | `50.029` | `54.537` |
| `mandelbrot_401` | `9.261` | `10.418` | — | `10.286` | `10.496` | `453.042` | `37.232` | `34.938` |
| `sieve_100k_x20` | `4.749` | `11.167` | `22.088` | `5.199` | `6.893` | `162.272` | `37.736` | `31.928` |
| `matmul_128` | `2.534` | `7.835` | — | `2.778` | `4.334` | `140.365` | `33.327` | `29.863` |
| `nbody_500k` | `15.188` | `480.383` | — | `14.870` | `21.507` | `2440.392` | `59.670` | `54.268` |
| `binary_trees_14` | `40.565` | `420.703` | — | `46.510` | `27.477` | `312.196` | `50.700` | `43.688` |
| `storage_7` | `4.560` | `20.483` | — | `3.862` | `4.856` | `39.477` | `30.590` | `23.792` |
| `base64_16k_x40` | `3.026` | `26.872` | `19.780` | `3.670` | `4.055` | `22.046` | `31.063` | `35.065` |
| `csv_agg_25000` | `3.549` | `61.590` | — | `3.748` | `6.700` | `29.509` | `35.055` | `38.723` |

### Key Takeaways & Next Compiler Optimization Targets
- **Close to C/Rust on process startup, JSON, ledger, and pure scalar loops (`mandelbrot_401`):** Wysna Native (`10.418 ms`) matches `rust` (`10.286 ms`) and `go` (`10.496 ms`), beats Python (`453.042 ms`), Node (`37.232 ms`), and Java (`34.938 ms`), and sits within ~12% of `clang -O3` (`9.261 ms`). Resident RSS (`1.61–11.80 MiB`) and standalone binaries (`88.8–162.2 KiB`) stay compact.
- **ZeroLang `v0.3.4` capability envelope:** Excels in build/diagnostic CLI latency (`24.83 ms` edited build, `8.33 ms` diagnostics) and tiny binaries (`16.2–52.8 KiB`), runs integer bounded-stack suites (`startup`, `sieve_100k_x20` at `22.088 ms`, `base64_16k_x40` at `19.780 ms`), and leaves `f64` locals and dynamic heap workloads unimplemented (`BLD004` / no heap allocator).
- **Measured bottlenecks to target next in Wysna:**
  1. **Scalar/struct field update CoW overhead (`nbody_500k` at `480.383 ms` vs C `15.188 ms`):** Mutable object field mutations (`Body` kinematics inside the 500k outer loop) go through ARC retain/release/property-slot dispatch rather than unboxed struct/in-place register scalarization.
  2. **Recursive heap allocation (`binary_trees_14` at `420.703 ms` vs Go `27.477 ms` / C `40.565 ms`):** Frequent short-lived tree-node `calloc` + ARC traffic motivates arena/bump pools or reuse analysis.
  3. **Substring/slice & byte-loop overhead (`csv_agg_25000` at `61.590 ms`, `base64_16k_x40` at `26.872 ms`):** Scanning slices without intermediate string allocations or exposing zero-copy byte-span loops will close most of the gap with C/Rust (`3.0–3.7 ms`).

---

## 5.2 Post-Optimization Results (Waves 1–3, 2026-12-01, 0 AI Tokens)

Following the baseline suite in Section 5.1, three optimization waves were executed in the compiler and native runtime while keeping full bounds checks (`W4002`), UTF-8 boundary traps (`W4003`), `INT32_MAX` refcount overflow guards, ASan/UBSan fallbacks, `WYSNA_MEM_CHECK=1` telemetry, and `WYSNA_COLLECT_CYCLES=1` cycle tracking intact:

- **Wave 1 (PR #238):** Intra-block ARC `clone`/`release` elision on class receivers, `static inline` typed object field setters, `static inline` `<math.h>` wrappers, and `--profile release` upgraded to `-O3 -DWYSNA_PROFILE_RELEASE=1` (no-op `push_frame`/`pop_frame`, preserving full traces in `dev`/`test`).
- **Wave 2 (PR #238):** Lazy `WWeakControl` allocation + slab/freelist pooling for compiler-emitted small class objects (`<= 4` fields), `WEnumSlab` + freelist pooling, and gated cycle-collector tracking.
- **Wave 3 (PR pending):** Public `std/bytes` zero-copy byte-scan primitives (`byte_len`, `byte_at`, `slice_bytes`, `from_bytes`) + fast UTF-8 validation/decode, rewritten byte-scanning hot loops in `std/encoding`, `std/csv`, `std/parse`, and `std/buffer`, and a single-threaded unmonitored inline ARC fast path in `runtime/wysna_sdk_abi.h`.

### Before vs After on Apple M3 (`p50_ms` across 15 runs + 3 warmups, checksums verified)

| Workload | Before (`p50_ms`) | After W1–3 (`p50_ms`) | Speedup | Stddev (`ms`) | RSS Before → After (`MiB`) | Binary Before → After (`KiB`) |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `startup` | `2.664` | `2.695` | `0.99×` | `0.437` | `1.61` → `1.64` | `88.8` → `89.0` |
| `json_1000` | `2.760` | `2.571` | `1.07×` | `0.185` | `2.25` → `2.23` | `162.2` → `162.6` |
| `json_10000` | `7.067` | `5.958` | `1.19×` | `0.179` | `5.38` → `5.47` | `162.2` → `162.6` |
| `ledger_1000` | `3.074` | `2.532` | `1.21×` | `0.221` | `2.00` → `1.98` | `127.4` → `127.6` |
| `ledger_20000` | `5.850` | `4.928` | `1.19×` | `0.279` | `5.97` → `5.97` | `127.4` → `127.6` |
| `mandelbrot_401` | `10.418` | `10.464` | `1.00×` | `0.590` | `1.64` → `1.66` | `124.4` → `124.6` |
| `sieve_100k_x20` | `11.167` | `11.457` | `0.97×` | `0.529` | `2.50` → `2.50` | `90.0` → `90.3` |
| `matmul_128` | `7.835` | `7.927` | `0.99×` | `0.478` | `2.34` → `2.34` | `126.0` → `125.9` |
| `nbody_500k` | `480.383` | `133.071` | **`3.61×`** | `9.793` | `1.67` → `1.66` | `126.0` → `125.6` |
| `binary_trees_14` | `420.703` | `231.147` | **`1.82×`** | `1.510` | `11.80` → `9.44` (`-20%`) | `125.4` → `125.4` |
| `storage_7` | `20.483` | `14.901` | **`1.37×`** | `0.543` | `5.42` → `4.88` (`-10%`) | `125.9` → `125.9` |
| `base64_16k_x40` | `26.872` | `9.814` | **`2.74×`** | `0.207` | `2.27` → `2.25` | `125.8` → `109.5` (`-13%`) |
| `csv_agg_25000` | `61.590` | `13.921` | **`4.42×`** | `0.211` | `7.20` → `7.16` | `142.7` → `126.7` (`-11%`) |

### Post-Optimization 8-Language Matrix (`p50_ms` across 15 runs)

| Workload | C (`clang -O3`) | Rust (`opt-level=3`) | ZeroLang `v0.3.4` | Wysna Native (W1–3) | Go `1.27` | Node `v26.8` | Java `25` | Python `3.14` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` | `2.453` | `2.485` | `2.521` | `2.695` | `3.340` | `30.241` | `22.340` | `18.117` |
| `json_1000` | — | `2.562` | — | `2.571` | `3.826` | `28.444` | `57.215` | `22.845` |
| `json_10000` | — | `3.556` | — | `5.958` | `6.235` | `30.302` | `65.117` | `25.588` |
| `ledger_1000` | — | `2.461` | — | `2.532` | `3.495` | `29.704` | `27.065` | `17.396` |
| `ledger_20000` | — | `4.533` | — | `4.928` | `5.608` | `35.814` | `38.332` | `22.717` |
| `mandelbrot_401` | `9.305` | `10.456` | — | `10.464` | `10.459` | `37.672` | `36.622` | `440.746` |
| `sieve_100k_x20` | `4.660` | `5.446` | `22.348` | `11.457` | `7.228` | `40.114` | `34.336` | `172.418` |
| `matmul_128` | `2.830` | `2.974` | — | `7.927` | `4.476` | `34.253` | `31.082` | `136.884` |
| `nbody_500k` | `15.091` | `14.880` | — | `133.071` | `21.383` | `63.789` | `55.149` | `2559.460` |
| `binary_trees_14` | `40.989` | `46.547` | — | `231.147` | `28.128` | `51.095` | `41.942` | `315.865` |
| `storage_7` | `4.717` | `3.897` | — | `14.901` | `5.177` | `31.481` | `24.536` | `40.078` |
| `base64_16k_x40` | `3.097` | `3.773` | `20.053` | `9.814` | `4.048` | `31.532` | `35.844` | `21.971` |
| `csv_agg_25000` | `3.590` | `3.854` | — | `13.921` | `6.827` | `35.098` | `38.812` | `29.873` |

### Build & Diagnostic Latency Summary (Post-W1–3)
- **Cold JSON build:** Wysna `1628 ms` (`1.74×` faster than Go `2836 ms`, `2.53×` faster than Rust `4124 ms`; Java `704 ms`).
- **Diagnostic latency (`--error-format=json`):** Wysna `29.35 ms` (`1.66×` faster than C `48.66 ms`, `5.66×` faster than Go `166.18 ms`, `8.14×` faster than Java `238.84 ms`, `8.92×` faster than Rust `261.80 ms`; ZeroLang `8.40 ms`).
- **Remaining Wave 4 targets:** Unboxed value structs / dense scalar `list[float]`/`list[int]` specialization and Perceus-style reuse/bump allocation for `nbody_500k` (`133.071 ms`), `binary_trees_14` (`231.147 ms`), `sieve_100k_x20` (`11.457 ms`), and `matmul_128` (`7.927 ms`).

---

## 5.3 Post-Optimization Results (Wave 4, 2026-12-01, 0 AI Tokens)

Wave 4 targeted the remaining CPU, recursion, and container bottlenecks in both runtime/SDK inline ABI and MIR-to-C99 codegen without relaxing any safety check (`W4002` bounds traps, `W4003` slot/container checks, `W4004` step quotas, `INT32_MAX` refcount overflow guards, ASan/UBSan fallbacks, `WYSNA_MEM_CHECK=1`, `WYSNA_COLLECT_CYCLES=1`, or CoW snapshot isolation):

- **Single-branch step-quota gate (`wysna_step_tick` + `step_quota_gate`):** Keeps exact `W4004` quota enforcement across tight loops and recursive functions via `wysna_step_tick_slow()`, eliminating redundant atomic/branch checks on unlimited runs.
- **Direct `std/math` inlining + duplicate extern suppression:** Dispatches all 23 `std/math` functions straight to `static inline` `<math.h>` helpers without pushing stack frames or double-wrapping calls.
- **`WListSlab` + freelist pooling & typed `list` accessors/mutators:** Pools `WListBuf` headers, skips heap backing allocation on empty `[]`, adds `static inline` `wysna_list_set_{float,int,bool}_at` and `wysna_list_get_owned_at` with tight unsigned bounds checks and CoW detach preservation, and adds single-threaded unmonitored inline fast paths in `wysna_sdk_abi.h` for `wysna_make_object_static`, `wysna_enum_payload`, `wysna_release_graph` (switch dispatch + tail chaining + hoisted frame), and `wysna_is_none` / `wysna_peek_optional`.
- **Generalized intra-block `tmp = clone(src)` elision & single-pass irrefutable pattern checks:** Extends clone elision cleanly to borrowed synchronous `call` arguments, `load_field`, `tuple_get`, `test`, readonly `runtime` ops, and `class` field stores with strict CoW interference guards on mutable containers; skips redundant child unwrapping for wildcard/binding-only pattern checks in `src/mir/Lowering.py`.

### Before vs After Wave 4 on Apple M3 (`p50_ms` across 15 runs + 3 warmups, checksums verified)

| Workload | Baseline (`p50_ms`) | After W1–3 (`p50_ms`) | After W4 (`p50_ms`) | Speedup vs Baseline | Speedup vs W1–3 | Stddev W4 (`ms`) | RSS Baseline → W4 (`MiB`) | Binary Baseline → W4 (`KiB`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `startup` | `2.664` | `2.695` | `2.538` | **`1.05×`** | `1.06×` | `0.164` | `1.61` → `1.62` | `88.8` → `89.3` |
| `json_1000` | `2.760` | `2.571` | `2.734` | `1.01×` | `0.94×` | `0.250` | `2.25` → `2.23` | `162.2` → `162.9` |
| `json_10000` | `7.067` | `5.958` | `5.862` | **`1.21×`** | `1.02×` | `0.224` | `5.38` → `5.45` | `162.2` → `162.9` |
| `ledger_1000` | `3.074` | `2.532` | `2.376` | **`1.29×`** | `1.07×` | `0.154` | `2.00` → `2.03` | `127.4` → `127.5` |
| `ledger_20000` | `5.850` | `4.928` | `4.832` | **`1.21×`** | `1.02×` | `0.250` | `5.97` → `5.72` | `127.4` → `127.5` |
| `mandelbrot_401` | `10.418` | `10.464` | `10.031` | **`1.04×`** | `1.04×` | `0.255` | `1.64` → `1.62` | `124.4` → `107.9` (`-13%`) |
| `sieve_100k_x20` | `11.167` | `11.457` | `9.997` | **`1.12×`** | `1.15×` | `0.166` | `2.50` → `2.53` | `90.0` → `106.5` |
| `matmul_128` | `7.835` | `7.927` | `6.221` | **`1.26×`** | **`1.27×`** | `0.334` | `2.34` → `2.34` | `126.0` → `109.1` (`-13%`) |
| `nbody_500k` | `480.383` | `133.071` | `65.409` | **`7.34×`** | **`2.03×`** | `0.885` | `1.67` → `1.69` | `126.0` → `108.9` (`-14%`) |
| `binary_trees_14` | `420.703` | `231.147` | `136.005` | **`3.09×`** | **`1.70×`** | `0.953` | `11.80` → `9.44` (`-20%`) | `125.4` → `108.8` (`-13%`) |
| `storage_7` | `20.483` | `14.901` | `9.814` | **`2.09×`** | **`1.52×`** | `0.149` | `5.42` → `4.38` (`-19%`) | `125.9` → `109.1` (`-13%`) |
| `base64_16k_x40` | `26.872` | `9.814` | `9.646` | **`2.79×`** | `1.02×` | `0.197` | `2.27` → `2.27` | `125.8` → `109.8` (`-13%`) |
| `csv_agg_25000` | `61.590` | `13.921` | `13.238` | **`4.65×`** | `1.05×` | `0.283` | `7.20` → `7.17` | `142.7` → `126.7` (`-11%`) |

### Post-Wave 4 8-Language Matrix (`p50_ms` across 15 runs)

| Workload | C (`clang -O3`) | Rust (`opt-level=3`) | ZeroLang `v0.3.4` | Wysna Native (W4) | Go `1.27` | Node `v26.8` | Java `25` | Python `3.14` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` | `2.045` | `2.234` | `2.466` | `2.538` | `3.129` | `27.393` | `19.563` | `16.437` |
| `json_1000` | — | `2.692` | — | `2.734` | `3.730` | `28.320` | `56.409` | `22.001` |
| `json_10000` | — | `3.495` | — | `5.862` | `6.228` | `30.199` | `64.614` | `25.439` |
| `ledger_1000` | — | `2.351` | — | `2.376` | `3.416` | `28.838` | `26.198` | `16.869` |
| `ledger_20000` | — | `4.452` | — | `4.832` | `5.341` | `35.465` | `37.461` | `22.211` |
| `mandelbrot_401` | `9.099` | `10.319` | — | `10.031` | `10.305` | `36.986` | `33.963` | `439.250` |
| `sieve_100k_x20` | `4.498` | `5.068` | `21.819` | `9.997` | `6.895` | `35.686` | `31.128` | `163.758` |
| `matmul_128` | `2.581` | `2.782` | — | `6.221` | `4.278` | `32.793` | `29.647` | `137.849` |
| `nbody_500k` | `14.801` | `14.463` | — | `65.409` | `21.003` | `59.140` | `51.416` | `2405.485` |
| `binary_trees_14` | `40.507` | `46.397` | — | `136.005` | `27.576` | `50.267` | `41.417` | `311.383` |
| `storage_7` | `4.476` | `3.734` | — | `9.814` | `4.904` | `30.343` | `23.213` | `38.841` |
| `base64_16k_x40` | `2.828` | `3.657` | `19.684` | `9.646` | `3.907` | `30.433` | `34.378` | `21.232` |
| `csv_agg_25000` | `3.631` | `3.768` | — | `13.238` | `6.603` | `34.637` | `37.704` | `29.159` |

### Build & Diagnostic Latency Summary (Post-W4)
- **Cold JSON build:** Wysna `2265 ms` (`2.00×` faster than Rust `4542 ms`, `1.16×` faster than Go `2623 ms`; Java `529 ms`).
- **Diagnostic latency (`check --output-format=json-v1`):** Wysna `16.52 ms` (`4.11 MiB` RSS) — `3.63×` faster than C `59.97 ms`, `12.48×` faster than Go `206.16 ms`, `14.97×` faster than Java `247.37 ms`, `18.21×` faster than Rust `300.86 ms` (ZeroLang `8.36 ms`).

---

## 6. Reproducing Locally

```sh
# 1. Cross-language runtime, build, and diagnostic latency benchmark
# Pass --workloads=core or a comma-separated subset to focus specific cases;
# pass --no-zero or --no-c to skip ZeroLang or C even when installed.
python3 bench/cross_language/run.py \
  --workloads=all \
  --wysna /path/to/wysna-native-sdk/bin/wysna \
  --cc /usr/bin/clang \
  --jackson /path/to/jackson-core-2.21.5.jar \
  --output bench/cross_language/results-local.json

# 2. 30-task AI authoring & repair benchmark (requires real provider credentials in env)
python3 bench/ai_eval/run_eval.py \
  --compiler /path/to/wysna-native-sdk/bin/wysna \
  --provider anthropic \
  --model claude-haiku-5-5 \
  --max-repair-cycles 3 \
  --output /tmp/wysna-ai-eval.json
```
