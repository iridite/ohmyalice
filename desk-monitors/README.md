<p align="left">
  <a href="../README.md">← Back to OhMyAlice</a> ·
  <a href="../README_CN.md">简体中文主页</a> ·
  <a href="../market-radar/README.md">← market-radar</a>
</p>

# `desk-monitors/` — Plug-and-Play Event Playbooks (FOMC / CPI / Earnings)

<p>
  <img src="https://img.shields.io/badge/mode-Strictly%20Read--Only-10B981?style=flat-square" alt="Read-Only" />
  <img src="https://img.shields.io/badge/output-Markdown%20%26%20JSON-06B6D4?style=flat-square" alt="Markdown & JSON" />
  <img src="https://img.shields.io/badge/smoke%20tests-2%2F2%20passing-10B981?style=flat-square" alt="2/2 Passing" />
</p>

把 `free-addons/` 与 `market-radar/` 编排成**一条命令出成稿**的事件驱动交易剧本（Macro Event Brief + US Earnings Catalyst Brief），可直接落盘并用 `alice inbox push --body-file` 推送到 OpenAlice Inbox。

---

## 📁 目录结构

```text
desk-monitors/
├── README.md
├── install.sh                                # 复制剧本脚本到 <workspace>/playbooks/
├── playbooks/
│   ├── macro_event_brief.py                  # 一键宏观事件多资产快报（Pre-FOMC / Post-CPI / NFP）
│   └── earnings_catalyst_brief.py            # 一键美股财报催化快报（期权隐含波动/GEX + SEC 财报/公告 + 快讯）
├── issues/
│   ├── macro-event-brief.example.md          # OpenAlice 一次性宏观事件定时 Issue 模板
│   └── earnings-preview.example.md           # OpenAlice 一次性美股财报定时 Issue 模板
└── scripts/
    └── verify-monitors.sh                    # 2 项端到端校验脚本
```

---

## ⚡ 安装与使用

```bash
./install.sh --workspace /path/to/your/openalice-workspace

# 1. 生成一份宏观事件前瞻/盘后多资产 Markdown 简报
cd /path/to/your/openalice-workspace
python3 playbooks/macro_event_brief.py \
  --event "Pre-CPI (2026-12-10)" \
  --crypto BTC \
  --equities IBIT,QQQ,NVDA \
  --format md \
  --output research/briefs/pre-cpi-20261210.md

# 2. 生成一份美股财报与期权 GEX 催化快报
python3 playbooks/earnings_catalyst_brief.py \
  --symbol NVDA \
  --expirations 3 \
  --format md \
  --output research/briefs/earnings-nvda.md
```
