# Native SDK

The `native-core-v1` SDK runs Wysna Compiler and the C toolchain as native executables. It includes the runtime headers, standard library, a pinned Zig 0.15.2 toolchain and its licenses. Python and Wysna Seed are build-time tools and are not included in the SDK.

This is the native compiler profile for development on `develop`. The [standalone Seed distribution](SEED_DISTRIBUTION.md) remains available for the broader Seed tooling set. This package does not change the default backend of the Python CLI or introduce a direct LLVM backend.

## Installation and commands

**One-line install (recommended):**

```powershell
# Windows (PowerShell)
irm https://wysna.wysofia.com/install.ps1 | iex
```

```sh
# macOS (arm64) & Linux (x64)
curl -fsSL https://wysna.wysofia.com/install.sh | sh
```

Or use Scoop (`scoop install https://wysna.wysofia.com/scoop/wysna.json`), the Windows GUI installer (`wysna-<version>-native-x86_64-windows-setup.exe`), or extract the archive into a new directory (`open-terminal.cmd` on Windows, or add `bin/` to `PATH` on macOS/Linux). The SDK locates its engine and toolchain from the executable's physical location, including invocation through a symlink.

```sh
wysna --version
wysna check program.wysna --output-format=json-v1
wysna fmt program.wysna --output-format=json-v1
wysna test tests/
wysna graph program.wysna --output-format=json-v1
wysna inspect program.wysna --symbol main --with-deps --output-format=json-v1
wysna patch program.wysna --symbol main --expect-graph-hash graph:... --with "..." --apply
wysna explain program.wysna --output-format=json-v1
wysna schema program.wysna --output-format=json-v1
wysna fix program.wysna --apply --output-format=json-v1
wysna skills overview --output-format=json-v1
wysna capabilities --output-format=json-v1
wysna mcp --root .
wysna lsp
wysna api std/json --output-format=json-v1
wysna project check
wysna project build --profile release
wysna project run -- --demo
wysna project test --list --output-format=json-v1
wysna project test --output-format=json-v1 --report-json tests.json --report-junit tests.xml
wysna emit-mir program.wysna -o program.mir.json
wysna emit-c program.wysna -o program.c
wysna build program.wysna -o program --profile release
wysna run program.wysna -- argument "two words"
```

Windows executables receive an `.exe` suffix and an explicit 8 MiB stack reserve, shared with the compiler bootstrap and Seed native linker policy. `run` builds a private temporary executable and forwards arguments after `--`, standard input/output/error, the working directory and the application's exit status. `--timeout-ms N` sets the application's deadline from 1 to 600000 ms; compilation phases each have a 600000 ms deadline. Interrupts cancel the child process tree before temporary artifacts are removed.

The `dev`, `release` and `size` profiles select `-O0 -g`, `-O2` and `-Os`. All profiles retain Wysna runtime checks. They do not enable fast-math or unchecked indexing. Source checking always precedes C compilation. Errors never trigger a Python fallback.

## Supported source profile

The native pipeline covers scalars, UTF-8 strings and paths, globals, collections, CoW mutation, direct ranges and nested tuple loop bindings, optional and Result channels, closed error unions, structs/enums, classes/inheritance/interfaces, pattern matching with guards, closures by snapshot, function values, concrete generic functions/structs/enums and the scalar/opaque C ABI. The profile and independent-verifier contracts are described in [MIR design](MIR_DESIGN.md).

Parameterized classes and interfaces (including constrained type parameters, independent generic methods `Box[T].transform[R]`, and parameterized class inheritance) as well as stackless CPS `async fn` coroutines and `from ... use` imports are supported in the native profile. `std/environment.arguments()`, `std/environment.get(name)` and `std/time.unix_seconds()` remain supported; C99 builds generated via Seed `wysna build --sandbox` (with optional `--allow`/`--deny`) enforce `WYSNA_DENY_CAP_*` capability sandbox guards (`W5006`) at runtime host boundaries. The native SDK includes `fmt`, `test`, `graph`, `inspect`, `patch`, `explain`, `schema` (`--emit-codecs`), `fix` (`--apply`, `--include-maybe`), `skills`, `capabilities`, `api` (`wysna.api-index/1`, stdlib and `--manifest`), `project new|lock|check|build|run|test` (`wysna.toml` v1, native C FFI flags `--include-dir`/`--link`/`--library`), `wysna mcp` (11 static tools over newline-delimited JSON-RPC 2.0 stdio with `--root` confinement), and `wysna lsp` (Stage-3 native LSP) without Python; library-mode exports and browser-library builds stay in Seed. Native profile exclusions report `W2013`; unsupported commands report `W5002`.

For a small CLI, read user arguments and environment configuration through the standard module:

```wysna
import "std/environment" as environment

let arguments = environment.arguments()
let name = if len(arguments) > 1 { arguments[1] } else { "world" }
let greeting = environment.get("WYSNA_GREETING") ?? "Hello"
print(greeting + ", " + name)
```

Run it with `wysna run greet.wysna -- Ada`; setting `WYSNA_GREETING` customizes the greeting. Environment access inherits the parent process and is not a sandbox boundary.

External C dependencies remain explicit:

