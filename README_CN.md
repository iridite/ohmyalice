<p align="center">
  <img src="./assets/banner.jpg" alt="OhMyAlice — OpenAlice 零密钥全市场感知与免费扩展套件" width="100%" />
</p>

<h1 align="center">OhMyAlice</h1>

<p align="center">
  <strong>给你的 <a href="https://github.com/TraderAlice/OpenAlice">OpenAlice</a> 交易桌装上机构级全市场感知阵列 —— 0 美元月费、0 API Key、一条命令开箱即用。</strong>
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <a href="./README_CN.md"><strong>简体中文</strong></a>
</p>

<p align="center">
  <a href="https://github.com/iridite/ohmyalice/releases/tag/v0.1.0"><img src="https://img.shields.io/badge/release-v0.1.0-10B981?style=flat-square" alt="Release v0.1.0" /></a>
  <a href="https://github.com/iridite/ohmyalice/stargazers"><img src="https://img.shields.io/github/stars/iridite/ohmyalice?style=flat-square&logo=github&color=10B981" alt="GitHub Stars" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-06B6D4?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/API%20Keys-%E5%AE%8C%E5%85%A8%E5%85%8D%E5%AF%86%E9%92%A5-10B981?style=flat-square" alt="完全免密钥" />
  <img src="https://img.shields.io/badge/runtime-uv%20PEP%20723%20%7C%20opencli-F59E0B?style=flat-square" alt="uv PEP 723" />
  <img src="https://img.shields.io/badge/OpenAlice-v0.95%2B%20%26%20Stdio%20v1-6366F1?style=flat-square" alt="OpenAlice Compatible" />
  <img src="https://img.shields.io/badge/%E7%AB%AF%E5%88%B0%E7%AB%AF%E5%AE%9E%E6%B5%8B-20%2F20%20%E9%80%9A%E8%BF%87-10B981?style=flat-square" alt="20/20 通过" />
</p>

<p align="center">
  <a href="#-%E4%B8%BA%E4%BB%80%E4%B9%88%E9%9C%80%E8%A6%81-ohmyalice">为什么需要</a> •
  <a href="#-%E6%95%B4%E4%BD%93%E6%9E%B6%E6%9E%84">整体架构</a> •
  <a href="#-30-%E7%A7%92%E4%B8%80%E9%94%AE%E9%83%A8%E7%BD%B2">一键部署</a> •
  <a href="#-%E6%A8%A1%E5%9D%97%E5%85%A8%E8%A7%88">模块全览</a> •
  <a href="#-%E7%9C%9F%E5%AE%9E%E8%BE%93%E5%87%BA%E7%A4%BA%E4%BE%8B">实测输出</a> •
  <a href="#-%E6%BC%94%E8%BF%9B%E8%B7%AF%E7%BA%BF">演进路线</a>
</p>

---

> **OpenAlice** 给了你一座*「一人华尔街」*。
> **OhMyAlice** 给它接上真正决定大趋势的**机构级市场感知层** —— **美联储净流动性、做市商期权 GEX 与 25D 偏度、4 所永续拥挤度、预测市场赔率跳变、SEC 一手财报/13F、以及 7×24 中文/全球快讯归档**，全部打包成零污染、自测闭环、即插即用的开源模块。

---

## ⚡ 为什么需要 OhMyAlice？

默认的 AI 交易工作台能看 K 线和基础新闻，但真正的 Alpha 和风控先机往往藏在**流动性拐点、做市商 Gamma 墙、多交易所仓位拥挤度与真金白银赔率突变**里：

