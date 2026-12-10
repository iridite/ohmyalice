#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE=""
WITH_OPENCLI=false
ENABLE_VENDORS=false
APPLY_NEWS_FEEDS=false
ENABLE_SCHEDULE=false
VERIFY=false

usage() {
  cat <<EOF
OhMyAlice unified installer — installs free-addons + market-radar + desk-monitors into an OpenAlice Workspace.

Usage: $0 --workspace <path> [options]

Options:
  --workspace <path>  Target OpenAlice Workspace directory (required)
  --with-opencli      Install @jackwener/opencli into ~/.local/bin if missing
  --enable-vendors    Enable eastmoney & twse vendors via alice CLI
  --apply-news-feeds  Safely enable verified extra RSS feeds (ft, economist-finance, scmp-economy)
  --enable-schedule   Install 2h read-only market-radar-2h-watch.md Issue
  --verify            Run full smoke test suites (19 checks) after installation
  -h, --help          Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace) WORKSPACE="${2:-}"; shift 2 ;;
    --with-opencli) WITH_OPENCLI=true; shift ;;
    --enable-vendors) ENABLE_VENDORS=true; shift ;;
    --apply-news-feeds) APPLY_NEWS_FEEDS=true; shift ;;
    --enable-schedule) ENABLE_SCHEDULE=true; shift ;;
    --verify) VERIFY=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ -z "$WORKSPACE" || ! -d "$WORKSPACE" ]]; then
  echo "Error: valid --workspace directory is required." >&2
  usage
  exit 1
fi

FREE_ARGS=(--workspace "$WORKSPACE")
[[ "$WITH_OPENCLI" == "true" ]] && FREE_ARGS+=(--with-opencli)
[[ "$ENABLE_VENDORS" == "true" ]] && FREE_ARGS+=(--enable-vendors)
[[ "$APPLY_NEWS_FEEDS" == "true" ]] && FREE_ARGS+=(--apply-news-feeds)

RADAR_ARGS=(--workspace "$WORKSPACE")
[[ "$ENABLE_SCHEDULE" == "true" ]] && RADAR_ARGS+=(--enable-schedule)

echo "=== [1/3] Installing OhMyAlice free-addons ==="
"$SCRIPT_DIR/free-addons/install.sh" "${FREE_ARGS[@]}"

echo ""
echo "=== [2/3] Installing OhMyAlice market-radar ==="
"$SCRIPT_DIR/market-radar/install.sh" "${RADAR_ARGS[@]}"

echo ""
echo "=== [3/3] Installing OhMyAlice desk-monitors ==="
"$SCRIPT_DIR/desk-monitors/install.sh" --workspace "$WORKSPACE"

if [[ "$VERIFY" == "true" ]]; then
  echo ""
  echo "=== Running Verification Suites (19 checks) ==="
  "$SCRIPT_DIR/free-addons/scripts/verify-all.sh" "$WORKSPACE/datafeeds"
  "$SCRIPT_DIR/market-radar/scripts/verify-radar.sh" "$WORKSPACE"
  "$SCRIPT_DIR/desk-monitors/scripts/verify-monitors.sh" "$WORKSPACE"
fi
