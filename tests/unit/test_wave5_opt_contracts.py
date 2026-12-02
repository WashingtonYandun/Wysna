"""Cross-engine contracts and memory safety tests for Wave 5 optimizations."""
import os
from pathlib import Path
import subprocess
import tempfile

import pytest

from compiler.Bootstrap import ensure_selfhost_compiler_binary
from compiler.CompilerService import CompilerService
from compiler.NativeToolchain import NativeToolchain
from common.Platform import executable_name
from tests.engine_harness import verify

ROOT = Path(__file__).resolve().parents[2]


def _verify_all(source: str, label: str, expected: str):
    compiler = ensure_selfhost_compiler_binary(str(ROOT))
    with tempfile.TemporaryDirectory(prefix=f"wysna-{label}-") as directory:
        ok, detail = verify(
            source,
            label,
            compiler,
            directory,
            expected=expected,
            strict=True,
            sanitize=os.environ.get("WYSNA_SANITIZE") == "1",
        )
        assert ok, detail


def _build_and_run(
    tmp_path: Path,
    source: str,
    name: str,
    *,
    sanitize: bool = False,
    check_mem: bool = True,
    extra_env=None,
):
    service = CompilerService()
    checked = service.check(source, f"{name}.wysna")
    c_src = service.emit_c(checked).source
    out_bin = tmp_path / executable_name(name)
    NativeToolchain(str(ROOT)).build(c_src, str(out_bin), sanitize=sanitize, profile="release")
    env = dict(os.environ)
    if check_mem:
        env["WYSNA_MEM_CHECK"] = "1"
        env["WYSNA_MEM_STATS"] = "1"
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run([str(out_bin)], env=env, capture_output=True, text=True, timeout=30)
    if check_mem and proc.returncode == 0:
        assert "[WYSNA_MEM_STATS]" in proc.stderr, proc.stderr
        assert "live=0" in proc.stderr, proc.stderr
    return proc, c_src


def test_option_some_niche_elision(tmp_path):
    source = """
import "std/async" as async_rt

enum Color {
    Red,
    Rgb(int, int, int)
}

fn describe_opt_opt(x: (int?)?) -> str {
    match x {
        Some(inner) => {
            match inner {
                Some(n) => { return "some-some-" + str(n) },
                None => { return "some-none" },
            }
        },
        None => { return "none" },
    }
}

fn async_ok() -> int? {
    return Some(77)
}

fn run_async() -> int {
    let h = async_rt.spawn[int?](|| => async_ok())
    let mut r = 0
    match (await h) {
        Some(v) => { r = v },
        None => { r = -1 },
    }
    return r
}

fn main() {
    let a: (int?)? = Some(None)
    let b: (int?)? = Some(Some(5))
    let c: (int?)? = None
    print(describe_opt_opt(a), describe_opt_opt(b), describe_opt_opt(c))
    print(a == b, a == Some(None), b ?? Some(0))

    let ro: (int ! str)? = Some(Ok(42))
    let re: (int ! str)? = Some(Err("boom"))
    match ro {
        Some(v) => { print(v) },
        None => { print("bad-ro") },
    }
    match re {
        Some(v) => { print(v) },
        None => { print("bad-re") },
    }

    let c1: Color? = Some(Color.Red)
    let c2: Color? = Some(Color.Rgb(1, 2, 3))
    print(str(c1), str(c2), c1 == Some(Color.Red), c2 ?? Color.Red)

    let kv: int? = None
    let mut d: dict[str, int?] = {"k": kv, "v": Some(9)}
    print(str(d.get("missing")), str(d.get("k")), str(d.get("v")))

    print(run_async())
}
main()
"""
    expected = (
        "some-none some-some-5 none\n"
        "false true 5\n"
        "Ok(42)\n"
        "Err(boom)\n"
        "Color.Red Color.Rgb(1, 2, 3) true Color.Rgb(1, 2, 3)\n"
        "none none 9\n"
        "77\n"
    )
    _verify_all(source, "w5-opt-niche", expected)
    proc, _ = _build_and_run(tmp_path, source, "opt_niche_san", sanitize=True, check_mem=True)
    assert proc.returncode == 0, proc.stderr


