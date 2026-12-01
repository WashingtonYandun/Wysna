"""ZeroLang v0.3.4 semantic tool registry and smoke workspace adapter for bench/agent_scale."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable, Dict, List, Optional, Tuple


def find_zero_binary(explicit: Optional[str] = None) -> Optional[str]:
    """Locate the ZeroLang CLI binary from explicit path, PATH, or ~/.zero/bin/zero."""
    if explicit:
        found = shutil.which(explicit)
        return str(Path(found).resolve()) if found else None
    found = shutil.which("zero")
    if found:
        return str(Path(found).resolve())
    home_bin = Path.home() / ".zero" / "bin" / "zero"
    return str(home_bin.resolve()) if home_bin.is_file() else None


def _run_zero_cli(
    ws: Path,
    cli_args: List[str],
    zero_bin: Optional[str],
    *,
    stdin_text: Optional[str] = None,
    timeout_s: int = 120,
) -> str:
    resolved = find_zero_binary(zero_bin)
    if not resolved:
        return "ToolError: ZeroLang binary ('zero') is not installed"
    proc = subprocess.run(
        [resolved, *cli_args],
        cwd=ws,
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    combined = (proc.stdout or "") + (f"\n[stderr]\n{proc.stderr}" if proc.stderr else "")
    return f"exit={proc.returncode}\n{combined.strip()}"


def register_zerolang_tools(
    reg: Any,
    resolve_confined_path: Callable[[Path | str, str], Path],
    zero_bin: Optional[str] = None,
) -> None:
    """Register ZeroLang graph-native semantic tools onto a ``ToolRegistry``."""

    def tool_zero_query(ws: Path, args: Dict[str, Any]) -> str:
        cli_args = ["query", "--json", "--no-help"]
        if args.get("fn"):
            cli_args.extend(["--fn", str(args["fn"])])
        if args.get("find"):
            cli_args.extend(["--find", str(args["find"])])
        if args.get("refs"):
            cli_args.extend(["--refs", str(args["refs"])])
        if args.get("calls"):
            cli_args.extend(["--calls", str(args["calls"])])
        if args.get("node"):
            cli_args.extend(["--node", str(args["node"])])
        if args.get("handles"):
            cli_args.append("--handles")
        if args.get("full"):
            cli_args.append("--full")
        target = str(args.get("target", ".")).strip() or "."
        resolved = resolve_confined_path(ws, target) if target != "." else ws
        cli_args.append(str(resolved))
        return _run_zero_cli(ws, cli_args, zero_bin)

    def tool_zero_view(ws: Path, args: Dict[str, Any]) -> str:
        cli_args = ["view"]
        if args.get("fn"):
            cli_args.extend(["--fn", str(args["fn"])])
            if args.get("around"):
                cli_args.extend(["--around", str(args["around"])])
            elif args.get("handles"):
                cli_args.append("--handles")
        elif args.get("outline"):
            outline_path = resolve_confined_path(ws, str(args["outline"]))
            cli_args.extend(["--outline", str(outline_path)])
        else:
            return "Error: zero_view requires 'fn' or 'outline'"
        cli_args.append(".")
        return _run_zero_cli(ws, cli_args, zero_bin)

    def tool_zero_patch(ws: Path, args: Dict[str, Any]) -> str:
        cli_args = ["patch", "--json"]
        if args.get("dry_run"):
            cli_args.append("--dry-run")
        cli_args.append(".")
        stdin_text: Optional[str] = None
        if args.get("replace_in_fn"):
            old = args.get("old")
            new = args.get("new")
            if old is None or new is None:
                return "Error: replace_in_fn requires 'old' and 'new'"
            cli_args.extend(["--replace-in-fn", str(args["replace_in_fn"]), "--old", str(old), "--new", str(new)])
        elif args.get("replace_fn"):
            body = args.get("body")
            if body is None:
                return "Error: replace_fn requires 'body'"
            cli_args.extend(["--replace-fn", str(args["replace_fn"]), "--body-file", "-"])
            stdin_text = str(body)
        elif args.get("op"):
            ops = args["op"] if isinstance(args["op"], list) else [args["op"]]
            for op in ops:
                cli_args.extend(["--op", str(op)])
        else:
            return "Error: zero_patch requires 'replace_in_fn', 'replace_fn', or 'op'"
        return _run_zero_cli(ws, cli_args, zero_bin, stdin_text=stdin_text)

    def tool_zero_check(ws: Path, args: Dict[str, Any]) -> str:
        target = str(args.get("target", ".")).strip() or "."
        resolved = resolve_confined_path(ws, target) if target != "." else ws
        return _run_zero_cli(ws, ["check", "--json", str(resolved)], zero_bin)

    def tool_zero_test(ws: Path, args: Dict[str, Any]) -> str:
        cli_args = ["test", "--json"]
        if args.get("filter"):
            cli_args.extend(["--filter", str(args["filter"])])
        cli_args.append(".")
        return _run_zero_cli(ws, cli_args, zero_bin)

    def tool_zero_skills(ws: Path, args: Dict[str, Any]) -> str:
        name = str(args.get("name", "list")).strip()
        if not name or name == "list":
            return _run_zero_cli(ws, ["skills", "list"], zero_bin)
        cli_args = ["skills", "get", name]
        if args.get("topic"):
            cli_args.extend(["--topic", str(args["topic"])])
        return _run_zero_cli(ws, cli_args, zero_bin)

    reg.register("zero_query", '{"fn"?: "name", "find"?: "text", "calls"?: "name", "refs"?: "name", "handles"?: true}', tool_zero_query)
    reg.register("zero_view", '{"fn"?: "name", "around"?: "text", "outline"?: "src/file.0"}', tool_zero_view)
    reg.register("zero_patch", '{"replace_in_fn"?: "fn", "old"?: "txt", "new"?: "txt", "op"?: "patchOp"}', tool_zero_patch)
    reg.register("zero_check", '{"target"?: "."}', tool_zero_check)
    reg.register("zero_test", '{"filter"?: "name"}', tool_zero_test)
    reg.register("zero_skills", '{"name": "agent|language|stdlib|list", "topic"?: "std.json"}', tool_zero_skills)


def generate_zerolang_smoke_project(output_dir: Path, zero_bin: Optional[str] = None) -> Dict[str, Any]:
    """Create a minimal multi-module ZeroLang v0.3.4 workspace (T1-style discount change)."""
    resolved = find_zero_binary(zero_bin)
    if not resolved:
        raise RuntimeError("ZeroLang binary ('zero') is required to build zero.graph")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "src").mkdir(parents=True, exist_ok=True)

    (output_dir / "zero.toml").write_text(
        '[package]\n'
        'name = "zero_scale_smoke"\n'
        'version = "0.1.0"\n'
        'license = "MIT"\n\n'
        '[targets.cli]\n'
        'kind = "exe"\n'
        'main = "src/main.0"\n'
        'defaultTarget = "host"\n'
        'devTarget = "host"\n'
        'releaseProfile = "release-fast"\n\n'
        '[deps]\n\n'
        '[profiles.release-fast]\n'
        'inherits = "release-fast"\n',
        encoding="utf-8",
    )
    (output_dir / "src" / "pricing.0").write_text(
        "pub fn tier_two_discount(subtotal_cents: i64) -> i64 {\n"
        "    return subtotal_cents * 85 / 100\n"
        "}\n\n"
        'test "tier two discount target 25 percent" {\n'
        "    expect tier_two_discount(1000) == 750\n"
        "}\n",
        encoding="utf-8",
    )
    (output_dir / "src" / "main.0").write_text(
        "use pricing\n"
        "use std.fmt\n\n"
        "pub fn main(world: World) -> Void raises {\n"
        "    let net: i64 = tier_two_discount(1000)\n"
        "    var buf: [32]u8 = [0_u8; 32]\n"
        "    let out: Maybe<Span<u8>> = std.fmt.i32(buf, net as i32)\n"
        "    if out.has {\n"
        "        check world.out.write(out.value)\n"
        '        check world.out.write("\\n")\n'
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    imp = subprocess.run([resolved, "import", "--json", "."], cwd=output_dir, capture_output=True, text=True, check=True)
    return json.loads(imp.stdout)


def verify_zerolang_smoke_oracle(workspace: Path, zero_bin: Optional[str] = None) -> Tuple[bool, str]:
    """Run ``zero check``, ``zero test``, and native execution oracle expecting stdout ``750``."""
    resolved = find_zero_binary(zero_bin)
    if not resolved:
        return False, "ZeroLang binary not found"
    chk = subprocess.run([resolved, "check", "--json", "."], cwd=workspace, capture_output=True, text=True, timeout=60)
    if chk.returncode != 0:
        return False, f"zero check failed: {chk.stdout or chk.stderr}"
    tst = subprocess.run([resolved, "test", "--json", "."], cwd=workspace, capture_output=True, text=True, timeout=60)
    if tst.returncode != 0:
        return False, f"zero test failed: {tst.stdout or tst.stderr}"
    exe = workspace / ".zero" / "smoke_oracle_bin"
    bld = subprocess.run(
        [resolved, "build", "--emit", "exe", "--profile", "release-fast", "--out", str(exe), "."],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if bld.returncode != 0 or not exe.is_file():
        return False, f"zero build failed: {bld.stderr or bld.stdout}"
    run_proc = subprocess.run([str(exe)], cwd=workspace, capture_output=True, text=True, timeout=30)
    if run_proc.returncode != 0 or run_proc.stdout.strip() != "750":
        return False, f"unexpected runtime output (exit={run_proc.returncode}): {run_proc.stdout!r}"
    return True, "ok (check, test, run == 750)"
