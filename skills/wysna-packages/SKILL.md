---
name: wysna-packages
description: >-
  Manage Wysna packages, dependencies, reusable libraries, and frameworks using npm-style commands (`wysna init`, `wysna add`, `wysna install`, `wysna remove`, `wysna packages`). Use when creating a project or library, adding/installing/removing dependencies, publishing tarballs or registries, or importing `pkg/<alias>/<module>`.
---

# Wysna Packages & Libraries (`v1.2`)

Wysna uses `wysna.toml` (manifest), `wysna.lock` (SHA-256 content-addressed lockfile), `vendor/<sha256>/` (immutable materialized packages), and a content-addressed cache — matching npm ergonomics without unpinned remote scripts or lifecycle hooks.

## Command Quick Reference

| Command | Equivalent Workflow | Behavior |
| :--- | :--- | :--- |
| `wysna init [name] [--lib]` | `npm init` | Scaffolds an app or reusable library (`--lib` adds `src/lib.wysna` + tests + `.gitignore`); omits `name` to initialize current directory safely without overwriting existing files |
| `wysna add <spec> [--as alias]` | `npm install <pkg>` | Resolves a local dir (`../my-lib`), `.tar` archive, `https://`/`http://`/`file://` URL, or registry spec (`name[@version]`), verifies SHA-256, materializes under `vendor/<sha256>`, pins `wysna.toml`, and updates `wysna.lock` |
| `wysna install [spec]` | `npm install` / `npm ci` | With no arg, installs all declared dependencies into `vendor/<sha256>` (using cache first, then `url` / registry); pass `--frozen --offline` in CI to require cached SHA-256 hits and synced `wysna.lock` |
| `wysna remove <alias> [--prune]` | `npm uninstall` | Removes `[dependencies.<alias>]` from `wysna.toml`, refreshes `wysna.lock`, and with `--prune` deletes unreferenced `vendor/<sha256>` directories |
| `wysna packages list` | `npm ls` | Shows declared dependencies, resolved versions/hashes, install status, and `lock_status` (`synced` / `stale` / `missing`) |
| `wysna packages search [query]` | `npm search` | Queries `wysna.registry-index/1` (`--registry` or `WYSNA_REGISTRY`) |
| `wysna packages pack -o pkg.tar` | `npm pack` | Emits a canonical deterministic USTAR v1 tarball and prints `archive_sha256` |

## Consuming Packages in `.wysna` Code

Declared dependencies under `[dependencies.<alias>]` are imported anywhere in your project using the `pkg/<alias>/` namespace:

```wysna
# Whole-module namespace import
import "pkg/math-kit/lib" as math_kit

# Selective agent-first import
from "pkg/http-router/router" use { Router, route }

fn main() -> unit {
    print(math_kit.greet("Wysna"))
}
```

> Both direct dependencies AND transitive dependencies (when package `a` depends on `b`, and `b` imports `pkg/c/...`) are resolved automatically by `wysna project check`, `build`, `run`, and `test`.

## Creating & Publishing a Library or Framework

### 1. Scaffold a Library Package

```sh
wysna init http-router --lib
cd http-router
```

Structure created:
- `wysna.toml` — strict manifest v1 (`sources.root = "src"`, `[targets.app]`, `[[tests]]`)
- `src/lib.wysna` — public library entrypoint exporting `pub fn`, `pub struct`, `pub enum`, `pub interface`, `pub class`
- `src/main.wysna` — runnable smoke/demo entrypoint
- `tests/lib_test.wysna` — automated unit test importing `lib` and `std/test`
- `.gitignore` — ignores `build/`, `.wysna_cache/`, `vendor/`

### 2. Design Public APIs & Re-Exports

Only symbols marked `pub` are accessible to downstream consumers:

```wysna
# src/lib.wysna — barrel entrypoint for a framework
pub import "./router"
pub import "./middleware"

pub fn framework_version() -> str {
    return "1.0.0"
}
```

### 3. Test Locally & Consume During Development

```sh
# Inside the library: check and test
wysna project check
wysna project test

# In a separate consumer app: add local directory directly
wysna init my-service
cd my-service
wysna add ../http-router
wysna project check --frozen
wysna project run
```

### 4. Publish a Reproducible Archive & JSON Registry Entry

```sh
wysna packages pack --manifest http-router/wysna.toml -o dist/http-router-1.0.0.tar --output-format=json-v1
```

Upload `http-router-1.0.0.tar` to static hosting (GitHub Releases, CDN, S3, or local shared directory), record `result.archive_sha256`, and add it to your `wysna.registry-index/1` JSON index (schema in [references/manifest-and-registry.md](references/manifest-and-registry.md)).

Consumers install with:

```sh
wysna add http-router@1.0.0 --registry https://packages.example.com/index.json
```

## Schema & CI Reference

- Complete `wysna.toml`, `wysna.lock`, `wysna.registry-index/1` schema, offline cache paths, and diagnostic troubleshooting (`W5002`/`W5004`/`W5005`): see [references/manifest-and-registry.md](references/manifest-and-registry.md).
