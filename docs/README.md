# Documentation

Start with [Product scope and maintenance policy](SCOPE.md) to distinguish the recommended Native SDK installation, supported workflows, experimental targets, and security limits.

[The language specification](../SPEC.md) defines Wysna syntax and semantics. The documents below are organized by role:

## Getting started and guides

- [Native SDK](NATIVE_SDK.md): default Python-free compiler SDK, native/WASM targets, commands, and provenance.
- [Projects](PROJECTS.md): manifests (`wysna.toml`), local dependencies, lockfiles, targets, and user tests.
- [AI agent workflow](AI_AGENT_GUIDE.md): deterministic project workflow, target discovery (`api`/`graph`), surgical `patch`, and diagnostics.
- [Architecture contracts](ARCHITECTURE_CONTRACTS.md): typed role attributes, dependency rules, and static verification (`W6101`/`W6102`).
- [Seed distribution](SEED_DISTRIBUTION.md): relocatable Seed installation with private CPython, REPL, and browser-library targets.
- [Isolated Linux SDK](ISOLATED_SDK.md): read-only Docker runner and resource limits for agent execution.

## Language, runtime, and libraries

- [Standard library](STDLIB.md): packages and their current contracts.
- [Known limits](KNOWN_LIMITS.md): exact supported bounds, operational limits, and deferred language decisions.
- [Ownership and lifetimes](OWNERSHIP_LIFETIME.md): ARC, Copy-on-Write, weak references, and deterministic cleanup.
- [Effect and capability reports](EFFECTS.md): read-only `wysna explain`, `--sandbox` enforcement, capability model, and limits.
- [C interoperability](FFI_VALIDATION.md): scalar/opaque ABI, foreign functions, and SQLite pilot.
- [Worker safety and task groups](WORKER_SAFETY.md): transfer boundaries (`W2014`/`W2015`), CPU task groups, and HTTP groups.
- [Service foundations](SERVICE_FOUNDATIONS.md): bounded loopback service contracts and limits.

## Compiler internals and evidence

- [Compiler architecture](COMPILER_ARCHITECTURE.md): session ownership, semantic rule domains, tool boundaries, and runtime headers.
- [Type system](TYPE_SYSTEM_DESIGN.md): canonical types, assignability, variance, and generic substitution.
- [HIR](HIR_DESIGN.md): typed intermediate representation and verification boundary.
- [MIR](MIR_DESIGN.md): verified intermediate representation and current lowering boundary.
- [Engine support](ENGINE_PARITY_MATRIX.md): tested fixture coverage across Wysna Seed and Wysna Compiler.
- [Benchmarks](BENCHMARKS.md): 8-language runtime/RSS/binary comparisons, optimization waves, `run-cache` timings, and AI evaluation results.
- [Maintainer tools index](../tools/README.md): categorized guide to build, conformance, packaging, validation, and showcase scripts in `tools/`.

## Experimental and qualification

- [Experimental LLVM](LLVM_EXPERIMENTAL.md): frozen opt-in Seed LLVM backend and qualification policy.
- [Seed LLVM SDK](LLVM_SDK.md): relocatable Seed installation with pinned LLVM tools.
- [Release notes](release-notes/): versioned release notes archive.
