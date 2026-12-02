# Wysna Workflow for AI Agents

Use the installed Seed CLI as the project workflow. It provides deterministic
project checks, builds, tests, API discovery and versioned machine output. The standalone `native-core-v1` SDK provides `check`, `fmt`, `test`, `build`, `run`, `graph`,
`inspect`, `patch`, `explain`, `fix`, `schema`, `mcp`, `api`, `capabilities`, `skills`,
`project new|lock|check|build|run|test`, and Stage-3 native `lsp` without Python. The native SDK also builds standalone
WASI commands. Seed provides WASI project workflows, execution, and library-mode browser exports.

## Discover the installed toolchain

Start by reading the commands and target contracts from the compiler you will run:

```sh
wysna capabilities --output-format=json-v1
wysna api std/json --output-format=json-v1
```

The `wysna.capabilities/1` result reports the installed commands and each target's
engine, backend, triple and capabilities. Its `build_requirements` and
`run_requirements` arrays contain objects with `name`, `version` and `provided_by`
fields. Select only a profile returned by this command. A target's presence does
not mean every Wysna compiler implementation supports it; inspect the `engine`
field and use the matching installed toolchain.

## Create, check, build and test a project

```sh
wysna project new hello-agent --output-format=json-v1
wysna project check --manifest hello-agent/wysna.toml --output-format=json-v1
wysna project build --manifest hello-agent/wysna.toml --output-format=json-v1
wysna project run --manifest hello-agent/wysna.toml
wysna project test --manifest hello-agent/wysna.toml --list --output-format=json-v1
wysna project test --manifest hello-agent/wysna.toml --case test:example --output-format=json-v1 --report-json hello-agent/test-report.json --report-junit hello-agent/test-report.xml
```

Use `wysna api --manifest path/to/wysna.toml --output-format=json-v1` to inspect
the checked project's modules and public symbols before choosing library calls.
Use `--frozen` on project checks and builds when the project includes a lockfile.
Program arguments belong after `--` for `project run` and are passed as separate
arguments, without implicit shell parsing.

## Handle diagnostics and self-heal from their source snapshot

Prefer `--output-format=json-v1` for `check`, `fix`, `schema`, and `project check`.
The type checker recovers across independent statements, class methods, and generic
templates to report up to 100 independent diagnostics in a single pass while
suppressing cascade noise from failed bindings.

Read each diagnostic's `code`, `severity`, `stage`, `message`, `data`, `related`,
and `fixes`:
- If `primary_span` is present, its offsets `start_byte` and `end_byte` are UTF-8
  byte offsets into the source identified by `source_id`; verify `source_sha256`
  before editing that snapshot. Do not treat byte offsets as Unicode character
  indexes, and do not guess a location when `primary_span` is absent.
- `data` carries structured machine facts (`expected`, `found`, `context`,
  `argument_index`, `parameter_name`, `callee`, `expected_arity`,
  `found_arity`, `conversion_hint`, `unwrap_hint`, `missing_field`, `help`)
  described by [wysna-tool-result.v1.schema.json](../schemas/wysna-tool-result.v1.schema.json).
- `related` points to secondary source spans (such as the callee declaration on
  `W2001`/`W2005`, immutable `let` on `W3001`, or prior declaration on `W1002`).
- `fixes` contains SHA-256-guarded byte-range edits (`applicability: "machine"` or
  `"maybe"`). Run `wysna fix --apply --output-format=json-v1 <file.wysna>` before
  spending an LLM repair turn for automatic repair of identifier/field typos,
  immutable `let` -> `let mut` bindings, `str(...)` wrapping on `W2001` string concatenation mismatches,
  and foreign operator/visibility slips (`&&` -> `and`, binary `||` -> `or`, prefix `!` -> `not`, legacy `public` -> `pub` and `private` -> `priv`).
  Use `wysna api std/csv --output-format=json-v1` (or `wysna skills stdlib`) to confirm module exports such as `csv.parse`, `csv.parse_records`, and `csv.stringify`.

Re-run the check after editing and require a successful result before building.

## Extract JSON Schemas, Tool Contracts, and Use the MCP Server

Generate JSON Schema (Draft 2020-12) `$defs` for `struct`/`enum` types and LLM
tool definitions (including verified MIR `effects`, `capabilities`, `pure`, and
`idempotent` flags) directly from Wysna source:

```sh
wysna schema --output-format=json-v1 src/main.wysna
```

For multi-turn agent loops, start the persistent in-memory Model Context Protocol
server over stdio to avoid Python startup and temporary-file overhead on every check:

