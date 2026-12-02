# Wysna AI Authoring and Repair Benchmark (SPEC-002)

This benchmark implements the canonical evaluation protocol defined in **[SPEC-002 (AI Tooling & Authoring)](../../SPEC.md)** and **ADR-030 / ADR-032**. Its purpose is to empirically measure how easily an AI agent can author, typecheck, execute, and repair idiomatic Wysna code.

---

## 1. Methodology & Evaluation Protocol

For published cross-language runtime comparisons and live `claude-haiku-5-5` empirical snapshots on `1.1.0`, see [docs/BENCHMARKS.md](../../docs/BENCHMARKS.md).

1. **Cohort-frozen 30 Tasks:** The evaluation corpus contains exactly 30 tasks spanning 4 core domains. Tasks testing capabilities not yet present in the current toolchain (e.g. native SQLite driver) are formally registered as `BLOCKED` with explicit rationale, rather than removed.
2. **Hidden Test Oracles:** The model receives only task descriptions, constraints, and workspace skeleton fixtures. All functional validation runs against independent, hidden oracles.
3. **Multi-Turn Repair Loop ($\le 3$ Repairs):**
   - **Attempt 0 (Initial Generation):** Measures direct authoring capability (`Pass@1`).
   - **Attempts 1–3 (Diagnostic Feedback):** If the program fails static check (`wysna check --json`) or functional execution, compiler diagnostics (error code, file, line, span, and message) are fed back to the model.
   - **Effectiveness gate:** 90% raw functional Pass@1, 95% functional Pass@1 including deterministic autofix, and median repair submissions <= 1.5 on the full 30-task corpus. See `acceptance.py`. Mock reports cannot satisfy this gate.
4. **Zero Collateral Repository Impact:** All evaluation workspaces run inside isolated temporary directories (`tempfile.TemporaryDirectory()`). The compiler under test is treated as a black-box toolchain via CLI.

---

## 2. Corpus Taxonomy (30 Tasks)

| Domain | Tasks | Scope | Supported in 0.8.0 |
| :--- | :---: | :--- | :---: |
| **CLI & Scripting** | 12 (`TASK-01` .. `TASK-12`) | Argument parsing (`args()`), subcommands, flags, exit codes, string formatting. | 12 / 12 |
| **Data & Files** | 8 (`TASK-13` .. `TASK-20`) | JSON, CSV aggregation, key flattening, list merges, file I/O (`read_file`, `write_file`), byte checksums. | 8 / 8 |
| **Multi-Module Projects** | 6 (`TASK-21` .. `TASK-26`) | Module imports (`pub fn`), cross-module structs, circular dependency resolution, lockfile verification. | 6 / 6 |
| **System & SQLite** | 4 (`TASK-27` .. `TASK-30`) | Resource lifecycle safety, in-memory relational queries, transactional commit/rollback (plus reusable C FFI in `examples/packages/sqlite`). | 4 / 4 |

---

## 3. Metrics Recorded

- **`raw_pass_at_1_rate`:** First-response functional success without autofix. `pass_at_1_rate` includes deterministic autofix but no additional model response.
- **`Pass@3`:** Functional success within three total model responses. The default budget allows four total responses: initial generation plus three repairs; `resolved_rate` reports success within that whole budget.
- **Taxonomy of Failures:**
  - `syntax`: Parser error or invalid token sequence.
  - `type`: Type checker failure (mismatch, missing field, unhandled error union).
  - `circular_dependency`: Unresolved import cycle (`W1003`).
  - `api_hallucination`: Invocations of non-existent standard library or Python functions.
  - `oracle_mismatch`: Clean compilation, but functional output diverges from expected.
  - `runtime_panic`: Toolchain crash, unhandled exception, or unexpected exit code.
- **Latency & Token Efficiency:** Milliseconds elapsed and token counts per attempt.

---

## 4. Usage

### Dry-run / CI Verification (Mock Provider)
```bash
python3 bench/ai_eval/run_eval.py --provider=mock --output=bench/ai_eval/results/dry_run.json
```

### Single Task Test
```bash
python3 bench/ai_eval/run_eval.py --provider=mock --task=TASK-01
```

### Real AI Evaluation via Gemini API
```bash
export GEMINI_API_KEY="your-api-key"
python3 bench/ai_eval/run_eval.py --provider=gemini --model=gemini-2.5-flash --output=bench/ai_eval/results/gemini_baseline.json
```

### Local Models (Ollama / LM Studio / OpenAI-Compatible)
```bash
python3 bench/ai_eval/run_eval.py \
  --provider=openai \
  --base-url="http://localhost:1234/v1" \
  --model="qwen2.5-coder-7b-instruct" \
  --output=bench/ai_eval/results/local_baseline.json
```

### Resumable Real-Model Evaluation

