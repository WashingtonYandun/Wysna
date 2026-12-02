---
name: wysna-agent-workflow
description: >-
  Inspect, edit, test, and verify Wysna codebases using token-efficient compiler tools (`graph`, `inspect`, `patch`, `fix`, `schema`, `explain`, `mcp`). Use when an AI agent navigates a Wysna codebase, repairs diagnostics, configures MCP, or enforces capabilities/WASM targets.
---

# Wysna Agent Workflow (Token-Efficient & Hash-Guarded)

Wysna embeds its semantic graph, byte-budgeted inspector, checked patcher, auto-fixer, JSON Schema exporter, and MCP server directly into the native `wysna` binary (zero Python required).

## Standard Coding Loop

1. **Discover capabilities & embedded rules:**
   ```sh
   wysna capabilities --output-format=json-v1
   wysna skills agent-loop --output-format=json-v1
   ```
2. **Explore relationships without loading whole files (`graph`):**
   ```sh
   wysna graph src/main.wysna --output-format=json-v1
   wysna graph src/main.wysna --symbol Service --rel impact --output-format=json-v1
   wysna graph src/main.wysna --symbol Drawable --rel implements --output-format=json-v1
   ```
   Supported `--rel` queries: `implements`, `hierarchy`, `usages`, `callers`, `callees`, `impact`.
3. **Slice exact symbols within a token/byte budget (`inspect`):**
   ```sh
   wysna inspect src/main.wysna --symbols evaluate,Repository --with-deps --max-bytes 2048 --output-format=json-v1
   ```
   Follow `omitted[].ref` only when omitted bodies are actually needed.
4. **Apply checked, hash-guarded edits (`patch`):**
   ```sh
   # Preview in memory (returns updated diagnostics & graph_hash)
   wysna patch src/main.wysna --symbol evaluate --with-file new_fn.wysna --expect-graph-hash <hash> --output-format=json-v1
   # Apply once diagnostics are clean
   wysna patch src/main.wysna --symbol evaluate --with-file new_fn.wysna --expect-graph-hash <hash> --apply --output-format=json-v1
   ```
   Multi-file coordinated edits across a project:
   ```sh
   wysna patch --manifest wysna.toml --edits changes.json --test --output-format=json-v1
   wysna patch --manifest wysna.toml --edits changes.json --test --apply --expect-plan-hash <plan_hash> --output-format=json-v1
   ```
5. **Auto-repair mechanical slips (`fix`) & decode errors (`explain`):**
   ```sh
   wysna fix --apply --output-format=json-v1 src/main.wysna
   wysna explain --code W2001 --output-format=json-v1
   wysna explain src/main.wysna --function evaluate --output-format=json-v1
   ```
6. **Verify via project check & deterministic test plan:**
   ```sh
   wysna project check --manifest wysna.toml --frozen --output-format=json-v1
   wysna project test --discover --list --frozen --output-format=json-v1
   wysna project test --discover --frozen --expect-plan-hash <plan_hash> --output-format=json-v1
   ```

## Persistent In-Memory MCP Server

Avoid process startup overhead in multi-turn agent loops by connecting your IDE/agent client to:

```sh
wysna mcp --root . --allow-exec
```

All paths are strictly confined to `--root`; Omit `--allow-exec` for read-only / check-only sessions (`list: true` test discovery remains allowed).

## LLM Tool Schemas & Agent Contracts

Generate JSON Schema (Draft 2020-12) `$defs` and verified MIR effect metadata (`pure`, `idempotent`, `capabilities`):

```sh
wysna schema --output-format=json-v1 src/main.wysna
wysna schema --all --emit-codecs -o src/codecs.wysna src/models.wysna
```

## Targets & Capability Policies

| Target / Flag | Use Case | Command |
| :--- | :--- | :--- |
| Native binary (`dev` / `release` / `size`) | Maximum host speed | `wysna build src/main.wysna --profile=release -o app` |
| Static capability gate | Deny network/processes at compile+runtime | `wysna build --deny=network,processes src/main.wysna` |
| Standalone WASI Preview 1 | Sandboxed `.wasm` with preopened dirs | `wysna build src/main.wysna --target=wasi -o app.wasm` |
| Web / Browser / Node.js ES module | `.wasm` + `.mjs` + `.d.ts` bundle | `wysna build src/main.wysna --target=web -o app.wasm` |