```sh
wysna mcp --root .
wysna mcp --root . --allow-exec
```

The MCP server exposes 13 tools confined to `--root`: `wysna_check`, `wysna_fix`,
`wysna_fmt`, `wysna_explain`, `wysna_schema`, `wysna_api`, `wysna_capabilities`,
`wysna_graph`, `wysna_inspect` (single symbol, index, or batch `symbols`), `wysna_patch`
(`source`, `symbol`, `hunks`, `create`, `delete`), `wysna_project_check`, `wysna_project_test`
(`list: true` always allowed; test execution requires `--allow-exec`), and `wysna_skills`.

For zero-Python native semantic inspection, checked edits, and editor integration in
the standalone SDK / Selfhost Stage-2+ toolchain:

```sh
wysna graph src/main.wysna --output-format=json-v1
wysna graph src/main.wysna --symbol Service --rel impact --output-format=json-v1
wysna inspect src/main.wysna --symbol run_pipeline --with-deps --max-bytes 2048 --output-format=json-v1
wysna patch src/main.wysna --symbol Service.run --expect-graph-hash graph:... --with "..." --apply --output-format=json-v1
wysna patch src/main.wysna --symbol Service.run --old "limit + 1" --new "limit + 2" --expect-graph-hash graph:... --apply --output-format=json-v1
wysna patch --manifest wysna.toml --edits changes.json --apply --expect-plan-hash HASH --output-format=json-v1
wysna lsp
```

`wysna inspect` enforces UTF-8 byte budgets via `--max-bytes` (`--source-offset` / `--offset`), returns resumable fetch handles in `omitted[].ref`, and surfaces `call_resolution` plus `analysis_boundaries` (`virtual-dispatch`, `indirect-call`, `c-ffi`) across `graph` and `inspect`. Both Seed and the Native SDK (`patch --symbol ... --old ... --new ...`, `patch --manifest ... --edits ...` accepting `source`, `symbol+replacement`, `symbol+old_text+new_text`, `symbol+hunks`, `hunks`, `create`, `delete`, and `wysna_patch` MCP) support checked surgical and multi-file workspace patches with unified diffs, impact selection, plan-hash validation (`W5005`), and staged publication with rollback if a later operation fails.

To enforce constraints across classes, declare roles using a typed attribute and architecture rules in `wysna.toml`. Use `wysna_graph` with `manifest` and `role` to locate classes; `wysna_project_check` and `wysna_patch` report `W6101` for forbidden dependency edges and `W6102` when role evidence is missing. See [Architecture Contracts](ARCHITECTURE_CONTRACTS.md).

`wysna patch` rejects stale `graph:...` hashes with `W5005` and verifies types in
memory before mutating disk. When applying edits via Seed CLI or MCP (`wysna patch --apply`
and `wysna fix --apply`), cooperating Wysna writers serialize per file with a cooperative
lock, re-verify the exact source SHA-256 inside the critical section (failing with `W5005`
on concurrent modification), and publish atomically while preserving UTF-8 line endings
and file permissions. External editors that write directly without using Wysna tooling do
not hold the cooperative lock; optimistic revision verification still rejects stale snapshots
detected before replacement.

### Query Diagnostic Context

Pass `diagnostics[].primary_span` or `related[].span` directly to `wysna inspect FILE --span 'JSON' --max-bytes 1024 --output-format=json-v1`, or invoke MCP `wysna_inspect` with `path`, `span`, and `max_bytes`. `wysna.inspect-span/1` returns the original range and UTF-8 byte limits of the snippet; it works even on code with type errors and rejects stale source hashes with `W5005`.

- On `W1005`, each candidate includes its ID and declaration span when source is available; use the ID for semantic queries and the span to read context without resolving ambiguity first.
- On `W2001` and `W2005`, inspect the declaration span under `related` to read the signature and use `data` to pinpoint the mismatched type or argument.
- On `W6102` with `unclassified_target`, `related` points to the class missing a role; for indirect calls, inspect both the call site and `data.boundary`.

After preparing edits, run a multi-file patch with `--test`. For code still containing type errors, supply `source` or `hunks` to submit the corrected revision.

### Test the Candidate Before Applying

```sh
wysna patch --manifest wysna.toml --edits changes.json --test --discover --output-format=json-v1
wysna patch --manifest wysna.toml --edits changes.json --test --discover --apply --expect-plan-hash HASH --output-format=json-v1
```

