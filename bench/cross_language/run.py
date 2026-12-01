#!/usr/bin/env python3
"""Measure equivalent cross-language CPU, memory, codec, I/O, and build workloads."""
import argparse
import base64 as py_base64
from collections import defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "cases"
C_LANG = "c"
LANGUAGES = ("c", "wysna", "go", "rust", "python", "javascript", "java")
ZEROLANG = "zerolang"
BASELINE = "wysna_baseline"
COMPILED = ("c", "wysna", BASELINE, "go", "rust", "java", ZEROLANG)
JACKSON_SHA256 = "b64b5874162b503a0e58a8f7758266e8dd9f91bf49e3a59ae0b5f47589a231b7"
FILES = {
    "c": "main.c",
    "wysna": "main.wysna",
    "go": "main.go",
    "rust": "main.rs",
    "python": "main.py",
    "javascript": "main.cjs",
    "java": "Main.java",
    BASELINE: "main.wysna",
    ZEROLANG: "src/main.0",
}
CARGO_BINARIES = {"startup": "hello", "json": "payload", "ledger": "ledger_bench"}
CORE_WORKLOADS = ("startup", "json", "ledger")
EXTENDED_WORKLOADS = (
    "nbody",
    "mandelbrot",
    "sieve",
    "matmul",
    "binary_trees",
    "storage",
    "base64",
    "csv_agg",
)
ALL_WORKLOADS = (*CORE_WORKLOADS, *EXTENDED_WORKLOADS)

UNSUPPORTED_REASONS = {
    C_LANG: {
        "json": "ISO C99 standard library has no built-in JSON parser or hash-map container.",
        "ledger": "ISO C99 standard library has no built-in hash-map/rollback collection.",
    },
    ZEROLANG: {
        "json": (
            "v0.3.4 BLD004 (no GeneralAlloc/PageAlloc), MEM003 (128 KiB stack frame limit vs ~350 KB payload), "
            "no JsonDoc array/object traversal or i32 decoder, and Void main cannot return exit code 2"
        ),
        "ledger": (
            "v0.3.4 BLD004 (no dynamic allocators), MEM003 (128 KiB stack frame limit), "
            "no HashMap/Dict in std.collections, and Void main cannot return exit code 2"
        ),
        "nbody": "v0.3.4 BLD004 rejects f64 local types in typed graph MIR and std.math lacks f64 sqrt.",
        "mandelbrot": "v0.3.4 BLD004 rejects f64 local types in typed graph MIR on both direct and llvm backends.",
        "matmul": "v0.3.4 BLD004 rejects f64 local types and MEM003 caps stack locals at 128 KiB (3x 128x128 f64 requires 384 KiB).",
        "binary_trees": "v0.3.4 BLD004 rejects dynamic heap allocators (GeneralAlloc/PageAlloc) needed for recursive trees.",
        "storage": "v0.3.4 BLD004 rejects dynamic heap allocators needed for recursive 4-ary tree lists.",
        "csv_agg": "v0.3.4 BLD004 rejects GeneralAlloc for arbitrary-size CSV row ingestion and stdlib lacks a CSV module.",
    },
}


def case_root_for(language):
    return "wysna" if language == BASELINE else language


def supported_suites(language, selected=ALL_WORKLOADS):
    root = CASES / case_root_for(language)
    return tuple(suite for suite in selected if (root / suite).is_dir())


def resolve_selected_workloads(spec: str) -> tuple[str, ...]:
    raw = spec.strip()
    if not raw or raw == "all":
        return ALL_WORKLOADS
    if raw == "core":
        return CORE_WORKLOADS
    if raw == "extended":
        return ("startup", *EXTENDED_WORKLOADS)
    requested = tuple(part.strip() for part in raw.split(",") if part.strip())
    unknown = [name for name in requested if name not in ALL_WORKLOADS]
    if unknown:
        raise ValueError(f"Unknown workload(s): {', '.join(unknown)}. Valid: {', '.join(ALL_WORKLOADS)}")
    return tuple(dict.fromkeys(requested))


