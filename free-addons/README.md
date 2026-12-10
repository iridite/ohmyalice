# OhMyAlice — `free-addons`

一套面向 [OpenAlice](https://github.com/TraderAlice/OpenAlice) 的**免 API Key（Keyless）开源扩展包**，补齐美股期权链与 Greeks、中国 A 股与 7×24 中文电报、4 所永续合约仓位与稳定币流量、预测市场隐含概率、SEC EDGAR 一手公告与财报，以及 `opencli` 公开财经源和脱敏配置模板。

## 目录结构

```text
free-addons/
├── README.md
├── install.sh                          # 一键部署脚本（复制脚本/Skill，可选装 opencli & 开本地 vendor）
├── datafeeds/
│   ├── us_options.py                   # 美股/ETF 期权链 + BS Greeks + Max Pain + IV 期限结构 (Stdio v1 + CLI)
│   ├── cn_market.py                    # 财联社 7×24 电报 + 中国宏观(CPI/PMI/LPR/M2) + 个股资金流 + A股前复权K线 (Stdio v1 + CLI)
│   ├── crypto_positioning.py           # Binance/OKX/Bybit/Hyperliquid 永续 Funding/OI/基差/多空比 + DefiLlama 稳定币/收入 + 恐慌指数
│   ├── prediction_markets.py           # Polymarket + Kalshi 宏观/加密/地缘事件隐含概率
│   └── sec_edgar.py                    # SEC EDGAR 10-K/10-Q/8-K/13F-HR 公告、US-GAAP XBRL 财报与公告全文抽取
├── configs/                            # 脱敏配置模板（不含任何密钥）
│   ├── market-data.example.json        # TraderHub + eastmoney/twse 扩展行情源模板
│   ├── provider-keys.example.json      # 用户全局 Key 占位模板（可选填免费 FRED/FMP/EIA/BLS Key）
│   ├── news.recommended.json           # 28 源精选 RSS 菜单（默认启用 15 个核心宏观/美股/亚太/加密源）
│   └── trading.keyless.example.json    # UTA 免 Key 只读加密行情源模板（okx/binance/bybit）
├── skills/
│   └── free-addons/
│       └── SKILL.md                    # 可直接放入 .agents/skills/ 的 OpenAlice Agent Skill
└── scripts/
    ├── verify-all.sh                   # 一键连通性冒烟测试（5 个 uv 脚本 + opencli 公开财经源）
    └── register-datafeeds.sh           # OpenAlice dev+ (PR #1873/#1882) 一键 `alice datafeed register` 辅助脚本
```

## 前置依赖

- [`uv`](https://docs.astral.sh/uv/)（用于 `uv run --script`，自动按 PEP 723 隔离安装依赖，不污染系统 Python）
- `jq`（用于校验脚本和命令行过滤）
- Node.js / `npm`（仅在需要安装可选的 `@jackwener/opencli` 时需要）

## 一键安装

```bash
# 1. 部署到指定 OpenAlice Workspace（会复制 datafeeds/ 与 .agents/skills/free-addons/）
./install.sh --workspace /path/to/your/openalice-workspace

# 2. 同时安装 @jackwener/opencli 到 ~/.local/bin 并开启 OpenAlice 内置 eastmoney/twse 行情源
./install.sh --workspace /path/to/your/openalice-workspace --with-opencli --enable-vendors

# 3. 跑一遍全量连通性校验
./scripts/verify-all.sh /path/to/your/openalice-workspace/datafeeds
```

## 常用命令速查

### 1. 美股期权链 + BS Greeks + Max Pain（`us_options.py`）

```bash
uv run --script datafeeds/us_options.py chain --symbol NVDA --near-atm 6
uv run --script datafeeds/us_options.py summary --symbol NVDA --expirations 4
uv run --script datafeeds/us_options.py bars --symbol NVDA --resolution 1D --limit 60
```

### 2. 中文 7×24 电报 + 中国宏观 + A 股资金流（`cn_market.py`）

```bash
uv run --script datafeeds/cn_market.py cls-news --limit 20
uv run --script datafeeds/cn_market.py macro --indicator pmi --limit 12   # cpi | pmi | lpr | m2
uv run --script datafeeds/cn_market.py fund-flow --symbol 600519 --limit 10
uv run --script datafeeds/cn_market.py bars --symbol 600519 --resolution 1D --limit 30
```

### 3. 加密 4 所永续仓位 + 稳定币流量 + 恐慌指数（`crypto_positioning.py`）

```bash
uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
uv run --script datafeeds/crypto_positioning.py perp --symbol ETH
uv run --script datafeeds/crypto_positioning.py stablecoins --limit 10
uv run --script datafeeds/crypto_positioning.py fees --limit 15
uv run --script datafeeds/crypto_positioning.py fng --limit 7
```

### 4. 预测市场隐含概率（`prediction_markets.py`）

```bash
uv run --script datafeeds/prediction_markets.py trending --limit 10
uv run --script datafeeds/prediction_markets.py macro --limit 12
uv run --script datafeeds/prediction_markets.py search --query "Fed|FOMC|Bitcoin" --limit 10
```

### 5. SEC EDGAR 一手公告 & 13F & XBRL 财报（`sec_edgar.py`）

```bash
uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
uv run --script datafeeds/sec_edgar.py facts --symbol AAPL --periods 4
uv run --script datafeeds/sec_edgar.py search-cik --query "Berkshire" --limit 5
uv run --script datafeeds/sec_edgar.py read --url <sec_archive_url> --max-chars 6000
```

### 6. `opencli` 免登录公开财经适配器（无需浏览器）

```bash
# 中文财经 & A 股
opencli eastmoney kuaixun --limit 20 -f json
opencli eastmoney northbound -f json
opencli eastmoney longhu --limit 20 -f json
opencli eastmoney convertible --limit 20 -f json
opencli sinafinance rolling-news -f json
opencli ths hot-rank --limit 20 -f json
opencli 36kr news --limit 20 -f json

# 全球 & 加密
opencli bloomberg markets --limit 20 -f json
opencli binance price BTCUSDT -f json
opencli defillama protocols --limit 20 -f json
opencli coingecko global -f json
```

## 脱敏配置模板说明（`configs/`）

所有配置文件均为**示例/参考模板**，安装脚本**不会**自动覆盖你的真实 `~/.openalice` 配置：

- `configs/market-data.example.json` → 参考复制到 `<OPENALICE_HOME>/data/config/market-data.json`（开启 TraderHub + `eastmoney`/`twse`）。
- `configs/provider-keys.example.json` → 参考复制到 `~/.openalice/provider-keys.json`（可选填入自己申请的免费 FRED/FMP/EIA/BLS Key）。
- `configs/news.recommended.json` → 参考合并到 `<OPENALICE_HOME>/data/config/news.json`（推荐 18 个已验证 HTTP 200 的默认启用源 + 10 个可选源）。
- `configs/trading.keyless.example.json` → 参考在 OpenAlice Web UI 的 Trading 页面开启 `okx` / `binance` / `bybit` 只读免 Key 加密行情源。

## 对接 OpenAlice `dev` 新版 Script Datafeed Runtime

`us_options.py` 与 `cn_market.py` 已实现 OpenAlice **Stdio JSON v1** 协议（`protocol: 1`）。当你的 OpenAlice 升级到包含 PR #1873/#1882（`alice datafeed`）的版本后，可直接运行：

```bash
cd /path/to/your/openalice-workspace
/path/to/ohmyalice/free-addons/scripts/register-datafeeds.sh
```
