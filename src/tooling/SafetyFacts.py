"""Structured static safety and capability facts (`wysna.safety-facts/1`)."""
import os

from tooling.CapabilityPolicy import CAPABILITY_NAMES, parse_capabilities


SCHEMA_VERSION = "wysna.safety-facts/1"
MEMORY_MODEL = "arc+cow"


def _contract_source_key(source):
    file_path = getattr(source, "file", "") or ""
    normalized = os.path.realpath(file_path) if file_path else ""
    return (normalized, getattr(source, "line", 0), getattr(source, "col", 0))


def _policy_summary(policy, *, checked, capabilities=(), untrusted_externs=(),
                    resolved_complete=True):
    if policy is None:
        return None
    mode, allowed_caps = policy
    sorted_policy_caps = sorted(allowed_caps)
    if not checked:
        return {
            "mode": mode,
            "capabilities": sorted_policy_caps,
            "passed": None,
            "violations": [],
        }
    if untrusted_externs:
        violations = ["native-ffi"]
    elif not resolved_complete:
        violations = ["unknown"]
    elif mode == "deny":
        violations = sorted(set(capabilities) & set(allowed_caps))
    else:
        violations = sorted(set(capabilities) - set(allowed_caps))
    return {
        "mode": mode,
        "capabilities": sorted_policy_caps,
        "passed": len(violations) == 0 and not untrusted_externs and bool(resolved_complete),
        "violations": violations,
    }


def unchecked_safety_facts(*, policy=None):
    """Return safety_facts for a check invocation that failed before MIR lowering."""
    return {
        "schema_version": SCHEMA_VERSION,
        "memory_model": MEMORY_MODEL,
        "checked": False,
        "capabilities": [],
        "untrusted_externs": [],
        "arc_cycles": 0,
        "contracts": 0,
        "policy": _policy_summary(policy, checked=False),
    }


def collect_safety_facts(service, checked, *, arc_cycles=0, policy=None):
    """Build deterministic static safety_facts from a typechecked Seed program."""
    report, untrusted_bindings = service.explain_with_foreign_bindings(checked)
    program = report.get("program", {})
    raw_caps = program.get("resolved_capabilities", program.get("capabilities", ()))
    capabilities = sorted(cap for cap in raw_caps if cap in CAPABILITY_NAMES)
    untrusted_externs = sorted(set(untrusted_bindings or ()))
    resolved_complete = bool(
        program.get("resolved_complete", program.get("complete_within_model", True))
    )

    mir_module = service.lower_mir(checked)
    contract_keys = set()
    for fn in mir_module.functions:
        for block in fn.blocks:
            for op in block.operations:
                if op.opcode == "runtime" and op.data.get("name") == "wysna_builtin_contract_assert_at":
                    contract_keys.add(_contract_source_key(op.source))

    return {
        "schema_version": SCHEMA_VERSION,
        "memory_model": MEMORY_MODEL,
        "checked": True,
        "capabilities": capabilities,
        "untrusted_externs": untrusted_externs,
        "arc_cycles": int(arc_cycles),
        "contracts": len(contract_keys),
        "policy": _policy_summary(
            policy,
            checked=True,
            capabilities=capabilities,
            untrusted_externs=untrusted_externs,
            resolved_complete=resolved_complete,
        ),
    }


def parse_mcp_capability_policy(arguments):
    """Parse optional MCP allow_capabilities / deny_capabilities arguments."""
    has_allow = "allow_capabilities" in arguments and arguments["allow_capabilities"] is not None
    has_deny = "deny_capabilities" in arguments and arguments["deny_capabilities"] is not None
    if has_allow and has_deny:
        raise ValueError("allow_capabilities and deny_capabilities cannot be combined")
    if not has_allow and not has_deny:
        return None
    mode = "allow" if has_allow else "deny"
    key = "allow_capabilities" if has_allow else "deny_capabilities"
    raw = arguments[key]
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"'{key}' must be a non-empty array of capability names")
    if not all(isinstance(item, str) for item in raw):
        raise ValueError(f"'{key}' entries must be strings")
    return (mode, parse_capabilities(",".join(raw)))
