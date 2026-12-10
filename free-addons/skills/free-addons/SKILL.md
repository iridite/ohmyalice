---
name: free-addons
description: >
  Keyless multi-asset data sources installed from OhMyAlice free-addons:
  US equity/ETF option chains with Black-Scholes Greeks & Max Pain (us_options.py),
  China A-share bars, CLS 7x24 telegraphs, CN macro & capital flows (cn_market.py),
  4-venue crypto perp funding/OI/basis + DefiLlama stablecoins/fees + Fear & Greed (crypto_positioning.py),
  Polymarket + Kalshi implied probabilities (prediction_markets.py),
  SEC EDGAR 10-K/10-Q/8-K/13F filings & US-GAAP XBRL facts (sec_edgar.py),
  plus keyless public opencli financial adapters (Eastmoney, Sina Finance, THS, Bloomberg, Binance, DefiLlama, CoinGecko).
---

# OhMyAlice Free Addons (`datafeeds/` + `opencli`)

All scripts live under `datafeeds/` in the Workspace and run via `uv run --script` with PEP 723 inline dependencies — no virtual environment setup and no API keys required. Every command prints JSON on stdout (`{"ok": true, "data": ...}` or `{"ok": false, "error": "..."}`).

## 1. US Equity / ETF Options & OHLCV (`datafeeds/us_options.py`)

```bash
# Option chain enriched with Black-Scholes Greeks (auto-solves IV after-hours when bid=ask=0)
uv run --script datafeeds/us_options.py chain --symbol NVDA --near-atm 6
uv run --script datafeeds/us_options.py chain --symbol SPY --expiration 2026-12-18 --type call

# Put/Call OI & Volume ratios, Max Pain, Expected Move, multi-expiration IV term structure
uv run --script datafeeds/us_options.py summary --symbol NVDA --expirations 4

# Adjusted OHLCV bars (also supports OpenAlice Stdio JSON v1 on stdin)
uv run --script datafeeds/us_options.py bars --symbol NVDA --resolution 1D --limit 60
```

## 2. China A-Shares, CLS 7x24 Wire & CN Macro (`datafeeds/cn_market.py`)

```bash
uv run --script datafeeds/cn_market.py cls-news --limit 20
uv run --script datafeeds/cn_market.py macro --indicator pmi --limit 12   # cpi | pmi | lpr | m2
uv run --script datafeeds/cn_market.py fund-flow --symbol 600519 --limit 10
uv run --script datafeeds/cn_market.py bars --symbol 600519 --resolution 1D --limit 30
```

## 3. Crypto Perp Positioning, Stablecoins & Sentiment (`datafeeds/crypto_positioning.py`)

```bash
uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
uv run --script datafeeds/crypto_positioning.py perp --symbol ETH          # Binance + OKX + Bybit + Hyperliquid
uv run --script datafeeds/crypto_positioning.py stablecoins --limit 10     # DefiLlama 1d/7d/30d supply flows
uv run --script datafeeds/crypto_positioning.py fees --limit 15            # DefiLlama protocol 24h/7d fees
uv run --script datafeeds/crypto_positioning.py fng --limit 7              # Crypto Fear & Greed Index
```

## 4. Prediction Markets (`datafeeds/prediction_markets.py`)

```bash
uv run --script datafeeds/prediction_markets.py trending --limit 10
uv run --script datafeeds/prediction_markets.py macro --limit 12
uv run --script datafeeds/prediction_markets.py search --query "Fed|FOMC|Bitcoin" --limit 10
```

## 5. SEC EDGAR Primary Filings & XBRL (`datafeeds/sec_edgar.py`)

```bash
uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
uv run --script datafeeds/sec_edgar.py facts --symbol AAPL --periods 4
uv run --script datafeeds/sec_edgar.py search-cik --query "Berkshire" --limit 5
uv run --script datafeeds/sec_edgar.py read --url <sec_archive_url> --max-chars 6000
```

## 6. Keyless Public `opencli` Finance Adapters (No Browser Required)

If `opencli` is installed (`command -v opencli`):

```bash
# China A-shares & 7x24 Chinese financial news
opencli eastmoney kuaixun --limit 20 -f json
opencli eastmoney northbound -f json
opencli eastmoney longhu --limit 20 -f json
opencli eastmoney convertible --limit 20 -f json
opencli eastmoney announcement --limit 20 -f json
opencli sinafinance rolling-news -f json
opencli ths hot-rank --limit 20 -f json
opencli 36kr news --limit 20 -f json

# Global & Crypto
opencli bloomberg markets --limit 20 -f json     # also: economics, crypto, tech, industries
opencli binance price BTCUSDT -f json            # also: ticker, klines, depth, gainers, losers
opencli defillama protocols --limit 20 -f json
opencli coingecko global -f json
```

## Operating Notes

- Preserve `asOf` and source attribution in all research outputs.
- `us_options.py` marks `ivSource: "bs_solved"` when Yahoo returns missing/stale after-hours quotes (`bid=ask=0`); do not present after-hours BS-solved IV as executable live OPRA quotes.
- Both `us_options.py` and `cn_market.py` implement OpenAlice **Stdio JSON v1** (`protocol: 1`) when invoked with JSON on stdin, ready for `alice datafeed register`.