def test_list_inline_small_storage_cow_and_u8(tmp_path):
    source = """
fn main() {
    let empty: list[int] = []
    let mut small = [10, 20]
    let snap_small = small
    small.append(30)
    small.append(40)
    print(len(empty), len(snap_small), snap_small[1], len(small), small[3])

    let snap_boundary = small
    small.append(50)
    small.append(60)
    print(len(snap_boundary), snap_boundary[3], len(small), small[5])

    let popped1 = small.pop()
    let popped2 = small.pop()
    print(popped1, popped2, len(small), small[3])

    let mut clear_me = [1, 2, 3]
    let snap_clear = clear_me
    clear_me.clear()
    clear_me.append(99)
    print(len(snap_clear), snap_clear[2], len(clear_me), clear_me[0])

    let mut bs: list[u8] = [1, 2, 3, 4, 5]
    let snap_bs = bs
    bs[0] = 77
    print(int(snap_bs[0]), int(bs[0]), len(bs))
}
main()
"""
    expected = (
        "0 2 20 4 40\n"
        "4 40 6 60\n"
        "60 50 4 40\n"
        "3 3 1 99\n"
        "1 77 5\n"
    )
    _verify_all(source, "w5-list-inline", expected)
    proc, _ = _build_and_run(tmp_path, source, "list_inline_san", sanitize=True, check_mem=True)
    assert proc.returncode == 0, proc.stderr


