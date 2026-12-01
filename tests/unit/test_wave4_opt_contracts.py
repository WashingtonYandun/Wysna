"""Cross-engine contracts and safety verification for Wave 4 runtime/codegen optimizations."""
import os
from pathlib import Path
import subprocess
import tempfile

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


def _build_and_run_release(tmp_path: Path, source: str, name: str, extra_env=None, check_mem=True):
    service = CompilerService()
    checked = service.check(source, f"{name}.wysna")
    c_src = service.emit_c(checked).source
    out_bin = tmp_path / executable_name(name)
    NativeToolchain(str(ROOT)).build(c_src, str(out_bin), profile="release")
    env = dict(os.environ)
    if check_mem:
        env["WYSNA_MEM_CHECK"] = "1"
        env["WYSNA_MEM_STATS"] = "1"
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run([str(out_bin)], env=env, capture_output=True, text=True, timeout=20)
    if check_mem and proc.returncode == 0:
        assert "[WYSNA_MEM_STATS]" in proc.stderr, proc.stderr
        assert "live=0" in proc.stderr, proc.stderr
    return proc


def test_step_quota_gate_w4004(tmp_path):
    loop_src = """
fn spin() -> int {
    let mut i = 0
    while i < 1000 {
        i = i + 1
    }
    return i
}
fn main() {
    print(spin())
}
main()
"""
    rec_src = """
fn rec(n: int) -> int {
    if n <= 0 { return 0 }
    return 1 + rec(n - 1)
}
fn main() {
    print(rec(200))
}
main()
"""
    for label, src in (("quota_loop", loop_src), ("quota_rec", rec_src)):
        ok_proc = _build_and_run_release(tmp_path, src, f"{label}_ok")
        assert ok_proc.returncode == 0, ok_proc.stderr

        trap_proc = _build_and_run_release(
            tmp_path,
            src,
            f"{label}_trap",
            extra_env={"WYSNA_MAX_STEPS": "50"},
            check_mem=False,
        )
        assert trap_proc.returncode != 0
        assert "W4004" in trap_proc.stderr, trap_proc.stderr


def test_typed_list_bounds_cow_64bit_and_empty_slab(tmp_path):
    source = """
class Box {
    pub x: int
    pub fn init(x: int) { this.x = x }
}

fn main() {
    let mut fl: list[float] = [1.5, 2.5, 3.5]
    let fl_snap = fl
    fl[1] = 9.25
    print(int(fl_snap[1] * 100.0), int(fl[1] * 100.0))

    let big_pos = 1152921504606846976
    let big_neg = -1152921504606846976
    let mut il: list[int] = [1, 2, big_pos]
    let il_snap = il
    il[0] = big_neg
    print(il_snap[0], il[0], il[2])

    let mut bl: list[bool] = [true, false]
    let bl_snap = bl
    bl[1] = true
    print(bl_snap[1], bl[1])

    let boxes: list[Box] = [Box(10), Box(20)]
    let b1 = boxes[1]
    print(b1.x)

    let mut empty: list[int] = []
    let sliced = slice(empty, 0, 0)
    empty.append(7)
    empty.clear()
    empty.append(42)
    print(len(sliced), len(empty), empty[0])
}
main()
"""
    expected = "250 925\n1 -1152921504606846976 1152921504606846976\nfalse true\n20\n0 1 42\n"
    _verify_all(source, "wave4_list_fastpaths.wysna", expected)
    mem_proc = _build_and_run_release(tmp_path, source, "wave4_list_fastpaths_mem")
    assert mem_proc.returncode == 0, mem_proc.stderr
    assert mem_proc.stdout == expected

    for label, oob_src in (
        ("wave4_oob_read_neg", "fn main() { let xs = [1, 2]\n print(xs[-1]) }\nmain()\n"),
        ("wave4_oob_read_hi", "fn main() { let xs = [1.0, 2.0]\n print(xs[2]) }\nmain()\n"),
        ("wave4_oob_write_neg", "fn main() { let mut xs = [1.0, 2.0]\n xs[-1] = 3.0 }\nmain()\n"),
        ("wave4_oob_write_hi", "fn main() { let mut xs = [true, false]\n xs[2] = true }\nmain()\n"),
    ):
        _verify_all(oob_src, f"{label}.wysna", "# RUNTIME_PANIC: W4002\n")