def default_zero_executable():
    found = shutil.which("zero")
    if found:
        return found
    candidate = Path.home() / ".zero" / "bin" / "zero"
    return str(candidate) if candidate.is_file() else None


def default_cc_executable():
    return shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    executables = ("wysna", "go", "rustc", "cargo", "python", "node", "java", "javac")
    for name in executables:
        parser.add_argument(
            "--" + name,
            default=sys.executable if name == "python" else shutil.which(name),
        )
    parser.add_argument("--cc", default=default_cc_executable(), help="C99 compiler (clang/gcc)")
    parser.add_argument("--no-c", action="store_true", help="skip C hardware reference even if clang/cc is found")
    parser.add_argument("--zero", default=default_zero_executable(), help="optional path to ZeroLang 'zero' CLI")
    parser.add_argument("--no-zero", action="store_true", help="skip ZeroLang even if installed on PATH or ~/.zero/bin/zero")
    parser.add_argument("--cargo-home", type=Path)
    parser.add_argument("--baseline-wysna", metavar="EXECUTABLE")
    parser.add_argument("--jackson", required=True, type=Path, help="path to jackson-core-2.21.5.jar")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--workloads", default="all", help="all, core, extended, or comma-separated suite names")
    parser.add_argument("--samples", default=30, type=int)
    parser.add_argument("--build-samples", default=5, type=int)
    options = parser.parse_args()
    try:
        options.selected_suites = resolve_selected_workloads(options.workloads)
    except ValueError as error:
        parser.error(str(error))
    if options.samples < 3 or options.build_samples < 3:
        parser.error("use at least three samples")
    if not all(getattr(options, name) for name in executables):
        parser.error("provide executable paths for wysna, go, rustc, cargo, python, node, java, javac")
    if options.no_zero:
        options.zero = None
    if options.no_c:
        options.cc = None
    if not hasattr(os, "wait4"):
        parser.error("the benchmark requires wait4 for process RSS measurements")
    options.jackson = options.jackson.resolve()
    try:
        with options.jackson.open("rb") as dependency:
            checksum = hashlib.file_digest(dependency, "sha256").hexdigest()
    except OSError as error:
        parser.error(str(error))
    if checksum != JACKSON_SHA256:
        parser.error("Jackson dependency does not match the pinned SHA-256")
    for name in (*executables, "cc", "baseline_wysna", "zero"):
        value = getattr(options, name)
        if value:
            executable = shutil.which(value)
            if not executable:
                parser.error(f"executable not found: {value}")
            setattr(options, name, str(Path(executable).absolute()))
    return options


def run(command, cwd, env, stdin=None):
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        start = time.perf_counter_ns()
        child = subprocess.Popen(command, cwd=cwd, env=env, stdin=stdin, stdout=stdout, stderr=stderr)
        _, status, usage = os.wait4(child.pid, 0)
        elapsed = (time.perf_counter_ns() - start) / 1e6
        child.returncode = os.waitstatus_to_exitcode(status)
        stdout.seek(0)
        stderr.seek(0)
        multiplier = 1 if sys.platform == "darwin" else 1024
        return {
            "ms": elapsed,
            "rss": usage.ru_maxrss * multiplier,
            "exit": child.returncode,
            "stdout": stdout.read().decode(errors="replace"),
            "stderr": stderr.read().decode(errors="replace"),
        }


def assert_output(sample, output, status=0, label=""):
    assert sample["exit"] == status and sample["stdout"].strip() == output, (label, output, sample)


def pct(values, level):
    return statistics.quantiles(values, n=100, method="inclusive")[level - 1]


def summarize(samples):
    times = [sample["ms"] for sample in samples]
    return {
        "n": len(samples),
        "p50_ms": statistics.median(times),
        "p95_ms": pct(times, 95),
        "stddev_ms": statistics.stdev(times) if len(times) >= 2 else 0.0,
        "min_ms": min(times),
        "p50_rss_bytes": statistics.median(sample["rss"] for sample in samples),
        "samples": [[round(sample["ms"], 5), sample["rss"]] for sample in samples],
    }


