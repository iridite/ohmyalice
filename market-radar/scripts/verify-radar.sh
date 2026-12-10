#!/usr/bin/env bash
set -euo pipefail

WORKSPACE="${1:-$(pwd)}"
PASS=0
FAIL=0

check_cmd() {
  local label="$1"
  shift
  printf "  %-34s ... " "$label"
  local out
  if out=$("$@" 2>/dev/null) && echo "$out" | jq -e '.ok == true' >/dev/null 2>&1; then
    echo "OK"
    PASS=$((PASS + 1))
  else
    echo "FAIL"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Verifying OhMyAlice market-radar ($WORKSPACE) ==="
check_cmd "cross_asset_regime: snapshot"    uv run --script "$WORKSPACE/datafeeds/cross_asset_regime.py" snapshot
check_cmd "catalyst_radar: collect"         python3 "$WORKSPACE/datafeeds/catalyst_radar.py" collect
check_cmd "catalyst_radar: grep"            python3 "$WORKSPACE/datafeeds/catalyst_radar.py" grep --pattern "美联储|Fed|BTC|CPI" --lookback-hours 48 --limit 5
check_cmd "market_radar_watch: full run"    python3 "$WORKSPACE/research/monitors/market_radar_watch.py"

echo ""
echo "Summary: $PASS passed, $FAIL failed."
[[ "$FAIL" -eq 0 ]]
