"""Strict parser and validator for Wysna project manifest version 1."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
from pathlib import PureWindowsPath
import re

try:
    import tomllib
except ImportError:  # Python 3.10 ships without tomllib.
    from common._vendor import tomli as tomllib

from common.Version import WYSNA_VERSION


class ManifestError(ValueError):
    """A user-facing manifest or lockfile error."""


class ManifestIOError(ManifestError):
    """A manifest or dependency could not be read due to a filesystem failure."""


_NAME = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
_SEMVER_NUMBER = r"(?:0|[1-9][0-9]*)"
_SEMVER_PRERELEASE_ID = r"(?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
_VERSION = re.compile(
    rf"^{_SEMVER_NUMBER}\.{_SEMVER_NUMBER}\.{_SEMVER_NUMBER}"
    rf"(?:-{_SEMVER_PRERELEASE_ID}(?:\.{_SEMVER_PRERELEASE_ID})*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
_LANGUAGE_VERSION = ".".join(WYSNA_VERSION.split(".")[:2])
_MAX_TEST_TIMEOUT_MS = 600_000


def validate_package_name(name):
    """Validate the same package-name contract for manifests and scaffolds."""
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ManifestError("package.name must start with a lowercase letter and contain only lowercase letters, digits, or hyphens")
    return name


def _keys(value, allowed, label):
    if not isinstance(value, dict):
        raise ManifestError(f"{label} must be a table")
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise ManifestError(f"unknown key in {label}: {unknown[0]}")


def _required_string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{label} must be a non-empty string")
    return value


def _safe_relative_path(value, label):
    value = _required_string(value, label)
    if ("\\" in value or value.startswith("/") or ":" in value or "\x00" in value
            or PureWindowsPath(value).is_absolute()):
        raise ManifestError(f"{label} must be a relative path using '/' separators")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ManifestError(f"{label} must not contain empty, '.' or '..' path components")
    return value


@dataclass(frozen=True)
class ProjectTest:
    name: str
    entry: str
    timeout_ms: int


@dataclass(frozen=True)
class WasiPreopen:
    path: str
    access: str
    host_path: Path


@dataclass(frozen=True)
class Target:
    name: str
    entry: str
    profile: str
    preopens: tuple = ()
    fuel: int = 100_000_000
    memory_limit_mb: int = 128


@dataclass(frozen=True)
class ArchitectureRule:
    id: str
    from_role: str
    relations: tuple[str, ...]
    deny_roles: tuple[str, ...]


@dataclass(frozen=True)
class ArchitecturePolicy:
    schema_path: str
    schema_name: str
    roles: tuple[str, ...]
    rules: tuple[ArchitectureRule, ...]


def _architecture_strings(value, label):
    if not isinstance(value, list) or not value or any(not isinstance(item, str) for item in value):
        raise ManifestError(f"{label} must be a non-empty array of strings")
    if len(value) != len(set(value)):
        raise ManifestError(f"{label} must not contain duplicates")
    return tuple(value)


def _architecture_policy(raw):
    _keys(raw, {"role_attribute", "roles", "rules"}, "architecture")
    identity = _required_string(raw.get("role_attribute"), "architecture.role_attribute")
    file, separator, name = identity.partition("::")
    identifier = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    if not separator or not file.endswith(".wysna") or not identifier.fullmatch(name):
        raise ManifestError("architecture.role_attribute must be a relative .wysna path followed by ::Schema")
    _safe_relative_path(file, "architecture.role_attribute")
    roles = _architecture_strings(raw.get("roles"), "architecture.roles")
    if any(not identifier.fullmatch(role) for role in roles):
        raise ManifestError("architecture.roles must contain identifiers")
    raw_rules = raw.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise ManifestError("architecture.rules must be a non-empty array of tables")
    rules = []
    ids = set()
    for index, item in enumerate(raw_rules):
        label = f"architecture.rules[{index}]"
        _keys(item, {"id", "from_role", "relations", "deny_roles", "severity"}, label)
        rule_id = _required_string(item.get("id"), f"{label}.id")
        if not _NAME.fullmatch(rule_id) or rule_id in ids:
            raise ManifestError(f"{label}.id must be a unique lowercase name")
        ids.add(rule_id)
        from_role = _required_string(item.get("from_role"), f"{label}.from_role")
        denied = _architecture_strings(item.get("deny_roles"), f"{label}.deny_roles")
        if from_role not in roles or not set(denied).issubset(roles):
            raise ManifestError(f"{label} refers to an unknown role")
        relations = _architecture_strings(item.get("relations"), f"{label}.relations")
        if not set(relations).issubset({"calls", "uses_type"}):
            raise ManifestError(f"{label}.relations must contain only calls or uses_type")
        if item.get("severity") != "error":
            raise ManifestError(f"{label}.severity must be 'error'")
        rules.append(ArchitectureRule(rule_id, from_role, relations, denied))
    return ArchitecturePolicy(file, name, roles, tuple(rules))


@dataclass(frozen=True)
class ProjectManifest:
    path: Path
    root: Path
    name: str
    version: str
    language_version: str
    compiler_version: str
    source_root: Path
    targets: dict
    dependencies: dict
    tests: tuple
    raw_sha256: str
    raw: bytes
    architecture: ArchitecturePolicy | None = None

    @classmethod
    def load(cls, path, *, host_root=None):
        manifest_path = Path(path).expanduser().resolve()
        try:
            raw = manifest_path.read_bytes()
            data = tomllib.loads(raw.decode("utf-8"))
        except OSError as error:
            raise ManifestIOError(f"cannot read manifest '{manifest_path}': {error}") from error
        except (UnicodeError, ValueError) as error:
            raise ManifestError(f"cannot read manifest '{manifest_path}': {error}") from error
        if not isinstance(data, dict):
            raise ManifestError("manifest root must be a table")
        _keys(data, {"manifest_version", "package", "toolchain", "sources", "targets", "dependencies", "tests", "architecture"}, "manifest")
        if isinstance(data.get("manifest_version"), bool) or data.get("manifest_version") != 1:
            raise ManifestError("manifest_version must be exactly 1")

        package = data.get("package")
        _keys(package, {"name", "version", "language"}, "package")
        name = _required_string(package.get("name"), "package.name")
        version = _required_string(package.get("version"), "package.version")
        language = _required_string(package.get("language"), "package.language")
        validate_package_name(name)
        if not _VERSION.fullmatch(version):
            raise ManifestError("package.version must be an exact semantic version")
        if language != _LANGUAGE_VERSION:
            raise ManifestError(f"package.language must be exactly '{_LANGUAGE_VERSION}' for this compiler")

        toolchain = data.get("toolchain")
        _keys(toolchain, {"compiler", "stdlib"}, "toolchain")
        compiler_version = _required_string(toolchain.get("compiler"), "toolchain.compiler")
        stdlib = _required_string(toolchain.get("stdlib"), "toolchain.stdlib")
        if compiler_version != WYSNA_VERSION:
            raise ManifestError(f"toolchain.compiler must exactly match this compiler ({WYSNA_VERSION})")
        if stdlib != "bundled":
            raise ManifestError("toolchain.stdlib must be 'bundled'")

        sources = data.get("sources")
        _keys(sources, {"root"}, "sources")
        source_rel = _safe_relative_path(sources.get("root"), "sources.root")
        root = manifest_path.parent.resolve()
        source_root = _contained_path(root, source_rel, "sources.root", require_exists=True)
        if not source_root.is_dir():
            raise ManifestError("sources.root must name an existing directory")

        raw_targets = data.get("targets")
        if not isinstance(raw_targets, dict) or not raw_targets:
            raise ManifestError("targets must contain at least one named target")
        targets = {}
        for target_name, raw_target in raw_targets.items():
            if not _NAME.fullmatch(target_name):
                raise ManifestError(f"invalid target name '{target_name}'")
            _keys(raw_target, {"entry", "profile", "preopens", "fuel", "memory_limit_mb"},
                  f"targets.{target_name}")
            entry = _safe_relative_path(raw_target.get("entry"), f"targets.{target_name}.entry")
            profile = _required_string(raw_target.get("profile"), f"targets.{target_name}.profile")
            if profile not in ("native-cli", "wasi-command", "browser-library"):
                raise ManifestError(
                    f"targets.{target_name}.profile must be 'native-cli', 'wasi-command', or 'browser-library' in manifest version 1"
                )
            raw_preopens = raw_target.get("preopens", [])
            if not isinstance(raw_preopens, list):
                raise ManifestError(f"targets.{target_name}.preopens must be an array of tables")
            preopens = []
            seen_preopens = set()
            for index, raw_preopen in enumerate(raw_preopens):
                label = f"targets.{target_name}.preopens[{index}]"
                _keys(raw_preopen, {"path", "access"}, label)
                relative = _safe_relative_path(raw_preopen.get("path"), f"{label}.path")
                access = _required_string(raw_preopen.get("access"), f"{label}.access")
                if access not in ("read-only", "read-write"):
                    raise ManifestError(f"{label}.access must be 'read-only' or 'read-write'")
                if relative in seen_preopens:
                    raise ManifestError(f"{label}.path duplicates another preopen")
                seen_preopens.add(relative)
                preopen_path = _contained_path(root, relative, f"{label}.path", require_exists=True)
                if not preopen_path.is_dir():
                    raise ManifestError(f"{label}.path must name an existing directory")
                preopens.append(WasiPreopen(relative, access, preopen_path))
            fuel = raw_target.get("fuel", 100_000_000)
            if isinstance(fuel, bool) or not isinstance(fuel, int) or not 1_000 <= fuel <= 10_000_000_000:
                raise ManifestError(f"targets.{target_name}.fuel must be between 1000 and 10000000000")
            memory_limit_mb = raw_target.get("memory_limit_mb", 128)
            if (isinstance(memory_limit_mb, bool) or not isinstance(memory_limit_mb, int)
                    or not 8 <= memory_limit_mb <= 1024):
                raise ManifestError(f"targets.{target_name}.memory_limit_mb must be between 8 and 1024")
            wasi_settings = {"preopens", "fuel"}.intersection(raw_target)
            memory_setting = "memory_limit_mb" in raw_target
            if profile == "native-cli" and (wasi_settings or memory_setting):
                raise ManifestError(
                    f"targets.{target_name} resource settings require a WASM target profile"
                )
            if profile == "browser-library" and wasi_settings:
                raise ManifestError(
                    f"targets.{target_name} preopens and fuel require profile = 'wasi-command'"
                )
            entry_path = _contained_path(root, entry, f"targets.{target_name}.entry", require_exists=True)
            if not entry_path.is_file() or entry_path.suffix != ".wysna":
                raise ManifestError(f"targets.{target_name}.entry must name an existing .wysna source file")
            targets[target_name] = Target(target_name, entry, profile, tuple(preopens), fuel,
                                          memory_limit_mb)

        raw_dependencies = data.get("dependencies", {})
        if not isinstance(raw_dependencies, dict):
            raise ManifestError("dependencies must be a table")
        dependencies = {}
        for alias, raw_dependency in raw_dependencies.items():
            if not _NAME.fullmatch(alias):
                raise ManifestError(f"invalid dependency alias '{alias}'")
            _keys(raw_dependency, {"path", "version", "url", "sha256", "registry"}, f"dependencies.{alias}")
            raw_path = raw_dependency.get("path")
            raw_version = raw_dependency.get("version")
            raw_url = raw_dependency.get("url")
            raw_sha256 = raw_dependency.get("sha256")
            raw_registry = raw_dependency.get("registry")
            if raw_version is not None:
                ver_s = _required_string(raw_version, f"dependencies.{alias}.version")
                if not _VERSION.fullmatch(ver_s):
                    raise ManifestError(f"dependencies.{alias}.version must be an exact semantic version")
            if raw_sha256 is not None:
                sha_s = _required_string(raw_sha256, f"dependencies.{alias}.sha256")
                if not re.fullmatch(r"[0-9a-f]{64}", sha_s):
                    raise ManifestError(f"dependencies.{alias}.sha256 must be 64 lowercase hexadecimal digits")
            if raw_url is not None:
                url_s = _required_string(raw_url, f"dependencies.{alias}.url")
                if not url_s.startswith(("https://", "http://", "file://")) or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url_s):
                    raise ManifestError(f"dependencies.{alias}.url must be an https://, http://, or file:// URL without whitespace")
            if raw_registry is not None:
                reg_s = _required_string(raw_registry, f"dependencies.{alias}.registry")
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in reg_s):
                    raise ManifestError(f"dependencies.{alias}.registry must be a valid registry string")
            if raw_path is None:
                if raw_sha256 is not None:
                    dependency_rel = f"vendor/{raw_sha256}"
                elif raw_url is not None or raw_version is not None:
                    raise ManifestError(f"dependencies.{alias} is not installed; run 'wysna install'")
                else:
                    raise ManifestError(f"dependencies.{alias}.path must be a non-empty string")
            else:
                dependency_rel = _safe_relative_path(raw_path, f"dependencies.{alias}.path")
            try:
                dependency_path = _contained_path(root, dependency_rel, f"dependencies.{alias}.path", require_exists=True)
            except ManifestError:
                if host_root is not None and (dependency_rel == "vendor" or dependency_rel.startswith("vendor/")):
                    try:
                        dependency_path = _contained_path(host_root, dependency_rel, f"dependencies.{alias}.path", require_exists=True)
                    except ManifestError:
                        dependency_path = None
                else:
                    dependency_path = None
                if dependency_path is None:
                    if raw_url is not None or raw_version is not None or raw_sha256 is not None:
                        if ("\\" not in dependency_rel and not dependency_rel.startswith("/") and ":" not in dependency_rel
                                and all(part not in ("", ".", "..") for part in dependency_rel.split("/"))):
                            raise ManifestError(f"dependencies.{alias} is not installed at '{dependency_rel}'; run 'wysna install'")
                    raise
            if not dependency_path.is_dir():
                raise ManifestError(f"dependencies.{alias}.path must name a directory")
            dependencies[alias] = dependency_path

        raw_tests = data.get("tests", [])
        if not isinstance(raw_tests, list):
            raise ManifestError("tests must be an array of tables")
        tests, seen_names = [], set()
        for index, raw_test in enumerate(raw_tests):
            _keys(raw_test, {"name", "entry", "timeout_ms"}, f"tests[{index}]")
            test_name = _required_string(raw_test.get("name"), f"tests[{index}].name")
            if not _NAME.fullmatch(test_name) or test_name in seen_names:
                raise ManifestError(f"tests[{index}].name must be unique and use lowercase letters, digits, or hyphens")
            seen_names.add(test_name)
            entry = _safe_relative_path(raw_test.get("entry"), f"tests[{index}].entry")
            entry_path = _contained_path(root, entry, f"tests[{index}].entry", require_exists=True)
            if not entry_path.is_file() or entry_path.suffix != ".wysna":
                raise ManifestError(f"tests[{index}].entry must name an existing .wysna source file")
            timeout_ms = raw_test.get("timeout_ms", 10_000)
            if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or not 1 <= timeout_ms <= _MAX_TEST_TIMEOUT_MS:
                raise ManifestError(f"tests[{index}].timeout_ms must be between 1 and {_MAX_TEST_TIMEOUT_MS}")
            tests.append(ProjectTest(test_name, entry, timeout_ms))

        return cls(manifest_path, root, name, version, language, compiler_version,
                   source_root, targets, dependencies, tuple(tests),
                   hashlib.sha256(raw).hexdigest(), raw,
                   _architecture_policy(data["architecture"]) if "architecture" in data else None)


def _contained_path(root, relative, label, *, require_exists):
    root = Path(root).resolve()
    candidate = root.joinpath(*relative.split("/"))
    try:
        resolved = candidate.resolve(strict=require_exists)
        resolved.relative_to(root)
    except (OSError, ValueError) as error:
        raise ManifestError(f"{label} escapes the project root or cannot be resolved") from error
    if os.path.commonpath((str(root), str(resolved))) != str(root):
        raise ManifestError(f"{label} escapes the project root")
    return resolved
