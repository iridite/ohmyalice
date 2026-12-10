---
title: US Equity Pre/Post-Earnings Catalyst Brief (Template)
status: backlog
priority: medium
assignee: "@new-each-run"
agent: agy
credentialSource: native
when:
  kind: at
  at: "2026-12-15T20:00:00Z"
timeout: 15m
---

Generate a **strictly read-only** pre- or post-earnings catalyst brief for a target US stock (replace `NVDA` with your target ticker). **NEVER place, modify, or cancel any orders.**

1. Run the earnings catalyst playbook:
   ```bash
   python3 playbooks/earnings_catalyst_brief.py \
     --symbol NVDA \
     --expirations 3 \
     --format md \
     --output research/briefs/earnings-nvda-latest.md
   ```
2. If a brand-new `8-K` or `10-Q` appeared in section 3, pull its plain text directly with:
   ```bash
   uv run --script datafeeds/sec_edgar.py read --url <sec_url> --max-chars 6000
   ```
3. Push the final brief to Inbox via `alice inbox push --body-file research/briefs/earnings-nvda-latest.md` and mark this one-shot issue done.
