# Wysna Projects

Project mode adds a manifest, deterministic local dependency resolution, explicit
lockfile updates, project commands, and isolated user test entries. Single-file
commands remain available and `wysna test` continues to run compiler maintenance
tests.

## Create a project

Run `wysna project new example-tool` to create a new directory with a manifest,
native CLI entry point and one test. The destination must not already exist and
the command never overwrites existing files. Then run `wysna project check`,
`wysna project run` and `wysna project test` from that directory. Run
`wysna project lock` before using `--frozen`.

`--output-format=json-v1` returns a versioned result with the created files as
artifacts. If creation fails and another process has changed or added files, the
command preserves those files and reports the partial directory for inspection.

## Manifest version 1

Create `wysna.toml` at the package root:

```toml
manifest_version = 1

[package]
name = "example-tool"
version = "0.1.0"
language = "1.1"

[toolchain]
compiler = "1.1.0"
stdlib = "bundled"

[sources]
root = "src"

[targets.app]
entry = "src/main.wysna"
profile = "native-cli"

[targets.wasm]
entry = "src/main.wysna"
profile = "wasi-command"
fuel = 100000000
memory_limit_mb = 128
preopens = [{ path = "data", access = "read-only" }]

[targets.web]
entry = "src/library.wysna"
profile = "browser-library"
memory_limit_mb = 128

[dependencies.stats]
path = "vendor/stats"

[[tests]]
name = "valid-input"
entry = "tests/valid_input.wysna"
timeout_ms = 10000
```

The compiler and standard library versions must match the installed toolchain.
Manifest keys are strict; unsupported fields and profiles fail instead of being
silently ignored. Dependency paths must remain inside the declaring package. Each
dependency has its own `wysna.toml` and source root. Project manifests do not run
install hooks, plugins, or registry lookups.

