#!/usr/bin/env python3
"""
US Equity Pre/Post-Earnings Catalyst Brief Generator (Strictly Read-Only).

Combines in one concurrent call:
- Options implied move (+/-$ & +/-%), ATM IV term structure, Max Pain, Dealer GEX,
  Call/Put Gamma Walls, Zero-Gamma Flip, 25D Skew & optional Alpaca live quote (us_options.py)
- Latest SEC EDGAR 10-K / 10-Q / 8-K filings & US-GAAP XBRL financials (sec_edgar.py)
- Optional TraderHub analyst consensus estimates (traderhub equity estimates)
- Latest matching financial wire headlines (catalyst_radar.py)

Usage:
  python3 playbooks/earnings_catalyst_brief.py --symbol NVDA --format md
  python3 playbooks/earnings_catalyst_brief.py --symbol AAPL --format json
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


def _run_json(cmd: list[str], timeout: int = 60) -> Any:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(WORKSPACE_ROOT))
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:220] or f"exit {proc.returncode}")
    txt = proc.stdout
    starts = [i for i in (txt.find("{"), txt.find("[")) if i != -1]
    if not starts:
        raise RuntimeError(f"non-JSON stdout: {txt[:120]}")
    return json.loads(txt[min(starts):])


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


def _fmt_num(val: Any, prefix: str = "", suffix: str = "", decimals: int = 2) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{prefix}{float(val):,.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return str(val)


def render_markdown(payload: dict[str, Any]) -> str:
    sym = payload["symbol"]
    opt = payload.get("options") or {}
    alp = opt.get("alpacaQuote") or {}
    term = opt.get("termStructure") or []
    filings = payload.get("secFilings") or {}
    facts = payload.get("secFacts") or {}
    metrics = facts.get("metrics") or {}
    wire = (payload.get("wireHeadlines") or {}).get("results") or []

    entity = filings.get("entityName") or facts.get("entityName") or sym
    lines: list[str] = [
        f"# Earnings & Catalyst Brief — {sym} ({entity})",
        "",
        f"> **asOf**: `{payload['asOf']}` · **Spot**: `{_fmt_num(opt.get('underlyingPrice'), '$')}`"
        + (f" · **Alpaca Last**: `{_fmt_num(alp.get('last'), '$')}` (`{alp.get('source')}`)" if alp.get("last") else "")
        + f" · **CIK**: `{filings.get('cik', 'N/A')}`",
        "",
        "## 1. Options Implied Move, Dealer GEX & IV Term Structure",
        "",
        "| Expiration | DTE | ATM IV | Exp Move | Put/Call OI | Max Pain | Net GEX (1%) | Zero-Gamma Flip | Call / Put Wall | RR25 Skew |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]

    for row in term:
        cw = _fmt_num((row.get("callGammaWall") or {}).get("strike"), "$", decimals=1)
        pw = _fmt_num((row.get("putGammaWall") or {}).get("strike"), "$", decimals=1)
        lines.append(
            f"| `{row.get('expiration')}` | {row.get('dte')} | `{_fmt_num(row.get('atmIvPct'), suffix='%')}` | "
            f"`±{_fmt_num(row.get('expectedMoveUsd'), '$')}` (`±{_fmt_num(row.get('expectedMovePct'), suffix='%')}`) | "
            f"{row.get('putCallOiRatio')} | {_fmt_num(row.get('maxPainStrike'), '$', decimals=1)} | "
            f"{_fmt_usd_compact(row.get('netGex1pctUsd'))} | {_fmt_num(row.get('zeroGammaFlipStrike'), '$')} | "
            f"{cw} / {pw} | `{_fmt_num(row.get('rr25SkewPct'), suffix='%')}` |"
        )

    lines.extend([
        "",
        "## 2. SEC EDGAR US-GAAP Financial Baseline (XBRL)",
        "",
        "| Metric | Latest Annual (10-K) | Latest Quarter (10-Q) |",
        "|---|---|---|",
    ])
    for label, key in (
        ("Revenue", "revenue"),
        ("Operating Income", "operatingIncome"),
        ("Net Income", "netIncome"),
        ("Diluted EPS", "epsDiluted"),
        ("Cash & Equivalents", "cash"),
        ("Long-Term Debt", "longTermDebt"),
    ):
        node = metrics.get(key) or {}
        a0 = (node.get("annual") or [None])[0]
        q0 = (node.get("quarterly") or [None])[0]
        is_eps = key == "epsDiluted"
        a_str = (f"{_fmt_num(a0['val'], '$')} (FY{a0.get('fy')} `{a0.get('end')}`)" if is_eps else f"{_fmt_usd_compact(a0['val'])} (FY{a0.get('fy')} `{a0.get('end')}`)") if a0 else "N/A"
        q_str = (f"{_fmt_num(q0['val'], '$')} ({q0.get('fp')} `{q0.get('end')}`)" if is_eps else f"{_fmt_usd_compact(q0['val'])} ({q0.get('fp')} `{q0.get('end')}`)") if q0 else "N/A"
        lines.append(f"| **{label}** | {a_str} | {q_str} |")

    lines.extend(["", "## 3. Recent Primary SEC Filings (10-K / 10-Q / 8-K)", ""])
    for f in (filings.get("filings") or [])[:6]:
        items = f" (Items `{f['items']}`)" if f.get("items") else ""
        lines.append(f"- `{f.get('filingDate')}` **{f.get('form')}**{items} — report `{f.get('reportDate')}` · [SEC Document]({f.get('url')})")

    lines.extend(["", "## 4. Recent Financial Wire Mentions (72h)", ""])
    if wire:
        for it in wire[:6]:
            lines.append(f"- `{str(it.get('time', ''))[:16]}Z` [{it.get('source')}] {it.get('title')}")
    else:
        lines.append(f"- *(No `{sym}` mentions in local wire archive over last 72h)*")

    if payload.get("errors"):
        lines.extend(["", "## Partial Fetch Warnings", ""])
        for k, err in payload["errors"].items():
            lines.append(f"- `{k}`: {err}")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="US Equity Pre/Post-Earnings Catalyst Brief Generator")
    parser.add_argument("--symbol", required=True, help="US equity ticker, e.g. NVDA, AAPL, MSFT")
    parser.add_argument("--expirations", type=int, default=3, help="Number of option expirations (default: 3)")
    parser.add_argument("--format", choices=["json", "md"], default="md")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    sym = args.symbol.strip().upper()
    jobs: dict[str, list[str]] = {
        "options": [
            "uv", "run", "--script", str(DATAFEEDS_DIR / "us_options.py"),
            "summary", "--symbol", sym, "--expirations", str(args.expirations), "--with-alpaca-quote",
        ],
        "filings": [
            "uv", "run", "--script", str(DATAFEEDS_DIR / "sec_edgar.py"),
            "filings", "--symbol", sym, "--forms", "10-K,10-Q,8-K", "--limit", "8",
        ],
        "facts": [
            "uv", "run", "--script", str(DATAFEEDS_DIR / "sec_edgar.py"),
            "facts", "--symbol", sym, "--periods", "3",
        ],
        "wire": [
            "python3", str(DATAFEEDS_DIR / "catalyst_radar.py"),
            "grep", "--pattern", sym, "--lookback-hours", "72", "--limit", "6",
        ],
    }

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_run_json, cmd, 70) for k, cmd in jobs.items()}
        for k, fut in futs.items():
            try:
                res = fut.result()
                if isinstance(res, dict) and res.get("ok") is False:
                    errors[k] = str(res.get("error") or "ok=false")
                else:
                    results[k] = res.get("data") if isinstance(res, dict) and "data" in res else res
            except Exception as exc:
                errors[k] = str(exc)[:220]

    payload = {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "symbol": sym,
        "options": results.get("options"),
        "secFilings": results.get("filings"),
        "secFacts": results.get("facts"),
        "wireHeadlines": results.get("wire"),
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
