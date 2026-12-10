---
name: free-addons
description: >
  Keyless multi-asset data sources and market-perception radar installed from OhMyAlice:
  cross-asset macro & Fed net liquidity regime (cross_asset_regime.py),
  US equity/ETF option chains with BS Greeks, GEX, 25D Skew, Max Pain & optional Alpaca quote (us_options.py),
  4-venue crypto perp positioning, 3-venue orderbook depth, 30d funding z-score, Deribit GEX/25D Skew, DefiLlama stablecoins/fees & Fear & Greed (crypto_positioning.py),
  Polymarket + Kalshi implied probabilities & liquid odds-jump tracker (prediction_markets.py),
  Chinese & global wire incremental JSONL archive & catalyst radar (catalyst_radar.py),
  China A-share bars/CLS/macro/fund-flow (cn_market.py),
  SEC EDGAR 10-K/10-Q/8-K/13F filings & US-GAAP XBRL facts (sec_edgar.py),
  CFTC COT official institutional positioning & 52w crowding extremes (cftc_cot.py),
  plus keyless public opencli financial adapters.
---

# OhMyAlice Free Addons & Market Radar (`datafeeds/` + `opencli`)

All scripts live under `datafeeds/` in the Workspace and print JSON on stdout (`{"ok": true, "data": ...}` or `{"ok": false, "error": "..."}`). Python scripts with external deps use PEP 723 headers via `uv run --script`.

## 1. Cross-Asset Macro, Fed Net Liquidity & Regime Radar (`datafeeds/cross_asset_regime.py`)

```bash
uv run --script datafeeds/cross_asset_regime.py snapshot          # Net Liquidity, VIX/VIX3M, HY OAS, USDJPY carry, BTC-QQQ corr, Regime
uv run --script datafeeds/cross_asset_regime.py liquidity --weeks 16
```

## 2. US Equity / ETF Options, BS Greeks, GEX & 25D Skew (`datafeeds/us_options.py`)

```bash
uv run --script datafeeds/us_options.py chain --symbol NVDA --near-atm 6
uv run --script datafeeds/us_options.py summary --symbol IBIT --expirations 2 --with-alpaca-quote
uv run --script datafeeds/us_options.py summary --symbol NVDA --expirations 4
uv run --script datafeeds/us_options.py bars --symbol NVDA --resolution 1D --limit 60
```

## 3. Crypto Positioning, Depth, Funding Z-Score & Deribit GEX (`datafeeds/crypto_positioning.py`)

```bash
uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
uv run --script datafeeds/crypto_positioning.py perp --symbol ETH
uv run --script datafeeds/crypto_positioning.py depth --symbol BTC
uv run --script datafeeds/crypto_positioning.py funding-regime --symbol BTC --days 30
uv run --script datafeeds/crypto_positioning.py deribit-gex --symbol BTC --expirations 4
uv run --script datafeeds/crypto_positioning.py stablecoins --limit 10
uv run --script datafeeds/crypto_positioning.py fees --limit 15
uv run --script datafeeds/crypto_positioning.py fng --limit 7
```

## 4. Prediction Markets & Liquid Odds Delta (`datafeeds/prediction_markets.py`)

```bash
uv run --script datafeeds/prediction_markets.py trending --limit 10
uv run --script datafeeds/prediction_markets.py macro --limit 12
uv run --script datafeeds/prediction_markets.py search --query "Fed|FOMC|Bitcoin" --limit 10
uv run --script datafeeds/prediction_markets.py delta --threshold 5.0
```

## 5. Chinese & Global Wire Archive + Catalyst Radar (`datafeeds/catalyst_radar.py`)

```bash
python3 datafeeds/catalyst_radar.py collect
python3 datafeeds/catalyst_radar.py grep --pattern "美联储|CPI|BTC|央行" --lookback-hours 24 --limit 20
python3 datafeeds/catalyst_radar.py window --from 2026-12-10 --pattern "美联储|CPI" --limit 40
python3 datafeeds/catalyst_radar.py scan --odds-threshold 5.0
```

## 6. China A-Shares (`datafeeds/cn_market.py`) & SEC EDGAR (`datafeeds/sec_edgar.py`)

```bash
uv run --script datafeeds/cn_market.py cls-news --limit 20
uv run --script datafeeds/cn_market.py macro --indicator pmi --limit 12   # cpi | pmi | lpr | m2
uv run --script datafeeds/cn_market.py fund-flow --symbol 600519 --limit 10
uv run --script datafeeds/cn_market.py bars --symbol 600519 --resolution 1D --limit 30

uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
uv run --script datafeeds/sec_edgar.py facts --symbol AAPL --periods 4
uv run --script datafeeds/sec_edgar.py read --url <sec_archive_url> --max-chars 6000
```

## 7. Keyless Public `opencli` Finance Adapters (No Browser Required)

```bash
opencli eastmoney kuaixun --limit 20 -f json
opencli eastmoney northbound -f json
opencli eastmoney longhu --limit 20 -f json
opencli eastmoney convertible --limit 20 -f json
opencli sinafinance rolling-news -f json
opencli ths hot-rank --limit 20 -f json
opencli bloomberg markets --limit 20 -f json     # also: economics, crypto, tech, industries
opencli binance price BTCUSDT -f json
opencli defillama protocols --limit 20 -f json
opencli coingecko global -f json
```

## 8. CFTC COT Institutional Positioning (`datafeeds/cftc_cot.py`)

```bash
uv run --script datafeeds/cftc_cot.py board                     # 8 core assets (CME BTC, SPX, NDX, JPY, UST10Y, DXY, GOLD, WTI) + 52w extremes
uv run --script datafeeds/cftc_cot.py asset --symbol BTC        # 8-week detailed Asset Manager vs Leveraged Funds history
uv run --script datafeeds/cftc_cot.py asset --symbol JPY        # Yen carry crowding deep-dive
```

## 9. One-Shot Event Playbooks (`playbooks/`)

```bash
# Macro event brief (Pre-FOMC / Post-CPI / NFP) -> Markdown or JSON
python3 playbooks/macro_event_brief.py --event "Pre-CPI" --crypto BTC --equities IBIT,QQQ,NVDA --format md --output research/briefs/macro-latest.md

# US equity pre/post-earnings catalyst brief (Options GEX + SEC XBRL/filings + wire)
python3 playbooks/earnings_catalyst_brief.py --symbol NVDA --expirations 3 --format md --output research/briefs/earnings-nvda.md
```

## Operating Notes

- Preserve `asOf` and source attribution in all outputs.
- `us_options.py` marks `ivSource: "bs_solved"` when Yahoo returns missing/stale after-hours quotes (`bid=ask=0`); do not present BS-solved IV as executable OPRA quotes.
- Dealer GEX uses the standard `+Call / -Put` per 1% spot move convention; always state this convention when interpreting positive/negative gamma regimes.
- Both `us_options.py` and `cn_market.py` implement OpenAlice **Stdio JSON v1** (`protocol: 1`) on stdin.
