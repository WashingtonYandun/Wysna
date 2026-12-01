"""ZeroLang v0.3.4 LLM evaluation harness adapter reusing EvaluationHarness models and metrics."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

from bench.ai_eval.harness import EvaluationHarness
from bench.ai_eval.models import Task, TaskTestCase
from bench.ai_eval.providers import AnthropicProvider, GeminiProvider, MockProvider, OpenAICompatibleProvider

DEFAULT_ZERO_MANIFEST = """[package]
name = "ai_eval_task"
version = "0.1.0"
license = "MIT"

[targets.cli]
kind = "exe"
main = "{entrypoint}"
defaultTarget = "host"
devTarget = "host"
releaseProfile = "release-fast"

[deps]

[profiles.release-fast]
inherits = "release-fast"
"""

ZEROLANG_SYSTEM_PROMPT = """You are an expert ZeroLang (v0.3.4) systems engineer.

Key ZeroLang v0.3.4 rules:
1. Entrypoint: `pub fn main(world: World) -> Void raises { ... }`.
2. Output: `check world.out.write("text\\n")` or `check world.err.write("err\\n")`.
3. Declarations: `let` (immutable), `var` (mutable), `const`, `type Name { field: T }`, `enum`, `choice`, `fn`.
4. Strings and Views: `String`, `Span<u8>`, `MutSpan<u8>`, `std.mem.span("...")`, `std.mem.eql(a, b)`.
5. Error handling & Maybe: `Maybe<T>` checked with `if x.has { ... x.value ... }` or `check` / `rescue ... err ...`.
6. Hosted APIs: explicit `std.args.get(idx)`, `std.fs.host()`, caller-owned buffers `[N]u8`.

