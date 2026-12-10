#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE=""

usage() {
  cat <<EOF
Usage: $0 --workspace <path>

Installs OhMyAlice desk-monitors event playbooks (macro_event_brief.py & earnings_catalyst_brief.py)
into <workspace>/playbooks/.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace) WORKSPACE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ -z "$WORKSPACE" || ! -d "$WORKSPACE" ]]; then
  echo "Error: valid --workspace directory is required." >&2
  exit 1
fi

echo "==> Installing event playbooks into $WORKSPACE/playbooks/"
mkdir -p "$WORKSPACE/playbooks" "$WORKSPACE/research/briefs"
cp "$SCRIPT_DIR"/playbooks/*.py "$WORKSPACE/playbooks/"
chmod +x "$WORKSPACE"/playbooks/*.py

echo "Done! Try:"
echo "  cd \"$WORKSPACE\" && python3 playbooks/macro_event_brief.py --event \"Pre-CPI\" --format md"
echo "  cd \"$WORKSPACE\" && python3 playbooks/earnings_catalyst_brief.py --symbol NVDA --format md"
