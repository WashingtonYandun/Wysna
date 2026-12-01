"""Cross-engine contracts for Wave 3 byte primitives, stdlib fast paths, and SDK RC inline path."""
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


def test_std_bytes_primitives_and_utf8_parity():
    source = """
import "std/bytes" as utf8
import "std/csv" as csv
import "std/encoding" as enc
import "std/parse" as parse

fn main() {
    let text = "Aé🚀Z"
    print(utf8.byte_len(text), utf8.byte_at(text, 0), utf8.byte_at(text, 1), utf8.byte_at(text, 7))
    print(utf8.slice_bytes(text, 0, 3), utf8.slice_bytes(text, 3, 8))
    let rebuilt = utf8.from_bytes(utf8.encode(text)) else err { "ERR" }
    print(rebuilt == text)

    let bad_utf8 = match utf8.from_bytes([65, 195, 40]) {
        Ok(_) => -1,
        Err(e) => e.offset,
    }
    let bad_trunc = match utf8.decode([240, 159]) {
        Ok(_) => -1,
        Err(e) => e.offset,
    }
    let bad_surr = match utf8.from_bytes([237, 160, 128]) {
        Ok(_) => -1,
        Err(e) => e.offset,
    }
    print(bad_utf8, bad_trunc, bad_surr)

    let rows = csv.parse("id,name,val\\n1,café,42\\n2,\\"hello, world\\",-99\\n") else err { [] }
    let parsed_id = parse.parse_int("  +42 ") else err { -1 }
    let parsed_val = parse.parse_float(" -3.5e1 ") else err { 0.0 }
    print(len(rows), rows[1][1], rows[2][1], parsed_id, int(parsed_val))
    print(enc.base64_decode_str(enc.base64_encode_str("Wave3 🚀 CSV")) else err { "ERR" })
}
main()
"""
    _verify_all(
        source,
        "wave3_bytes_primitives.wysna",
        "8 65 195 90\nAé 🚀Z\ntrue\n2 0 0\n3 café hello, world 42 -35\nWave3 🚀 CSV\n",
    )

    oob_src = """
import "std/bytes" as utf8
fn main() {
    print(utf8.byte_at("abc", 3))
}
main()
"""
    _verify_all(oob_src, "wave3_byte_at_oob.wysna", "# RUNTIME_PANIC: W4002\n")


def test_sdk_abi_rc_fast_path_memcheck_and_telemetry(tmp_path):
    source = """
class Box {
    pub x: int
    pub fn init(x: int) { this.x = x }
}
fn main() {
    let items: list[Box] = [Box(1), Box(2), Box(3)]
    let mut sum = 0
    for i in 0..1000 {
        let b = items[i % 3]
        let o: Box? = Some(b)
        match o {
            Some(v) => { sum = sum + v.x },
            None => {},
        }
    }
    print(sum)
}
main()
"""
    service = CompilerService()
    checked = service.check(source, "wave3_rc_fastpath.wysna")
    c_src = service.emit_c(checked).source
    out_bin = tmp_path / executable_name("wave3_rc_fastpath")
    NativeToolchain(str(ROOT)).build(c_src, str(out_bin), profile="release")

    # Standard release run (mem_telemetry_disabled = true fast path)
    fast = subprocess.run([str(out_bin)], capture_output=True, text=True, timeout=15)
    assert fast.returncode == 0, fast.stderr
    assert fast.stdout == "1999\n"

    # Monitored run (WYSNA_MEM_CHECK=1 & WYSNA_MEM_STATS=1 must fall through cleanly)
    env = dict(os.environ, WYSNA_MEM_CHECK="1", WYSNA_MEM_STATS="1")
    mon = subprocess.run([str(out_bin)], env=env, capture_output=True, text=True, timeout=15)
    assert mon.returncode == 0, mon.stderr
    assert mon.stdout == "1999\n"
    assert "[WYSNA_MEM_STATS]" in mon.stderr
    assert "live=0" in mon.stderr
