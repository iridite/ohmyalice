#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${1:-$(pwd)}"
PASS=0
FAIL=0

check_json() {
  local label="$1"
  shift
  printf "  %-36s ... " "$label"
  local out
  if out=$("$@" 2>/dev/null) && echo "$out" | jq -e '.ok == true' >/dev/null 2>&1; then
    echo "OK"
    PASS=$((PASS + 1))
  else
    echo "FAIL"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Verifying OhMyAlice desk-monitors ($WORKSPACE) ==="
check_json "macro_event_brief (json)"     python3 "$WORKSPACE/playbooks/macro_event_brief.py" --event "SmokeTest" --equities IBIT,NVDA --format json
check_json "earnings_catalyst_brief NVDA" python3 "$WORKSPACE/playbooks/earnings_catalyst_brief.py" --symbol NVDA --expirations 2 --format json

echo ""
echo "Summary: $PASS passed, $FAIL failed."
[[ "$FAIL" -eq 0 ]]
