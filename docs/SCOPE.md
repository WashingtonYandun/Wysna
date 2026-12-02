# Product scope and maintenance policy

Wysna is a compiled general-purpose programming language for deterministic software, automation, and AI-assisted systems. CLI applications, backend/automation pipelines, data processing, and shared native/WebAssembly logic are primary workflows. **Wysna 1.2.0** is the current stable release line (published across macOS, Linux, and Windows installers); see [Known Limits](KNOWN_LIMITS.md) for exact operational bounds and security boundaries.

## Installation

For native and WebAssembly/WASI builds (`--target=web`, `--target=wasi`), the recommended default distribution is the [Native SDK](NATIVE_SDK.md). It bundles the self-hosted compiler written in Wysna, the Zig toolchain (with C99 used only as an internal lowering target), the standard library, project/lockfile workflows (`wysna.lock` with local or vendored packages), MCP server (`wysna mcp`), and native LSP (`wysna lsp`) with zero Python dependency. The [Seed distribution](SEED_DISTRIBUTION.md) provides the Python-backed reference interpreter (`wysna repl`), browser-library builds, and the experimental opt-in LLVM backend.

Installer artifacts are qualified per source commit. A package must pass installation, repair/update,
relocation where applicable, real program execution and uninstallation acceptance
on its OS before being announced as available. Signing and notarization are
separate recorded properties, not consequences of a checksum.

## Primary maintained workflow

- Seed parsing, checking, canonical types, verified HIR/MIR, C99 emission and runtime.
- Native CLI builds, scripting, project manifests/local lockfiles, formatter, LSP,
  structured diagnostics, API discovery and conservative effect reports.
- The language semantics common to native and the declared WASI profile. Host APIs
  have explicit target availability; portability does not mean ambient access to
  every host service on every target.
- Installed behavior and release provenance on Windows x64, macOS arm64 and Linux
  x64 for the supported package families.

The interpreter and AST C99 path remain independent verification oracles. They are
not separate products that an ordinary user must choose between.

## Experimental maintenance boundaries

- LLVM remains an explicit opt-in backend. Complete the already-authorized measured
  corrections, then prioritize correctness and the declared profile over expansion.
  No promotion to default follows from keeping its code.
- Wysna Compiler and its native SDK remain a bounded self-hosting implementation
  and developer distribution. They do not replace Seed's complete installed tools
  or imply universal parity.
- Browser libraries and the local service pilot retain their explicit contracts;
  they are not headline promises of mobile support or a public server platform.
- Experimental SDKs are not alternative recommendations on the main installation
  screen. Their documentation must state support, dependencies and limitations.

Do not remove a backend, oracle, target or test suite by filename or line count.
Retirement needs a replacement/compatibility decision, an inventory of unique
contracts, verified history and a migration. No such deletion is authorized by this
scope document.

## Security boundary

Native execution has the user's OS authority. Process separation alone does not
restrict filesystem access, networking or arbitrary native FFI. The service pilot
does not make untrusted native code safe.

WASI has a Wasmtime host boundary, declared preopens, fuel and linear-memory limits.
The current host's complete permissions must be inspected; a fuel budget is not
five seconds of CPU, and a linear-memory limit is not total process RSS.

`explain` reports conservative effects and unknowns. It does not prove purity or replace an OS kernel sandbox for arbitrary native C extensions. `wysna run --allow=...` and `--deny=...` enforce static capability gates before Seed interpretation (`W5006`), while `wysna build --sandbox` / `wysna emit-c --sandbox` (with optional `--allow=...` or `--deny=...`) compile `#define WYSNA_DENY_CAP_*` runtime guards directly into generated C99 host adapters (`W5006`). External native FFI libraries linked via `--link`/`--library` still operate with the host process's OS authority (and `--link-lib` cannot be combined with `--sandbox`).

A fully restricted execution profile still requires enforcement at every host
boundary, negative escape tests, bounded resource controls and audit semantics
before it can be advertised. Do not describe current Wysna as a secure runtime for
arbitrary untrusted code, or add a public code-execution endpoint on that assumption.

## CI and compatibility

Keep semantic/compiler/runtime regressions and installer acceptance on the relevant
change path. Run targeted experimental checks when their implementation or shared
dependencies change. Expensive complete campaigns also belong in release/manual or
scheduled qualification; moving a check must not create a green path for an affected
feature that was not tested.

Measure CI critical-path duration, actual matrix executions and runner usage rather
than imposing an arbitrary count of job definitions. Consolidating milestone-named
tests requires preserving their unique cases and assertions in feature tests.
Do not discard a regression merely because its original audit is complete.

Mutable captures, broader error unions, new memory/ABI models, concurrency, a public
registry and additional targets require separate design and acceptance. They are not
incidental changes to an installer or effect-report release.