The `wasi-command` profile builds a `wasm32-wasip1` command from Seed-generated C99.
The CI compatibility baseline uses [wasi-sdk 34](https://github.com/WebAssembly/wasi-sdk/releases/tag/wasi-sdk-34)
and verifies its release archive checksum; set `WASI_SDK_PATH` to a compatible SDK installation.
Running the artifact requires the [Wasmtime Python binding 50.0.1](https://pypi.org/project/wasmtime/50.0.1/).
Install the optional runner dependency with
`python -m pip install -e ".[wasi]"` in a checkout, or install the published package
with its `wasi` extra. WASI commands receive only their declared arguments, no inherited
environment, standard streams, clock/random access, and explicitly declared directory
preopens. A preopen maps to the same guest path; for example, `data` is available as
`data/input.txt`. `read-only` grants no filesystem writes. Each target defaults to 100
million fuel and 128 MiB of linear memory; `fuel` and `memory_limit_mb` can lower or
raise these values within manifest validation limits. Child processes, networking,
native C FFI, browser execution, and WASIp2 are outside this profile.
Wysna reserves a 1 MiB guest stack and places it before static data so stack overflow
traps instead of overwriting global state. The stack consumes part of the configured
linear-memory limit. Browser execution is a separate target profile.

Target checks reject unsupported imports and capabilities before invoking the SDK.
WASI build provenance includes the target triple, artifact kind, compiler identity,
module imports/exports, configured capabilities, fuel, memory and stack limits, and
preopens.

## Architecture and Packages

A manifest may declare optional constraints over class roles. `project check` and project patches validate those architecture rules before reporting success. See [Architecture Contracts](ARCHITECTURE_CONTRACTS.md).

### Modern npm-Style Workflow (`init`, `add`, `install`, `remove`, `packages list|search`)

The Native SDK provides high-level package workflows compatible with npm-style ergonomics without running arbitrary install-time execution hooks:

```sh
# 1. Create an application or a reusable library
wysna init my-app
wysna init math-kit --lib

# 2. Add dependencies from a local directory, .tar archive, HTTPS/file:// URL, or JSON registry
wysna add ../math-kit
wysna add ./math-kit-1.0.0.tar
wysna add https://packages.example.com/math-kit-1.0.0.tar
wysna add math-kit@1.0.0 --registry https://packages.example.com/index.json

# 3. Restore declared dependencies (or verify lockfile/cache in CI with --frozen --offline)
wysna install
wysna install --frozen --offline

# 4. Inspect installed dependencies, search a registry, or remove cleanly
wysna packages list --output-format=json-v1
wysna packages search math --registry https://packages.example.com/index.json
wysna remove math-kit --prune
```

Inside `[dependencies.<alias>]` of `wysna.toml`, in addition to `path`, optional provenance fields `version`, `url`, `sha256`, and `registry` are supported:

```toml
[dependencies.math-kit]
path = "vendor/e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
version = "1.0.0"
url = "https://packages.example.com/math-kit-1.0.0.tar"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
registry = "https://packages.example.com/index.json"
```

Registries serve static JSON indexes with `"schema_version": "wysna.registry-index/1"` (over HTTPS/HTTP, `file://`, or a local directory configurable via `--registry` or `WYSNA_REGISTRY`). Transitive `pkg/<alias>/<module>` imports resolve automatically when checking, building, or testing a project.

### Low-Level Offline Workflow (`pack`, `fetch`, `restore`)

`packages pack` emits a reproducible USTAR v1 archive. `packages fetch` verifies its SHA-256 digest and stages contents into `vendor/<sha256>` and the local cache. `packages add` registers the alias under `[dependencies.<alias>]`. After generating `wysna.lock`, the cache allows offline restoration of pinned dependencies.

```sh
wysna packages pack --manifest dependency/wysna.toml -o dependency.tar --output-format=json-v1
wysna packages fetch --manifest wysna.toml --archive dependency.tar --sha256 SHA256
wysna packages add dependency --manifest wysna.toml --path vendor/SHA256
wysna project lock --manifest wysna.toml
wysna packages restore --manifest wysna.toml
wysna project check --manifest wysna.toml --frozen
```

Pass the `result.archive_sha256` returned by packing into the subsequent commands. `wysna packages remove <alias>` deletes the entry from `wysna.toml` while preserving downloaded files unless `--prune` is supplied. The workflow supports local paths, SHA-256-verified USTAR archives, URLs, and static JSON registries.

## Browser library

The `browser-library` profile uses Seed-generated C99 and Emscripten 5.0.1 to produce
three files: the public ES module facade (`web.mjs`), its Emscripten loader
(`web.runtime.mjs`), and the WebAssembly module (`web.runtime.wasm`). Import the public
facade from a browser application or Node.js; it creates isolated instances and keeps
the loader object and linear-memory pointers private.

Only top-level, non-fallible `pub fn` declarations become operations. Parameters may be `int`,
`float`, `bool`, or `str`; results may also be `unit`. JavaScript integers must be
signed 64-bit `BigInt` values. Strings use explicit-length UTF-8 buffers, preserve
embedded NUL bytes, and are copied at the ABI boundary. Generated bindings own and
free those buffers, read the current memory view after growth, reject reentrant calls,
and invalidate an instance after a WebAssembly trap. Calls after destruction fail.
The default maximum linear memory is 128 MiB; set `memory_limit_mb` from 8 to 1024 in
the target manifest to change it.

The initial profile rejects top-level initialization and host APIs such as files,
environment access, time, processes, HTTP, native FFI, and console output. It does not
auto-call a Wysna `main` function. Composite values can cross as JSON encoded in `str`
when the application chooses that contract. `project run` does not execute this
library profile; import the generated facade in the host instead.

```wysna
pub fn add(left: int, right: int) -> int {
    return left + right
}

pub fn greet(name: str) -> str {
    return "Hello, " + name
}
```

```js
import { createWysna } from "./build/web.mjs";

const library = await createWysna();
const total = library.exports.add(41n, 1n);
const greeting = library.exports.greet("Washo");
library.destroy();
```

Emscripten is an explicit build dependency and is not downloaded by Wysna. CI uses
the official `emscripten-core/setup-emsdk` action pinned to SDK 5.0.1. Build
provenance records the SDK version, imports/exports, ABI version, memory limit, and
generated exports. Browser APIs and DOM access remain owned by the host application.

## Shared native and browser application

The shared browser app example keeps business logic in one Wysna module and calls it
from both a native command and a browser interface. The browser interface owns HTML,
input validation, and presentation; the Wysna module owns the calculation. CI builds
both targets and compares the native and WebAssembly results for the same input.

Build the CLI and WebAssembly library from the repository root:

    python main.py project build --manifest examples/shared-browser-app/wysna.toml --target app --output examples/shared-browser-app/build/quote
    python main.py project build --manifest examples/shared-browser-app/wysna.toml --target web --output examples/shared-browser-app/build/pricing.mjs

Run the native command with a quantity and a unit price in cents:

    examples/shared-browser-app/build/quote 3 1299

Serve the example directory and open its web interface:

    python3 -m http.server --directory examples/shared-browser-app 8000

The shared module returns 3897 cents for that input in both environments. See
[the complete example](../examples/shared-browser-app/README.md) for its browser UI
and project manifest.

Imports use existing Wysna syntax. Relative imports resolve inside the declared
`sources.root`; tests outside that directory can import package modules through
the same root. Declared dependencies use `pkg/<alias>/<module-path>`, for example:

```wysna
import "pkg/stats/summary.wysna"
```

Project resolution never falls back to the current working directory. Physical
path containment, symlink boundaries, and portable case/Unicode collisions are
checked before compiling.

## Commands

```sh
wysna project lock [--manifest path/to/wysna.toml] [--offline]
wysna project check [--manifest path/to/wysna.toml] [--frozen] [--offline]
wysna project build [--target app] [-o build/app] [--frozen] [--output-format=json-v1]
wysna project run [--target app] [-- args...]
wysna project test [--filter name] [--report-json report.json]
```

Without `--manifest`, Wysna searches from the current directory toward its parents.
`project lock` is the explicit lockfile writer. Its versioned JSON lock records
package identities, dependency aliases, exact compiler and standard-library
versions, and ordered hashes for dependency inputs. `--frozen` requires the lock
to exist and rejects manifest or dependency drift. Root-package source edits do
not require a lock refresh. Resolution is local and offline by design.

`project check` type-checks the selected target and validates its required
capabilities without executing it. `project build` generates the artifact declared
by the target profile and reports source, lock, target, and toolchain provenance in
machine output. Native `project run` uses the reference interpreter and sets
`args()[0]` to "wysna"; arguments after `--` are passed unchanged. A `wasi-command`
target is compiled and executed in a fresh Wasmtime instance with the manifest's
capability and resource limits.

Each `[[tests]]` entry runs in its own process. Tests execute sequentially, use
their declared timeout, and preserve stdout/stderr with a 1 MiB cap per stream.
`--filter` selects names by substring and fails if it matches nothing. An empty
suite exits nonzero and is reported as empty; it is not treated as functional
coverage. The aggregate report records each case's status, duration, exit code,
source hash, timeout, and bounded-output hashes.

## Scripting APIs

`std/environment` exposes the runner's argument vector and optional environment
lookup. `std/time` exposes Unix epoch seconds. `std/process.run` invokes an
executable with a separate argument list, without invoking a shell implicitly,
and enforces a timeout. Child stdout and stderr inherit the Wysna program's
streams. See [`examples/automation`](../examples/automation) for a project that
orchestrates a child command and has a user test entry. `std/http` adds a
synchronous HTTP/HTTPS client with verified TLS, explicit timeouts and body/header
limits; it returns redirects without following them and never retries automatically.
The native CLI profile reports network as an available host capability, but it is
not a network sandbox. See [`examples/basics/http_json_client.wysna`](../examples/basics/http_json_client.wysna)
for a JSON endpoint call.

`wysna api std/json --output-format=json-v1` returns public symbol signatures,
error channels, documentation when present, and explicit `unknown` values for
ownership and effect facts that are not currently encoded in the language metadata.
`wysna api --manifest path/to/wysna.toml` indexes a checked project module graph.
`wysna capabilities --output-format=json-v1` reports commands and target profiles
supported by the installed Seed compiler. The additive `target_profiles` field
includes the owning engine, backend, triple, artifact kind, capabilities and
build/run requirement objects (`name`, `version`, `provided_by`); consumers should
select a profile only when its engine matches the compiler they are invoking.
`wysna explain path/to/source.wysna --manifest path/to/wysna.toml` produces a
separate read-only [effect report](EFFECTS.md); project target checks do not
consume that report.

## Project Tests for AI Agents

The recommended workflow is to list, select, and execute a hash-verified test plan:

```sh
wysna project test --discover --list --frozen --output-format=json-v1
wysna project test --discover --case test:example --list --output-format=json-v1
wysna project test --discover --case test:example --expect-plan-hash HASH --output-format=json-v1 --report-json tests.json --report-junit tests.xml
```

The plan hash must match the same selection and lockfile state. If `--frozen` is used during listing, pass it during execution as well. `--list` neither compiles nor runs test entries; it returns `wysna.project-test-plan/1` in `result` with test IDs, relative paths, per-entry SHA-256 hashes, and timeouts. The hash covers the manifest, lockfile, SDK implementation fingerprint, selected cases, `.wysna` sources, local dependency manifests, and test helpers. `--list` identifies a workspace revision while files may still change concurrently; a stale hash fails with `W5005` (exit code 2) before launching any case, and the test report echoes the same `workspace_revision`.

Declared cases preserve manifest order. `--discover` appends `tests/**/test_*.wysna` and `tests/**/*_test.wysna` files in path order, skipping already-declared entries and symlinks, assigning IDs `test:auto:PATH`. `--case` selects one exact ID while `--filter` matches by name substring. A selection supports up to 4096 cases, and an empty suite exits with code 2.

Each test case executes in its own isolated process as a `native-cli` binary regardless of the application's target profile. Timeouts include checking, compilation, and execution. Both stdout and stderr retain up to 1 MiB; exceeding the limit stops the case and marks `output_limited`. Subsequent cases continue after a normal failure, whereas cancellation stops the suite, returns exit code 130, and records how many cases were `selected` vs `executed`. The child process tree and temporary fixture directory are cleaned up before publishing reports.

Under `--output-format=json-v1`, stdout emits a single `wysna.tool-result/1` envelope whose `result` holds `wysna.project-test-report/1`. Each case records `id`, `failure_kind`, `diagnostics`, UTF-8-decoded `stdout`/`stderr` (invalid bytes replaced), and captured-byte SHA-256 digests. NUL bytes remain preserved in JSON, while JUnit replaces disallowed XML control characters. Failure to write a report returns `W5004` (exit code 3) while keeping the executed result on stdout. Each report file is published atomically via individual replace (JSON and JUnit do not form a combined transaction); published artifacts include path and SHA-256, and report destinations cannot overwrite manifests, lockfiles, or sources.

`std/test` provides `expect`, `expect_equal_int`, and `expect_equal_text`, alongside `expect_equal[T]`, `expect_not_equal[T]`, `expect_close`, `expect_some[T]`, `expect_none[T]`, and `fixture_directory()`. `fixture_directory()` returns `str ! FixtureError` and requires the test runner environment, assigning each case a unique `WYSNA_TEST_TMPDIR` that is removed afterwards. This provides isolated scratch storage rather than an OS sandbox: executed tests retain process host permissions. Both Seed and the Native SDK (zero Python) support this workflow, and `wysna skills project-tests --output-format=json-v1` exposes the contract directly to agents.

### Coordinated Edits Sharing a Test Plan

`wysna patch --manifest wysna.toml --edits changes.json --output-format=json-v1` previews a coordinated batch edit in both Seed and the Native SDK. Each edit specifies a relative `.wysna` `path` with `source`, `symbol` and `replacement`, or `hunks` to modify an existing file, `create: true` with `source` to create a new file, or `delete: true` to delete one, while preserving `--discover` and `--frozen` options.

The preview validates targets, tests, and edited sources in memory, returning diffs, hashes, selected test IDs, and the expected post-edit workspace revision. Tests loading an edited file are marked `affected`, while others are conservatively flagged `uncertain`.

To apply the batch, pass the same arguments with `--apply --expect-plan-hash HASH`. Both engines re-verify workspace state, stage temporary files before publishing, and roll back already-published writes if a later step fails. Seed also serializes cooperative writers with per-file locks. If an external modification prevents restoration, the error identifies any preserved backup path; external readers may see intermediate steps and rollback requires the process to stay alive.

After applying edits, run `wysna project test --list --output-format=json-v1` with the same engine and selection; `result.workspace_revision` must match `workspace_revision_after` from the patch, and execution then uses the new `--expect-plan-hash`.
