"""Validate cross-agent skills bundle (`skills/`) and embedded `wysna skills packages` parity."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.build_selfhost_dev import assemble_dev_sdk

SKILLS_ROOT = ROOT / "skills"
SKILL_DIRS = ("wysna-language", "wysna-packages", "wysna-agent-workflow")


@pytest.fixture(scope="module")
def native_driver() -> Path:
    report = assemble_dev_sdk(["driver", "zig-shim", "project", "compiler"])
    return Path(report["driver"])


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    assert text.startswith("---\n"), "SKILL.md must start with YAML frontmatter"
    end = text.find("\n---\n", 4)
    assert end > 0, "unterminated YAML frontmatter"
    header = text[4:end]
    body = text[end + 5:]
    fields: dict[str, str] = {}
    lines = header.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if ":" in line and not line.startswith(" "):
            key, rest = line.split(":", 1)
            key = key.strip()
            val = rest.strip()
            if val in (">-", "|"):
                idx += 1
                chunks = []
                while idx < len(lines) and (lines[idx].startswith("  ") or lines[idx].strip() == ""):
                    chunks.append(lines[idx].strip())
                    idx += 1
                fields[key] = " ".join(c for c in chunks if c)
                continue
            fields[key] = val.strip('"').strip("'")
        idx += 1
    return fields, body


def test_skill_files_frontmatter_links_and_stdlib_coverage():
    assert (SKILLS_ROOT / "README.md").is_file()
    link_re = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")

    for name in SKILL_DIRS:
        skill_dir = SKILLS_ROOT / name
        skill_md = skill_dir / "SKILL.md"
        assert skill_md.is_file(), f"missing {skill_md}"
        raw = skill_md.read_text(encoding="utf-8")
        assert len(raw.splitlines()) < 500, f"{skill_md} exceeds 500 lines"
        assert "\\scripts\\" not in raw and "\\references\\" not in raw

        meta, body = _parse_frontmatter(raw)
        assert meta.get("name") == name
        assert re.fullmatch(r"[a-z0-9-]{1,64}", name)
        desc = meta.get("description", "")
        assert 10 <= len(desc) <= 1024

        for target in link_re.findall(body):
            if target.startswith(("http://", "https://")):
                continue
            assert "\\" not in target
            assert target.count("/") <= 1, f"link in {skill_md} must be 1 level deep: {target}"
            resolved = (skill_dir / target).resolve()
            assert resolved.is_file(), f"broken link target {target} in {skill_md}"

    stdlib_ref = (SKILLS_ROOT / "wysna-language/references/stdlib-reference.md").read_text(encoding="utf-8")
    stdlib_modules = sorted(p.stem for p in (ROOT / "stdlib").glob("*.wysna"))
    assert len(stdlib_modules) == 26
    for mod in stdlib_modules:
        assert f"`std/{mod}`" in stdlib_ref, f"missing std/{mod} in stdlib-reference.md"


def test_skill_language_first_example_compiles_with_native_check(native_driver, tmp_path):
    skill_md = (SKILLS_ROOT / "wysna-language/SKILL.md").read_text(encoding="utf-8")
    match = re.search(r"```wysna\n(.*?)```", skill_md, re.DOTALL)
    assert match is not None
    sample = tmp_path / "skill_sample.wysna"
    sample.write_text(match.group(1), encoding="utf-8")

    res = subprocess.run(
        [str(native_driver), "check", "--output-format=json-v1", str(sample)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert res.returncode == 0, f"skill example check failed: stdout={res.stdout} stderr={res.stderr}"
    payload = json.loads(res.stdout)
    assert payload["status"] == "ok" and payload["diagnostics"] == []


def test_embedded_packages_skill_matches_seed_and_native_sdk(native_driver, tmp_path):
    seed_res = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "skills", "packages", "--output-format=json-v1"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert seed_res.returncode == 0, seed_res.stderr
    seed_payload = json.loads(seed_res.stdout)

    native_res = subprocess.run(
        [str(native_driver), "skills", "packages", "--output-format=json-v1"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert native_res.returncode == 0, native_res.stderr
    native_payload = json.loads(native_res.stdout)

    assert seed_payload["result"]["topic"] == "packages"
    assert native_payload["result"] == seed_payload["result"]
    assert "wysna install" in native_payload["result"]["content"]
    assert "pkg/<alias>/<module>" in native_payload["result"]["content"]
