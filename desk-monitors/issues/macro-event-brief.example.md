---
title: Post-CPI / Post-FOMC Multi-Asset Decision Brief (Template)
status: backlog
priority: high
assignee: "@new-each-run"
agent: agy
credentialSource: native
when:
  kind: at
  at: "2026-12-10T13:45:00Z"
timeout: 15m
---

Generate a **strictly read-only** multi-asset decision brief 15 minutes after a high-impact US macro release (CPI / FOMC / NFP). **NEVER place, modify, or cancel any orders.**

1. Run the one-shot multi-asset playbook generator:
   ```bash
   python3 playbooks/macro_event_brief.py \
     --event "Post-CPI Brief" \
     --crypto BTC \
     --equities IBIT,QQQ,NVDA \
     --format md \
     --output research/briefs/macro-event-latest.md
   ```
2. Cross-verify the headline macro release numbers (Actual vs Consensus) with `alice rss window` and `search_web`, and inspect your live broker positions read-only via `alice-uta account portfolio` & `alice-uta order list`.
3. Synthesize a concise, actionable decision summary (Upside Break / Downside Flush / Range Hold scenarios) and deliver it via:
   ```bash
   alice inbox push --body-file research/briefs/macro-event-latest.md
   ```
4. Mark this one-shot issue done when complete.
