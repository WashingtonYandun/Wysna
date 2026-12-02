# Wysna 1.1 Complete Syntax & Semantics Reference

## 1. Reserved Keywords (32 Total)

- **Declarations (11):** `fn`, `let`, `mut`, `struct`, `enum`, `import`, `from`, `use`, `pub`, `priv`, `extern`
- **Object-Oriented (6):** `class`, `interface`, `extends`, `implements`, `this`, `super`
- **Control Flow (10):** `if`, `elif`, `else`, `for`, `while`, `in`, `match`, `return`, `break`, `continue`
- **Boolean Literals (2):** `true`, `false`
- **Logical Operators (3):** `and`, `or`, `not`

Prelude identifiers (not keywords): `int`, `float`, `u8`, `bool`, `str`, `unit`, `Some`, `None`, `Ok`, `Err`, `Weak`, `opaque`, `print`, `len`, `enumerate`, `dict_items`, `bytes`, `slice`, `join_strings`, `ord`, `chr`, `args`, `read_file`, `write_file`, `exit`.

## 2. Comments & Statement Separation

- Single-line comments: `# ...` until end of line.
- Statements end on newlines outside `(...)` and `[...]`, or explicit `;`.
- Binary operators continuing an expression must sit at the end of the preceding line (`a +\n b`).
- Careful with leading `-` on a new line after a call: `f()\n-x` parses as two statements (`W6001` warns about `-x`).

## 3. Types & Literals

| Type | Description & Literals | Notes |
| :--- | :--- | :--- |
| `int` | Signed 64-bit two's-complement (`42`, `1_000`, `0xFF`, `0b1010`) | Wrapping `+`, `-`, `*`, unary `-`; `/0` and `%0` trap (`W4001`) |
| `float` | IEEE-754 `binary64` (`3.14`, `-0.5`, never `.5` or `1.`) | `NaN != NaN` is `true`, all other `NaN` comparisons are `false`; `/0.0` traps |
| `u8` | Unsigned 8-bit integer (`0..255`) | Checked literal coercion or `u8(x) -> u8?`; packed byte layout in `list[u8]` |
| `bool` | `true`, `false` | Truthiness is strict: conditions require `bool` |
| `str` | Immutable UTF-8 text (`"hi\n\u{1F680}"`) | Scalar code-point indexing `s[i]`, `len(s)` counts code points; `<`, `<=`, `>`, `>=` unsupported (use `std/algorithms`) |
| `unit` | Absence of value | Bare `return` allowed; omitting `-> ReturnType` on `fn` defaults to `-> unit` |
| `T?` | Explicit optional (`Some(v)` / `None`) | Non-nullable by default; unwrap with `?` or `a ?? default` |
| `T ! E` | Recoverable result (`Ok(v)` / `Err(e)`) | Multi-error union `T ! E1 | E2`; propagate `?`, handle `else err { ... }` |
| `list[T]` | Dynamic CoW array (`[1, 2, 3]`) | `.append(v)`, `.pop()`, `.clear()`, `.contains(v)`, `.is_empty()` |
| `dict[K, V]` | Insertion-ordered CoW hash table (`{"a": 1}`) | Keys `K`: `int`, `str`, `bool`, `enum`, or `tuple` of valid keys (`float` keys rejected `W2010`). `d[k]` traps if missing; `d.get(k) -> V?` |
| `(T1, T2)` | Immutable tuple (`tuple[T1, T2]`, `(1, "ok")`, `()`) | Positional `.0`, `.1` or `let (a, b) = pair` |
| `struct` | Pure CoW value record | Mandatory named init `S { a: 1 }` and spread `S { ..base, a: 2 }` |
| `enum` | Tagged union (`enum Shape { Circle(float), None }`) | Exhaustive `match` required |
| `class` / `interface` | ARC reference objects & contracts | Single inheritance (`extends`), multi-`implements`, `ClassName(...)` |
| `Weak[C]` | Non-owning handle to class `C` | `weak(obj)` creates, `upgrade(w) -> C?` promotes |

## 4. Operators & Precedence (Highest -> Lowest)

1. Grouping `(...)`, tuple `(a, b)`
2. Member `.`, index `[]`, call `()`, try `?`, inline fallback `else { ... }` / `else err { ... }`
3. Prefix `await expr` (`await f()?` parses as `(await f())?`)
4. Prefix `-`, `not`
5. `*`, `/`, `%`
6. `+`, `-` (`+` also concatenates `str`)
7. Ranges `a..b` (exclusive), `a..=b` (inclusive)
8. `<`, `<=`, `>`, `>=`, `in`
9. `==`, `!=` (value equality for primitives/values/structs; reference identity for classes)
10. `and` (short-circuit)
11. `or` (short-circuit)
12. `??` (null-coalescing on `T?`)
13. `=`, `+=`, `-=`, `*=`

*Evaluation order is strictly left-to-right across all calls, binary expressions, assignments, and composite literals.*

## 5. Declarations & Generics

### Functions, Lambdas & Static Attributes

