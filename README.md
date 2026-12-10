<p align="center">
  <img src="./assets/banner.jpg" alt="OhMyAlice — Zero-Key Market Perception & Free Addons for OpenAlice" width="100%" />
</p>

<h1 align="center">OhMyAlice</h1>

<p align="center">
  <strong>Turn your <a href="https://github.com/TraderAlice/OpenAlice">OpenAlice</a> trading desk into a Bloomberg-grade multi-asset sensor array — for $0/month and zero API keys.</strong>
</p>

<p align="center">
  <a href="./README.md"><strong>English</strong></a> ·
  <a href="./README_CN.md">简体中文</a>
</p>

<p align="center">
  <a href="https://github.com/iridite/ohmyalice/releases/tag/v0.1.0"><img src="https://img.shields.io/badge/release-v0.1.0-10B981?style=flat-square" alt="Release v0.1.0" /></a>
  <a href="https://github.com/iridite/ohmyalice/stargazers"><img src="https://img.shields.io/github/stars/iridite/ohmyalice?style=flat-square&logo=github&color=10B981" alt="GitHub Stars" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-06B6D4?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/API%20Keys-Zero%20Required-10B981?style=flat-square" alt="Zero API Keys" />
  <img src="https://img.shields.io/badge/runtime-uv%20PEP%20723%20%7C%20opencli-F59E0B?style=flat-square" alt="uv PEP 723" />
  <img src="https://img.shields.io/badge/OpenAlice-v0.95%2B%20%26%20Stdio%20v1-6366F1?style=flat-square" alt="OpenAlice Compatible" />
  <img src="https://img.shields.io/badge/smoke%20tests-20%2F20%20passing-10B981?style=flat-square" alt="20/20 Passing" />
</p>

<p align="center">
  <a href="#-why-ohmyalice">Why OhMyAlice</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-30-second-quick-start">Quick Start</a> •
  <a href="#-modules">Modules</a> •
  <a href="#-live-output-showcase">Live Showcase</a> •
  <a href="#-roadmap">Roadmap</a>
</p>

---

> **OpenAlice** gave you a *"one-person Wall Street"*.
> **OhMyAlice** wires up the missing institutional market-perception layer — **Fed net liquidity, options dealer GEX & 25D skew, 4-venue perp crowding, prediction-market odds jumps, SEC 10-K/8-K/13F filings, and 7×24 Chinese/global financial wires** — packaged as zero-bloat, dogfooded, drop-in modules.

---

## ⚡ Why OhMyAlice?

Out of the box, an AI trading desk sees price candles and basic headlines. Real edge lives in **liquidity regimes, dealer gamma positioning, cross-venue crowding, and real-money odds shifts**.

| Perception Layer | Stock OpenAlice | OpenAlice + **OhMyAlice** |
|---|---|---|
| **Macro & Liquidity** | Static FRED cards | **Fed Net Liquidity (`WALCL − TGA − RRP`)**, HY OAS, 10Y Real Yield, `VIX/VIX3M` backwardation, `USDJPY` carry unwind watch, BTC/QQQ rolling correlation & composite **Regime Scorer** |
| **US Equity / ETF Options** | Broker-gated | **Keyless full option chains** (`yfinance`) + pure-Python **Black-Scholes Greeks**, after-hours IV solver, **Dealer GEX**, Call/Put Gamma Walls, Zero-Gamma Flip, **25D Skew**, Max Pain, Expected Move + optional **Alpaca UTA** live quote |
| **Crypto Microstructure** | Single-exchange K-lines | **4-venue Perp OI & weighted Funding** (Binance/OKX/Bybit/Hyperliquid) + **30d Funding Z-Score** + **3-venue Orderbook Depth Imbalance** + **Deribit Live GEX / 25D Skew** + DefiLlama Stablecoin Flows & Fees + Fear & Greed |
| **Event Probabilities** | News headlines only | **Polymarket + Kalshi** live implied probabilities + **stateful liquid Odds-Delta tracker** (filters out illiquid ghost contracts) |
| **Primary US Filings** | Form-4 insiders | Official **SEC EDGAR** `10-K / 10-Q / 8-K / 13F-HR` lookup, standardized **US-GAAP XBRL** financials & clean plain-text filing extraction |
| **Chinese & Global Wires** | English RSS only | **7×24 CLS Telegraph + Eastmoney + Sina Finance + Bloomberg** incremental deduplicated JSONL archive (`grep` / `window` for retrospectives) + `opencli` public adapters (Northbound, Longhu, Convertibles, THS) |
| **Autonomous Radar** | Manual ad-hoc checks | **2-hour strictly read-only stateful radar** (`market-radar-2h-watch`) with **12h per-signal cooldowns** — exits silently unless a high-conviction regime/odds/microstructure trigger fires |
| **Multi-Runtime Skills** | Manual prompting | Drop-in **`SKILL.md`** auto-mirrored into **both `.agents/skills/` and `.claude/skills/`** so Antigravity, Codex, and Claude Code know every command immediately |