def test_class_field_union_and_optional_overwrite_no_leak(tmp_path):
    source = """
struct TagError {
    msg: str
}

class Holder {
    pub opt: float?
    pub res: float ! TagError
    pub fn init(o: float?, r: float ! TagError) {
        this.opt = o
        this.res = r
    }
}

fn fail_val(flag: bool) -> float ! TagError {
    if flag { return Err(TagError { msg: "failure-message-longer-than-sso" }) }
    return 1.5
}

fn main() {
    let h = Holder(Some(3.25), fail_val(true))
    h.opt = 7.5
    h.res = 2.25
    let o = h.opt ?? 0.0
    let r = h.res else err { -1.0 }
    print(int(o * 100.0), int(r * 100.0))
}
main()
"""
    expected = "750 225\n"
    _verify_all(source, "wave4_class_union_field.wysna", expected)
    mem_proc = _build_and_run_release(tmp_path, source, "wave4_class_union_mem")
    assert mem_proc.returncode == 0, mem_proc.stderr
    assert mem_proc.stdout == expected


def test_generalized_clone_elision_cow_safety(tmp_path):
    source = """
struct Pair {
    a: int,
    b: str
}

fn sum_list(xs: list[int]) -> int {
    let mut total = 0
    for v in xs {
        total = total + v
    }
    return total
}

fn mutate_copy(xs: list[int]) -> list[int] {
    let mut copy = xs
    copy[0] = 999
    copy.append(88)
    return copy
}

fn read_pair_sum(p: Pair) -> int {
    return p.a + len(p.b)
}

fn main() {
    let mut xs: list[int] = [1, 2, 3]
    let s1 = sum_list(xs)
    let modified = mutate_copy(xs)
    let snap = xs
    xs.append(4)
    let s2 = sum_list(xs)
    let s_snap = sum_list(snap)
    let s_mod = sum_list(modified)

    let p = Pair { a: 10, b: "wysna-cow-safe-string" }
    let ps = read_pair_sum(p) + read_pair_sum(p)

    print(s1, s_snap, s2, s_mod, xs[0], modified[0], ps)
}
main()
"""
    expected = "6 6 10 1092 1 999 62\n"
    _verify_all(source, "wave4_clone_elision_cow.wysna", expected)
    mem_proc = _build_and_run_release(tmp_path, source, "wave4_clone_elision_cow_mem")
    assert mem_proc.returncode == 0, mem_proc.stderr
    assert mem_proc.stdout == expected


def test_std_math_3_engine_parity(tmp_path):
    source = """
import "std/math" as math

fn main() {
    let s = int(math.sqrt(9.0) + math.abs(-4.0) + math.floor(2.9) + math.ceil(2.1))
    let r = int(math.round(3.6) + math.trunc(-3.9))
    let p = int(math.pow(2.0, 5.0) + math.hypot(3.0, 4.0) + math.fmod(10.5, 4.0) * 2.0)
    let e = int(math.log(math.exp(3.0)) + math.log2(16.0) + math.log10(1000.0))
    let trig = int((math.sin(0.0) + math.cos(0.0) + math.tan(0.0) + math.asin(0.0) + math.acos(1.0) + math.atan(0.0) + math.atan2(0.0, 1.0)) * 100.0)
    print(s, r, p, e, trig)
    print(math.is_nan(math.NAN), math.is_inf(math.INF), math.is_finite(1.0), math.is_finite(math.INF))
}
main()
"""
    expected = "12 1 42 10 100\ntrue true true false\n"
    _verify_all(source, "wave4_std_math.wysna", expected)
    mem_proc = _build_and_run_release(tmp_path, source, "wave4_std_math_mem")
    assert mem_proc.returncode == 0, mem_proc.stderr
    assert mem_proc.stdout == expected


def test_wave4_workload_smoke_memcheck(tmp_path):
    bt_src = """
enum Tree {
    Leaf,
    Node(Tree, Tree)
}

fn make_tree(depth: int) -> Tree {
    if depth <= 0 {
        return Tree.Node(Tree.Leaf, Tree.Leaf)
    }
    return Tree.Node(make_tree(depth - 1), make_tree(depth - 1))
}

fn check_tree(t: Tree) -> int {
    return match t {
        Tree.Leaf => 0,
        Tree.Node(left, right) => 1 + check_tree(left) + check_tree(right),
    }
}

fn main() {
    let t = make_tree(6)
    print(check_tree(t))
}
main()
"""
    expected = "127\n"
    _verify_all(bt_src, "wave4_bt_smoke.wysna", expected)
    mem_proc = _build_and_run_release(tmp_path, bt_src, "wave4_bt_smoke_mem")
    assert mem_proc.returncode == 0, mem_proc.stderr
    assert mem_proc.stdout == expected