```wysna
pub struct ApiMeta { version: int, route: str }

@ApiMeta(version: 1, route: "/items")
@must_use
pub fn find_item[T](items: list[T], pred: fn(T) -> bool) -> T?
    requires not items.is_empty()
{
    for item in items {
        if pred(item) { return Some(item) }
    }
    return None
}

# Deprecated marker emits W6004 on direct calls
@deprecated("use find_item instead")
pub fn legacy_find(xs: list[int]) -> int? {
    return find_item[int](xs, |n: int| => n > 0)
}
```

- Visibility: `pub` (exported), `priv` (private to module/class; top-level default is module-private).
- Lambdas: `|param: Type| => expr` or `|a: int, b: int| -> int { return a + b }`. Captures outer lexical bindings by immutable snapshot (`W3001` on mutation).
- Preconditions / Postconditions: `requires cond`, `ensures cond` (binds `result`, runs on success return, traps `W4005` if violated).
- Struct field constraints: `struct Port { value: int requires value >= 1 and value <= 65535 }`.

### Structs, Enums, Classes & Interfaces

```wysna
enum JsonNode {
    Null,
    Bool(bool),
    Num(float),
    Str(str),
}

struct Point {
    x: int
    y: int
}

interface Serializable {
    fn to_json() -> str
}

class User implements Serializable {
    pub id: int
    priv secret: str

    fn init(id: int, secret: str) {
        this.id = id
        this.secret = secret
    }

    pub fn to_json() -> str {
        return "{\"id\":" + str(this.id) + "}"
    }
}
```

- Subclass constructors invoke `super.init(...)` when extending a base class (`extends`).
- Interface contracts reject missing methods at compile time (`W3003`).

### C Foreign Function Interface (`extern "C"`)

```wysna
extern "C" fn sqlite3_libversion() -> str
extern "C" fn custom_add(a: int32, b: int32) -> int32
```

Supported FFI scalar aliases: `int`, `int32`, `int64`, `float`, `double`, `bool`, `u8`, `str`, `opaque`, `unit`. Link via CLI flags `--include-dir`, `--link`, `--library-dir`, `--library`. Unavailable in `wasi-command` and `browser-library`.

## 6. Control Flow & Exhaustive `match`

### Loops (`for`, `while`, `break`, `continue`)

```wysna
for i in 0..10 { ... }              # 0..9 (+1 step; runtime limit 100_000_000)
for i in 1..=10 { ... }             # 1..10 inclusive
for item in items { ... }           # list[T] element loop
for idx, val in enumerate(items) { ... }
for k, v in counts { ... }          # dict[K, V] key-value loop

let mut n = 100
while n > 0 {
    if n == 50 { break }
    n -= 10
    if n % 20 == 0 { continue }
}
```

### Pattern Matching (`match`)

```wysna
fn classify(x: int) -> str {
    return match x {
        0 => "zero",
        1 | 2 => "pair",
        3..=9 => "digit",
        v if v < 0 => "negative",
        _ => "large",
    }
}

match pt {
    Point { x: 0, y } => print("on y-axis:", y),
    Point { x, .. } => print("x is:", x),
}
```

- Guards (`if cond`) do NOT contribute to unconditional exhaustiveness coverage.
- Tuple patterns require parentheses: `match pair { (0, b) => ..., (a, b) => ... }`.
- Unreachable arms emit `W6003`; non-exhaustive matches emit `W2003`.

## 7. Modules, Re-exports & Packages

```wysna
# Standard library
import "std/json"
import "std/algorithms" as alg
from "std/text" use { trim, split, contains as has_sub }

# Local project modules (relative to sources.root or current file)
import "domain/user"
from "./helpers" use parse_id

# Installed dependencies from wysna.toml [dependencies.<alias>]
import "pkg/math-kit/lib" as math_kit
from "pkg/http-router/router" use { Router, route }

# Re-exporting symbols cleanly from a package entrypoint ("barrel")
pub import "internal/core"
```

## 8. Diagnostic Code Families

- `W0xxx`: Lexical & syntax errors (`W0001`–`W0006`)
- `W1xxx`: Name resolution, duplicate symbols, module/circular imports (`W1001`–`W1005`)
- `W2xxx`: Types, exhaustiveness (`W2003`), arity (`W2005`), error/optional unwrapping (`W2006`), dict key type (`W2010`), worker boundary (`W2014`/`W2015`)
- `W3xxx`: `let` mutability (`W3001`), visibility (`W3002`), OOP/interface (`W3003`), constructor init (`W3004`)
- `W4xxx`: Deterministic runtime traps (`W4001` div/mod by zero, `W4002` bounds/key missing, `W4003` runtime panic, `W4004` quota, `W4005` `requires`/`ensures` failure)
- `W5xxx`: CLI usage (`W5002`), file I/O (`W5003`/`W5004`), stale lock/plan/hash (`W5005`), sandbox policy (`W5006`)
- `W6xxx`: Non-blocking lints (`W6001` discarded expr, `W6002` ARC strong cycle, `W6003` unreachable match arm, `W6004` `@deprecated`, `W6005` `@must_use`)
