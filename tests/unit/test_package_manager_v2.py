"""npm-style package manager workflows, HTTP/registry fetch, transitive imports, and --prune."""
import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.Platform import executable_name
from project.Manifest import ProjectManifest
from tools.build_selfhost_dev import assemble_dev_sdk


def _has_zig(driver: Path) -> bool:
    return (driver.parent.parent / "toolchain/zig" / executable_name("zig")).is_file()


@pytest.fixture(scope="module")
def native_driver() -> Path:
    report = assemble_dev_sdk(["driver", "zig-shim", "project", "compiler"])
    return Path(report["driver"])


def _run(driver: Path, cwd: Path, *args: str, env_extra: dict | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [str(driver), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )


def _run_json(driver: Path, cwd: Path, *args: str, env_extra: dict | None = None) -> tuple[int, dict]:
    res = _run(driver, cwd, *args, "--output-format=json-v1", env_extra=env_extra)
    assert res.stderr == "", f"unexpected stderr: {res.stderr!r} (stdout={res.stdout!r})"
    return res.returncode, json.loads(res.stdout)


def _serve_dir(directory: Path) -> tuple[ThreadingHTTPServer, str, threading.Thread]:
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(directory))

    class QuietHandler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(directory), **kw)

        def log_message(self, format, *args):  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", thread


def test_init_app_and_lib_and_non_destructive_cwd(native_driver, tmp_path):
    # Named library scaffold
    rc_lib, lib_payload = _run_json(native_driver, tmp_path, "init", "math-lib", "--lib")
    assert rc_lib == 0 and lib_payload["command"] == "project.init"
    lib_dir = tmp_path / "math-lib"
    assert (lib_dir / "src/lib.wysna").is_file()
    assert (lib_dir / "tests/lib_test.wysna").is_file()
    assert (lib_dir / ".gitignore").is_file()

    rc_chk, chk_payload = _run_json(native_driver, lib_dir, "project", "check", "--manifest", str(lib_dir / "wysna.toml"))
    assert rc_chk == 0 and chk_payload["status"] == "ok"

    rc_list, list_payload = _run_json(native_driver, lib_dir, "project", "test", "--list", "--manifest", str(lib_dir / "wysna.toml"))
    assert rc_list == 0 and list_payload["result"]["selected"] == 1

    if _has_zig(native_driver):
        rc_test, test_payload = _run_json(native_driver, lib_dir, "project", "test", "--manifest", str(lib_dir / "wysna.toml"))
        assert rc_test == 0 and test_payload["status"] == "ok"

    # In-place cwd init with sanitized directory name + refuse overwrite
    work = tmp_path / "My_Cool Service"
    work.mkdir()
    rc_cwd, cwd_payload = _run_json(native_driver, work, "init")
    assert rc_cwd == 0 and cwd_payload["status"] == "ok"
    assert (work / "wysna.toml").is_file()
    manifest = ProjectManifest.load(work / "wysna.toml")
    assert manifest.name == "my-cool-service"

    before_toml = (work / "wysna.toml").read_bytes()
    rc_dup, dup_payload = _run_json(native_driver, work, "init")
    assert rc_dup == 2 and dup_payload["diagnostics"][0]["code"] == "W5002"
    assert (work / "wysna.toml").read_bytes() == before_toml


def test_add_local_directory_and_import_and_run(native_driver, tmp_path):
    cache = tmp_path / "cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}
    assert _run_json(native_driver, tmp_path, "init", "math-lib", "--lib")[0] == 0
    assert _run_json(native_driver, tmp_path, "init", "consumer")[0] == 0

    math_dir = tmp_path / "math-lib"
    (math_dir / "src/lib.wysna").write_text(
        'pub fn version() -> str { return "0.1.0" }\n'
        'pub fn double_val(x: int) -> int { return x * 2 }\n',
        encoding="utf-8",
    )

    consumer = tmp_path / "consumer"
    rc_add, add_payload = _run_json(native_driver, consumer, "add", "../math-lib", env_extra=env_extra)
    assert rc_add == 0 and add_payload["status"] == "ok"
    assert add_payload["result"]["alias"] == "math-lib"
    assert add_payload["result"]["locked"] is True
    assert (consumer / "wysna.lock").is_file()

    (consumer / "src/main.wysna").write_text(
        'import "pkg/math-lib/lib" as math_lib\n\n'
        'fn main() -> unit {\n'
        '    print("doubled=" + str(math_lib.double_val(21)))\n'
        '}\n',
        encoding="utf-8",
    )

    rc_chk, chk_payload = _run_json(native_driver, consumer, "project", "check", "--frozen")
    assert rc_chk == 0 and chk_payload["status"] == "ok"

    if _has_zig(native_driver):
        res_run = _run(native_driver, consumer, "project", "run")
        assert res_run.returncode == 0, res_run.stderr
        assert "doubled=42" in res_run.stdout


