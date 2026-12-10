# OhMyAlice — `market-radar`

面向 [OpenAlice](https://github.com/TraderAlice/OpenAlice) 的**跨资产宏观体制 + 中文/全球快讯归档 + 低噪音状态机雷达**子模块（依赖 `free-addons/` 的底层免 Key 数据源，全部免 Key 运行；如本机配置了 FRED Key 或 Alpaca UTA 会自动无缝增强）。

## 目录结构

```text
market-radar/
├── README.md
├── install.sh                                # 一键部署到 OpenAlice Workspace（可选启用 2h 定时 Issue）
├── datafeeds/
│   ├── cross_asset_regime.py                 # 美联储净流动性 (WALCL-TGA-RRP) + VIX/VIX3M + HY OAS + USDJPY 套息 + BTC相关性 Regime 打分
│   └── catalyst_radar.py                     # 东财/新浪/财联社/彭博增量去重 JSONL 归档 + grep/window/scan 催化异动雷达
├── monitors/
│   └── market_radar_watch.py                 # 5 路并发、带 12h 冷却的状态机监控脚本（无触发则静默退出，零噪音）
├── issues/
│   └── market-radar-2h-watch.example.md      # 开箱即用的 OpenAlice 2h 定时巡检 Issue 模板（严格只读）
└── scripts/
    └── verify-radar.sh                       # 端到端冒烟测试
```

## 核心感知维度

1. **跨资产宏观与流动性 Regime（`cross_asset_regime.py`）**：
   - 美联储净流动性（USD Billions）= `WALCL / 1000 − WTREGEN / 1000 − RRPONTSYD`，附 1w / 4w / 13w 增量（优先走本地 FRED Key，无 Key 自动回退 `traderhub` CLI）；
   - `^VIX / ^VIX3M` 期限结构倒挂监控（`> 1.0` 触发 `BACKWARDATION_STRESS`）；
   - 高收益债利差 (`BAMLH0A0HYM2`)、10Y 实际利率 (`DFII10`)、圣路易斯金融压力指数 (`STLFSI4`)、`HYG/LQD`；
   - `USDJPY` 日元套息平仓预警、`DXY`、`BTC vs QQQ / GLD` 30d & 60d 滚动相关性体制识别。
2. **中文/全球快讯持久化归档（`catalyst_radar.py`）**：
   - 补齐 `alice rss` 缺少中文财经归档的空白，支持 `collect`、`grep`、`window`（按时间正序对齐 K 线做 `retrospective` 复盘）与 `scan`。
3. **统一低噪音状态机（`market_radar_watch.py`）**：
   - 单次并发跑完快讯归档、流动预测市场赔率跳变（`>= 5pp`）、跨资产 Regime 切换、BTC 30d 资金费率极端分位 / Deribit Gamma 翻转、恐慌指数极端跳变与 IBIT 期权结构；
   - 同类信号 12 小时冷却去重，正常震荡期 `"triggered": false` 静默退出不打扰。

## 一键安装

```bash
# 先确保已安装 ../free-addons
./install.sh --workspace /path/to/your/openalice-workspace --enable-schedule

# 跑一遍全链路校验
./scripts/verify-radar.sh /path/to/your/openalice-workspace
```
