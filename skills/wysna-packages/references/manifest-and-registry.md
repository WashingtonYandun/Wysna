# Manifest, Lockfile & Registry Reference

## 1. `wysna.toml` Schema (`manifest_version = 1`)

```toml
manifest_version = 1

[package]
name = "my-service"
version = "0.1.0"
language = "1.2"

[toolchain]
compiler = "1.2.0"
stdlib = "bundled"

[sources]
root = "src"

[targets.app]
entry = "src/main.wysna"
profile = "native-cli"

[dependencies.math-kit]
path = "vendor/e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
version = "1.0.0"
url = "https://packages.example.com/tarballs/math-kit-1.0.0.tar"
sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
registry = "https://packages.example.com/index.json"

[[tests]]
name = "example"
entry = "tests/example.wysna"
timeout_ms = 10000
```

### `[dependencies.<alias>]` Rules

| Key | Required? | Validation |
| :--- | :--- | :--- |
| `path` | Optional if `sha256` present (defaults to `vendor/<sha256>`) | Relative `/` path inside project root; no `.`/`..`/`\`/symlinks |
| `version` | Optional | Exact SemVer string (`MAJOR.MINOR.PATCH[-pre][+build]`) |
| `sha256` | Optional | 64 lowercase hexadecimal digits (`[0-9a-f]{64}`) |
| `url` | Optional | `https://`, `http://`, or `file://` URL with no whitespace/control chars |
| `registry` | Optional | Registry index path or URL with no control characters |

Unknown keys or duplicate keys fail immediately with `W5002`.

## 2. Registry Index Format (`wysna.registry-index/1`)

Serve this static JSON document over HTTPS, HTTP, `file://`, or a local directory containing `index.json`:

```json
{
  "schema_version": "wysna.registry-index/1",
  "packages": {
    "math-kit": {
      "description": "Deterministic vector and matrix math",
      "latest": "1.0.0",
      "versions": {
        "1.0.0": {
          "url": "tarballs/math-kit-1.0.0.tar",
          "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        }
      }
    }
  }
}
```

- Relative `versions.<ver>.url` values resolve against the directory of the index URL or file.
- Default registry resolution order: `--registry` flag -> `WYSNA_REGISTRY` env var -> `https://wysna.wysofia.com/registry/index.json`.

## 3. Package Cache & Clean CI Flow

Content-addressed cache directory resolution (`pkg_cache_dir`):
1. `--cache DIR` CLI flag
2. `WYSNA_PACKAGE_CACHE_HOME` env var
3. `$XDG_CACHE_HOME/wysna/packages-v1` (POSIX) or `$HOME/.cache/wysna/packages-v1`
4. `%LOCALAPPDATA%\Wysna\packages-v1` (Windows)

Recommended CI commands (commit `wysna.toml` and `wysna.lock`, ignore `vendor/`):

```sh
# Warm or restore from local cache in CI without touching the network:
wysna install --frozen --offline
wysna project check --frozen
wysna project test --frozen
```

## 4. Machine-Readable Schemas & Diagnostics

- `--output-format=json-v1` payloads:
  - `project.init`: artifacts list with `path`, `size_bytes`, `sha256`
  - `packages.add` (`wysna.package-add/1`): `alias`, `name`, `version`, `path`, `archive_sha256`, `changed`, `locked`
  - `packages.install` (`wysna.package-install/1`): `total`, `installed`, `up_to_date`, `locked`, `packages`
  - `packages.remove` (`wysna.package-remove/1`): `alias`, `changed`, `pruned`, `locked`
  - `packages.list` (`wysna.package-list/1`): `manifest`, `packages[]` (`lock_status`: `synced` | `stale` | `missing`)
  - `packages.search` (`wysna.package-search/1`): `query`, `results[]` (`name`, `latest`, `description`, `versions`)
- Error codes:
  - `W5002`: Invalid manifest/alias/semver/path or stale `wysna.lock`
  - `W5004`: Network download failure or missing archive in offline cache
  - `W5005`: SHA-256 mismatch, modified `vendor/<sha256>`, or failed manifest precondition