def test_borrowed_list_readonly_class_items_and_aliasing_safety(tmp_path):
    tree_source = """
class Node {
    pub val: int
    pub left: Node?
    pub right: Node?
    pub children: list[Node]
    pub fn init(val: int, left: Node?, right: Node?, children: list[Node]) {
        this.val = val
        this.left = left
        this.right = right
        this.children = children
    }
}

fn check_pair(n: Node) -> int {
    let mut sum = n.val
    match n.left {
        Some(l) => { sum = sum + check_pair(l) },
        None => {},
    }
    match n.right {
        Some(r) => { sum = sum + check_pair(r) },
        None => {},
    }
    return sum
}

fn count_children(n: Node) -> int {
    let mut sum = 1
    for c in n.children {
        sum = sum + count_children(c)
    }
    return sum
}

fn step_bodies(bodies: list[Node]) -> int {
    let mut i = 0
    while i < len(bodies) {
        let b = bodies[i]
        b.val = b.val + 1
        i = i + 1
    }
    let mut acc = 0
    for b in bodies {
        acc = acc + b.val
    }
    return acc
}

fn clear_opt_left(n: Node) { n.left = None }
fn clear_children(n: Node) { n.children.clear() }

fn alias_opt_safety(n: Node) -> int {
    match n.left {
        Some(l) => {
            clear_opt_left(n)
            return l.val
        },
        None => { return 0 },
    }
}

fn alias_iter_safety(n: Node) -> int {
    let mut s = 0
    for c in n.children {
        clear_children(n)
        s = s + c.val
    }
    return s
}

fn alias_index_safety(n: Node) -> int {
    let c = n.children[0]
    clear_children(n)
    return c.val
}

fn main() {
    let e: list[Node] = []
    let leaf1 = Node(10, None, None, e)
    let leaf2 = Node(20, None, None, e)
    let root = Node(5, Some(leaf1), Some(leaf2), [leaf1, leaf2])
    print(check_pair(root), count_children(root), step_bodies([leaf1, leaf2]))

    let t1 = Node(3, Some(Node(42, None, None, e)), None, [Node(88, None, None, e)])
    print(alias_opt_safety(t1), alias_iter_safety(t1))
    let t2 = Node(4, None, None, [Node(91, None, None, e)])
    print(alias_index_safety(t2))
}
main()
"""
    expected = "35 3 32\n42 88\n91\n"
    _verify_all(tree_source, "w5-borrow-trees", expected)
    proc, c_src = _build_and_run(tmp_path, tree_source, "borrow_trees_san", sanitize=True, check_mem=True)
    assert proc.returncode == 0, proc.stderr

    compiler = ensure_selfhost_compiler_binary(str(ROOT))
    tree_path = tmp_path / "borrow_trees_selfhost.wysna"
    self_c_path = tmp_path / "borrow_trees_selfhost.c"
    tree_path.write_text(tree_source, encoding="utf-8")
    sh_emit = subprocess.run(
        [compiler, "--stdlib-root", str(ROOT / "stdlib"), str(tree_path), str(self_c_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert sh_emit.returncode == 0, sh_emit.stderr
    self_c = self_c_path.read_text(encoding="utf-8")

    for label, emitted in (("seed", c_src), ("selfhost", self_c)):
        for fn_sig, forbidden in (
            ("static int64_t wysna_fn_check_pair(", ("wysna_clone", "wysna_release")),
            ("static int64_t wysna_fn_count_children(", ("wysna_clone", "wysna_release")),
            ("static int64_t wysna_fn_step_bodies(", ("wysna_clone", "wysna_release", "wysna_list_get_owned_at")),
        ):
            start = emitted.find(fn_sig)
            assert start >= 0, (label, fn_sig)
            end = emitted.find("\n}\n", start)
            body = emitted[start:end]
            for token in forbidden:
                assert token not in body, f"[{label}] {token} unexpectedly present in {fn_sig}:\n{body}"
        assert "wysna_list_get_borrowed_at(" in emitted, label


def test_hoisted_scalar_loops_cow_oob_48bit_and_quota(tmp_path):
    ok_src = """
fn run_scalar_loops(xs_in: list[int], fs: list[float], bs_in: list[bool]) -> int {
    let mut xs = xs_in
    let mut bs = bs_in
    let mut sum_f = 0.0
    for i in 0..len(fs) {
        sum_f = sum_f + fs[i]
    }
    let mut i = 0
    while i < len(xs) {
        xs[i] = xs[i] + i * 2
        bs[i] = (i % 2) == 0
        i = i + 1
    }
    return int(sum_f * 10.0) + xs[0] + xs[2] + (if bs[0] { 1 } else { 0 })
}

fn cow_zero_and_alias_loops() -> int {
    let mut a = [1, 2, 3]
    let snap_a = a
    let mut n = 0
    let mut i = 0
    while i < n {
        a[i] = 99
        i = i + 1
    }
    while i < len(a) {
        a[i] = a[i] * 10
        i = i + 1
    }
    let mut c = [5, 6, 7]
    let mut j = 0
    let mut copy_last = 0
    while j < len(c) {
        let alias = c
        c[j] = 100 + j
        copy_last = alias[0]
        j = j + 1
    }
    return snap_a[0] + snap_a[2] + a[0] + a[2] + copy_last + c[2]
}

fn main() {
    let xs = [10, 20, 30]
    let fs = [1.5, 2.5]
    let bs = [false, true, false]
    print(run_scalar_loops(xs, fs, bs), xs[0], bs[1])
    print(cow_zero_and_alias_loops())
}
main()
"""
    expected = "85 10 true\n246\n"
    _verify_all(ok_src, "w5-scalar-hoist", expected)
    proc, c_src = _build_and_run(tmp_path, ok_src, "scalar_hoist_san", sanitize=True, check_mem=True)
    assert proc.returncode == 0, proc.stderr
    assert "wysna_list_scalar_rw_view(" in c_src
    assert "wysna_sdata_get_float_at(" in c_src
    assert "wysna_int_fits_48(" in c_src

    big_src = """
fn run_big(xs_in: list[int]) -> int {
    let mut xs = xs_in
    let big = 1152921504606846976
    let mut k = 0
    while k < 1 {
        xs[k] = xs[k] + big
        k = k + 1
    }
    return xs[0]
}
print(run_big([10]))
"""
    big_proc, big_c = _build_and_run(tmp_path, big_src, "scalar_big48_san", sanitize=True, check_mem=True)
    assert big_proc.returncode == 0, big_proc.stderr
    assert big_proc.stdout == "1152921504606846986\n"
    assert "wysna_int_fits_48(" in big_c

    for label, oob_src in (
        ("oob_read", "fn f() -> int { let a = [1, 2]; let mut s = 0; for i in 0..3 { s = s + a[i] }; return s }\nprint(f())\n"),
        ("oob_write", "fn f() -> int { let mut a = [1, 2]; for i in 0..3 { a[i] = i }; return a[0] }\nprint(f())\n"),
    ):
        oob_proc, _ = _build_and_run(tmp_path, oob_src, label, sanitize=True, check_mem=False)
        assert oob_proc.returncode != 0
        assert "W4002" in oob_proc.stderr, oob_proc.stderr

    quota_src = """
fn main() {
    let mut a = [1, 2, 3, 4]
    let mut s = 0
    let mut i = 0
    while i < 100 {
        a[i % 4] = i
        s = s + a[i % 4]
        i = i + 1
    }
    print(s)
}
main()
"""
    q_proc, _ = _build_and_run(
        tmp_path,
        quota_src,
        "scalar_quota",
        sanitize=False,
        check_mem=False,
        extra_env={"WYSNA_MAX_STEPS": "50"},
    )
    assert q_proc.returncode != 0
    assert "W4004" in q_proc.stderr, q_proc.stderr


def test_native_stdlib_encoding_csv_parse_parity_and_mem(tmp_path):
    source = """
import "std/encoding" as enc
import "std/csv" as csv
import "std/parse" as parse

fn main() {
    let b0: list[int] = []
    let e0 = enc.base64_encode(b0)
    let b1 = [77, 97, 110, 65, 66]
    let e1 = enc.base64_encode(b1)
    let eu = enc.base64url_encode([251, 255, 191, 63])
    let es = enc.base64url_encode_str("hi+?")
    print(e0 + "|" + e1 + "|" + eu + "|" + es)

    let d0 = enc.base64_decode("") else err { [999] }
    let d1 = enc.base64_decode(e1) else err { [999] }
    let du = enc.base64url_decode("-_-_") else err { [999] }
    let ds = enc.base64url_decode_str(es) else err { "bad" }
    print(len(d0), len(d1), d1[0], d1[4], len(du), du[2], ds)

    match enc.base64_decode("TWFuQUI") {
        Ok(_) => { print("unexpected-ok") },
        Err(e) => { print(e.codec, e.position, e.message) },
    }
    match enc.base64_decode("T!Fu") {
        Ok(_) => { print("unexpected-ok") },
        Err(e) => { print(e.codec, e.position, e.message) },
    }

    let c_ok = csv.parse("a,\\"b,\\\"\\\"c\\",d\\r\\n1,2,3\\n") else err { [] }
    print(len(c_ok), c_ok[0][0], c_ok[0][1], c_ok[1][2])
    match csv.parse("a,\\"unterminated") {
        Ok(_) => { print("unexpected-csv-ok") },
        Err(e) => { print(e.line, e.column, e.message) },
    }
    match csv.parse("a,\\"x\\"bad") {
        Ok(_) => { print("unexpected-csv-quote") },
        Err(e) => { print(e.line, e.column, e.message) },
    }

    let pi1 = parse.parse_int("  -42 \\n") else err { -999 }
    let pi2 = parse.parse_int("+9223372036854775807") else err { -999 }
    let pi3 = parse.parse_int("-9223372036854775808") else err { 0 }
    print(pi1, pi2, pi3)
    for bad in ["", "12x", "9223372036854775808", "-9223372036854775809", "99999999999999999999"] {
        match parse.parse_int(bad) {
            Ok(v) => { print("unexpected-pi", v) },
            Err(e) => { print(e.offset, e.message) },
        }
    }
    print(parse.parse_int("   ") else err { -1 })
}
main()
"""
    expected = (
        "|TWFuQUI=|-_-_Pw|aGkrPw\n"
        "0 5 77 66 3 191 hi+?\n"
        "base64 7 base64 input length must be a multiple of 4\n"
        "base64 1 invalid base64 character\n"
        "2 a b,\"c 3\n"
        "1 3 unterminated quoted CSV field\n"
        "1 6 unexpected character after closing quote in CSV field\n"
        "-42 9223372036854775807 -9223372036854775808\n"
        "0 expected integer\n"
        "2 expected ASCII digit\n"
        "18 integer overflow\n"
        "19 integer overflow\n"
        "18 integer overflow\n"
        "0\n"
    )
    _verify_all(source, "w5-stdlib-native", expected)
    proc, c_src = _build_and_run(tmp_path, source, "stdlib_native_san", sanitize=True, check_mem=True)
    assert proc.returncode == 0, proc.stderr
    for sym in (
        "wysna_stdlib_base64_encode(",
        "wysna_stdlib_base64_decode(",
        "wysna_stdlib_csv_parse(",
        "wysna_stdlib_parse_int(",
    ):
        assert sym in c_src, sym
