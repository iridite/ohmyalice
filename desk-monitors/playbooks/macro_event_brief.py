#!/usr/bin/env python3
"""
Macro Event Playbook Brief Generator (Pre-FOMC / Post-CPI / NFP — Strictly Read-Only).

Orchestrates OhMyAlice keyless datafeeds + optional Alpaca UTA quotes concurrently to produce
a structured JSON snapshot or an Inbox-ready Markdown briefing in one call:
- Cross-asset macro & Fed Net Liquidity regime (cross_asset_regime.py)
- Crypto 4-venue perp, 3-venue depth, 30d funding z-score, Deribit GEX/Skew & F&G (crypto_positioning.py)
- US Equity/ETF options GEX, Max Pain, Expected Move, 25D Skew & Alpaca live quotes (us_options.py)
- Polymarket + Kalshi live implied probabilities (prediction_markets.py)
- Chinese & Global 7x24 wire headlines (catalyst_radar.py)

Usage:
  python3 playbooks/macro_event_brief.py --event "Pre-CPI" --crypto BTC --equities IBIT,QQQ,NVDA --format md
  python3 playbooks/macro_event_brief.py --event "Post-FOMC" --format json
  python3 playbooks/macro_event_brief.py --event "Pre-CPI" --format md --output research/briefs/pre-cpi.md
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = SCRIPT_DIR.parent
DATAFEEDS_DIR = WORKSPACE_ROOT / "datafeeds"


def _run_json(cmd: list[str], timeout: int = 75) -> Any:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(WORKSPACE_ROOT))
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:220] or f"exit {proc.returncode}")
    txt = proc.stdout
    starts = [i for i in (txt.find("{"), txt.find("[")) if i != -1]
    if not starts:
        raise RuntimeError(f"non-JSON stdout: {txt[:120]}")
    return json.loads(txt[min(starts):])


def _fmt_num(val: Any, prefix: str = "", suffix: str = "", decimals: int = 2) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{prefix}{float(val):,.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_usd_compact(val: Any) -> str:
    if val is None:
        return "N/A"
    try:
        f = float(val)
        af = abs(f)
        sign = "-" if f < 0 else ""
        if af >= 1e9:
            return f"{sign}${af / 1e9:.2f}B"
        if af >= 1e6:
            return f"{sign}${af / 1e6:.2f}M"
        if af >= 1e3:
            return f"{sign}${af / 1e3:.1f}K"
        return f"{sign}${af:.2f}"
    except (TypeError, ValueError):
        return str(val)


def render_markdown(payload: dict[str, Any]) -> str:
    ev = payload["event"]
    as_of = payload["asOf"]
    reg_root = payload.get("crossAssetRegime") or {}
    reg = reg_root.get("regime") or {}
    liq = reg_root.get("fedLiquidity") or {}
    liq_lat = liq.get("latest") or {}
    stress = reg_root.get("fredStress") or {}
    mkt = reg_root.get("market") or {}
    assets = mkt.get("assets") or {}
    derived = mkt.get("derived") or {}
    corrs = reg_root.get("correlations") or {}

    crypto = payload.get("crypto") or {}
    perp_sum = (crypto.get("perp") or {}).get("summary") or {}
    depth_agg = (crypto.get("orderbookDepth") or {}).get("aggregate") or {}
    fr30 = crypto.get("fundingRegime30d") or {}
    dgex = (crypto.get("deribitOptionsGex") or {}).get("aggregate") or {}
    dexp0 = ((crypto.get("deribitOptionsGex") or {}).get("expirations") or [{}])[0]
    stables = (crypto.get("stablecoins") or {}).get("total") or {}
    fng = (crypto.get("fearAndGreed") or {}).get("latest") or {}

    lines: list[str] = [
        f"# Macro Event Brief — {ev}",
        "",
        f"> **asOf**: `{as_of}` · **Mode**: Strictly Read-Only · **Regime**: `{reg.get('overallRegime', 'N/A')}` (riskScore: `{reg.get('riskScore', 'N/A')}`)",
        "",
        "## 1. Cross-Asset Macro & Fed Liquidity Regime",
        "",
        "| Dimension | Reading | Detail / Signal |",
        "|---|---|---|",
        f"| **Overall Regime** | `{reg.get('overallRegime', 'N/A')}` | Liquidity: `{reg.get('liquidityRegime')}` · Vol: `{reg.get('volRegime')}` · Credit: `{reg.get('creditRegime')}` · Carry: `{reg.get('carryRegime')}` |",
        f"| **Fed Net Liquidity** | **{_fmt_num(liq_lat.get('netLiquidityBn'), '$', 'B')}** (`{liq_lat.get('date', 'N/A')}`) | 1w: `{_fmt_num(liq.get('delta1wBn'), '', 'B')}` · 4w: `{_fmt_num(liq.get('delta4wBn'), '', 'B')}` (WALCL `{_fmt_num(liq_lat.get('walclBn'), '$', 'B')}` − TGA `{_fmt_num(liq_lat.get('tgaBn'), '$', 'B')}` − RRP `{_fmt_num(liq_lat.get('rrpBn'), '$', 'B')}`) |",
        f"| **Volatility Structure** | VIX `{_fmt_num((assets.get('vix') or {}).get('close'))}` · VIX/VIX3M `{_fmt_num(derived.get('vixTermRatio'), decimals=4)}` | Backwardation: `{derived.get('vixBackwardation')}` |",
        f"| **Credit & Real Yield** | HY OAS `{_fmt_num((stress.get('hyOasPct') or {}).get('value'), suffix='%')}` · 10Y Real `{_fmt_num((stress.get('realYield10yPct') or {}).get('value'), suffix='%')}` | HYG/LQD 20d: `{_fmt_num(derived.get('hygLqdChg20dPct'), suffix='%')}` · 10Y-2Y: `{_fmt_num((stress.get('yieldCurve10y2yPct') or {}).get('value'), suffix='%')}` |",
        f"| **FX & Carry Watch** | DXY `{_fmt_num((assets.get('dxy') or {}).get('close'))}` · USDJPY `{_fmt_num((assets.get('usdjpy') or {}).get('close'))}` | USDJPY 5d: `{_fmt_num((assets.get('usdjpy') or {}).get('chg5dPct'), suffix='%')}` · 20d: `{_fmt_num((assets.get('usdjpy') or {}).get('chg20dPct'), suffix='%')}` |",
        f"| **BTC Beta Regime** | `{reg.get('btcBetaRegime', 'N/A')}` | 30d Corr BTC-QQQ: `{corrs.get('btcVsQqq30d')}` · BTC-GLD: `{corrs.get('btcVsGld30d')}` · BTC-DXY: `{corrs.get('btcVsDxy30d')}` |",
        "",
        f"## 2. Crypto Microstructure ({payload['cryptoSymbol']})",
        "",
        "| Metric | Value | Context |",
        "|---|---|---|",
        f"| **4-Venue Perp OI** | **{_fmt_usd_compact(perp_sum.get('totalOpenInterestUsd'))}** | OI-Weighted Funding: `{_fmt_num(perp_sum.get('oiWeightedFundingAnnualPct'), suffix='% ann', decimals=3)}` ({perp_sum.get('venuesOk')}/{perp_sum.get('venuesTotal')} venues) |",
        f"| **30d Funding Regime** | `{fr30.get('regime', 'N/A')}` | Latest `{_fmt_num(fr30.get('latestAnnualPct'), suffix='%')}` vs 30d Mean `{_fmt_num(fr30.get('meanAnnualPct'), suffix='%')}` · **Z={fr30.get('zScore')}** (`{fr30.get('percentile')}%` pct) |",
        f"| **Deribit Options GEX** | **{_fmt_usd_compact(dgex.get('totalNetGex1pctUsd'))}** (`{dgex.get('gammaRegime', 'N/A')}`) | Zero-Gamma Flip: **{_fmt_num(dgex.get('zeroGammaFlipStrike'), '$')}** · Call Wall `{_fmt_num((dgex.get('callGammaWall') or {}).get('strike'), '$')}` · Put Wall `{_fmt_num((dgex.get('putGammaWall') or {}).get('strike'), '$')}` |",
        f"| **Deribit Nearest Skew** | `{dexp0.get('expiration', 'N/A')}` (Max Pain `{_fmt_num(dexp0.get('maxPainStrike'), '$')}`) | ATM IV: `{_fmt_num(dexp0.get('atmIvPct'), suffix='%')}` · **RR25 Skew: `{_fmt_num(dexp0.get('rr25SkewPct'), suffix='%')}`** |",
        f"| **3-Venue Orderbook** | `{depth_agg.get('bias1pct', 'N/A')}` | Bid `{_fmt_usd_compact((depth_agg.get('band_1.0pct') or {}).get('bidUsd'))}` vs Ask `{_fmt_usd_compact((depth_agg.get('band_1.0pct') or {}).get('askUsd'))}` (Imb: `{(depth_agg.get('band_1.0pct') or {}).get('imbalance')}`) |",
        f"| **Stablecoins & F&G** | Supply **{_fmt_usd_compact(stables.get('circulatingUsd'))}** · F&G **`{fng.get('value')}` ({fng.get('classification')})** | Stablecoin 1d `{_fmt_usd_compact(stables.get('change1dUsd'))}` · 7d `{_fmt_usd_compact(stables.get('change7dUsd'))}` · 30d `{_fmt_usd_compact(stables.get('change30dUsd'))}` |",
        "",
        "## 3. US Equity / ETF Options & Live Alpaca Cross-Check",
        "",
        "| Ticker | Spot / Alpaca Last | Nearest Exp | Net GEX (1%) | Zero-Gamma Flip | Call / Put Wall | Max Pain | ATM IV / RR25 | Exp Move |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for sym, opt in (payload.get("equityOptions") or {}).items():
        if not isinstance(opt, dict) or opt.get("error"):
            lines.append(f"| **{sym}** | error: {opt.get('error') if isinstance(opt, dict) else 'N/A'} | - | - | - | - | - | - | - |")
            continue
        near = opt.get("nearest") or {}
        alp = opt.get("alpacaQuote") or {}
        px_str = _fmt_num(opt.get("underlyingPrice"), "$")
        if alp.get("last") is not None:
            px_str += f" / Alp `{_fmt_num(alp.get('last'), '$')}`"
        cw = _fmt_num((near.get("callGammaWall") or {}).get("strike"), "$", decimals=1)
        pw = _fmt_num((near.get("putGammaWall") or {}).get("strike"), "$", decimals=1)
        lines.append(
            f"| **{sym}** | {px_str} | `{near.get('expiration', 'N/A')}` | {_fmt_usd_compact(near.get('netGex1pctUsd'))} | "
            f"{_fmt_num(near.get('zeroGammaFlipStrike'), '$')} | {cw} / {pw} | {_fmt_num(near.get('maxPainStrike'), '$', decimals=1)} | "
            f"`{_fmt_num(near.get('atmIvPct'), suffix='%')}` / `{_fmt_num(near.get('rr25SkewPct'), suffix='%')}` | `±{_fmt_num(near.get('expectedMovePct'), suffix='%')}` |"
        )

    lines.extend(["", "## 4. CFTC Institutional Positioning & 52w Extremes (COT)", ""])
    cot = payload.get("cftcCot") or {}
    cot_ext = cot.get("extremes") or []
    if cot_ext:
        lines.append(f"> Latest CFTC Tuesday report: `{cot.get('latestReportDate', 'N/A')}`")
        lines.append("")
        lines.append("| Asset | Cohort | Net % OI | 52w Pct | 52w Z | 4w Delta | Signal / Read |")
        lines.append("|---|---|---|---|---|---|---|")
        for ex in cot_ext:
            lines.append(
                f"| **{ex.get('symbol')}** ({ex.get('name')}) | {ex.get('cohort')} | `{ex.get('netPctOi')}%` | "
                f"`{ex.get('percentile52w')}%` | `{ex.get('zScore52w')}` | `{ex.get('chg4wPctOi')}%` | "
                f"`{ex.get('signal')}` ({ex.get('interpretation')}) |"
            )
    else:
        lines.append("- *(No 52w institutional extremes flagged in latest CFTC COT report)*")

    lines.extend(["", "## 5. Prediction Market Implied Probabilities (Polymarket + Kalshi)", ""])
    pm = payload.get("predictionMarkets") or {}
    pm_rows = []
    for venue_key in ("polymarket", "kalshi"):
        for ev_item in (pm.get(venue_key) or [])[:4]:
            m0 = (ev_item.get("markets") or [{}])[0]
            if m0.get("yesProbPct") is not None:
                pm_rows.append(
                    f"- **[{venue_key}] {ev_item.get('title')}** → `{m0.get('question')}`: **{m0.get('yesProbPct')}%**"
                )
    lines.extend(pm_rows if pm_rows else ["- *(No active prediction markets matched)*"])

    lines.extend(["", "## 6. Latest Chinese & Global Financial Wire Headlines (12h)", ""])
    wire_items = ((payload.get("wireHeadlines") or {}).get("results") or [])[:8]
    if wire_items:
        for it in wire_items:
            lines.append(f"- `{str(it.get('time', ''))[:16]}Z` [{it.get('source')}] {it.get('title')}")
    else:
        lines.append("- *(No matching headlines in wire archive)*")

    if payload.get("errors"):
        lines.extend(["", "## Partial Fetch Warnings", ""])
        for k, err in payload["errors"].items():
            lines.append(f"- `{k}`: {err}")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="One-Shot Multi-Asset Macro Event Brief Generator")
    parser.add_argument("--event", default="Macro Event", help="Event label, e.g. 'Pre-CPI (2026-12-10)' or 'Post-FOMC'")
    parser.add_argument("--crypto", default="BTC", help="Primary crypto symbol (default: BTC)")
    parser.add_argument("--equities", default="IBIT,QQQ,NVDA", help="Comma-separated US equity/ETF tickers")
    parser.add_argument("--query", default="Fed|FOMC|CPI|Bitcoin|rate hike|rate cut", help="Prediction market & wire regex")
    parser.add_argument("--format", choices=["json", "md"], default="md", help="Output format (default: md)")
    parser.add_argument("--output", default=None, help="Optional output file path")
    args = parser.parse_args()

    equities = [e.strip().upper() for e in args.equities.split(",") if e.strip()]
    non_yf_jobs: dict[str, list[str]] = {
        "crypto": ["uv", "run", "--script", str(DATAFEEDS_DIR / "crypto_positioning.py"), "dashboard", "--symbol", args.crypto],
        "pm": ["uv", "run", "--script", str(DATAFEEDS_DIR / "prediction_markets.py"), "search", "--query", args.query, "--limit", "5"],
        "wire_collect": ["python3", str(DATAFEEDS_DIR / "catalyst_radar.py"), "collect"],
        "cot": ["uv", "run", "--script", str(DATAFEEDS_DIR / "cftc_cot.py"), "board"],
    }
    yf_jobs: list[tuple[str, list[str]]] = [
        ("regime", ["uv", "run", "--script", str(DATAFEEDS_DIR / "cross_asset_regime.py"), "snapshot"]),
    ] + [
        (
            f"opt:{eq}",
            [
                "uv", "run", "--script", str(DATAFEEDS_DIR / "us_options.py"),
                "summary", "--symbol", eq, "--expirations", "2", "--with-alpaca-quote",
            ],
        )
        for eq in equities
    ]

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}

    def _run_yf_serial() -> None:
        # Run Yahoo-backed scripts sequentially to avoid proxy TLS/crumb burst contention
        for k, cmd in yf_jobs:
            try:
                res = _run_json(cmd, 60)
                if isinstance(res, dict) and res.get("ok") is False:
                    errors[k] = str(res.get("error") or "ok=false")
                else:
                    results[k] = res.get("data") if isinstance(res, dict) and "data" in res else res
            except Exception as exc:
                errors[k] = str(exc)[:220]

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_run_json, cmd, 75) for k, cmd in non_yf_jobs.items()}
        yf_fut = ex.submit(_run_yf_serial)
        for k, fut in futs.items():
            try:
                res = fut.result()
                if isinstance(res, dict) and res.get("ok") is False:
                    errors[k] = str(res.get("error") or "ok=false")
                else:
                    results[k] = res.get("data") if isinstance(res, dict) and "data" in res else res
            except Exception as exc:
                errors[k] = str(exc)[:220]
        yf_fut.result()

    # Query freshly collected wire archive
    wire_grep = None
    try:
        wg = _run_json([
            "python3", str(DATAFEEDS_DIR / "catalyst_radar.py"), "grep",
            "--pattern", f"{args.query}|美联储|通胀|加息|降息|央行",
            "--lookback-hours", "12", "--limit", "8",
        ], timeout=15)
        wire_grep = wg.get("data") if isinstance(wg, dict) else wg
    except Exception as exc:
        errors["wire_grep"] = str(exc)[:180]

    eq_opts: dict[str, Any] = {}
    for eq in equities:
        k = f"opt:{eq}"
        eq_opts[eq] = results.get(k) if k in results else {"error": errors.get(k, "unavailable")}

    payload = {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "event": args.event,
        "cryptoSymbol": args.crypto.upper(),
        "crossAssetRegime": results.get("regime"),
        "crypto": results.get("crypto"),
        "equityOptions": eq_opts,
        "cftcCot": results.get("cot"),
        "predictionMarkets": results.get("pm"),
        "wireHeadlines": wire_grep,
        "errors": errors or None,
    }

    output_text = (
        render_markdown(payload)
        if args.format == "md"
        else json.dumps({"ok": True, "data": payload}, ensure_ascii=False, indent=2) + "\n"
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_text, encoding="utf-8")

    sys.stdout.write(output_text)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
