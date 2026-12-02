"""Regression contracts for Wave 1+2 runtime/codegen optimizations."""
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


def _verify_all(source: str, label: str, expected: str, *, sanitize: bool = False):
    compiler = ensure_selfhost_compiler_binary(str(ROOT))
    with tempfile.TemporaryDirectory(prefix=f"wysna-{label}-") as directory:
        ok, detail = verify(
            source,
            label,
            compiler,
            directory,
            expected=expected,
            strict=True,
            sanitize=sanitize,
        )
        assert ok, detail


def test_class_field_write_elides_clone_and_uses_direct_setters():
    source = """
class Node {
    pub x: float
    pub n: int
    pub ok: bool
    pub next: Node?

    pub fn init(x: float, n: int, ok: bool) {
        this.x = x
        this.n = n
        this.ok = ok
        this.next = None
    }
}

fn step(items: list[Node], reps: int) -> float {
    for _r in 0..reps {
        let cur = items[0]
        cur.x = cur.x + 1.5
        cur.n = cur.n + 2
        cur.ok = not cur.ok
    }
    return items[0].x + float(items[0].n)
}

fn main() {
    let a = Node(1.0, 10, false)
    let b = Node(2.0, 20, true)
    a.next = Some(b)
    let xs = [a, b]
    let total = step(xs, 4)
    a.next = None
    print(int(total), xs[0].n, xs[0].ok)
}
main()
"""
    service = CompilerService()
    emission = service.emit_c(service.check(source, "wave1_obj_set.wysna")).source
    step_idx = emission.index("static double wysna_fn_step(")
    step_end = emission.index("\n}\n", step_idx)
    step_body = emission[step_idx:step_end]
    assert "wysna_obj_field_set_float_at(" in step_body
    assert "wysna_obj_field_set_int_at(" in step_body
    assert "wysna_obj_field_set_bool_at(" in step_body
    assert "wysna_field_ref_at(" not in step_body
    assert "wysna_clone(" not in step_body
    _verify_all(source, "wave1_obj_set.wysna", "25 18 false\n")


def test_release_profile_builds_with_o3_and_noops_frame_stack(tmp_path):
    source = """
fn recurse(n: int) -> int {
    if n <= 0 { return 1 }
    return n + recurse(n - 1)
}
fn main() {
    print(recurse(10))
}
main()
"""
    service = CompilerService()
    checked = service.check(source, "release_o3.wysna")
    c_src = service.emit_c(checked).source
    out_bin = tmp_path / executable_name("release_o3")
    NativeToolchain(str(ROOT)).build(c_src, str(out_bin), profile="release")
    run = subprocess.run([str(out_bin)], capture_output=True, text=True, timeout=15)
    assert run.returncode == 0, run.stderr
    assert run.stdout == "56\n"

    # Also verify WYSNA_PROFILE_RELEASE leaves call_depth at 0 on C ABI.
    probe_c = tmp_path / "probe_release_frame.c"
    probe_c.write_text(
        r'''
#include "runtime/wysna_runtime.h"
#include <assert.h>
int main(void) {
    wysna_runtime_push_frame("f", "f.wysna", 1);
    assert(wysna_thread_diagnostics.call_depth == 0);
    wysna_runtime_pop_frame();
    wysna_runtime_cleanup();
    return 0;
}
''',
        encoding="utf-8",
    )
    probe_bin = tmp_path / executable_name("probe_release_frame")
    from common.Platform import compiler_command

    cc = compiler_command()
    flags = [] if os.name == "nt" else ["-lm"]
    built = subprocess.run(
        [*cc, "-std=c99", "-O3", "-DWYSNA_PROFILE_RELEASE=1", f"-I{ROOT}", str(probe_c), "-o", str(probe_bin), *flags],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert built.returncode == 0, built.stderr
    res = subprocess.run([str(probe_bin)], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, res.stderr


def test_slab_enums_pooled_objects_lazy_weak_and_cycle_collection(tmp_path):
    source = """
class Leaf {
    pub val: int
    pub fn init(val: int) { this.val = val }
}

class Peer {
    pub id: int
    pub peer: Peer?
    pub obs: Weak[Peer]?

    pub fn init(id: int) {
        this.id = id
        this.peer = None
        this.obs = None
    }
}

fn churn_slabs() -> int {
    let mut acc = 0
    for i in 0..6000 {
        let leaf = Leaf(i)
        let opt: Leaf? = Some(leaf)
        match opt {
            Some(v) => { acc = acc + (v.val % 7) },
            None => {},
        }
    }
    return acc
}

fn check_weak_and_cycle() -> int {
    let a = Peer(11)
    let b = Peer(22)
    a.peer = Some(b)
    b.peer = Some(a)
    let wa = weak(a)
    let upgraded_id = (upgrade(wa) ?? Peer(-1)).id
    # Break strong cycle after testing weak promotion, also allocate an uncollected cycle below.
    a.peer = None
    b.peer = None
    let c1 = Peer(33)
    let c2 = Peer(44)
    c1.peer = Some(c2)
    c2.peer = Some(c1)
    return upgraded_id
}

fn main() {
    let s = churn_slabs()
    let u = check_weak_and_cycle()
    print(s, u)
}
main()
"""
    service = CompilerService()
    checked = service.check(source, "wave2_slabs_cycles.wysna")
    c_src = service.emit_c(checked).source
    out_bin = tmp_path / executable_name("wave2_slabs_cycles")
    NativeToolchain(str(ROOT)).build(c_src, str(out_bin), profile="release")
    env = dict(os.environ, WYSNA_MEM_CHECK="1", WYSNA_COLLECT_CYCLES="1")
    run = subprocess.run([str(out_bin)], env=env, capture_output=True, text=True, timeout=20)
    assert run.returncode == 0, run.stderr
    assert run.stdout == "17997 11\n"

    # Also test ASan + UBSan path (non-slab fallback) with memcheck and cycle collector.
    asan_bin = tmp_path / executable_name("wave2_slabs_cycles_asan")
    NativeToolchain(str(ROOT)).build(c_src, str(asan_bin), sanitize=True)
    asan_env = dict(os.environ, WYSNA_MEM_CHECK="1", WYSNA_COLLECT_CYCLES="1")
    if os.name != "nt":
        asan_env["ASAN_OPTIONS"] = "detect_leaks=0"
        asan_env["UBSAN_OPTIONS"] = "halt_on_error=1"
    run_asan = subprocess.run([str(asan_bin)], env=asan_env, capture_output=True, text=True, timeout=20)
    assert run_asan.returncode == 0, run_asan.stderr
    assert run_asan.stdout == "17997 11\n"
