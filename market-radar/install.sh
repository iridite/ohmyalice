#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE=""
ENABLE_SCHEDULE=false

usage() {
  cat <<EOF
Usage: $0 --workspace <path> [--enable-schedule]

Options:
  --workspace <path>  Target OpenAlice Workspace directory (required)
  --enable-schedule   Copy market-radar-2h-watch.md into .alice/issues/
  -h, --help          Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace)
      WORKSPACE="${2:-}"
      shift 2
      ;;
    --enable-schedule)
      ENABLE_SCHEDULE=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ -z "$WORKSPACE" || ! -d "$WORKSPACE" ]]; then
  echo "Error: valid --workspace directory is required." >&2
  exit 1
fi

for req in us_options.py crypto_positioning.py prediction_markets.py cn_market.py; do
  if [[ ! -f "$WORKSPACE/datafeeds/$req" ]]; then
    echo "Warning: $WORKSPACE/datafeeds/$req not found. Install ../free-addons first for full market-radar functionality." >&2
  fi
done

echo "==> Installing market-radar datafeeds into $WORKSPACE/datafeeds/"
mkdir -p "$WORKSPACE/datafeeds"
cp "$SCRIPT_DIR"/datafeeds/*.py "$WORKSPACE/datafeeds/"
chmod +x "$WORKSPACE/datafeeds/catalyst_radar.py"

echo "==> Installing stateful monitor into $WORKSPACE/research/monitors/"
mkdir -p "$WORKSPACE/research/monitors"
cp "$SCRIPT_DIR/monitors/market_radar_watch.py" "$WORKSPACE/research/monitors/market_radar_watch.py"
chmod +x "$WORKSPACE/research/monitors/market_radar_watch.py"

if [[ "$ENABLE_SCHEDULE" == "true" ]]; then
  echo "==> Installing 2h scheduled Issue into $WORKSPACE/.alice/issues/market-radar-2h-watch.md"
  mkdir -p "$WORKSPACE/.alice/issues"
  cp "$SCRIPT_DIR/issues/market-radar-2h-watch.example.md" "$WORKSPACE/.alice/issues/market-radar-2h-watch.md"
fi

echo ""
echo "Done! Verify with:"
echo "  $SCRIPT_DIR/scripts/verify-radar.sh \"$WORKSPACE\""