def test_add_local_tarball_auto_sha256_and_mismatch_rejected(native_driver, tmp_path):
    cache = tmp_path / "cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}
    assert _run_json(native_driver, tmp_path, "init", "util-pkg", "--lib")[0] == 0
    tar_path = tmp_path / "util-pkg.tar"
    rc_pk, _ = _run_json(native_driver, tmp_path, "packages", "pack", "--manifest", str(tmp_path / "util-pkg/wysna.toml"), "-o", str(tar_path))
    assert rc_pk == 0

    assert _run_json(native_driver, tmp_path, "init", "app-one")[0] == 0
    app_dir = tmp_path / "app-one"
    manifest_before = (app_dir / "wysna.toml").read_bytes()

    rc_bad, bad_payload = _run_json(
        native_driver, app_dir, "add", str(tar_path), "--sha256", "0" * 64, env_extra=env_extra
    )
    assert rc_bad == 2 and bad_payload["diagnostics"][0]["code"] == "W5005"
    assert (app_dir / "wysna.toml").read_bytes() == manifest_before

    rc_ok, ok_payload = _run_json(native_driver, app_dir, "add", str(tar_path), env_extra=env_extra)
    assert rc_ok == 0 and ok_payload["result"]["archive_sha256"] == hashlib.sha256(tar_path.read_bytes()).hexdigest()


