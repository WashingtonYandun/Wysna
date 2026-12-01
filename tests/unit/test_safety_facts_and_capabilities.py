"""Tests for wysna.safety-facts/1, explicit check capability policy, audit-ops showcase, and VS Code sync."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from compiler.Bootstrap import ensure_selfhost_compiler_binary
from tests.unit.test_phase5_native_agent_autonomy import McpLineClient
from tooling.McpServer import McpServer, ToolError

SCHEMA_PATH = ROOT / "schemas/wysna-tool-result.v1.schema.json"
SEED = [sys.executable, str(ROOT / "main.py")]


@pytest.fixture(scope="module")
def schema_doc():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def selfhost_bin():
    return [ensure_selfhost_compiler_binary(str(ROOT))]


def _validate_envelope(payload: dict, schema_doc: dict):
    try:
        jsonschema = importlib.import_module("jsonschema")
        validator_cls = getattr(jsonschema, "Draft202012Validator", None)
        if validator_cls is not None:
            validator_cls.check_schema(schema_doc)
            validator_cls(schema_doc).validate(payload)
    except ImportError:
        pass
    facts = payload.get("safety_facts")
    assert isinstance(facts, dict), payload
    for key in schema_doc["$defs"]["SafetyFacts"]["required"]:
        assert key in facts, (key, facts)
    assert facts["schema_version"] == "wysna.safety-facts/1"
    assert facts["memory_model"] == "arc+cow"


def _run_check(cli: list[str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cli + ["check", "--output-format=json-v1", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def _mcp_check(cli: list[str], root: Path, arguments: dict) -> dict:
    if cli == SEED:
        raw = McpServer(str(root)).handle({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "wysna_check", "arguments": arguments},
        })["result"]["content"][0]["text"]
        return json.loads(raw)
    with subprocess.Popen(
        cli + ["mcp", "--root", str(root)],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        try:
            client = McpLineClient(proc)
            assert "serverInfo" in client.request("initialize", {})["result"]
            _, payload = client.call_tool("wysna_check", arguments)
            return payload
        finally:
            proc.kill()
            proc.wait(timeout=10)


def test_safety_facts_schema_and_parity_across_programs(tmp_path: Path, schema_doc: dict, selfhost_bin: list[str]):
    pure = tmp_path / "pure.wysna"
    pure.write_text("fn add(a: int, b: int) -> int { return a + b }\nfn main() -> unit { let _ = add(1, 2) }\n", encoding="utf-8")

    contracts = tmp_path / "contracts.wysna"
    contracts.write_text(
        "fn bounded(a: int, b: int) -> int\n"
        "    requires a > 0, b > 0\n"
        "    ensures result >= 2\n"
        "{\n"
        "    if a > b { return a + b }\n"
        "    return a + b\n"
        "}\n"
        "fn main() -> unit { print(bounded(1, 2)) }\n",
        encoding="utf-8",
    )

    cyclic = tmp_path / "cyclic.wysna"
    cyclic.write_text(
        "class NodeA { next: NodeB? fn init() { this.next = None } }\n"
        "class NodeB { back: NodeA? fn init() { this.back = None } }\n"
        "fn main() -> unit { let _a = NodeA() }\n",
        encoding="utf-8",
    )

    weak_broken = tmp_path / "weak_broken.wysna"
    weak_broken.write_text(
        "class NodeA { next: NodeB? fn init() { this.next = None } }\n"
        "class NodeB { back: Weak[NodeA] fn init() { this.back = weak(NodeA()) } }\n"
        "fn main() -> unit { let _a = NodeA() }\n",
        encoding="utf-8",
    )

    untrusted = tmp_path / "untrusted.wysna"
    untrusted.write_text(
        'extern "C" fn custom_ffi(x: int) -> int\n'
        "fn main() -> unit { print(custom_ffi(1)) }\n",
        encoding="utf-8",
    )

    bad_type = tmp_path / "bad_type.wysna"
    bad_type.write_text('fn main() -> unit { let x: int = "oops" }\n', encoding="utf-8")

    audit_main = ROOT / "examples/audit-ops/src/main.wysna"

    cases = [
        (pure, 0, {"checked": True, "capabilities": [], "untrusted_externs": [], "arc_cycles": 0, "contracts": 0}),
        (contracts, 0, {"checked": True, "capabilities": ["stdio"], "untrusted_externs": [], "arc_cycles": 0, "contracts": 3}),
        (cyclic, 0, {"checked": True, "capabilities": [], "untrusted_externs": [], "arc_cycles": 1, "contracts": 0}),
        (weak_broken, 0, {"checked": True, "capabilities": [], "untrusted_externs": [], "arc_cycles": 0, "contracts": 0}),
        (untrusted, 0, {"checked": True, "capabilities": ["native-ffi", "stdio"], "untrusted_externs": ["custom_ffi"], "arc_cycles": 0, "contracts": 0}),
        (bad_type, 1, {"checked": False, "capabilities": [], "untrusted_externs": [], "arc_cycles": 0, "contracts": 0}),
    ]

    for source, expected_rc, expected in cases:
        seed_res = _run_check(SEED, str(source))
        self_res = _run_check(selfhost_bin, str(source))
        assert seed_res.returncode == expected_rc, (source, seed_res.stdout, seed_res.stderr)
        assert self_res.returncode == expected_rc, (source, self_res.stdout, self_res.stderr)
        seed_json = json.loads(seed_res.stdout)
        self_json = json.loads(self_res.stdout)
        _validate_envelope(seed_json, schema_doc)
        _validate_envelope(self_json, schema_doc)
        assert seed_json["safety_facts"] == self_json["safety_facts"], (source, seed_json, self_json)
        for k, v in expected.items():
            assert seed_json["safety_facts"][k] == v, (source, k, seed_json["safety_facts"])

    seed_audit = json.loads(_run_check(SEED, str(audit_main)).stdout)
    self_audit = json.loads(_run_check(selfhost_bin, str(audit_main)).stdout)
    compiler_engine_audit = json.loads(_run_check(SEED, "--engine=compiler", str(audit_main)).stdout)
    _validate_envelope(seed_audit, schema_doc)
    _validate_envelope(self_audit, schema_doc)
    _validate_envelope(compiler_engine_audit, schema_doc)
    assert seed_audit["safety_facts"] == self_audit["safety_facts"] == compiler_engine_audit["safety_facts"]
    assert "filesystem.read" in seed_audit["safety_facts"]["capabilities"]
    assert seed_audit["safety_facts"]["contracts"] > 0


def test_check_capability_policy_seed_and_selfhost(tmp_path: Path, schema_doc: dict, selfhost_bin: list[str]):
    fs_prog = tmp_path / "reader.wysna"
    fs_prog.write_text(
        'fn main() -> unit {\n'
        '    let text = read_file("missing.txt") else err { "" }\n'
        '    print(len(text))\n'
        '}\n',
        encoding="utf-8",
    )

    for cli, extra in ((SEED, []), (selfhost_bin, []), (SEED, ["--engine=compiler"])):
        # Allowed explicitly (space-separated form)
        allowed = _run_check(cli, *extra, "--allow", "filesystem.read,stdio", str(fs_prog))
        assert allowed.returncode == 0, (cli, allowed.stdout, allowed.stderr)
        allowed_json = json.loads(allowed.stdout)
        _validate_envelope(allowed_json, schema_doc)
        assert allowed_json["safety_facts"]["policy"] == {
            "mode": "allow",
            "capabilities": ["filesystem.read", "stdio"],
            "passed": True,
            "violations": [],
        }

        # Denied explicitly (= form) -> exit 1 with W5006 and safety_facts
        denied = _run_check(cli, *extra, "--deny=filesystem.read", str(fs_prog))
        assert denied.returncode == 1, (cli, denied.stdout, denied.stderr)
        denied_json = json.loads(denied.stdout)
        _validate_envelope(denied_json, schema_doc)
        assert denied_json["status"] == "diagnostic_error"
        assert [d["code"] for d in denied_json["diagnostics"]] == ["W5006"]
        assert denied_json["safety_facts"]["checked"] is True
        assert denied_json["safety_facts"]["policy"] == {
            "mode": "deny",
            "capabilities": ["filesystem.read"],
            "passed": False,
            "violations": ["filesystem.read"],
        }

    # Combining --allow and --deny is rejected with usage exit 2
    bad_combo = subprocess.run(
        SEED + ["check", "--allow=stdio", "--deny=network", str(fs_prog)],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert bad_combo.returncode == 2


def test_mcp_wysna_check_capabilities_and_safety_facts(tmp_path: Path, schema_doc: dict, selfhost_bin: list[str]):
    src = 'fn main() -> unit { print("ok") }\n'
    for cli in (SEED, selfhost_bin):
        allowed = _mcp_check(cli, tmp_path, {"source": src, "allow_capabilities": ["stdio"]})
        _validate_envelope(allowed, schema_doc)
        assert allowed["status"] == "ok"
        assert allowed["safety_facts"]["policy"]["passed"] is True

        denied = _mcp_check(cli, tmp_path, {"source": src, "deny_capabilities": ["stdio"]})
        _validate_envelope(denied, schema_doc)
        assert denied["status"] == "diagnostic_error"
        assert [d["code"] for d in denied["diagnostics"]] == ["W5006"]
        assert denied["safety_facts"]["policy"] == {
            "mode": "deny",
            "capabilities": ["stdio"],
            "passed": False,
            "violations": ["stdio"],
        }

    with pytest.raises(ToolError):
        McpServer(str(tmp_path)).tool_wysna_check(
            {"source": src, "allow_capabilities": ["stdio"], "deny_capabilities": ["stdio"]}
        )


def test_demo_audit_ops_script_runs_end_to_end():
    res = subprocess.run(
        [str(ROOT / "tools/demo_audit_ops.sh")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert "[1/5] Static safety & capability analysis" in res.stdout
    assert "[2/5] Negative capability gate" in res.stdout
    assert "[5/5] Export machine-readable contract schema" in res.stdout
    assert "[OK] audit-ops showcase completed" in res.stdout


def test_vscode_extension_sync_and_syntax():
    ext_dir = ROOT / "editors/vscode-wysna"
    pkg = json.loads((ext_dir / "package.json").read_text(encoding="utf-8"))
    grammar = json.loads((ext_dir / "syntaxes/wysna.tmLanguage.json").read_text(encoding="utf-8"))
    cmds = {c["command"] for c in pkg["contributes"]["commands"]}
    assert {"wysna.projectImpact", "wysna.checkSafetyFacts"} <= cmds
    assert "onCommand:wysna.checkSafetyFacts" in pkg["activationEvents"]
    grammar_text = json.dumps(grammar)
    for token in ("requires", "ensures", "async", "await", "Weak", "Channel", "u8"):
        assert token in grammar_text
    node = shutil.which("node")
    if node:
        chk = subprocess.run([node, "--check", str(ext_dir / "extension.js")], capture_output=True, text=True)
        assert chk.returncode == 0, chk.stderr
