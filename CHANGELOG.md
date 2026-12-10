# Changelog

All notable changes to **OhMyAlice** are documented in this file.

## [v0.1.0] — 2026-12-10

Initial public release of OhMyAlice — a modular, zero-API-key market-perception and addons suite for [OpenAlice](https://github.com/TraderAlice/OpenAlice).

### Added
- **Project Charter & Documentation**:
  - Custom widescreen hero banner (`assets/banner.jpg`), bilingual `README.md` / `README_CN.md`, and contributor guide (`AGENTS.md`).
  - Unified root installer (`install.sh`) supporting `--with-opencli`, `--enable-vendors`, `--apply-news-feeds`, `--enable-schedule`, and `--verify` (19/19 end-to-end checks).
- **`free-addons/` (Keyless Multi-Asset Datafeeds & Config Kit)**:
  - `datafeeds/us_options.py`: Keyless US equity/ETF option chains (`yfinance`), pure-Python Black-Scholes Greeks, after-hours IV solver (`bs_solved`), Dealer GEX, Call/Put Gamma Walls, Zero-Gamma Flip, 25D Skew, Max Pain, Expected Move, optional read-only Alpaca UTA live quote cross-check, and OpenAlice Stdio JSON v1 support.
  - `datafeeds/crypto_positioning.py`: Concurrent 4-venue perp funding/OI/basis (Binance/OKX/Bybit/Hyperliquid), 3-venue orderbook depth imbalance & walls (exact OKX `ctVal` normalization), 30-day Binance funding rate Z-Score/percentile, Deribit live options GEX & 25D Skew, DefiLlama stablecoin flows & protocol fees, and Crypto Fear & Greed.
  - `datafeeds/prediction_markets.py`: Polymarket Gamma + Kalshi v2 implied probabilities (`trending`, `macro`, `search`) and stateful liquid odds-jump tracker (`delta`).
  - `datafeeds/cn_market.py`: CLS 7×24 Chinese financial telegraphs, China macro (CPI / PMI / LPR / M2), A-share capital flow, and forward-adjusted K-lines (AKShare 1.20+ compatible, Stdio JSON v1 + CLI).
  - `datafeeds/sec_edgar.py`: Official SEC EDGAR `10-K / 10-Q / 8-K / 13F-HR` filings, CIK search, multi-tag merged US-GAAP XBRL financials, and plain-text filing reader.
  - Sanitized zero-secret config templates (`configs/`), dual-runtime OpenAlice Agent Skill mirrored to both `.agents/skills/` and `.claude/skills/`, and 13-check `verify-all.sh`.
- **`market-radar/` (Cross-Asset Macro Regime & Wire Archive)**:
  - `datafeeds/cross_asset_regime.py`: Fed Net Liquidity (`WALCL/1000 − WTREGEN/1000 − RRPONTSYD`), HY OAS, 10Y Real Yield, STLFSI4, `^VIX / ^VIX3M` term structure, `HYG/LQD`, `DXY`, `USDJPY` carry unwind watch, 30d/60d BTC rolling correlations, and composite Regime Scorer.
  - `datafeeds/catalyst_radar.py`: Zero-dependency incremental JSONL archiver (Eastmoney, Sina Finance, CLS, Bloomberg) with `collect`, `grep`, `window` (oldest-first for retrospectives), and `scan`.
  - `monitors/market_radar_watch.py` + `issues/market-radar-2h-watch.example.md`: 5-way concurrent read-only stateful radar with 12-hour per-signal cooldowns.
- **`desk-monitors/` (One-Shot Event Playbooks)**:
  - `playbooks/macro_event_brief.py`: Concurrently compiles cross-asset macro, BTC microstructure, US ETF/equity options GEX + Alpaca quotes, Polymarket/Kalshi odds, and 7×24 wire headlines into Markdown or JSON.
  - `playbooks/earnings_catalyst_brief.py`: One-shot US equity pre/post-earnings brief combining options GEX/implied move, SEC EDGAR XBRL/filings, and wire mentions.
  - One-shot OpenAlice Issue templates (`issues/`).

### Dogfooding Fixes Included in v0.1.0
- Mirrored `SKILL.md` into both `.agents/skills/free-addons/` and `.claude/skills/free-addons/`.
- Added `openalice exec` fallback in `install.sh`, `us_options.py`, and `cross_asset_regime.py` so scripts work seamlessly inside or outside Workspace shells.
- Removed broken `marketwatch-pulse` (HTTP 400) from recommended RSS feeds, keeping 18 verified HTTP 200 feeds.
- Merged across all candidate US-GAAP revenue tags in `sec_edgar.py` to always return the latest fiscal period (fixing tag switches such as NVDA FY2022 → FY2026).
- Disabled `httpx` SOCKS5 keep-alive reuse in `cross_asset_regime.py` and serialized Yahoo calls in `macro_event_brief.py` to prevent proxy TLS stalls.
