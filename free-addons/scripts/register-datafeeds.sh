#!/usr/bin/env bash
set -euo pipefail

if ! command -v alice >/dev/null 2>&1; then
  echo "Error: 'alice' CLI not found on PATH." >&2
  exit 1
fi

if ! alice datafeed --help >/dev/null 2>&1; then
  echo "Error: Your OpenAlice build does not include 'alice datafeed' yet (requires PR #1873/#1882)." >&2
  echo "Run 'openalice update --channel dev --yes' once a newer dev build is published, then re-run this script." >&2
  exit 1
fi

echo "==> Verifying & registering datafeeds/us_options.py"
alice datafeed verify --entry datafeeds/us_options.py --symbol NVDA --resolution 1D
alice datafeed register --id us-options --entry datafeeds/us_options.py --display-name "US Options (yfinance + BS)"

echo "==> Verifying & registering datafeeds/cn_market.py"
alice datafeed verify --entry datafeeds/cn_market.py --symbol 600519 --resolution 1D
alice datafeed register --id cn-akshare --entry datafeeds/cn_market.py --display-name "CN A-Shares (AKShare)"

echo "==> Current registered custom datafeeds:"
alice datafeed list
