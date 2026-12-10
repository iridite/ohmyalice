---
title: Multi-asset market radar, CN wire archive & odds-jump watch (2h)
status: todo
priority: medium
assignee: "@new-each-run"
agent: agy
credentialSource: native
when:
  kind: every
  every: 2h
timeout: 15m
---

Run the unified 2-hour **strictly read-only** multi-asset market perception radar (`[[alpha-pursuit]]` / `[[crypto-btc]]`). **NEVER place, modify, or cancel any orders.**

### 1. Run the stateful market radar script
Execute:
```bash
python3 research/monitors/market_radar_watch.py
```

In one call, this script:
- Incrementally archives Chinese + global real-time financial wires (`eastmoney`, `sinafinance`, `cls`, `bloomberg`) into `research/monitors/cn-wire-archive.jsonl` (30-day rolling retention for retrospectives);
- Tracks liquid Polymarket + Kalshi probability jumps (`>= 5pp`) via `research/monitors/prediction-odds-state.json`;
- Evaluates cross-asset macro & Fed net liquidity regime (`WALCL - TGA - RRP`, VIX/VIX3M backwardation, HY OAS, USDJPY carry, BTC/QQQ correlation);
- Evaluates BTC 4-venue perp positioning, 30d funding z-score extremes, Deribit GEX flip & 25D skew, 3-venue orderbook depth, stablecoins, Fear & Greed, and IBIT options + Alpaca quote;
- Persists 12-hour per-signal cooldowns in `research/monitors/market-radar-state.json`.

### 2. Strictly low-noise exit rule
- Check `"triggered"` in the JSON output.
- If `"triggered": false` (including first baseline run): **exit silently immediately — do NOT call `alice inbox push`.**
- Do not alert on single-tick transient network errors; only alert when a real market trigger fires.

### 3. Brief & single Inbox alert (ONLY when `"triggered": true`)
1. Cross-check the newly triggered signal against `python3 datafeeds/catalyst_radar.py grep --pattern "..." --lookback-hours 4 --limit 10` and `alice rss grep` to identify the exact news/macro catalyst.
2. Push **ONE** concise, structured Chinese alert via `alice inbox push --body "..."` containing:
   - **触发信号与时间戳（`asOf`）**（跨资产 Regime 切换 / VIX 倒挂 / 预测市场赔率跳变 / 资金费率极端分位 / Deribit Gamma 翻转）；
   - **核心盘面与微结构快照**（美联储净流动性、VIX/VIX3M、BTC 4 所 OI 与加权费率、Deribit GEX/Zero-Gamma 翻转位、IBIT Alpaca 实时报价与 Max Pain、恐慌指数）；
   - **核实到的催化新闻**（附来源，若无明确催化如实说明）；
   - **只读观察建议**（关键观察位与风险提示，明确未执行任何交易）。
