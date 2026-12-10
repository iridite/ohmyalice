#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE=""
WITH_OPENCLI=false
ENABLE_VENDORS=false

usage() {
  cat <<EOF
Usage: $0 --workspace <path> [--with-opencli] [--enable-vendors]

Options:
  --workspace <path>  Target OpenAlice Workspace directory (required)
  --with-opencli      Install @jackwener/opencli into ~/.local/bin (no sudo)
  --enable-vendors    Run 'alice market vendor-set' for eastmoney & twse
  -h, --help          Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace)
      WORKSPACE="${2:-}"
      shift 2
      ;;
    --with-opencli)
      WITH_OPENCLI=true
      shift
      ;;
    --enable-vendors)
      ENABLE_VENDORS=true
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

if [[ -z "$WORKSPACE" ]]; then
  echo "Error: --workspace is required." >&2
  usage
  exit 1
fi

if [[ ! -d "$WORKSPACE" ]]; then
  echo "Error: workspace directory does not exist: $WORKSPACE" >&2
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "Warning: 'uv' is not installed. Install from https://docs.astral.sh/uv/ to run datafeeds/*.py." >&2
fi

echo "==> Installing datafeeds into $WORKSPACE/datafeeds/"
mkdir -p "$WORKSPACE/datafeeds"
cp "$SCRIPT_DIR"/datafeeds/*.py "$WORKSPACE/datafeeds/"

echo "==> Installing OpenAlice Skill into $WORKSPACE/.agents/skills/free-addons/"
mkdir -p "$WORKSPACE/.agents/skills/free-addons"
cp "$SCRIPT_DIR/skills/free-addons/SKILL.md" "$WORKSPACE/.agents/skills/free-addons/SKILL.md"

if [[ "$WITH_OPENCLI" == "true" ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "Error: npm not found; cannot install @jackwener/opencli." >&2
    exit 1
  fi
  echo "==> Installing @jackwener/opencli into \$HOME/.local"
  npm install -g --prefix "$HOME/.local" @jackwener/opencli
  echo "    Installed: $(command -v opencli || echo "$HOME/.local/bin/opencli")"
fi

if [[ "$ENABLE_VENDORS" == "true" ]]; then
  if command -v alice >/dev/null 2>&1; then
    echo "==> Enabling eastmoney & twse market vendors in OpenAlice"
    (cd "$WORKSPACE" && alice market vendor-set --vendor eastmoney --enabled true >/dev/null)
    (cd "$WORKSPACE" && alice market vendor-set --vendor twse --enabled true >/dev/null)
  else
    echo "Warning: 'alice' CLI not found on PATH; skipping vendor-set." >&2
  fi
fi

echo ""
echo "Done! Next steps:"
echo "  1. Smoke-test all feeds: $SCRIPT_DIR/scripts/verify-all.sh \"$WORKSPACE/datafeeds\""
echo "  2. Review sanitized config templates in: $SCRIPT_DIR/configs/"