Always output valid ZeroLang code inside a ```zero code block (or `### src/main.0` headers for multi-file output).
"""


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


class ZeroLangEvaluationHarness(EvaluationHarness):
    """EvaluationHarness adapter targeting the ZeroLang ``zero`` compiler CLI."""

    language_label = "ZeroLang"
    code_fence_tag = "zero"
    system_prompt = ZEROLANG_SYSTEM_PROMPT

    def __init__(
        self,
        repo_root: Optional[str] = None,
        zero_bin: Optional[str] = None,
        max_repair_cycles: int = 3,
        timeout_seconds: float = 20.0,
    ):
        resolved_zero = find_zero_binary(zero_bin)
        super().__init__(
            repo_root=repo_root,
            compiler_cmd=[resolved_zero] if resolved_zero else ["zero"],
            max_repair_cycles=max_repair_cycles,
            timeout_seconds=timeout_seconds,
        )
        self.zero_bin = resolved_zero

    @staticmethod
    def _effective_entrypoint(entrypoint: str) -> str:
        return entrypoint if entrypoint.endswith(".0") else "src/main.0"

    def extract_code_blocks(self, text: str) -> Dict[str, str]:
        """Extract ``.0`` source files from markdown headers or ```zero code blocks."""
        files: Dict[str, str] = {}
        header_pat = re.compile(r"###\s+`?([\w.\-_/]+\.0)`?\s*```(?:zero|zerolang|0)?\n(.*?)```", re.DOTALL)
        for fname, content in header_pat.findall(text):
            files[fname.strip()] = content
        if files:
            return files

        named_pat = re.compile(r"```(?:zero|zerolang|0)[:\s]+([\w.\-_/]+\.0)\n(.*?)```", re.DOTALL)
        for fname, content in named_pat.findall(text):
            files[fname.strip()] = content
        if files:
            return files

        single_pat = re.compile(r"```(?:zero|zerolang|0)?\n(.*?)```", re.DOTALL)
        single = single_pat.findall(text)
        if single:
            inner_hdr = re.compile(r"(?m)^###\s+`?([\w.\-_/]+\.0)`?\s*$")
            parts = inner_hdr.split(single[0])
            if len(parts) >= 3:
                for idx in range(1, len(parts), 2):
                    files[parts[idx].strip()] = parts[idx + 1].lstrip("\r\n")
                if files:
                    return files
            return {"src/main.0": single[0]}

        if "fn main" in text:
            return {"src/main.0": text}
        return {}

    def normalize_entrypoint(self, files: Dict[str, str], task: Task) -> Dict[str, str]:
        target_entry = self._effective_entrypoint(task.entrypoint)
        if len(files) != 1 or target_entry in files:
            return files
        (name, content), = files.items()
        if name in task.fixtures:
            return files
        try:
            self._resolve_confined_path(os.path.dirname(os.path.abspath(target_entry)) or ".", name)
        except ValueError:
            return files
        return {target_entry: content}

    def _ensure_manifest(self, workspace_dir: str, entrypoint: str) -> str:
        eff = self._effective_entrypoint(entrypoint)
        ws = Path(workspace_dir)
        manifest = ws / "zero.toml"
        if not manifest.is_file():
            manifest.write_text(DEFAULT_ZERO_MANIFEST.format(entrypoint=eff), encoding="utf-8")
        return eff

    @staticmethod
    def _parse_zero_json(raw_stdout: str) -> Tuple[Optional[bool], List[Dict[str, Any]]]:
        if not raw_stdout:
            return None, []
        try:
            payload = json.loads(raw_stdout)
        except json.JSONDecodeError:
            return None, []
        if not isinstance(payload, dict):
            return None, []
        diags: List[Dict[str, Any]] = list(payload.get("diagnostics") or [])
        readiness = payload.get("targetReadiness")
        if isinstance(readiness, dict):
            diags.extend(readiness.get("diagnostics") or [])
            ok = bool(payload.get("ok")) and bool(readiness.get("ok", True))
        else:
            ok = bool(payload.get("ok"))
        return ok, diags

    def run_check(self, workspace_dir: str, entrypoint: str) -> Tuple[bool, List[Dict[str, Any]], str]:
        if not self.zero_bin:
            return False, [{"code": "BLD000", "message": "ZeroLang binary not found"}], "zero binary not found"
        self._ensure_manifest(workspace_dir, entrypoint)
        ws = Path(workspace_dir)
        try:
            if not (ws / "zero.graph").is_file():
                imp = subprocess.run(
                    [self.zero_bin, "import", "--json", "."],
                    cwd=workspace_dir,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
                if imp.returncode != 0:
                    ok, diags = self._parse_zero_json(imp.stdout.strip())
                    return False, diags or [{"message": imp.stderr.strip() or imp.stdout.strip()}], imp.stderr.strip()
            chk = subprocess.run(
                [self.zero_bin, "check", "--json", "."],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
            ok, diags = self._parse_zero_json(chk.stdout.strip())
            passed = chk.returncode == 0 and (ok is not False) and not diags
            return passed, diags, chk.stderr.strip()
        except subprocess.TimeoutExpired:
            return False, [{"message": "ZeroLang check timed out"}], "TIMEOUT"
        except Exception as exc:
            return False, [{"message": str(exc)}], str(exc)

    def run_auto_fix(self, workspace_dir: str, files: Dict[str, str]) -> bool:
        return False

    def classify_error(self, stderr: str, diagnostics: List[Dict[str, Any]]) -> str:
        codes = {str(d.get("code", "")).upper() for d in diagnostics}
        combined = (stderr + " " + " ".join(str(d.get("message", "")) for d in diagnostics)).lower()
        if any(c.startswith("PAR") for c in codes) or "syntax" in combined:
            return "syntax"
        if any(c.startswith(("TYP", "ERR", "MEM", "BLD", "TAR")) for c in codes) or "type" in combined:
            return "type"
        if any(c.startswith(("NAM", "STD", "IMP")) for c in codes) or "unknown" in combined:
            return "api_hallucination"
        if "trap:" in combined:
            return "runtime_panic"
        return "oracle_mismatch"

    @staticmethod
    def format_diagnostic_for_prompt(diag: Dict[str, Any]) -> str:
        code = diag.get("code", "ZERO")
        msg = diag.get("message", "")
        line = diag.get("line")
        details = []
        if "expected" in diag and "actual" in diag:
            details.append(f"expected={diag['expected']}, actual={diag['actual']}")
        if diag.get("help"):
            details.append(f"help: {diag['help']}")
        loc = f" (line {line})" if line is not None else ""
        extra = f" [{' | '.join(details)}]" if details else ""
        return f"- [{code}] {msg}{loc}{extra}"

    def run_oracle_tests(
        self,
        workspace_dir: str,
        entrypoint: str,
        test_cases: List[TaskTestCase],
    ) -> Tuple[bool, Optional[str]]:
        if not self.zero_bin:
            return False, "ZeroLang binary not found"
        self._ensure_manifest(workspace_dir, entrypoint)
        bin_path = Path(workspace_dir) / ".zero" / "eval_runner"
        bin_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            build_proc = subprocess.run(
                [self.zero_bin, "build", "--emit", "exe", "--profile", "release-fast", "--out", str(bin_path), "."],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return False, f"Build timed out after {self.timeout_seconds}s"
        if build_proc.returncode != 0 or not bin_path.is_file():
            return False, f"Build failed (exit={build_proc.returncode}): {build_proc.stderr or build_proc.stdout}"

        for tc in test_cases:
            try:
                for name, content in tc.preserved_files.items():
                    path = self._resolve_confined_path(workspace_dir, name)
                    path.unlink(missing_ok=True)
                    if content is not None:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with path.open("xb") as fh:
                            fh.write(content.encode("utf-8"))
            except (OSError, ValueError) as exc:
                return False, f"Test '{tc.name}' fixture setup failed: {exc}"

            try:
                proc = subprocess.run(
                    [str(bin_path), *tc.args],
                    cwd=workspace_dir,
                    input=tc.stdin,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                return False, f"Test '{tc.name}' timed out after {self.timeout_seconds}s"

            if proc.returncode != tc.expected_exit:
                return False, (
                    f"Test '{tc.name}' exit mismatch: expected {tc.expected_exit}, "
                    f"got {proc.returncode}. Stderr: {proc.stderr}"
                )
            actual_out = proc.stdout.replace("\r\n", "\n").strip()
            expected_out = tc.expected_stdout.replace("\r\n", "\n").strip()
            if actual_out != expected_out:
                return False, (
                    f"Test '{tc.name}' stdout mismatch:\n--- Expected:\n{expected_out}\n--- Actual:\n{actual_out}"
                )
            if tc.expected_stderr is not None and proc.stderr != tc.expected_stderr:
                return False, f"Test '{tc.name}' stderr mismatch: expected {tc.expected_stderr!r}, got {proc.stderr!r}"
            for rel_path, expected_content in tc.file_assertions.items():
                try:
                    full_path = self._resolve_confined_path(workspace_dir, rel_path)
                except ValueError:
                    return False, f"Test '{tc.name}' file assertion escapes workspace: {rel_path}"
                if not full_path.is_file():
                    return False, f"Test '{tc.name}' expected file '{rel_path}' missing."
                if full_path.read_text(encoding="utf-8").strip() != expected_content.strip():
                    return False, f"Test '{tc.name}' content mismatch in '{rel_path}'."
        return True, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ZeroLang v0.3.4 LLM evaluation smoke/benchmark.")
    parser.add_argument("--provider", choices=["mock", "anthropic", "gemini", "openai"], default="mock")
    parser.add_argument("--model", default=None)
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--zero-bin", default=None)
    parser.add_argument("--max-repairs", type=int, default=2)
    args = parser.parse_args()

    harness = ZeroLangEvaluationHarness(zero_bin=args.zero_bin, max_repair_cycles=args.max_repairs)
    if args.provider == "mock":
        provider = MockProvider({"ZERO-HELLO": ['```zero\npub fn main(world: World) -> Void raises {\n    check world.out.write("ready\\n")\n}\n```']})
        task = Task(
            id="ZERO-HELLO",
            domain="cli_scripting",
            title="ZeroLang Hello",
            status="supported",
            entrypoint="src/main.0",
            instruction="Write a ZeroLang program that prints ready.",
            test_cases=[TaskTestCase(name="hello", expected_stdout="ready\n", expected_exit=0)],
        )
        res = harness.evaluate_task(task, provider)
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.status == "pass" else 1

    if args.provider == "anthropic":
        provider = AnthropicProvider(model=args.model or "claude-haiku-5-5")
    elif args.provider == "gemini":
        provider = GeminiProvider(model=args.model or "gemini-2.5-flash")
    else:
        provider = OpenAICompatibleProvider(base_url=args.base_url, model=args.model or "local-model")
    summary = harness.run_benchmark([], provider, provider_name=args.provider, model_name=args.model or "default")
    print(json.dumps(summary.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