def test_add_http_url_and_install_after_deleting_vendor(native_driver, tmp_path):
    cache = tmp_path / "cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}
    serve_root = tmp_path / "serve"
    serve_root.mkdir()

    assert _run_json(native_driver, tmp_path, "init", "net-lib", "--lib")[0] == 0
    tar_path = serve_root / "net-lib-0.1.0.tar"
    rc_pk, pk_payload = _run_json(native_driver, tmp_path, "packages", "pack", "--manifest", str(tmp_path / "net-lib/wysna.toml"), "-o", str(tar_path))
    assert rc_pk == 0
    expected_sha = pk_payload["result"]["archive_sha256"]

    server, base_url, thread = _serve_dir(serve_root)
    try:
        assert _run_json(native_driver, tmp_path, "init", "web-app")[0] == 0
        app_dir = tmp_path / "web-app"
        pkg_url = f"{base_url}/net-lib-0.1.0.tar"

        rc_add, add_payload = _run_json(native_driver, app_dir, "add", pkg_url, env_extra=env_extra)
        assert rc_add == 0 and add_payload["result"]["archive_sha256"] == expected_sha
        toml_txt = (app_dir / "wysna.toml").read_text(encoding="utf-8")
        assert f'url = "{pkg_url}"' in toml_txt
        assert f'sha256 = "{expected_sha}"' in toml_txt

        # Verify Seed ProjectManifest parser accepts the new metadata fields
        parsed_seed = ProjectManifest.load(app_dir / "wysna.toml")
        assert "net-lib" in parsed_seed.dependencies

        # Wipe vendor/ and cache completely, then restore purely with `wysna install`
        shutil.rmtree(app_dir / "vendor")
        shutil.rmtree(cache)
        before_toml = (app_dir / "wysna.toml").read_bytes()
        before_lock = (app_dir / "wysna.lock").read_bytes()

        rc_inst, inst_payload = _run_json(native_driver, app_dir, "install", env_extra=env_extra)
        assert rc_inst == 0 and inst_payload["result"]["installed"] == 1
        assert (app_dir / "wysna.toml").read_bytes() == before_toml
        assert (app_dir / "wysna.lock").read_bytes() == before_lock
        assert (app_dir / "vendor" / expected_sha / "src/lib.wysna").is_file()

        rc_chk, _ = _run_json(native_driver, app_dir, "project", "check", "--frozen")
        assert rc_chk == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_registry_search_add_version_and_multi_install_from_toml(native_driver, tmp_path):
    reg_dir = tmp_path / "registry"
    (reg_dir / "tarballs").mkdir(parents=True)

    assert _run_json(native_driver, tmp_path, "init", "alpha-pkg", "--lib")[0] == 0
    assert _run_json(native_driver, tmp_path, "init", "beta-pkg", "--lib")[0] == 0
    alpha_tar = reg_dir / "tarballs/alpha-pkg-0.1.0.tar"
    beta_tar = reg_dir / "tarballs/beta-pkg-0.1.0.tar"
    alpha_sha = _run_json(native_driver, tmp_path, "packages", "pack", "--manifest", str(tmp_path / "alpha-pkg/wysna.toml"), "-o", str(alpha_tar))[1]["result"]["archive_sha256"]
    beta_sha = _run_json(native_driver, tmp_path, "packages", "pack", "--manifest", str(tmp_path / "beta-pkg/wysna.toml"), "-o", str(beta_tar))[1]["result"]["archive_sha256"]

    index_data = {
        "schema_version": "wysna.registry-index/1",
        "packages": {
            "alpha-pkg": {
                "description": "Alpha numerical toolkit",
                "latest": "0.1.0",
                "versions": {"0.1.0": {"url": "tarballs/alpha-pkg-0.1.0.tar", "sha256": alpha_sha}},
            },
            "beta-pkg": {
                "description": "Beta formatter toolkit",
                "latest": "0.1.0",
                "versions": {"0.1.0": {"url": "tarballs/beta-pkg-0.1.0.tar", "sha256": beta_sha}},
            },
        },
    }
    (reg_dir / "index.json").write_text(json.dumps(index_data, indent=2), encoding="utf-8")

    # 1. Local directory registry search + add
    rc_srch, srch_payload = _run_json(native_driver, tmp_path, "packages", "search", "alpha", "--registry", str(reg_dir))
    assert rc_srch == 0 and [r["name"] for r in srch_payload["result"]["results"]] == ["alpha-pkg"]

    assert _run_json(native_driver, tmp_path, "init", "reg-app")[0] == 0
    app_dir = tmp_path / "reg-app"
    cache = tmp_path / "reg-cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}

    rc_add, add_payload = _run_json(
        native_driver, app_dir, "add", "alpha-pkg@0.1.0", "--registry", str(reg_dir), env_extra=env_extra
    )
    assert rc_add == 0 and add_payload["result"]["version"] == "0.1.0"

    # 2. HTTP registry + hand-edited multi-dependency unpinned wysna.toml -> `wysna install`
    server, base_url, thread = _serve_dir(reg_dir)
    try:
        assert _run_json(native_driver, tmp_path, "init", "multi-app")[0] == 0
        multi = tmp_path / "multi-app"
        manifest = multi / "wysna.toml"
        manifest.write_text(
            manifest.read_text(encoding="utf-8")
            + '\n[dependencies.alpha-pkg]\nversion = "0.1.0"\n'
            + '\n[dependencies.beta-pkg]\nversion = "0.1.0"\n',
            encoding="utf-8",
        )
        multi_cache = tmp_path / "multi-cache"
        multi_env = {"WYSNA_PACKAGE_CACHE_HOME": str(multi_cache)}

        rc_inst, inst_payload = _run_json(
            native_driver, multi, "install", "--registry", f"{base_url}/index.json", env_extra=multi_env
        )
        assert rc_inst == 0 and inst_payload["result"]["total"] == 2 and inst_payload["result"]["installed"] == 2
        assert (multi / "vendor" / alpha_sha / "src/lib.wysna").is_file()
        assert (multi / "vendor" / beta_sha / "src/lib.wysna").is_file()

        # Frozen offline install fails when vendor+cache empty, succeeds once cache warm
        shutil.rmtree(multi / "vendor")
        shutil.rmtree(multi_cache)
        rc_miss, miss_payload = _run_json(
            native_driver, multi, "install", "--frozen", "--offline", env_extra=multi_env
        )
        assert rc_miss == 3 and miss_payload["diagnostics"][0]["code"] == "W5004"

        rc_warm, _ = _run_json(
            native_driver, multi, "install", "--registry", f"{base_url}/index.json", env_extra=multi_env
        )
        assert rc_warm == 0
        shutil.rmtree(multi / "vendor")
        rc_ci, ci_payload = _run_json(
            native_driver, multi, "install", "--frozen", "--offline", env_extra=multi_env
        )
        assert rc_ci == 0 and ci_payload["result"]["installed"] == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_remove_prune_and_packages_list(native_driver, tmp_path):
    cache = tmp_path / "cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}
    assert _run_json(native_driver, tmp_path, "init", "shared-lib", "--lib")[0] == 0
    assert _run_json(native_driver, tmp_path, "init", "consumer")[0] == 0
    consumer = tmp_path / "consumer"

    r1 = _run_json(native_driver, consumer, "add", "../shared-lib", "--as", "alias-a", env_extra=env_extra)[1]
    sha = r1["result"]["archive_sha256"]
    r2 = _run_json(native_driver, consumer, "add", "../shared-lib", "--as", "alias-b", env_extra=env_extra)[1]
    assert r2["result"]["archive_sha256"] == sha

    rc_ls, ls_payload = _run_json(native_driver, consumer, "packages", "list")
    assert rc_ls == 0
    assert [p["alias"] for p in ls_payload["result"]["packages"]] == ["alias-a", "alias-b"]
    assert all(p["installed"] is True and p["lock_status"] == "synced" for p in ls_payload["result"]["packages"])

    # Removing first alias with --prune keeps vendor/<sha> because alias-b still references it
    rc_rm1, rm1 = _run_json(native_driver, consumer, "remove", "alias-a", "--prune")
    assert rc_rm1 == 0 and rm1["result"]["changed"] is True and rm1["result"]["pruned"] is False
    assert (consumer / "vendor" / sha / "src/lib.wysna").is_file()

    # Removing last alias with --prune deletes vendor/<sha> and keeps --frozen green
    rc_rm2, rm2 = _run_json(native_driver, consumer, "remove", "alias-b", "--prune")
    assert rc_rm2 == 0 and rm2["result"]["changed"] is True and rm2["result"]["pruned"] is True
    assert not (consumer / "vendor" / sha).exists()
    assert _run_json(native_driver, consumer, "project", "check", "--frozen")[0] == 0