---

> **Strictly read-only perception layer** — OhMyAlice extends what OpenAlice sees; trading execution, portfolio risk, and backtesting stay with native OpenAlice (`UTA` & `Auto-Quant-V2`). See [`AGENTS.md`](./AGENTS.md) for contributor conventions.

## 🧭 Architecture

```mermaid
flowchart LR
    subgraph Sources["Keyless Public Sources ($0/mo)"]
        S1["FRED / Yahoo / Alpaca UTA"]
        S2["Binance / OKX / Bybit / Hyperliquid / Deribit"]
        S3["DefiLlama / Alternative.me"]
        S4["Polymarket / Kalshi"]
        S5["SEC EDGAR / AKShare / opencli Wires"]
    end

    subgraph OhMyAlice["OhMyAlice Modules"]
        FA["free-addons/\n5 uv PEP 723 Datafeeds\n+ opencli + Sanitized Configs"]
        MR["market-radar/\ncross_asset_regime.py\ncatalyst_radar.py\nmarket_radar_watch.py"]
    end

    subgraph Desk["OpenAlice Trading Desk"]
        SK["Agent Skills\n.agents/skills & .claude/skills"]
        AR["30d JSONL Wire Archive\n& Odds-Delta State"]
        SC["2h Headless Radar Issue\n(12h Cooldown, Read-Only)"]
        DF["Stdio JSON v1 Protocol\n(alice datafeed Ready)"]
    end

    S1 & S2 & S3 & S4 & S5 --> FA
    FA --> MR
    FA --> SK
    FA --> DF
    MR --> AR
    MR --> SC
    SC -->|"High-Conviction Alert Only"| INBOX["OpenAlice Inbox / Telegram"]
```

---

## 🚀 30-Second Quick Start

