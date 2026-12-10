<p align="left">
  <a href="../README.md">← Back to OhMyAlice</a> ·
  <a href="../README_CN.md">简体中文主页</a> ·
  <a href="../market-radar/README.md">market-radar →</a>
</p>

# `free-addons/` — Keyless Multi-Asset Datafeeds & Config Kit

<p>
  <img src="https://img.shields.io/badge/API%20Keys-Zero%20Required-10B981?style=flat-square" alt="Zero API Keys" />
  <img src="https://img.shields.io/badge/datafeeds-5%20uv%20PEP%20723%20scripts-06B6D4?style=flat-square" alt="5 Datafeeds" />
  <img src="https://img.shields.io/badge/smoke%20tests-13%2F13%20passing-10B981?style=flat-square" alt="13/13 Passing" />
</p>

面向 [OpenAlice](https://github.com/TraderAlice/OpenAlice) 的**零密钥（Keyless）多资产数据源、脱敏配置模板与双目录 Agent Skill 套件**——补齐美股期权链与做市商 GEX、加密 4 所永续微结构与 Deribit GEX、Polymarket/Kalshi 赔率跳变、中国 A 股与财联社 7×24 电报、SEC EDGAR 一手公告，以及 `opencli` 公开财经源。

---

## 📁 目录结构

```text
free-addons/
├── README.md
├── install.sh                          # 一键部署（双镜像 .agents & .claude Skill，支持 --with-opencli / --enable-vendors / --apply-news-feeds）
├── datafeeds/
│   ├── us_options.py                   # 美股/ETF 期权链 + BS Greeks + GEX/25D Skew/Max Pain + 可选 Alpaca 实时报价 (Stdio v1 + CLI)
│   ├── crypto_positioning.py           # 4 所永续 Funding/OI + 3 所盘口厚度墙 + 30d 费率分位 + Deribit GEX/Skew + 稳定币/收入 + 恐慌指数
│   ├── prediction_markets.py           # Polymarket + Kalshi 隐含概率 + 流动性过滤赔率跳变 delta 状态机
│   ├── cn_market.py                    # 财联社 7×24 电报 + 中国宏观(CPI/PMI/LPR/M2) + A股资金流/前复权K线 (Stdio v1 + CLI)
│   └── sec_edgar.py                    # SEC EDGAR 10-K/10-Q/8-K/13F-HR 公告、US-GAAP XBRL 财报与公告全文抽取
├── configs/                            # 100% 脱敏配置模板（不含任何密钥）
│   ├── market-data.example.json        # TraderHub + eastmoney/twse 扩展行情源模板
│   ├── provider-keys.example.json      # 用户全局 Key 占位模板（可选填免费 FRED/FMP/EIA/BLS Key）
│   ├── news.recommended.json           # 28 源精选 RSS 菜单（18 个实测 HTTP 200 默认启用源）
│   └── trading.keyless.example.json    # UTA 免 Key 只读加密行情源模板（okx/binance/bybit）
├── skills/
│   └── free-addons/
│       └── SKILL.md                    # 自动同步到 .agents/skills/ 与 .claude/skills/ 的 Agent Skill
└── scripts/
    ├── verify-all.sh                   # 13 项全量连通性冒烟校验
    └── register-datafeeds.sh           # OpenAlice dev+ (PR #1873/#1882) 一键 `alice datafeed register`
```

---

## ⚡ 安装与校验

```bash
# 安装到指定 OpenAlice Workspace（同时装 opencli、开 eastmoney/twse、优化 18 源 RSS）
./install.sh \
  --workspace /path/to/your/openalice-workspace \
  --with-opencli \
  --enable-vendors \
  --apply-news-feeds

# 跑 13 项全量连通性校验
./scripts/verify-all.sh /path/to/your/openalice-workspace/datafeeds
```

---

## 🛠️ 常用命令速查

```bash
# 1. 美股/ETF 期权链 + BS Greeks + GEX + 25D Skew + Alpaca 报价校验
uv run --script datafeeds/us_options.py chain --symbol NVDA --near-atm 6
uv run --script datafeeds/us_options.py summary --symbol IBIT --expirations 2 --with-alpaca-quote

# 2. 加密 4 所永续 + 3 所盘口厚度 + 30d 费率分位 + Deribit GEX/Skew + 稳定币 + 恐慌指数
uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
uv run --script datafeeds/crypto_positioning.py depth --symbol BTC
uv run --script datafeeds/crypto_positioning.py funding-regime --symbol BTC --days 30
uv run --script datafeeds/crypto_positioning.py deribit-gex --symbol BTC --expirations 4

# 3. Polymarket + Kalshi 隐含概率与流动性过滤赔率跳变
uv run --script datafeeds/prediction_markets.py macro --limit 12
uv run --script datafeeds/prediction_markets.py delta --threshold 5.0

# 4. 财联社 7×24 电报 + 中国宏观 + A 股资金流/前复权 K 线
uv run --script datafeeds/cn_market.py cls-news --limit 20
uv run --script datafeeds/cn_market.py macro --indicator pmi --limit 12   # cpi | pmi | lpr | m2
uv run --script datafeeds/cn_market.py fund-flow --symbol 600519 --limit 10

# 5. SEC EDGAR 一手公告 + 13F 机构持仓 + US-GAAP XBRL
uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
uv run --script datafeeds/sec_edgar.py facts --symbol AAPL --periods 4

# 6. opencli 免登录公开财经适配器（无需浏览器）
opencli eastmoney kuaixun --limit 20 -f json
opencli eastmoney northbound -f json
opencli eastmoney longhu --limit 20 -f json
opencli sinafinance rolling-news -f json
opencli bloomberg markets --limit 20 -f json
opencli binance price BTCUSDT -f json
opencli defillama protocols --limit 20 -f json
```

---

## 🧩 脱敏配置模板说明（`configs/`）

安装脚本**绝不覆盖**你的私有密钥；`configs/` 下的模板仅供安全参考：
- `market-data.example.json` → `<OPENALICE_HOME>/data/config/market-data.json`（TraderHub + `eastmoney`/`twse`）
- `provider-keys.example.json` → `~/.openalice/provider-keys.json`（可选填入免费 FRED/FMP/EIA/BLS Key）
- `news.recommended.json` → `<OPENALICE_HOME>/data/config/news.json`（18 个已验证 HTTP 200 默认启用源）
- `trading.keyless.example.json` → 参考在 OpenAlice Web UI 的 Trading 页勾选 `okx` / `binance` / `bybit` 只读源

## 🔌 对接 OpenAlice `dev` 新版 Script Datafeed Runtime

`us_options.py` 与 `cn_market.py` 已实现 **Stdio JSON v1**（`protocol: 1`），升级到含 PR #1873/#1882 的 OpenAlice 版本后直接执行：

```bash
cd /path/to/your/openalice-workspace
/path/to/ohmyalice/free-addons/scripts/register-datafeeds.sh
```