Pass `result.plan_hash` from the first call as `HASH`. With `--test`, Seed and the Native SDK execute `project test` on an isolated temporary copy of the candidate with its test fixtures and local dependencies, running all declared cases (and discovered cases in `tests/`, including new ones created by the candidate, when `--discover` is set). `result.tests` reports which cases reach each edit (marking unprovable reach conservatively as `uncertain` and executing them). `result.test_timing_ms` separates candidate staging from runner time, while the Native SDK also reports per-case `compile_ms` and `run_ms`.

`result.test_verification` binds status, durations, failure reasons, and output hashes to both the plan and candidate revision. An empty, canceled, or failing suite leaves `written: false`. The apply step re-runs tests before writing, returning `W5005` if inputs changed since preview. Store tool outputs outside the project root or inside an ignored build directory.

In MCP, pass `test: true` to `wysna_patch` and start the server with `--allow-exec`. Temporary staging isolates project-relative writes; native test runs retain host process permissions (including access to absolute paths), so execute trusted suites only.

### Selecting Symbols for Query or Patch

If a short name matches multiple declarations, `graph`, `inspect`, and `patch` fail with `W1005`. Under `json-v1`, `diagnostics[].data.candidates` lists `id`, `qualified_name`, `signature`, file, and location; pass the chosen `id` to `--symbol` and use the matching `data.graph_hash` when applying a hash-locked patch.

Query imported declarations from the file that uses them; to patch an imported declaration by symbol, open the defining file itself and refresh its hash. Patching validates the target file before locating the declaration range.

### Invoking a Tool with a Typed Contract

Declare the tool and its versioned identity in a module:

```wysna
struct AgentTool { id: str, version: int }

@AgentTool(id: "ops.summarize", version: 1)
pub fn summarize(count: int) -> int {
    return count + 1
}
```

Generate a checked adapter and execute it with JSON arguments:

```sh
wysna schema src/tools.wysna --function summarize --emit-tool -o adapter.wysna --output-format=json-v1
wysna run adapter.wysna --sandbox --allow=arguments,stdio --timeout-ms 5000 -- '{"count":2}'
```

The generated adapter validates input types, rejects extra fields in arguments or decoded structs, and caps JSON inputs at 65,536 bytes, depth 32, and 4,096 nodes, returning envelope identity and contract version:

```json
{"schema_version":"wysna.agent-tool-result/1","id":"ops.summarize","version":1,"status":"ok","value":3}
```

`status` is `ok`, `error` for a fallible error-union return, or `invalid_input` for validation failure (`encoding_error` signals JSON serialization failure; process failures are reported separately). Exporting validates the adapter with `arguments` and `stdio` permissions and requires a `pub`, pure, synchronous, concrete function with effect-free module initialization. Parameters, return values, and errors must be representable with standard codecs, and contract structs/enums must be `pub`. Generated adapters embed absolute paths to sources and must be regenerated if the project moves; `-o` requires a non-existent path.

### Migrating Visibility

Use `pub` and `priv` for explicit visibility (unmodified declarations retain their defaults). Files using older visibility keywords receive `W0006` along with a mechanical fix:

```sh
wysna fix src/tools.wysna --output-format=json-v1
wysna fix src/tools.wysna --apply --output-format=json-v1
```

## Agent-First Imports & Token Optimization

When generating Wysna code, agents should prefer the selective `from ... use { ... }` syntax over namespace qualification:

```wysna
from std.text use {
    contains,
    to_lower,
    split as text_split,
}
```

- **Token Economy:** Direct symbol importing avoids repetitive `module.` qualifiers, saving ~13%–22% BPE tokens in dense multi-step logic.
- **Canonical Formatting:** Multiple symbols must be enclosed in braces `{ ... }` with trailing commas; single symbols can be unbraced (`from std.text use to_lower`).
- **Disambiguation:** If symbol names clash across imported modules, assign local aliases using `as` (`User as DomainUser`).
- **Bootstrap Namespace Parity:** Selective `from ... use { ... }` imports (including aliases) and whole-module namespace imports (`import "std/json"`) are both supported across Seed and the self-hosted `native-core-v1` compiler.
- **Self-Healing Autofix (`wysna fix`):** Automatically repairs immutable assignment targets (`W3001`: `let` -> `let mut`), misnamed class constructors (`W3004`: `fn ClassName` -> `fn init`), scalar string concatenations (`W2001`: `+ scalar` -> `+ str(scalar)`), high-confidence identifier typos (`W1001`), and common foreign syntax (`&&` -> `and`, binary `||` -> `or`, prefix `!` -> `not`, legacy `public` -> `pub` and `private` -> `priv`; `else if` is also accepted alongside canonical `elif`). Pass `--include-maybe` to also apply tentative repairs such as appending `?` on `W2001` optional/result mismatches (`T?` / `T ! E`) when the enclosing function allows propagation (whereas supplying a fallback via `?? <default>` remains an explicit domain decision).

