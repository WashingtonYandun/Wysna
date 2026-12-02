---
name: wysna-language
description: >-
  Write, debug, and review idiomatic Wysna 1.1 source code (.wysna). Use whenever creating, editing, refactoring, or explaining Wysna programs, functions, structs, classes, interfaces, error channels, workers, or standard library calls.
---

# Wysna Language Guide (v1.1)

Wysna is a statically typed, compiled general-purpose and agent-first language with deterministic Atomic ARC + Copy-on-Write value semantics, explicit nullability (`T?`), recoverable error channels (`T ! E`), and C99 / WASI / browser WebAssembly targets.

## High-Signal Rules (Prevent First-Attempt Errors)

1. **Boolean & logic keywords:** Always use `and`, `or`, `not` (`&&`, `||`, `!` are compile errors). No C ternary `cond ? a : b`; use `if cond { a } else { b }` as an expression.
2. **Branching:** Use `if cond { ... } elif other { ... } else { ... }`. Semicolons are optional statement separators; newlines end statements outside `()` and `[]`.
3. **Bindings:** `let x = 1` is immutable; `let mut y = 2` is mutable. Empty literals require type annotations (`let mut items: list[str] = []`, `let mut map: dict[str, int] = {}`). Function parameters are always immutable.
4. **Canonical spellings:**
   - Construct classes directly: `Service("cfg")` (never `new Service(...)`).
   - Empty optional is `None` (never `null` or `nil`; `none` is deprecated).
   - Catch-all match arm is `_ => ...` (never `* =>` or `else =>`).
   - Struct literals MUST use named fields: `Point { x: 1, y: 2 }` or spread `Point { ..p, y: 9 }`.
   - Use `elif`, not `else if` (though `else if` is accepted, `wysna fmt` canonicalizes `elif`).
5. **Non-nullability (`T?`) vs Fallibility (`T ! E`):**
   - `expr?` unwraps `T?` inside `-> U?` OR `T ! E` inside `-> U ! E`.
   - `expr ?? fallback` applies ONLY to `T?` (not `T ! E`).
   - For `T ! E`, recover inline with `expr else err { fallback }` or unwrap with `?`.
   - Dictionary lookup `d[k]` panics (`W4002`) when absent; use `d.get(k)` for safe `V?` lookup.
6. **Value Semantics vs Reference Identity:**
   - `struct`, `enum`, `list`, `dict`, `tuple`, `str` are **pure values** with Copy-on-Write (`b = a; b[0] = 9` never mutates `a`).
   - `class` instances have **reference identity** (`==` checks object identity) and ARC lifetime. Use `Weak[C]` (`weak(obj)` / `upgrade(handle)`) to break strong cycles (`W6002`).
7. **Worker Safety (`std/async.spawn`, `std/algorithms.parallel_*`):**
   - Worker callbacks must be closed functions or lambdas capturing immutable transferrable values (`W2014` rejects `class`, `interface`, `Weak`, `opaque`; `W2015` rejects host effects or uncaptured globals).
8. **Static Function Attributes:** Place `@must_use`, `@deprecated("reason")`, or user-defined typed metadata `@TagStruct(field: "val")` above top-level `fn` definitions.

## Idiomatic Examples

### CLI Program with Error Channels & Match

```wysna
import "std/io"
import "std/json"
import "std/algorithms" as alg

enum Severity {
    Low
    High
}

struct Event {
    service: str
    severity: Severity
    code: int
}

@must_use
pub fn load_summary(path: str) -> str ! IoError | json.JsonError {
    let raw = io.read_text(path)?
    let doc = json.parse(raw)?
    let code = json.get_int(doc, "code")?
    let sev = if code >= 500 { Severity.High } else { Severity.Low }
    let label = match sev {
        Severity.Low => "ok",
        Severity.High => "critical",
    }
    return label + ":" + str(code)
}

fn main() -> unit {
    let summary = load_summary("event.json") else err {
        match err {
            IoError(io_e) => eprint("io error: " + io_e.message),
            json.JsonError(j_e) => eprint("json error: " + j_e.message),
        }
        exit(1)
    }
    print(summary)
}
```

### OOP Interfaces, Classes & Lambdas

```wysna
interface Scorer {
    fn score(x: int) -> int
}

class WeightedScorer implements Scorer {
    pub weight: int

    fn init(weight: int) {
        this.weight = weight
    }

    pub fn score(x: int) -> int {
        return x * this.weight
    }
}

fn apply_all(xs: list[int], s: Scorer) -> list[int] {
    let mut out: list[int] = []
    for x in xs {
        out.append(s.score(x))
    }
    return out
}
```

## Complete References

- Full lexical, type, expression, statement, pattern-matching, OOP, FFI, and module grammar: see [references/syntax-reference.md](references/syntax-reference.md).
- Complete inventory of all 26 `std/*` modules and runtime contracts: see [references/stdlib-reference.md](references/stdlib-reference.md).