def _reference_nbody_energy(steps: int) -> tuple[int, int]:
    import math
    pi = 3.141592653589793
    solar_mass = 4.0 * pi * pi
    days_per_year = 365.24
    bodies = [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, solar_mass],
        [4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
         1.66007664274403694e-03 * days_per_year, 7.69901118419740425e-03 * days_per_year,
         -6.90460016972063023e-05 * days_per_year, 9.54791938424326609e-04 * solar_mass],
        [8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
         -2.76742510726862411e-03 * days_per_year, 4.99852801234917238e-03 * days_per_year,
         2.30417297573763929e-05 * days_per_year, 2.85885980666130812e-04 * solar_mass],
        [1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
         2.96460137564761618e-03 * days_per_year, 2.37847173959480950e-03 * days_per_year,
         -2.96589568540237556e-05 * days_per_year, 4.36624404335156298e-05 * solar_mass],
        [1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
         2.68067772490389322e-03 * days_per_year, 1.62824170038242295e-03 * days_per_year,
         -9.51592254519715870e-05 * days_per_year, 5.15138902046611451e-05 * solar_mass],
    ]
    px = sum(b[3] * b[6] for b in bodies)
    py = sum(b[4] * b[6] for b in bodies)
    pz = sum(b[5] * b[6] for b in bodies)
    bodies[0][3] = -px / solar_mass
    bodies[0][4] = -py / solar_mass
    bodies[0][5] = -pz / solar_mass

    def energy():
        e = 0.0
        for i in range(5):
            bi = bodies[i]
            e += 0.5 * bi[6] * (bi[3] * bi[3] + bi[4] * bi[4] + bi[5] * bi[5])
            for j in range(i + 1, 5):
                bj = bodies[j]
                dx = bi[0] - bj[0]
                dy = bi[1] - bj[1]
                dz = bi[2] - bj[2]
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                e -= (bi[6] * bj[6]) / dist
        return e

    e0 = energy()
    dt = 0.01
    for _ in range(steps):
        for i in range(5):
            bi = bodies[i]
            for j in range(i + 1, 5):
                bj = bodies[j]
                dx = bi[0] - bj[0]
                dy = bi[1] - bj[1]
                dz = bi[2] - bj[2]
                d2 = dx * dx + dy * dy + dz * dz
                mag = dt / (d2 * math.sqrt(d2))
                mi = bj[6] * mag
                mj = bi[6] * mag
                bi[3] -= dx * mi
                bi[4] -= dy * mi
                bi[5] -= dz * mi
                bj[3] += dx * mj
                bj[4] += dy * mj
                bj[5] += dz * mj
        for bi in bodies:
            bi[0] += dt * bi[3]
            bi[1] += dt * bi[4]
            bi[2] += dt * bi[5]
    e1 = energy()
    return int(round(e0 * 1e9)), int(round(e1 * 1e9))


def _reference_mandelbrot(size: int) -> tuple[int, int]:
    inside = 0
    weighted = 0
    inv_size = 1.0 / float(size)
    for y in range(size):
        ci = 2.0 * float(y) * inv_size - 1.0
        for x in range(size):
            cr = 2.0 * float(x) * inv_size - 1.5
            zr = 0.0
            zi = 0.0
            escaped = False
            for _ in range(50):
                zr2 = zr * zr
                zi2 = zi * zi
                if zr2 + zi2 > 4.0:
                    escaped = True
                    break
                zi = 2.0 * zr * zi + ci
                zr = zr2 - zi2 + cr
            if not escaped:
                inside += 1
                weighted = (weighted + y * size + x + 1) % 1000000007
    return inside, weighted


def _reference_matmul(n: int) -> tuple[int, int]:
    a = [((i * 31 + j * 17) % 100) / 100.0 for i in range(n) for j in range(n)]
    b = [((i * 13 + j * 29) % 100) / 100.0 for i in range(n) for j in range(n)]
    c = [0.0] * (n * n)
    for i in range(n):
        row = i * n
        for k in range(n):
            aik = a[row + k]
            krow = k * n
            for j in range(n):
                c[row + j] += aik * b[krow + j]
    trace = sum(c[i * n + i] for i in range(n))
    total = sum(c)
    return int(round(trace * 1000.0)), int(round(total * 10.0))