def test_transitive_dependency_import_resolution(native_driver, tmp_path):
    cache = tmp_path / "cache"
    env_extra = {"WYSNA_PACKAGE_CACHE_HOME": str(cache)}
    assert _run_json(native_driver, tmp_path, "init", "leaf", "--lib")[0] == 0
    assert _run_json(native_driver, tmp_path, "init", "mid", "--lib")[0] == 0
    assert _run_json(native_driver, tmp_path, "init", "top-app")[0] == 0

    (tmp_path / "leaf/src/lib.wysna").write_text("pub fn magic() -> int { return 77 }\n", encoding="utf-8")
    assert _run_json(native_driver, tmp_path / "mid", "add", "../leaf", env_extra=env_extra)[0] == 0
    (tmp_path / "mid/src/lib.wysna").write_text(
        'import "pkg/leaf/lib" as leaf\n'
        'pub fn combined() -> int { return leaf.magic() + 23 }\n',
        encoding="utf-8",
    )
    (tmp_path / "mid/tests/lib_test.wysna").write_text(
        'import "std/test"\nimport "lib"\nfn main() -> unit { test.expect_equal_int(lib.combined(), 100, "trans") }\n',
        encoding="utf-8",
    )

    top = tmp_path / "top-app"
    rc_top, top_payload = _run_json(native_driver, top, "add", "../mid", env_extra=env_extra)
    assert rc_top == 0, top_payload
    mid_sha = top_payload["result"]["archive_sha256"]
    assert not (top / "vendor" / mid_sha / "vendor").exists()
    (top / "src/main.wysna").write_text(
        'import "pkg/mid/lib" as mid\nfn main() -> unit { print("result=" + str(mid.combined())) }\n',
        encoding="utf-8",
    )
    assert _run_json(native_driver, top, "project", "check", "--frozen")[0] == 0
    if _has_zig(native_driver):
        res_run = _run(native_driver, top, "project", "run")
        assert res_run.returncode == 0, res_run.stderr
        assert "result=100" in res_run.stdout