| 感知维度 | 原生 OpenAlice | 装上 **OhMyAlice** 之后 |
|---|---|---|
| **跨资产宏观与流动性** | 静态 FRED 卡片 | **美联储净流动性 (`WALCL − TGA − RRP`)**、高收益债利差、10Y 实际利率、`VIX/VIX3M` 倒挂预警、`USDJPY` 日元套息平仓监控、BTC/QQQ 滚动相关性与自动 **Regime 打分** |
| **美股 / ETF 期权** | 需先接实盘券商 | **免 Key 完整期权链** + 纯 Python **Black-Scholes Greeks** + 盘后 IV 反解 + **Dealer GEX / Call·Put 墙 / Zero-Gamma 翻转位 / 25D Skew / Max Pain / 隐含波动区间** + 可选 **Alpaca UTA** 实时报价校验 |
| **加密衍生品微结构** | 单所 K 线 | **4 所永续 OI 与加权费率**（Binance/OKX/Bybit/Hyperliquid）+ **30d 费率 Z-Score 分位** + **3 所盘口厚度失衡与挂单墙** + **Deribit 实时 GEX & 25D Skew** + DefiLlama 稳定币流量/协议收入 + 恐慌指数 |
| **事件隐含概率** | 仅看新闻报道 | **Polymarket + Kalshi** 实时真金白银赔率 + **带流动性过滤的赔率跳变（Odds Delta）状态机** |
| **美股一手公告** | 仅 Form-4 内部人 | 官方 **SEC EDGAR** `10-K / 10-Q / 8-K / 13F-HR` 检索、标准化 **US-GAAP XBRL** 财报与公告纯文本抽取 |
| **中文与全球快讯** | 仅英文 RSS | **财联社 7×24 + 东财快讯 + 新浪滚动 + 彭博** 增量去重 JSONL 归档（支持 `grep` / `window` 对齐 K 线复盘）+ `opencli` 免登录公开适配器（北向/龙虎榜/可转债/同花顺） |
| **低噪音自动雷达** | 手动临时查询 | **每 2 小时严格只读状态机**（`market-radar-2h-watch`），内置 **12h 同类信号冷却** —— 无高置信度异动时静默退出，绝不刷屏 |
| **多 Agent 零摩擦接入** | 手动写 Prompt | 自动将 **`SKILL.md`** 双镜像安装到 **`.agents/skills/` 和 `.claude/skills/`**，Antigravity / Codex / Claude Code 打开即会调用 |

---

> **纯只读感知扩展层**：OhMyAlice 只增强 OpenAlice 的市场感知与开箱体验；下单执行、组合风控和回测均交由原生 OpenAlice（`UTA` 与 `Auto-Quant-V2`）负责。开发约定见 [`AGENTS.md`](./AGENTS.md)。

## 🧭 整体架构

```mermaid
flowchart LR
    subgraph Sources["全免 Key 公开数据源 ($0/月)"]
        S1["FRED / Yahoo / Alpaca UTA"]
        S2["Binance / OKX / Bybit / Hyperliquid / Deribit"]
        S3["DefiLlama / Alternative.me"]
        S4["Polymarket / Kalshi"]
        S5["SEC EDGAR / AKShare / opencli 财经源"]
    end

    subgraph OhMyAlice["OhMyAlice 模块套件"]
        FA["free-addons/\n5 个 uv PEP 723 数据源\n+ opencli + 脱敏配置模板"]
        MR["market-radar/\ncross_asset_regime.py\ncatalyst_radar.py\nmarket_radar_watch.py"]
    end

    subgraph Desk["OpenAlice 交易工作台"]
        SK["Agent Skills\n.agents/skills & .claude/skills"]
        AR["30 天快讯 JSONL 归档\n& 赔率跳变状态机"]
        SC["2h 只读定时雷达 Issue\n(12h 冷却, 零误报)"]
        DF["Stdio JSON v1 协议\n(alice datafeed 即插即用)"]
    end

    S1 & S2 & S3 & S4 & S5 --> FA
    FA --> MR
    FA --> SK
    FA --> DF
    MR --> AR
    MR --> SC
    SC -->|"仅高置信度异动触发"| INBOX["OpenAlice Inbox / Telegram"]
```

---

## 🚀 30 秒一键部署

