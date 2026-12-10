# OhMyAlice

Community addons, keyless data sources, sanitized configuration templates, and agent skills for [OpenAlice](https://github.com/TraderAlice/OpenAlice).

## Modules

| Module | Description | Status |
|---|---|---|
| [`free-addons/`](./free-addons/) | Zero-API-key data sources (US options + BS Greeks, CN A-share & CLS 7x24 wire, 4-venue crypto perp positioning + stablecoins, Polymarket/Kalshi implied probabilities, SEC EDGAR filings/XBRL), `opencli` finance setup, sanitized config templates, and a drop-in OpenAlice Skill. | Ready |

## Quick Start

```bash
git clone https://github.com/iridite/ohmyalice.git
cd ohmyalice/free-addons
./install.sh --workspace /path/to/your/openalice-workspace
```

See [`free-addons/README.md`](./free-addons/README.md) for full documentation, individual CLI commands, and OpenAlice `alice datafeed` integration.

## License

MIT — see [LICENSE](./LICENSE).