```sh
wysna build program.wysna --include-dir vendor/include --link vendor/adapter.c --library-dir vendor/lib --library sqlite3
```

`--link` accepts a file, `--library` a library name, and `--include-dir` and `--library-dir` existing directories. These are argument-vector operations, never shell fragments. Libraries must be compatible with the SDK target and architecture; a host SDK that supplies only arm64e symbols is not sufficient for an arm64 target. HTTP requires separately installed libcurl 8.3 or newer and its include/link inputs; libcurl is not part of the offline core bundle.

## Reproducible Packages for Agents

`wysna init|add|install|remove` and `wysna packages list|search|pack|fetch|add|remove|restore` run natively in Selfhost (zero Python). The SDK advertises them in `native-sdk.json`, pins USTAR v1 archives by SHA-256 inside `vendor/<sha256>`, flattens transitive dependencies via hoisting, and supports local directories, `.tar` files, HTTP/HTTPS/`file://` URLs, and static `wysna.registry-index/1` JSON indexes without running arbitrary install hooks. `fetch` verifies checksums and populates the cache, `add`/`install` materialize and update `wysna.toml` + `wysna.lock`, and `install --frozen --offline` / `restore` rebuild `vendor/` strictly offline from cache. All subcommands support `--output-format=json-v1`.

## Files, caches and updates

Build and file-emission outputs are staged in a private directory beside the destination and renamed only after success. Existing output survives source and compiler errors. A source file, a source alias and a `.wysna` destination are rejected. Relative imports resolve beside their importing source; standard-library resolution uses this installed SDK, rejects parent traversal and symlinks outside the standard-library root, and never falls back to the current directory when a bundled module is missing. These checks do not make an installation writable by an adversary into a filesystem sandbox.

Zig's local cache is temporary. The persistent global cache is outside the SDK, under `WYSNA_CACHE_HOME` when set, otherwise the user's cache directory (`LOCALAPPDATA/Wysna` on Windows or `XDG_CACHE_HOME`/`HOME/.cache` on Unix). Toolchain cache variables are restored before the application starts. The installation can remain read-only.

Install an update into a new directory and switch the terminal's PATH or symlink. Do not unpack over an active installation. Uninstall by removing the extracted SDK directory; projects and generated executables are independent. The optional Wysna cache can be removed separately. The portable SDK makes no persistent PATH, registry or Python changes.

## Build and provenance

```sh
python tools/package_native.py --output dist/wysna-native --archive
```

The package builder verifies downloaded toolchain hashes and rejects unsafe archive members. `native-sdk.json` records the source commit, whether the checkout was dirty, compiler fingerprint, native bootstrap hashes, component provenance and file checksums. It preserves all toolchain license notices. Explicit targets use macOS 13 or newer, Windows GNU x64, or Linux musl; they do not inherit a host SDK or CPU tuning. Each target still requires its own installed acceptance gate.

Seed lowers the compiler source through verified HIR/MIR and emits `bootstrap.c` to construct an initial engine. That engine emits native MIR C0; C0 builds Stage 1, which emits C1; C1 builds Stage 2, which emits C2. Packaging requires `C0 == C1 == C2` and unchanged compiler inputs. The Seed HIR emission is recorded separately and is not relabeled as native C0. The independent AST C99 emitter remains a conformance oracle.

CI must build and test each announced platform independently, including an installation outside the checkout without host Python or CC discovery. A successful build on one platform does not certify another platform. Archive artifacts are development builds; release promotion remains separate.

## Bootstrapping the Compiler from a Native SDK

On macOS arm64 and Linux x64, run from a checkout with the bundled compiler in `selfhost/compiler.wysna`, passing an existing Native SDK verified against its release checksums:

```sh
tools/bootstrap_from_native.sh /path/to/sdk /path/to/new-output-dir
```

The prior SDK builds Stage 1 with its bundled Zig; all three stages must emit identical C from the same compiler sources, leaving the final binary under `stage3` inside the output directory using the compiler, Zig, and POSIX tools (official release packaging still uses the Seed bootstrap and validators).

Both dependency-free workspaces and projects with package dependencies emit matching `wysna.lock` files from `project lock`, and `--frozen` validates manifests, toolchain versions, and input SHA-256 checksums.

## WASI Commands with Bundled Zig

```sh
wysna build --target=wasi main.wysna -o main.wasm --output-format=json-v1
```

The SDK builds a WASI Preview 1 module returning profile `wasi-command`, triple `wasm32-wasip1`, and artifact `wasm_module`, using bundled Zig and reserving a 1 MiB guest stack while rejecting network, process, and native FFI capabilities. Execute the module with a WASI runtime declaring explicit preopens; Seed supports WASI project execution and manifests, and CI verifies each platform SDK binary against Wasmtime on Linux.

## Agent Project Testing

The SDK implements the [project test protocol](PROJECTS.md#project-tests-for-ai-agents) with hash-locked plans, exact case selection, `--discover`, JSON/JUnit reports, temporary fixtures, and bounded stream capture (`wysna test PATH` keeps its compiler fixture/.expected contract). The [isolated Linux profile](ISOLATED_SDK.md) runs the installed SDK inside an offline container with a read-only project root, CPU/memory quotas, and JSON output.