## Execution Quotas, Effect Cassettes, and First-Class Contracts

To safeguard agent loops against runaway execution and unrepeatable I/O side-effects:

- **Enforce quotas:** Pass `--max-steps=<N>` (instruction budget) and `--max-heap-mb=<N>` (memory budget). Exceeding limits halts execution deterministically with error code `[W4004]`. In native binaries, set `WYSNA_MAX_STEPS` and `WYSNA_MAX_HEAP_BYTES`.
- **Capture and replay effects:** Use `wysna run --record-trace=trace.json <file.wysna>` to capture all external operations (HTTP, clock, filesystem) into a versioned `wysna.effect.trace/1` cassette. Use `--replay-trace=trace.json` to rerun offline with bit-identical deterministic results.
- **Write declarative contracts:** Add `requires` preconditions and `ensures` postconditions (referencing `result`) to function declarations. `wysna schema` automatically reflects them as JSON Schema bounds for LLM tool calling.

## Respect declared limits

- Use `native-cli` for host executables, `wasi-command` for constrained WASI
  commands, and `browser-library` for the generated browser ABI. The capability
  response states the toolchain and runtime each one needs.
- The native SDK currently implements `native-core-v1` source checking, MIR/C99
  emission, native build/run/test/fmt, Agent-First tools (`graph`, `inspect`, `patch`,
  `explain`, `schema`, `fix`, `api`, `capabilities`, `skills`, `mcp`, `project new|lock|check|build|run|test`),
  and Stage-3 native `lsp` without Python. It builds standalone WASI commands with
  `build --target=wasi`. Seed provides WASI project workflows, execution, and
  library-mode browser exports.
- Effect reports, `safety_facts` (`wysna.safety-facts/1`), and capability policies help audit programs before building or running: `wysna check --output-format=json-v1 <file>` emits top-level `safety_facts` (`memory_model: "arc+cow"`, `capabilities`, `untrusted_externs`, `arc_cycles`, `contracts`, and optional `policy`), `wysna check --allow/--deny` (and MCP `wysna_check` with `allow_capabilities`/`deny_capabilities`) plus Seed `wysna run --allow/--deny` enforce static capability gates (`W5006`), and Seed `wysna build --sandbox` compiles `WYSNA_DENY_CAP_*` runtime guards (`W5006`). None of these replace an OS kernel sandbox for arbitrary native C extensions. Run `./tools/demo_audit_ops.sh` (`make demo`) for an end-to-end walkthrough of `safety_facts`, fail-closed `W5006` denial, project tests, native build execution, and tool schema export on `examples/audit-ops`.
- AI authoring and self-healing repair benchmarks live in `bench/ai_eval/`
  (`harness.py` and `token_audit.py`); outside this evaluation suite, Wysna
  has not been measured against other languages for general AI-authored
  program quality.

See [project workflows](PROJECTS.md), [native SDK](NATIVE_SDK.md),
[effect contracts](EFFECTS.md), and [Seed distribution](SEED_DISTRIBUTION.md) for
the complete interfaces and limitations.

## Symbol Impact Across a Project

Query declared targets and user tests affected by a symbol from the manifest:

```sh
wysna graph --manifest examples/shared-browser-app/wysna.toml --symbol quote_validation_code --rel impact
```

Add `--output-format=json-v1` to receive `wysna.project-impact/1`, or invoke MCP `wysna_graph` with `manifest`, `symbol`, and `relation: "impact"`.

Each entry reports `impact_status`. `affected` carries a dependency/call chain to the symbol (including `references_function` when passed as a value), `uncertain` flags an unresolved boundary such as indirect calls, JavaScript, or external C code, and `no-static-path` means the static graph found no path or recorded boundary. The boolean `affected` field stays present for existing clients.

For browser libraries, analysis starts from public functions; use qualified IDs to distinguish colliding symbol names.

## Planning Tests Before Running

Consult `wysna skills project-tests --output-format=json-v1`. Always list the exact test selection first and pass its `result.plan_hash` via `--expect-plan-hash`. Read `result.cases[].failure_kind` and `diagnostics`, preserve reports, and verify artifact SHA-256 checksums. Pass `--discover` explicitly and `--case` with the exact case ID. See [Project Tests for AI Agents](PROJECTS.md#project-tests-for-ai-agents) for bounds, cancellation, fixtures, and hash scope.
