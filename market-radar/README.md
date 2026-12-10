<p align="left">
  <a href="../README.md">← Back to OhMyAlice</a> ·
  <a href="../README_CN.md">简体中文主页</a> ·
  <a href="../free-addons/README.md">← free-addons</a>
</p>

# `market-radar/` — Cross-Asset Regime, Wire Archive & 2h Stateful Radar

<p>
  <img src="https://img.shields.io/badge/mode-Strictly%20Read--Only-10B981?style=flat-square" alt="Read-Only" />
  <img src="https://img.shields.io/badge/anti--spam-12h%20Per--Signal%20Cooldown-06B6D4?style=flat-square" alt="12h Cooldown" />
  <img src="https://img.shields.io/badge/smoke%20tests-4%2F4%20passing-10B981?style=flat-square" alt="4/4 Passing" />
</p>

面向 [OpenAlice](https://github.com/TraderAlice/OpenAlice) 的**跨资产宏观体制引擎 + 中文/全球快讯增量归档 + 低噪音 2 小时状态机雷达**——把零散的数据管道升级为全天候自动感知阵列。

---

## 📁 目录结构

```text
market-radar/
├── README.md
├── install.sh                                # 一键部署到 OpenAlice Workspace（支持 --enable-schedule）
├── datafeeds/
│   ├── cross_asset_regime.py                 # 美联储净流动性 (WALCL-TGA-RRP) + VIX/VIX3M + HY OAS + USDJPY 套息 + BTC相关性 Regime
│   └── catalyst_radar.py                     # 东财/新浪/财联社/彭博增量去重 JSONL 归档 + grep/window/scan 催化异动雷达
├── monitors/
│   └── market_radar_watch.py                 # 5 路并发、带 12h 冷却的状态机监控器（~11 秒跑完，无触发静默退出）
├── issues/
│   └── market-radar-2h-watch.example.md      # 开箱即用的 OpenAlice 2h 只读定时巡检 Issue 模板
└── scripts/
    └── verify-radar.sh                       # 4 项端到端冒烟校验
```

---

## 📡 三大核心感知层

1. **跨资产宏观与流动性 Regime（`cross_asset_regime.py`）**
   - 美联储净流动性（USD Billions）= `WALCL / 1000 − WTREGEN / 1000 − RRPONTSYD`，附 1w / 4w / 13w 增量（有 FRED Key 走直连，无 Key 自动回退 `traderhub` CLI）；
   - `^VIX / ^VIX3M` 期限结构倒挂监测（`> 1.0` 触发 `BACKWARDATION_STRESS`）；
   - `HY OAS (BAMLH0A0HYM2)`、`10Y 实际利率 (DFII10)`、`STLFSI4`、`HYG/LQD`、`DXY`、`USDJPY` 日元套息平仓预警；
   - `BTC vs QQQ / GLD / DXY / USDJPY` 30d & 60d 滚动相关性体制识别 + 综合 Regime 打分。
2. **中文/全球快讯持久化归档（`catalyst_radar.py`）**
   - 纯 Python 标准库、零第三方依赖，并发去重把东财 7×24、新浪滚动、财联社电报、彭博 Markets/Economics 归档到 `research/monitors/cn-wire-archive.jsonl`（30 天滚动留存）；
   - 支持 `collect`、`grep`、`window`（时间正序输出，直接对齐 K 线做 `retrospective` 复盘）与 `scan`。
3. **统一低噪音状态机（`market_radar_watch.py`）**
   - 一次并发跑完快讯归档、流动性过滤后的 Polymarket/Kalshi 赔率跳变（`>= 5pp`）、跨资产 Regime 翻转、VIX 倒挂、BTC 30d 费率极端 Z-Score、Deribit Gamma 翻转、恐慌指数跳变与 IBIT 期权结构；
   - 严格 12 小时同类信号冷却去重，常规震荡期返回 `"triggered": false` 静默退出，绝不骚扰 Inbox。

---

## ⚡ 安装与校验

```bash
# 先确保已安装 ../free-addons（或直接运行仓库根目录的 ../install.sh）
./install.sh --workspace /path/to/your/openalice-workspace --enable-schedule

# 跑 4 项全链路校验
./scripts/verify-radar.sh /path/to/your/openalice-workspace
```