### 环境要求
- [`uv`](https://docs.astral.sh/uv/)（通过 PEP 723 自动隔离管理依赖，绝不污染系统 Python 环境）
- `jq` 与 `python3`
- Node.js / `npm` *（可选，仅在加 `--with-opencli` 时需要）*

### 一行命令全量安装（推荐）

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
<summary><strong>安装参数说明（全部显式可选，绝不覆盖你的任何私钥/密钥）</strong></summary>

| 参数 | 作用 |
|---|---|
| `--workspace <path>` | *（必填）* 目标 OpenAlice Workspace 路径。复制脚本到 `datafeeds/` 与 `research/monitors/`，并将 `SKILL.md` 双镜像安装到 `.agents/skills/free-addons/` 与 `.claude/skills/free-addons/`。 |
| `--with-opencli` | 若未安装，免 `sudo` 自动将 `@jackwener/opencli` 装到 `~/.local/bin`。 |
| `--enable-vendors` | 开启 OpenAlice 内置免 Key 的 `eastmoney`（A股）与 `twse`（台股）行情源（自动兼容 `openalice exec`）。 |
| `--apply-news-feeds` | 在不覆盖用户自定义源的前提下，安全启用实测 HTTP 200 的内置 RSS 源（`ft`、`economist-finance`、`scmp-economy`）并关闭失效的 `marketwatch-pulse`（HTTP 400）。 |
| `--enable-schedule` | 安装严格只读的 2 小时市场雷达定时任务 `.alice/issues/market-radar-2h-watch.md`。 |
| `--verify` | 安装完毕后立即实跑 `verify-all.sh`（13 项）+ `verify-radar.sh`（4 项）+ `verify-monitors.sh`（2 项），共 **19 项**端到端冒烟验证。 |

</details>

---

## 📦 模块全览

OhMyAlice 采用清爽的**同仓子目录模块化设计**（非 git submodule），既可一键全装，也可按需单独取用：

### 1. [`free-addons/`](./free-addons/) — 免 Key 多资产数据源、`opencli` 与脱敏配置模板

- **[`us_options.py`](./free-addons/datafeeds/us_options.py)** — 美股/ETF 期权链 + BS Greeks + 盘后 IV 反解 + Dealer GEX / Call·Put 墙 / Zero-Gamma 翻转位 / 25D Skew / Max Pain / 隐含波动区间 + 可选 Alpaca UTA 实时报价校验。*（同时支持 Stdio JSON v1 与 CLI）*
- **[`crypto_positioning.py`](./free-addons/datafeeds/crypto_positioning.py)** — 4 所永续 OI 与加权费率（Binance/OKX/Bybit/Hyperliquid）、3 所盘口厚度失衡与挂单墙、30 天费率 Z-Score/分位、Deribit 实时 GEX & 25D Skew、DefiLlama 稳定币 1d/7d/30d 流量与协议收入、恐慌贪婪指数。
- **[`prediction_markets.py`](./free-addons/datafeeds/prediction_markets.py)** — Polymarket + Kalshi 隐含概率（`trending` / `macro` / `search`）与带流动性过滤的 `delta` 赔率跳变追踪。
- **[`cn_market.py`](./free-addons/datafeeds/cn_market.py)** — 财联社 7×24 电报、中国宏观（CPI / PMI / LPR / M2）、A 股主力资金流与前复权 K 线（适配 AKShare 1.20+）。*（支持 Stdio JSON v1 与 CLI）*
- **[`sec_edgar.py`](./free-addons/datafeeds/sec_edgar.py)** — SEC EDGAR 官方 `10-K / 10-Q / 8-K / 13F-HR` 公告、CIK 检索、US-GAAP XBRL 财报与公告纯文本抽取。
- **[`cftc_cot.py`](./free-addons/datafeeds/cftc_cot.py)** — CFTC 官方 Socrata API 机构持仓周报（CME 比特币、标普、纳指、日元、10Y 美债、美元、黄金、原油），输出 52 周净头寸分位、Z-Score、1w/4w 调仓与极端拥挤预警。
- **[`configs/`](./free-addons/configs/)** — 100% 脱敏配置模板（零密钥）。
- **[`skills/free-addons/SKILL.md`](./free-addons/skills/free-addons/SKILL.md)** — 即插即用的 OpenAlice Agent Skill。

### 2. [`market-radar/`](./market-radar/) — 跨资产 Regime 引擎、快讯归档与状态机雷达

- **[`cross_asset_regime.py`](./market-radar/datafeeds/cross_asset_regime.py)** — 美联储净流动性、HY OAS、10Y 实际利率、STLFSI4、`VIX/VIX3M` 期限结构、`HYG/LQD`、`DXY`、`USDJPY` 套息平仓监控、BTC 30d/60d 相关性与综合 Regime 判定。
- **[`catalyst_radar.py`](./market-radar/datafeeds/catalyst_radar.py)** — 零外部依赖的中文/全球快讯增量去重归档器（东财 + 新浪 + 财联社 + 彭博，30 天滚动留存），支持 `grep` / `window`（时间正序对齐复盘）/ `scan`。
- **[`market_radar_watch.py`](./market-radar/monitors/market_radar_watch.py)** — 5 路并发、带 12h 冷却的状态机监控器，无异动静默退出。
- **[`market-radar-2h-watch.example.md`](./market-radar/issues/market-radar-2h-watch.example.md)** — 开箱即用的 2h 只读 OpenAlice 定时 Issue 模板。

### 3. [`desk-monitors/`](./desk-monitors/) — 一键事件驱动交易剧本（FOMC / CPI / 财报）

- **[`macro_event_brief.py`](./desk-monitors/playbooks/macro_event_brief.py)** — 一次并发汇总跨资产流动性 Regime、BTC 4 所微结构与 Deribit GEX、美股/ETF 期权 GEX 与 Alpaca 实时报价、Polymarket/Kalshi 赔率及 7×24 快讯，直接生成可推 Inbox 的 Markdown 或 JSON 简报。
- **[`earnings_catalyst_brief.py`](./desk-monitors/playbooks/earnings_catalyst_brief.py)** — 一键美股财报催化快报：期权隐含波动区间/GEX 期限结构 + SEC EDGAR US-GAAP 财报与最新 10-K/10-Q/8-K + 近期快讯。
- **[`issues/`](./desk-monitors/issues/)** — 开箱即用的 OpenAlice 一次性事件定时 Issue 模板（`macro-event-brief.example.md`、`earnings-preview.example.md`）。

---

## 📸 真实输出示例

以下为真实 OpenAlice 实盘桌面 dogfooding 单次运行快照（全程零付费接口，耗时 11 秒）：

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

---

## 🛡️ 全链路 Dogfooding 与工程细节

- **零密钥安全底线**：所有配置均为脱敏示例，仓库内严格禁止任何真实 API Key、账号 ID 或本地路径。
- **原生 SOCKS 代理兼容**：全部 `httpx` 脚本自带 `httpx[socks]` 声明，代理环境下开箱即用。
- **盘后期权合理性修正**：自动识别 Yahoo 盘后 `bid=ask=0` 导致的假低 IV，并用 BS 模型从 `mark` 反解补全（明确标记 `ivSource: "bs_solved"`）。
- **防刷屏状态机**：预测市场过滤低流动性僵尸合约 + 全信号 12 小时冷却去重，只在真正变盘时打扰你。
- **前向兼容 OpenAlice `dev`**：`us_options.py` 与 `cn_market.py` 已实现 **Stdio JSON v1**（`protocol: 1`），等官方发版后直接 `alice datafeed register` 挂进主界面。

---

## 🗺️ 演进路线

- [x] **`free-addons/`** — 6 个免 Key 多资产 `uv` 数据源（含官方 CFTC COT 机构持仓）、`opencli` 公开财经适配、脱敏模板与双目录 `SKILL.md`
- [x] **`market-radar/`** — 跨资产美联储净流动性 Regime、Deribit/美股 GEX & 25D Skew、3 所盘口深度、中文/全球快讯归档、2h 状态机雷达
- [x] **`desk-monitors/`** — 只读事件驱动剧本模板（FOMC 前瞻 / CPI 盘后复盘 / 美股财报异动快报 + Issue 模板）
- [ ] **`alt-data-exports/`** — 免 Key 历史另类因子导出（Funding / 净流动性 / VIX 期限结构 / F&G / COT → CSV/Parquet），纯给原生 `Auto-Quant-V2` 喂弹药
- [ ] **`realtime-sentinel`** — 轻量公开 WebSocket 秒级盘中哨兵（1m/5m 爆量插针、永续-现货基差瞬间撕裂）
- [ ] **原生 `alice datafeed` 接入** — 随 OpenAlice 下一版 `dev`/beta 预编译包一键挂进官方 Datafeed Center

---

## ⭐ Star History

<p align="center">
  <a href="https://star-history.com/#iridite/ohmyalice&Date">
    <img src="https://api.star-history.com/svg?repos=iridite/ohmyalice&type=Date" alt="Star History Chart" width="680" />
  </a>
</p>

---

## ⚠️ 免责声明与开源协议

本项目仅提供**只读市场研究与感知工具**，不构成任何投资建议，也不会自动执行任何交易。所有实盘下单请始终通过 OpenAlice UTA 人工审批流程完成。

基于 [MIT License](./LICENSE) 开源。