def _reference_sieve(limit: int) -> tuple[int, int]:
    flags = bytearray([1]) * (limit + 1)
    flags[0] = 0
    flags[1] = 0
    p = 2
    while p * p <= limit:
        if flags[p]:
            for m in range(p * p, limit + 1, p):
                flags[m] = 0
        p += 1
    primes = [k for k in range(2, limit + 1) if flags[k]]
    return len(primes), sum(primes) % 1000000007


def fixture_set(directory, selected=ALL_WORKLOADS):
    fixtures = {}
    selected_set = set(selected)

    if "json" in selected_set:
        for count in (1000, 10000):
            records = [
                {"id": index if index % 17 else -index, "units": index * 137 % 1201 - 100, "active": index % 7 != 0}
                for index in range(1, count + 1)
            ]
            valid = [row for row in records if row["id"] > 0 and row["active"] and 0 <= row["units"] <= 1000]
            path = directory / f"payload-{count}.json"
            payload = json.dumps(records, separators=(",", ":")).encode("ascii")
            path.write_bytes(payload)
            fixtures[f"json_{count}"] = {
                "suite": "json",
                "args": [str(path)],
                "expected": f"{len(valid)} {count-len(valid)} {sum(row['units'] for row in valid)}",
                "records": count,
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        for name, source in (
            ("truncated", '[{"id":1,"units":8,"active":true}'),
            ("typed", '[{"id":1,"units":"8","active":true}]'),
        ):
            (directory / f"invalid-{name}.json").write_text(source, encoding="utf-8")

    if "ledger" in selected_set:
        for count in (1000, 20000):
            fixtures[f"ledger_{count}"] = {
                "suite": "ledger",
                "args": [str(count)],
                "expected": f"{count+1} {7+sum(index%1000+1 for index in range(1,count+1))} true",
                "records": count * 2,
            }

    if "startup" in selected_set:
        fixtures["startup"] = {"suite": "startup", "args": [], "expected": "ready", "records": 0}

    if "nbody" in selected_set:
        steps = 500000
        e0_q, e1_q = _reference_nbody_energy(steps)
        fixtures["nbody_500k"] = {
            "suite": "nbody",
            "args": [str(steps)],
            "expected": f"{e0_q} {e1_q}",
            "records": steps,
        }

    if "mandelbrot" in selected_set:
        size = 401
        inside, weighted = _reference_mandelbrot(size)
        fixtures["mandelbrot_401"] = {
            "suite": "mandelbrot",
            "args": [str(size)],
            "expected": f"{inside} {weighted}",
            "records": size * size,
        }

    if "sieve" in selected_set:
        count, psum = _reference_sieve(100000)
        fixtures["sieve_100k_x20"] = {
            "suite": "sieve",
            "args": [],
            "expected": f"{count} {psum}",
            "records": 2000000,
        }

    if "matmul" in selected_set:
        size = 128
        trace_q, total_q = _reference_matmul(size)
        fixtures["matmul_128"] = {
            "suite": "matmul",
            "args": [str(size)],
            "expected": f"{trace_q} {total_q}",
            "records": size * size,
        }

    if "binary_trees" in selected_set:
        max_depth = 14
        min_depth = 4
        long_lived = (1 << (max_depth + 1)) - 1
        total_check = 0
        for depth in range(min_depth, max_depth + 1, 2):
            iterations = 1 << (max_depth - depth + min_depth)
            nodes_per_tree = (1 << (depth + 1)) - 1
            total_check += iterations * nodes_per_tree
        fixtures["binary_trees_14"] = {
            "suite": "binary_trees",
            "args": [str(max_depth)],
            "expected": f"{long_lived} {total_check}",
            "records": total_check + long_lived,
        }

    if "storage" in selected_set:
        depth = 7
        rounds = 5
        nodes_per_tree = (4 ** (depth + 1) - 1) // 3
        fixtures["storage_7"] = {
            "suite": "storage",
            "args": [str(depth), str(rounds)],
            "expected": str(nodes_per_tree * rounds),
            "records": nodes_per_tree * rounds,
        }

    if "base64" in selected_set:
        raw = bytes((i * 73 + 19) % 256 for i in range(16384))
        enc_len = len(py_base64.b64encode(raw))
        raw_sum = sum(raw)
        rounds = 40
        fixtures["base64_16k_x40"] = {
            "suite": "base64",
            "args": [],
            "expected": f"{enc_len * rounds} {raw_sum * rounds}",
            "records": len(raw) * rounds,
            "bytes": len(raw),
        }

    if "csv_agg" in selected_set:
        regions = ("NA", "EU", "APAC", "LATAM")
        cats = ('"retail,core"', '"cloud,ops"', "enterprise", '"partner,tier"')
        csv_path = directory / "payload-25000.csv"
        lines = ["id,region,category,units,active\n"]
        sums = {"NA": 0, "EU": 0, "APAC": 0, "LATAM": 0}
        accepted = 0
        for i in range(1, 25001):
            row_id = i if i % 19 else -i
            region = regions[i % 4]
            cat = cats[i % 4]
            units = (i * 97) % 1000
            active = "true" if i % 5 != 0 else "false"
            lines.append(f"{row_id},{region},{cat},{units},{active}\n")
            if row_id > 0 and active == "true":
                accepted += 1
                sums[region] += units
        payload_bytes = "".join(lines).encode("ascii")
        csv_path.write_bytes(payload_bytes)
        fixtures["csv_agg_25000"] = {
            "suite": "csv_agg",
            "args": [str(csv_path)],
            "expected": f"{accepted} {sums['NA']} {sums['EU']} {sums['APAC']} {sums['LATAM']}",
            "records": 25000,
            "bytes": len(payload_bytes),
            "sha256": hashlib.sha256(payload_bytes).hexdigest(),
        }

    return fixtures


def scoped_environment(options, work):
    keep = {"PATH", "LANG", "LC_ALL", "TMPDIR", "TMP", "TEMP", "SDKROOT", "DEVELOPER_DIR"}
    env = {key: value for key, value in os.environ.items() if key in keep}
    caches = {
        key: work / name
        for key, name in [
            ("GOCACHE", "go-cache"),
            ("CARGO_TARGET_DIR", "cargo-target"),
            ("ZIG_GLOBAL_CACHE_DIR", "zig-global"),
            ("ZIG_LOCAL_CACHE_DIR", "zig-local"),
            ("WYSNA_CACHE_HOME", "wysna-cache"),
            ("WYSNA_BASELINE_CACHE", "wysna-baseline-cache"),
            ("PYTHONPYCACHEPREFIX", "pycache"),
        ]
    }
    for path in caches.values():
        path.mkdir()
    env.update({key: str(path) for key, path in caches.items()})
    env.update(
        GOTOOLCHAIN="local",
        GOPROXY="off",
        GOSUMDB="off",
        GOENV="off",
        GOWORK="off",
        RUSTC=str(options.rustc),
    )
    if options.cargo_home:
        env["CARGO_HOME"] = str(options.cargo_home.resolve())
    return env, caches


def java_classpath(options, suite, output):
    paths = [str(output)]
    if suite == "json":
        paths.append(str(options.jackson))
    return os.pathsep.join(paths)


def launch_command(options, language, suite, directory, output):
    if language == "java":
        return [options.java, "-cp", java_classpath(options, suite, output), "Main"]
    if language in COMPILED:
        return [str(output)]
    executable = options.python if language == "python" else options.node
    return [executable, str(directory / FILES[language])]


def build(options, language, case, directory, output, env, caches):
    if language == C_LANG:
        command = [options.cc, "-O3", "-std=c99", "main.c", "-lm", "-o", str(output)]
    elif language in ("wysna", BASELINE):
        executable = options.wysna if language == "wysna" else options.baseline_wysna
        if language == BASELINE:
            env = {**env, "WYSNA_CACHE_HOME": str(caches["WYSNA_BASELINE_CACHE"])}
        command = [executable, "build", "main.wysna", "--profile", "release", "-o", str(output)]
    elif language == ZEROLANG:
        command = [options.zero, "build", "--emit", "exe", "--profile", "release-fast", "--out", str(output), "."]
    elif language == "go":
        command = [options.go, "build", "-o", str(output), "." if (directory / "go.mod").is_file() else "main.go"]
    elif language == "java":
        output.mkdir(exist_ok=True)
        sources = sorted(path.name for path in directory.glob("*.java"))
        command = [options.javac, "-encoding", "UTF-8", "-cp", java_classpath(options, case, output), "-d", str(output), *sources]
    else:
        if (directory / "Cargo.toml").is_file():
            command = [options.cargo, "build", "--release", "--locked", "--offline"]
        else:
            command = [options.rustc, "-C", "opt-level=3", "main.rs", "-o", str(output)]
    sample = run(command, directory, env)
    assert sample["exit"] == 0, (language, case, sample)
    if language == "rust" and (directory / "Cargo.toml").is_file():
        shutil.copy2(caches["CARGO_TARGET_DIR"] / "release" / CARGO_BINARIES[case], output)
    assert (output / "Main.class" if language == "java" else output).is_file(), (language, case)
    return sample


def startup_edit(options, language, directory, output, env, caches):
    source = directory / FILES[language]
    original = source.read_text(encoding="utf-8")
    assert original.count("ready") == 1
    do_build = language in COMPILED
    results = []
    try:
        for sample_id in range(options.build_samples + 1):
            message = f"ready-{sample_id + 100}"
            source.write_text(original.replace("ready", message), encoding="utf-8")
            if do_build:
                sample = build(options, language, "startup", directory, output, env, caches)
                command = launch_command(options, language, "startup", directory, output)
                checked = run(command, directory, env)
                assert_output(checked, message)
            elif language == "python":
                sample = run([options.python, "-m", "py_compile", str(source)], directory, env)
            else:
                sample = run([options.node, "--check", str(source)], directory, env)
            assert sample["exit"] == 0, sample
            results.append(sample)
    finally:
        source.write_text(original, encoding="utf-8")
    kind = "release_rebuild" if do_build else "syntax_check"
    if language == "java":
        kind = "bytecode_rebuild"
    return {"kind": kind, **summarize(results[1:])}


def diagnostics(options, work, env, active_languages):
    directory = work / "diagnostics"
    directory.mkdir()
    sources = {
        "c": 'int main(void) { int value = "wrong"; return value; }\n',
        "wysna": 'let value: int = "wrong"\nprint(value)\n',
        "go": 'package main\nvar value int = "wrong"\nfunc main() {}\n',
        "rust": 'fn main() { let value: i64 = "wrong"; println!("{value}"); }\n',
        "python": 'value: int = "wrong"\nprint(value)\n',
        "javascript": 'const value = "wrong";\nconsole.log(value);\n',
        "java": 'public final class Main { int value = "wrong"; }\n',
    }
    peer_langs = [lang for lang in active_languages if lang in sources]
    for language in peer_langs:
        (directory / FILES[language]).write_text(sources[language], encoding="utf-8")
    commands = {
        "c": [options.cc, "-std=c99", "-fsyntax-only", "-Werror", FILES["c"]] if options.cc else [],
        "wysna": [options.wysna, "check", FILES["wysna"], "--output-format=json-v1"],
        "go": [options.go, "build", "-json", FILES["go"]],
        "rust": [options.rustc, "--crate-name", "bad_type", "--emit=metadata", "--error-format=json", FILES["rust"]],
        "python": [options.python, "-m", "py_compile", FILES["python"]],
        "javascript": [options.node, "--check", FILES["javascript"]],
        "java": [options.javac, "-XDrawDiagnostics", FILES["java"]],
    }
    results = {}
    for language in peer_langs:
        result = run(commands[language], directory, env)
        assert result["exit"] == (0 if language in ("python", "javascript") else 1), (language, result)
        for stream in ("stdout", "stderr"):
            result[stream] = result[stream].replace(str(work), "<workspace>")
        results[language] = {**result, "command": commands[language][1:], "source": sources[language]}
    if ZEROLANG in active_languages:
        zero_source = 'pub fn main(world: World) -> Void raises {\n    let value: i64 = "wrong"\n    check world.out.write("x\\n")\n}\n'
        zero_dir = directory / "zerolang_probe"
        shutil.copytree(CASES / ZEROLANG / "startup", zero_dir)
        (zero_dir / FILES[ZEROLANG]).write_text(zero_source, encoding="utf-8")
        zero_cmd = [options.zero, "check", "--json", "."]
        result = run(zero_cmd, zero_dir, env)
        assert result["exit"] == 1, (ZEROLANG, result)
        for stream in ("stdout", "stderr"):
            result[stream] = result[stream].replace(str(work), "<workspace>")
        results[ZEROLANG] = {**result, "command": zero_cmd[1:], "source": zero_source}
    return results


def main():
    options = arguments()
    base_languages = tuple(lang for lang in LANGUAGES if lang != C_LANG or options.cc)
    active_languages = (*base_languages, ZEROLANG) if options.zero else base_languages
    variants = (*active_languages, BASELINE) if options.baseline_wysna else active_languages
    selected = options.selected_suites

    with tempfile.TemporaryDirectory(prefix="wysna-cross-language-run-") as temporary:
        work = Path(temporary)
        codes = work / "cases"
        shutil.copytree(CASES, codes)
        if options.baseline_wysna:
            shutil.copytree(codes / "wysna", codes / BASELINE)
        bin_dir = work / "bin"
        bin_dir.mkdir()
        inputs = work / "inputs"
        inputs.mkdir()
        fixtures = fixture_set(inputs, selected)
        env, caches = scoped_environment(options, work)
        randomizer = random.Random(31973)

        cold = {}
        warm = {}
        sizes = defaultdict(dict)
        launch = {}
        source_sizes = defaultdict(dict)
        for language in variants:
            for suite in supported_suites(language, selected):
                files = [
                    path
                    for path in (codes / case_root_for(language) / suite).rglob("*")
                    if path.suffix in (".c", ".wysna", ".go", ".rs", ".py", ".cjs", ".java", ".0")
                ]
                source_sizes[language][suite] = {
                    "bytes": sum(path.stat().st_size for path in files),
                    "nonblank_lines": sum(
                        sum(bool(line.strip()) for line in path.read_text().splitlines())
                        for path in files
                    ),
                    "files": len(files),
                }

        if "json" in selected:
            cold_order = [
                language
                for language in variants
                if language in COMPILED and "json" in supported_suites(language, selected)
            ]
            randomizer.shuffle(cold_order)
            for language in cold_order:
                directory = codes / case_root_for(language) / "json"
                output = bin_dir / f"{language}-json"
                cold[language] = build(options, language, "json", directory, output, env, caches)["ms"]
                print(f"{language} JSON cold build: {cold[language]:.0f} ms", flush=True)
        else:
            cold_order = []

        order = list(variants)
        randomizer.shuffle(order)
        for language in order:
            for suite in supported_suites(language, selected):
                directory = codes / case_root_for(language) / suite
                output = bin_dir / f"{language}-{suite}"
                if language in COMPILED:
                    if suite != "json":
                        build(options, language, suite, directory, output, env, caches)
                    file_paths = list(output.glob("*.class")) if language == "java" else [output]
                    sizes[language][suite] = sum(path.stat().st_size for path in file_paths)
                launch[(language, suite)] = launch_command(options, language, suite, directory, output)
            if "startup" in selected:
                warm[language] = startup_edit(
                    options, language, codes / case_root_for(language) / "startup",
                    bin_dir / f"{language}-edited", env, caches,
                )
                print(f"{language} edited CLI p50: {warm[language]['p50_ms']:.2f} ms", flush=True)

        validations = {}
        for language in variants:
            suites = supported_suites(language, selected)
            count = 0
            for name, fixture in fixtures.items():
                if fixture["suite"] not in suites:
                    continue
                command = [*launch[(language, fixture["suite"])], *fixture["args"]]
                assert_output(run(command, work, env), fixture["expected"], label=f"{language}:{name}")
                count += 1
            if "json" in suites:
                for invalid in ("truncated", "typed"):
                    command = [*launch[(language, "json")], str(inputs / f"invalid-{invalid}.json")]
                    assert_output(run(command, work, env), "", 2)
                    count += 1
            if "ledger" in suites:
                assert_output(run([*launch[(language, "ledger")], "0"], work, env), "", 2)
                count += 1
            validations[language] = count
        print(f"All {len(variants)} toolchain variants passed workload output and exit-code checks.", flush=True)

        series = defaultdict(lambda: defaultdict(list))
        runtime_first_orders = {}
        for name, fixture in fixtures.items():
            order_seed = [lang for lang in variants if fixture["suite"] in supported_suites(lang, selected)]
            randomizer.shuffle(order_seed)
            runtime_first_orders[name] = order_seed
            for repetition in range(options.samples + 3):
                shift = repetition % len(order_seed)
                order = order_seed[shift:] + order_seed[:shift]
                for language in order:
                    command = [*launch[(language, fixture["suite"])], *fixture["args"]]
                    sample = run(command, work, env)
                    assert_output(sample, fixture["expected"])
                    if repetition >= 3:
                        series[name][language].append(sample)
            print(f"{name}: {options.samples} recorded runs per language", flush=True)

        executables = {
            "wysna": options.wysna,
            "go": options.go,
            "rust": options.rustc,
            "python": options.python,
            "javascript": options.node,
            "java": options.java,
        }
        if options.cc:
            executables[C_LANG] = options.cc
        if options.zero:
            executables[ZEROLANG] = options.zero
        if options.baseline_wysna:
            executables[BASELINE] = options.baseline_wysna
        versions = {}
        for language, executable in executables.items():
            flag = "version" if language == "go" else "--version"
            version = run([executable, flag], work, env)
            assert version["exit"] == 0, (language, version)
            versions[language] = (version["stdout"] or version["stderr"]).splitlines()[0].strip()
        probes = diagnostics(options, work, env, active_languages)
        if sys.platform == "darwin":
            host = run(["/usr/sbin/sysctl", "machdep.cpu.brand_string", "hw.model", "hw.ncpu", "hw.memsize"], work, env)
            os_info = run(["/usr/bin/sw_vers"], work, env)
            hardware = host["stdout"].strip() if host["exit"] == 0 else platform.machine()
            system = os_info["stdout"].strip() if os_info["exit"] == 0 else platform.platform()
        else:
            hardware = f"{platform.machine()}, {os.cpu_count()} logical CPUs"
            system = platform.platform()
        sdks = {}
        for language in ("wysna", BASELINE):
            if language not in executables:
                continue
            manifest_path = Path(executables[language]).resolve().parent.parent / "native-sdk.json"
            manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
            sdks[language] = {key: manifest.get(key) for key in ("source_commit", "source_dirty", "target")}
        selected_set = set(selected)
        unsupported = {
            lang: {k: v for k, v in reasons.items() if k in selected_set}
            for lang, reasons in UNSUPPORTED_REASONS.items()
            if lang in variants and any(k in selected_set for k in reasons)
        }
        result = {
            "hardware": hardware,
            "os": system,
            "versions": versions,
            "wysna_sdks": sdks,
            "java_dependency": {
                "package": "com.fasterxml.jackson.core:jackson-core:2.21.5",
                "bytes": options.jackson.stat().st_size,
                "sha256": JACKSON_SHA256,
            },
            "protocol": {
                "samples": options.samples,
                "build_samples": options.build_samples,
                "warmups": 3,
                "order_seed": 31973,
                "workloads": list(selected),
                "cold_json_order": cold_order,
                "runtime_first_orders": runtime_first_orders,
            },
            "validation_checks": validations,
            "fixtures": {
                name: {key: val for key, val in fixture.items() if key != "args"}
                for name, fixture in fixtures.items()
            },
            "runtime": {
                name: {language: summarize(values) for language, values in languages.items()}
                for name, languages in series.items()
            },
            "cold_json_build_ms": cold,
            "edited_cli": warm,
            "java_class_bytes": sizes.pop("java", {}),
            "binary_bytes": sizes,
            "source": source_sizes,
            "diagnostics": probes,
            "unsupported_workloads": unsupported,
        }
        options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
