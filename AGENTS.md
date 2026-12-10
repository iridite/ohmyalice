# OhMyAlice — Agent & Contributor Guide

OhMyAlice is the **read-only market-perception and addons layer** for OpenAlice (like `oh-my-zsh` for `zsh`).

## First-Principles Boundaries

1. **Extend perception, never replace OpenAlice core.**
   - Build keyless datafeeds, cross-asset regime signals, wire archives, read-only event briefs, config templates, and Agent Skills.
   - Leave order execution, broker state, portfolio risk/stress engines, backtesting, and scheduling daemons to OpenAlice (`UTA`, `Auto-Quant-V2`, `.alice/issues/`).
2. **Strictly read-only & sanctioned sources.**
   - Never mutate broker state, store credentials, commit personal IDs/paths, or bypass CAPTCHAs/Cloudflare/paywalls.
3. **Zero environment pollution.**
   - Python scripts use PEP 723 (`uv run --script`) or stdlib only, returning `{"ok": true, "data": ...}` / `{"ok": false, "error": "..."}` with `asOf` timestamps.
   - Prefer OpenAlice **Stdio JSON v1** (`protocol: 1`) on K-line/option datafeeds so they register cleanly with `alice datafeed`.
   - Use `httpx[socks]` with `max_keepalive_connections=0` for proxy resilience.
4. **Verify before pushing.**
   - Run the module's `verify-*.sh` script and confirm zero secrets before committing.
   - Mirror `SKILL.md` into both `.agents/skills/` and `.claude/skills/`.
