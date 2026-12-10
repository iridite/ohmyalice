#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE=""
WITH_OPENCLI=false
ENABLE_VENDORS=false
APPLY_NEWS_FEEDS=false
OPENALICE_HOME_ARG=""

usage() {
  cat <<EOF
Usage: $0 --workspace <path> [options]

Options:
  --workspace <path>      Target OpenAlice Workspace directory (required)
  --with-opencli          Install @jackwener/opencli into ~/.local/bin (no sudo)
  --enable-vendors        Enable eastmoney & twse market vendors via alice CLI
  --apply-news-feeds      Safely enable verified extra built-in RSS feeds (ft, economist-finance, scmp-economy)
  --openalice-home <dir>  Override OpenAlice home for --apply-news-feeds (default: auto-detect)
  -h, --help              Show this help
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
    --apply-news-feeds)
      APPLY_NEWS_FEEDS=true
      shift
      ;;
    --openalice-home)
      OPENALICE_HOME_ARG="${2:-}"
      shift 2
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
  usage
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

if [[ -d "$WORKSPACE/.claude" ]]; then
  echo "==> Mirroring Skill into $WORKSPACE/.claude/skills/free-addons/ (Claude Code runtime)"
  mkdir -p "$WORKSPACE/.claude/skills/free-addons"
  cp "$SCRIPT_DIR/skills/free-addons/SKILL.md" "$WORKSPACE/.claude/skills/free-addons/SKILL.md"
fi

if [[ "$WITH_OPENCLI" == "true" ]]; then
  if command -v opencli >/dev/null 2>&1; then
    echo "==> opencli already installed: $(command -v opencli) ($(opencli --version 2>/dev/null || echo unknown))"
  else
    if ! command -v npm >/dev/null 2>&1; then
      echo "Error: npm not found; cannot install @jackwener/opencli." >&2
      exit 1
    fi
    echo "==> Installing @jackwener/opencli into \$HOME/.local"
    npm install -g --prefix "$HOME/.local" @jackwener/opencli
    echo "    Installed: $(command -v opencli || echo "$HOME/.local/bin/opencli")"
  fi
fi

run_alice() {
  if (cd "$WORKSPACE" && alice "$@" >/dev/null 2>&1); then
    return 0
  elif command -v openalice >/dev/null 2>&1 && (cd "$WORKSPACE" && openalice exec alice "$@" >/dev/null 2>&1); then
    return 0
  fi
  return 1
}

if [[ "$ENABLE_VENDORS" == "true" ]]; then
  echo "==> Enabling eastmoney & twse market vendors in OpenAlice"
  run_alice market vendor-set --vendor eastmoney --enabled true || echo "Warning: could not enable eastmoney via CLI" >&2
  run_alice market vendor-set --vendor twse --enabled true || echo "Warning: could not enable twse via CLI" >&2
fi

if [[ "$APPLY_NEWS_FEEDS" == "true" ]]; then
  OA_HOME="${OPENALICE_HOME_ARG:-${OPENALICE_HOME:-}}"
  if [[ -z "$OA_HOME" ]]; then
    # Infer from workspace path <OPENALICE_HOME>/workspaces/workspaces/<ws>
    CANDIDATE="$(cd "$WORKSPACE/../../.." 2>/dev/null && pwd || true)"
    if [[ -f "$CANDIDATE/data/config/news.json" ]]; then
      OA_HOME="$CANDIDATE"
    elif [[ -f "$HOME/.openalice-trader/data/config/news.json" ]]; then
      OA_HOME="$HOME/.openalice-trader"
    elif [[ -f "$HOME/.openalice/data/config/news.json" ]]; then
      OA_HOME="$HOME/.openalice"
    fi
  fi
  if [[ -n "$OA_HOME" && -f "$OA_HOME/data/config/news.json" ]]; then
    echo "==> Enabling verified RSS feeds (ft, economist-finance, scmp-economy) in $OA_HOME/data/config/news.json"
    python3 - "$OA_HOME/data/config/news.json" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
d = json.loads(p.read_text(encoding="utf-8"))
enable_set = {"ft", "economist-finance", "scmp-economy"}
disable_broken = {"marketwatch-pulse"}
enabled_now, disabled_now = [], []
for f in d.get("feeds", []):
    src = f.get("source")
    if src in enable_set and not f.get("enabled"):
        f["enabled"] = True
        enabled_now.append(src)
    elif src in disable_broken and f.get("enabled"):
        f["enabled"] = False
        disabled_now.append(src)
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"    Enabled: {enabled_now}, Disabled broken: {disabled_now}, Total active: {sum(1 for x in d.get('feeds', []) if x.get('enabled'))}")
PY
  else
    echo "Warning: news.json not found; skipping --apply-news-feeds." >&2
  fi
fi

echo ""
echo "Done! Next steps:"
echo "  1. Smoke-test all feeds: $SCRIPT_DIR/scripts/verify-all.sh \"$WORKSPACE/datafeeds\""
echo "  2. Review sanitized config templates in: $SCRIPT_DIR/configs/"