### Prerequisites
- [`uv`](https://docs.astral.sh/uv/) (handles all Python dependencies automatically in isolated PEP 723 caches — zero virtualenv pollution)
- `jq` and `python3`
- Node.js / `npm` *(optional, only needed for `--with-opencli`)*

### One-Command Install (Recommended)

```bash
git clone https://github.com/iridite/ohmyalice.git
cd ohmyalice

./install.sh \
  --workspace /path/to/your/openalice-workspace \
  --with-opencli \
  --enable-vendors \
  --apply-news-feeds \
  --enable-schedule \
  --verify
```

<details>
<summary><strong>What every installer flag does (opt-in, never overwrites secrets)</strong></summary>

| Flag | Action |
|---|---|
| `--workspace <path>` | *(Required)* Target OpenAlice Workspace directory. Copies scripts into `datafeeds/` & `research/monitors/`, and mirrors `SKILL.md` into both `.agents/skills/free-addons/` and `.claude/skills/free-addons/`. |
| `--with-opencli` | Installs `@jackwener/opencli` into `~/.local/bin` (no `sudo` required) if not already present. |
| `--enable-vendors` | Enables OpenAlice's built-in keyless `eastmoney` (CN A-shares) & `twse` (Taiwan equities) search vendors (automatically falls back to `openalice exec`). |
| `--apply-news-feeds` | Safely enables verified HTTP 200 built-in RSS feeds (`ft`, `economist-finance`, `scmp-economy`) and disables broken `marketwatch-pulse` (HTTP 400) without touching custom user feeds. |
| `--enable-schedule` | Installs the strictly read-only 2-hour radar schedule into `.alice/issues/market-radar-2h-watch.md`. |
| `--verify` | Runs `verify-all.sh` (13 checks), `verify-radar.sh` (4 checks), and `verify-monitors.sh` (2 checks) — **19/19** end-to-end against live endpoints. |

</details>

---

## 📦 Modules

OhMyAlice is structured as clean, composable subdirectories (**not** git submodules) so you can install the full stack or cherry-pick a single module:

### 1. [`free-addons/`](./free-addons/) — Keyless Multi-Asset Datafeeds, `opencli` & Config Templates

- **[`us_options.py`](./free-addons/datafeeds/us_options.py)** — US equity/ETF option chains + Black-Scholes Greeks + after-hours IV solver + Dealer GEX, Call/Put Walls, Zero-Gamma Flip, 25D Skew, Max Pain, Expected Move + optional Alpaca UTA quote cross-check. *(Stdio JSON v1 + CLI)*
- **[`crypto_positioning.py`](./free-addons/datafeeds/crypto_positioning.py)** — 4-venue perp OI & OI-weighted annualized funding (Binance/OKX/Bybit/Hyperliquid), 3-venue orderbook depth imbalance & walls, 30d funding rate Z-Score/percentile, Deribit live GEX & 25D Skew, DefiLlama stablecoin 1d/7d/30d supply flows & protocol fees, Crypto Fear & Greed.
- **[`prediction_markets.py`](./free-addons/datafeeds/prediction_markets.py)** — Polymarket Gamma + Kalshi v2 implied probabilities (`trending`, `macro`, `search`) + stateful liquid odds-jump `delta` tracker.
- **[`cn_market.py`](./free-addons/datafeeds/cn_market.py)** — CLS 7×24 Chinese financial telegraphs, China macro (CPI / PMI / LPR / M2), A-share individual capital flow & forward-adjusted K-lines via AKShare 1.20+. *(Stdio JSON v1 + CLI)*
- **[`sec_edgar.py`](./free-addons/datafeeds/sec_edgar.py)** — Official SEC EDGAR `10-K / 10-Q / 8-K / 13F-HR` filings, CIK search, US-GAAP XBRL facts, and clean plain-text filing reader.
- **[`cftc_cot.py`](./free-addons/datafeeds/cftc_cot.py)** — Official CFTC Socrata API institutional positioning (Asset Managers vs Leveraged Funds / Managed Money) across CME BTC, SPX, NDX, JPY, UST10Y, DXY, Gold & WTI with 52-week percentiles, Z-Scores & crowding extremes.
- **[`configs/`](./free-addons/configs/)** — 100% sanitized templates (`market-data.example.json`, `provider-keys.example.json`, `news.recommended.json`, `trading.keyless.example.json`).
- **[`skills/free-addons/SKILL.md`](./free-addons/skills/free-addons/SKILL.md)** — Drop-in Agent Skill covering every script and keyless `opencli` finance adapter.

### 2. [`market-radar/`](./market-radar/) — Cross-Asset Regime Engine, Wire Archive & Stateful Radar

- **[`cross_asset_regime.py`](./market-radar/datafeeds/cross_asset_regime.py)** — Fed Net Liquidity (`WALCL/1000 − WTREGEN/1000 − RRPONTSYD`), HY OAS, 10Y Real Yield, STLFSI4, `^VIX / ^VIX3M` term structure, `HYG/LQD`, `DXY`, `USDJPY` carry unwind watch, 30d/60d BTC rolling correlations & deterministic Regime Scorer.
- **[`catalyst_radar.py`](./market-radar/datafeeds/catalyst_radar.py)** — Zero-dependency stdlib incremental JSONL archiver (`eastmoney` + `sinafinance` + `cls` + `bloomberg`, 30-day rolling retention) with Unix-style `grep`, `window` (oldest-first for retrospectives), and `scan`.
- **[`market_radar_watch.py`](./market-radar/monitors/market_radar_watch.py)** — 5-way concurrent stateful scanner with 12-hour per-signal cooldowns; exits silently with `"triggered": false` during normal chop.
- **[`market-radar-2h-watch.example.md`](./market-radar/issues/market-radar-2h-watch.example.md)** — Ready-to-run OpenAlice scheduled Issue template (strictly read-only).

### 3. [`desk-monitors/`](./desk-monitors/) — One-Shot Event Playbooks (FOMC / CPI / Earnings)

- **[`macro_event_brief.py`](./desk-monitors/playbooks/macro_event_brief.py)** — Concurrently compiles cross-asset macro & Fed liquidity, BTC microstructure + Deribit GEX, US ETF/equity options GEX + Alpaca quotes, Polymarket/Kalshi odds, and 7×24 wire headlines into a single Inbox-ready Markdown or JSON brief.
- **[`earnings_catalyst_brief.py`](./desk-monitors/playbooks/earnings_catalyst_brief.py)** — One-shot US equity earnings brief combining options implied move & GEX term structure, SEC EDGAR US-GAAP XBRL financials & recent 10-K/10-Q/8-K links, and recent wire mentions.
- **[`issues/`](./desk-monitors/issues/)** — Ready-to-schedule one-shot OpenAlice Issue templates (`macro-event-brief.example.md`, `earnings-preview.example.md`).

<details>
<summary><strong>Command Cheat Sheet (click to expand)</strong></summary>

```bash
# Cross-asset macro & Fed net liquidity regime
uv run --script datafeeds/cross_asset_regime.py snapshot
uv run --script datafeeds/cross_asset_regime.py liquidity --weeks 16

# US equity / ETF options GEX, 25D skew, Max Pain & Alpaca live quote
uv run --script datafeeds/us_options.py summary --symbol NVDA --expirations 4 --with-alpaca-quote
uv run --script datafeeds/us_options.py chain --symbol IBIT --near-atm 6

# Crypto 4-venue perp, 3-venue depth, 30d funding z-score & Deribit GEX
uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
uv run --script datafeeds/crypto_positioning.py deribit-gex --symbol BTC --expirations 4

# Polymarket + Kalshi implied probabilities & liquid odds jumps
uv run --script datafeeds/prediction_markets.py macro --limit 12
uv run --script datafeeds/prediction_markets.py delta --threshold 5.0

# Chinese & global financial wire archive + retrospective event window
python3 datafeeds/catalyst_radar.py collect
python3 datafeeds/catalyst_radar.py grep --pattern "美联储|CPI|BTC|Fed" --lookback-hours 24
python3 datafeeds/catalyst_radar.py window --from 2026-12-10 --pattern "CPI|Fed"

# SEC EDGAR filings, 13F institutions & US-GAAP XBRL
uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
uv run --script datafeeds/sec_edgar.py facts --symbol AAPL --periods 4

# Keyless opencli public finance adapters (no browser required)
opencli eastmoney kuaixun --limit 20 -f json
opencli eastmoney northbound -f json
opencli bloomberg markets --limit 20 -f json
opencli binance price BTCUSDT -f json
opencli defillama protocols --limit 20 -f json
```

</details>

---

## 📸 Live Output Showcase

Real snapshots captured from a single live dogfooding run (zero paid data subscriptions):

<details open>
<summary><strong>1. Unified 5-Way Market Radar Snapshot (<code>python3 research/monitors/market_radar_watch.py</code> — 11s runtime)</strong></summary>

```json
{
  "ok": true,
  "triggered": false,
  "errors": null,
  "snapshot": {
    "overallRegime": "CAUTIOUS_MIXED",
    "riskScore": 0,
    "fedNetLiquidityBn": 5774.2,
    "vixTermRatio": 0.9389,
    "btcTotalOiUsd": 12514924886.76,
    "btcFundingAnnualPct": 1.296,
    "btcFundingZ30d": -1.064,
    "deribitGammaRegime": "NEGATIVE_GAMMA_VOLATILE",
    "deribitZeroGammaFlip": 48291.01,
    "fngValue": 5,
    "ibitAlpacaLast": 28.32,
    "ibitMaxPain": 28.0,
    "ibitRr25SkewPct": -9.93,
    "wireArchivedTotal": 151
  }
}
```

</details>

<details>
<summary><strong>2. US Options Dealer GEX + 25D Skew + Alpaca Cross-Check (<code>us_options.py summary --symbol NVDA</code>)</strong></summary>

```json
{
  "source": "yfinance+bs+alpaca",
  "underlyingPrice": 132.82,
  "nearest": {
    "expiration": "2026-12-11",
    "putCallOiRatio": 0.603,
    "maxPainStrike": 138.0,
    "netGex1pctUsd": 64571183.03,
    "gammaRegime": "POSITIVE_GAMMA_PIN",
    "callGammaWall": { "strike": 140.0, "gex1pctUsd": 21553905.93 },
    "putGammaWall": { "strike": 125.0, "gex1pctUsd": -9514930.01 },
    "zeroGammaFlipStrike": 132.34,
    "atmIvPct": 131.76,
    "rr25SkewPct": -9.97,
    "expectedMovePct": 8.74
  }
}
```

</details>

---

## 🛡️ Dogfooded & Production-Hardened

Every module in OhMyAlice is actively dogfooded on a live OpenAlice trading desk:
- **Zero-secret guarantee**: All configs in `configs/` are sanitized templates; `provider-keys.json`, `accounts.json`, and `sealing.key` are gitignored.
- **SOCKS proxy native**: All `httpx` scripts declare `httpx[socks]` via PEP 723 so they work seamlessly behind proxies.
- **After-hours options realism**: Automatically detects stale/zero after-hours Yahoo quotes (`bid=ask=0`) and solves consistent Black-Scholes IV from `mark` (explicitly tagged `ivSource: "bs_solved"`).
- **Anti-spam by design**: Liquid-market volume filters on prediction odds delta + 12-hour per-signal cooldowns prevent Inbox noise.
- **Future-ready for OpenAlice `dev`**: `us_options.py` and `cn_market.py` already speak **Stdio JSON v1** (`protocol: 1`) — ready for `alice datafeed register` the moment you upgrade to an OpenAlice build with PR #1873/#1882.

---

## 🗺️ Roadmap

- [x] **`free-addons/`** — 6 keyless multi-asset `uv` datafeeds (incl. official CFTC COT institutional positioning), `opencli` public finance setup, sanitized configs, dual-runtime `SKILL.md`
- [x] **`market-radar/`** — Cross-asset Fed net liquidity regime, Deribit/US GEX & 25D Skew, 3-venue orderbook depth, CN/global wire archive, stateful 2h radar
- [x] **`desk-monitors/`** — Plug-and-play read-only event playbooks (Pre-FOMC / Post-CPI / Earnings Catalyst brief generators + Issue templates)
- [ ] **`alt-data-exports/`** — Export historical Funding, Net Liquidity, VIX term structure, Fear & Greed & CFTC COT to CSV/Parquet to feed native `Auto-Quant-V2`
- [ ] **`realtime-sentinel`** — Lightweight public WebSocket anomaly watcher (1m/5m volume spikes, perp-spot basis dislocations)
- [ ] **Native `alice datafeed` integration** — One-click registration when OpenAlice ships its next `dev`/beta binary with PR #1878/#1882

---

## 🤝 Contributing

PRs, new keyless datafeeds, and market-radar heuristics are warmly welcome!
1. Keep all scripts self-contained with PEP 723 headers (`uv run --script`) or Python stdlib.
2. Never hardcode API keys, personal account IDs, or bypass anti-bot/CAPTCHA gates — public, sanctioned endpoints only.
3. Add a check to `verify-all.sh` or `verify-radar.sh` and confirm `0 failed` before opening a PR.

---

## ⭐ Star History

<p align="center">
  <a href="https://star-history.com/#iridite/ohmyalice&Date">
    <img src="https://api.star-history.com/svg?repos=iridite/ohmyalice&type=Date" alt="Star History Chart" width="680" />
  </a>
</p>

---

## ⚠️ Disclaimer & License

OhMyAlice is **strictly read-only research and market-perception tooling**. Nothing in this repository places trades, provides financial advice, or guarantees data accuracy. Always verify live quotes and broker execution directly through your broker / OpenAlice UTA approval flow.

Released under the [MIT License](./LICENSE).
