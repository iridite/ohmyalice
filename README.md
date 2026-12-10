# OhMyAlice

Community addons, keyless multi-asset data sources, institutional market-perception radars, sanitized configuration templates, and drop-in agent skills for [OpenAlice](https://github.com/TraderAlice/OpenAlice).

## Modules

| Module | Description | Status |
|---|---|---|
| [`free-addons/`](./free-addons/) | Zero-API-key multi-asset data sources: US options (BS Greeks + GEX + 25D Skew + Max Pain + optional Alpaca quote), CN A-share & CLS 7x24 wire, 4-venue crypto perp positioning + 3-venue depth + 30d funding z-score + Deribit GEX/Skew + DefiLlama stablecoins/fees + Fear & Greed, Polymarket/Kalshi implied probabilities & liquid odds delta, SEC EDGAR filings/XBRL, `opencli` setup, sanitized config templates, and a drop-in OpenAlice Skill. | Ready |
| [`market-radar/`](./market-radar/) | Cross-asset macro & Fed net liquidity regime engine (`WALCL - TGA - RRP`, VIX/VIX3M backwardation, HY OAS, USDJPY carry unwind, BTC/QQQ correlations), Chinese & global financial wire incremental JSONL archive (`grep`/`window`/`scan`), and a low-noise stateful 2h OpenAlice scheduled radar monitor. | Ready |

## Quick Start

```bash
git clone https://github.com/iridite/ohmyalice.git

# 1. Install keyless multi-asset datafeeds + Agent Skill (+ optional opencli)
cd ohmyalice/free-addons
./install.sh --workspace /path/to/your/openalice-workspace --with-opencli --enable-vendors

# 2. Install cross-asset macro regime, CN/global wire archive & 2h low-noise radar
cd ../market-radar
./install.sh --workspace /path/to/your/openalice-workspace --enable-schedule
```

## License

MIT — see [LICENSE](./LICENSE).