Pass `--checkpoint` to persist each completed task atomically. If the process
stops because of a provider quota, interruption, or network failure, rerun the
same command with the same checkpoint path. The runner resumes only when the
model, endpoint, task corpus, source revision/tree, task filter, and repair
budget still match. Use a different path for `--output`; the final JSON report
is written after the remaining tasks finish.

```bash
python3 bench/ai_eval/run_eval.py \
  --provider=openai \
  --base-url=https://openrouter.ai/api/v1 \
  --model=nvidia/nemotron-3.5-super-vl:free \
  --checkpoint=bench/ai_eval/results/nemotron_30.checkpoint.json \
  --output=bench/ai_eval/results/nemotron_30.json
```

The API key is read from `OPENROUTER_API_KEY` (or can be provided through the
provider's supported configuration). Do not use a paid model for this run.

---

## 5. Running Tests
```bash
PYTHONPATH=. pytest bench/ai_eval/tests/test_harness.py
```

## Model-Selected Queries

Use `ab_cohort.py --interactive-tools` to compare two conditions with the same
model and the same tests. Both can read a Wysna file from the working project.
Condition B can also query `graph` and `inspect` by symbol. Each attempt allows
two queries and one final response. Measurement adds the query turns and tokens
to the total.

```sh
python3 bench/ai_eval/ab_cohort.py --interactive-tools --provider openai --base-url http://localhost:1234/v1 --model MODEL_ID --output /tmp/wysna-ab.json
```

Reports with `oracle_revision: 2` verify the rejection diagnostic on `stderr`
and the file state immediately after each invalid batch. The oracle tests one
missing target and one target that already contains data. To compare historical
success rates, run both conditions with the same oracle revision.

Run evaluations with generated code inside an isolated environment.
The mock provider verifies the query protocol. To measure success rate, latency,
and token usage for a real model, use a real provider that reports usage.

## Observed Impact on Projects

`impact_benchmark.py` contrasts the semantic graph with behavioral changes in
the declared tests of `shared-browser-app` and `audit-ops`. By default, it
applies five mutations in temporary copies and runs the tests before and after.
It also supports comparing one Git revision against another revision or against
the working tree. Changes in exit code and `stdout` serve as the oracle for
tests that pass on the base revision and keep the same source.
Both revisions are evaluated using the same compiler and standard library from
the checkout running the benchmark.

```sh
python3 bench/ai_eval/impact_benchmark.py --output /tmp/wysna-impact.json
python3 bench/ai_eval/impact_benchmark.py \
  --project examples/audit-ops --base 2c77631 --entry src/main.wysna \
  --symbol parse_events_json --symbol decode_event --output /tmp/wysna-impact-revisions.json
```

Pass `--native-compiler` with the path to the Selfhost compiler to also measure
its graph. The report includes observed tests found by the graph, uncertain
tests, omissions, graph time, and selected test time. Selection includes
uncertain entries. Context comparison uses lexical tokens as an approximation.
Billed tokens and model latency are measured against a real provider in the A/B
harness.

## Deferred Campaigns and Offline Verification

Live campaigns are deferred by maintainer decision due to lack of budget and
credentials. No automatic run is scheduled when quotas reset. Mock providers
verify oracles, recovery, and metrics; they do not estimate real model
effectiveness.

Both runners accept `--checkpoint` and save each finished task/condition. An
in-progress condition is retried if the process fails midway. There is no
mid-response recovery from the provider. Re-running the same command preserves
finished conditions, attempts, and diagnostics. Changes to corpus, Git
revision/working tree, model, endpoint, or parameters invalidate the checkpoint.
Do not mix revision 2 checkpoints with import-oracle revision 3.

OpenRouter accepts only model IDs ending in `:free`. A daily
`free-models-per-day` error stops the run without retries; transient limits use
backoff. There is no fallback to paid models. Credentials are never written to
checkpoints.

The `import-style` suite has three tasks (sum, product, and max), with distinct
input cases per task. Condition A requires namespace imports and Condition B
requires selective imports. The oracle checks the actual AST declarations. The
`default` suite measures semantic context across six tasks. `--interactive-tools`
measures model-selected queries; none of these options yet implement a
dedicated comparison for `patch --symbol`.

To validate the protocol locally without contacting external services:

    python3 -m pytest -q bench/ai_eval/tests/
    python3 bench/ai_eval/run_eval.py --provider=mock --checkpoint=/tmp/mock30.checkpoint.json --output=/tmp/mock30.json
    python3 bench/ai_eval/ab_cohort.py --provider=mock --suite=import-style --repetitions=3 --checkpoint=/tmp/mock-imports.checkpoint.json --output=/tmp/mock-imports.json

Mock fallback responses do not solve the full corpus; their pass rates do not
represent the quality of Wysna or of any model.
