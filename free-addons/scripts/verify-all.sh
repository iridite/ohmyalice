#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATAFEEDS_DIR="${1:-$SCRIPT_DIR/../datafeeds}"

PASS=0
FAIL=0

check_cmd() {
  local label="$1"
  shift
  printf "  %-32s ... " "$label"
  local out
  if out=$("$@" 2>/dev/null) && echo "$out" | jq -e '.ok == true' >/dev/null 2>&1; then
    echo "OK"
    PASS=$((PASS + 1))
  else
    echo "FAIL"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Verifying OhMyAlice free-addons ($DATAFEEDS_DIR) ==="

check_cmd "us_options: chain NVDA"       uv run --script "$DATAFEEDS_DIR/us_options.py" chain --symbol NVDA --near-atm 2
check_cmd "us_options: summary+GEX NVDA" uv run --script "$DATAFEEDS_DIR/us_options.py" summary --symbol NVDA --expirations 2
check_cmd "cn_market: cls-news"          uv run --script "$DATAFEEDS_DIR/cn_market.py" cls-news --limit 2
check_cmd "cn_market: macro pmi"         uv run --script "$DATAFEEDS_DIR/cn_market.py" macro --indicator pmi --limit 2
check_cmd "crypto_pos: dashboard BTC"    uv run --script "$DATAFEEDS_DIR/crypto_positioning.py" dashboard --symbol BTC
check_cmd "crypto_pos: deribit-gex BTC"  uv run --script "$DATAFEEDS_DIR/crypto_positioning.py" deribit-gex --symbol BTC --expirations 2
check_cmd "prediction_markets: trending" uv run --script "$DATAFEEDS_DIR/prediction_markets.py" trending --limit 2
check_cmd "sec_edgar: filings NVDA"      uv run --script "$DATAFEEDS_DIR/sec_edgar.py" filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 2
check_cmd "cftc_cot: institutional board" uv run --script "$DATAFEEDS_DIR/cftc_cot.py" board

if command -v opencli >/dev/null 2>&1; then
  echo ""
  echo "=== Verifying opencli public finance adapters ==="
  check_cmd "opencli: eastmoney kuaixun"   opencli eastmoney kuaixun --limit 2 -f json
  check_cmd "opencli: sinafinance news"    opencli sinafinance rolling-news -f json
  check_cmd "opencli: binance BTCUSDT"     opencli binance price BTCUSDT -f json
  check_cmd "opencli: defillama protocols" opencli defillama protocols --limit 2 -f json
  check_cmd "opencli: bloomberg markets"   opencli bloomberg markets --limit 2 -f json
else
  echo ""
  echo "(opencli not installed; skipping opencli checks)"
fi

echo ""
echo "Summary: $PASS passed, $FAIL failed."
[[ "$FAIL" -eq 0 ]]
