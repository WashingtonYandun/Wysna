#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WYSNA_BIN=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --wysna)
      if [ "$#" -lt 2 ]; then
        echo "error: --wysna requires a path" >&2
        exit 2
      fi
      WYSNA_BIN="$2"
      shift 2
      ;;
    -h|--help)
      echo "Usage: ./tools/demo_audit_ops.sh [--wysna PATH]"
      exit 0
      ;;
    *)
      echo "error: unknown option '$1'" >&2
      exit 2
      ;;
  esac
done

if [ -z "$WYSNA_BIN" ]; then
  if [ -x "$ROOT/wysna" ]; then
    WYSNA_BIN="$ROOT/wysna"
  elif command -v wysna >/dev/null 2>&1; then
    WYSNA_BIN="$(command -v wysna)"
  else
    echo "error: no wysna executable found" >&2
    exit 2
  fi
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/wysna-demo.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

cd "$ROOT"

echo "==> [1/5] Static safety & capability analysis (json-v1)"
CHECK_JSON="$("$WYSNA_BIN" check --output-format=json-v1 examples/audit-ops/src/main.wysna)"
python3 - "$CHECK_JSON" <<'PY'
import json, sys
payload = json.loads(sys.argv[1])
facts = payload["safety_facts"]
assert payload["status"] == "ok", payload
assert facts["schema_version"] == "wysna.safety-facts/1"
assert facts["checked"] is True
print(
    f"    memory_model={facts['memory_model']} capabilities={facts['capabilities']} "
    f"contracts={facts['contracts']} arc_cycles={facts['arc_cycles']} "
    f"untrusted_externs={facts['untrusted_externs']}"
)
PY

echo "==> [2/5] Negative capability gate (deny filesystem.read -> expect W5006)"
set +e
DENY_JSON="$("$WYSNA_BIN" check --deny=filesystem.read --output-format=json-v1 examples/audit-ops/src/main.wysna 2>/dev/null)"
DENY_RC=$?
set -e
if [ "$DENY_RC" -eq 0 ]; then
  echo "error: expected policy denial to fail with W5006" >&2
  exit 1
fi
python3 - "$DENY_JSON" <<'PY'
import json, sys
payload = json.loads(sys.argv[1])
assert payload["status"] == "diagnostic_error", payload
codes = [d["code"] for d in payload["diagnostics"]]
assert "W5006" in codes, payload
policy = payload["safety_facts"]["policy"]
assert policy["passed"] is False and "filesystem.read" in policy["violations"], policy
print(f"    blocked cleanly: codes={codes} violations={policy['violations']}")
PY

echo "==> [3/5] Project check & tests (examples/audit-ops)"
"$WYSNA_BIN" project check --manifest examples/audit-ops/wysna.toml >/dev/null
"$WYSNA_BIN" project test --manifest examples/audit-ops/wysna.toml

echo "==> [4/5] Build & run native audit-ops binary (--demo)"
OUT_BIN="$TMP_DIR/audit-ops"
"$WYSNA_BIN" build examples/audit-ops/src/main.wysna -o "$OUT_BIN"
"$OUT_BIN" --demo

echo "==> [5/5] Export machine-readable contract schema (audit.wysna)"
SCHEMA_JSON="$("$WYSNA_BIN" schema examples/audit-ops/src/audit.wysna --output-format=json-v1)"
python3 - "$SCHEMA_JSON" <<'PY'
import json, sys
payload = json.loads(sys.argv[1])
assert payload["status"] == "ok", payload
result = payload.get("result", payload)
tools = result.get("tools", [])
names = [t.get("name") or t.get("function", {}).get("name") for t in tools]
print(f"    exported tool schemas: count={len(tools)} names={names}")
PY

echo "[OK] audit-ops showcase completed"
