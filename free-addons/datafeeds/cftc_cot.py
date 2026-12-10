# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0"]
# ///
"""
CFTC Commitments of Traders (COT) Institutional Positioning & Crowding Radar (Keyless Official US Gov API).

Sources (100% public, official CFTC Socrata Open Data API — zero scraping, zero API keys):
- Traders in Financial Futures (TFF, dataset gpe5-46if):
  Asset Managers (real money) vs Leveraged Funds (hedge funds / CTAs) for:
  BTC (CME Bitcoin), SPX (E-Mini S&P 500), NDX (Nasdaq-100), JPY (Japanese Yen), UST10Y (10Y Note), DXY (USD Index)
- Disaggregated Commodities (dataset 72hh-3qpy):
  Managed Money positioning for GOLD (COMEX Gold) & WTI (NYMEX Crude Oil)

Focuses on actionable normalized metrics (not raw contract counts):
- Net % of Open Interest, 52-week percentile (0-100%), 52-week Z-Score
- 1-week and 4-week institutional flow deltas
- Automated `extremes` list surfacing crowded-long (>=90th pct) / crowded-short (<=10th pct) setups

Usage:
  uv run --script datafeeds/cftc_cot.py board
  uv run --script datafeeds/cftc_cot.py asset --symbol BTC --weeks 52
  uv run --script datafeeds/cftc_cot.py asset --symbol JPY --weeks 52
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx


TIMEOUT = httpx.Timeout(12.0, connect=6.0)
NO_KEEPALIVE = httpx.Limits(max_keepalive_connections=0, max_connections=4)
HEADERS = {"User-Agent": "OpenAliceResearchDesk/1.0"}

TFF_DATASET = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
DISAGG_DATASET = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"

TFF_MARKETS: dict[str, dict[str, str]] = {
    "133741": {"symbol": "BTC", "name": "CME Bitcoin"},
    "13874A": {"symbol": "SPX", "name": "E-Mini S&P 500"},
    "209742": {"symbol": "NDX", "name": "Nasdaq-100 Mini"},
    "097741": {"symbol": "JPY", "name": "Japanese Yen (Carry Watch)"},
    "043602": {"symbol": "UST10Y", "name": "US 10Y Treasury Note"},
    "098662": {"symbol": "DXY", "name": "US Dollar Index"},
}

DISAGG_MARKETS: dict[str, dict[str, str]] = {
    "088691": {"symbol": "GOLD", "name": "COMEX Gold"},
    "067651": {"symbol": "WTI", "name": "NYMEX WTI Crude Oil"},
}

SYMBOL_TO_META: dict[str, tuple[str, str]] = {
    **{v["symbol"]: ("tff", k) for k, v in TFF_MARKETS.items()},
    **{v["symbol"]: ("disagg", k) for k, v in DISAGG_MARKETS.items()},
}


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _analyze_series(rows_asc: list[dict[str, Any]], long_key: str, short_key: str, weeks: int) -> dict[str, Any] | None:
    points: list[dict[str, Any]] = []
    for r in rows_asc:
        oi = _f(r.get("open_interest_all"))
        lng = _f(r.get(long_key))
        sht = _f(r.get(short_key))
        if oi is None or oi <= 0 or lng is None or sht is None:
            continue
        net = lng - sht
        net_pct = (net / oi) * 100.0
        points.append({
            "date": str(r.get("report_date_as_yyyy_mm_dd") or "")[:10],
            "oi": int(round(oi)),
            "long": int(round(lng)),
            "short": int(round(sht)),
            "net": int(round(net)),
            "netPctOi": round(net_pct, 2),
        })

    if not points:
        return None

    window = points[-weeks:]
    latest = window[-1]
    pct_vals = [p["netPctOi"] for p in window]
    cur_pct = latest["netPctOi"]

    mean = sum(pct_vals) / len(pct_vals)
    var = sum((x - mean) ** 2 for x in pct_vals) / max(len(pct_vals), 1)
    std = math.sqrt(var)
    z = ((cur_pct - mean) / std) if std > 1e-9 else 0.0
    pct_rank = sum(1 for x in pct_vals if x <= cur_pct) / len(pct_vals) * 100.0

    chg_1w = (latest["net"] - window[-2]["net"]) if len(window) >= 2 else None
    chg_4w = (latest["net"] - window[-5]["net"]) if len(window) >= 5 else None
    chg_1w_pct_oi = round(cur_pct - window[-2]["netPctOi"], 2) if len(window) >= 2 else None
    chg_4w_pct_oi = round(cur_pct - window[-5]["netPctOi"], 2) if len(window) >= 5 else None

    if pct_rank >= 90.0 or z >= 1.75:
        signal = "EXTREME_HIGH_52W"
        interp = "crowded_long" if cur_pct > 0 else "shorts_unwound"
    elif pct_rank <= 10.0 or z <= -1.75:
        signal = "EXTREME_LOW_52W"
        interp = "washed_out_long" if cur_pct > 0 else "crowded_short"
    elif pct_rank >= 75.0:
        signal = "HIGH_52W"
        interp = "leaning_long" if cur_pct > 0 else "light_short"
    elif pct_rank <= 25.0:
        signal = "LOW_52W"
        interp = "light_long" if cur_pct > 0 else "leaning_short"
    else:
        signal = "NEUTRAL"
        interp = "neutral"

    return {
        "reportDate": latest["date"],
        "windowWeeks": len(window),
        "openInterest": latest["oi"],
        "longContracts": latest["long"],
        "shortContracts": latest["short"],
        "netContracts": latest["net"],
        "netPctOi": cur_pct,
        "chg1wContracts": chg_1w,
        "chg4wContracts": chg_4w,
        "chg1wPctOi": chg_1w_pct_oi,
        "chg4wPctOi": chg_4w_pct_oi,
        "percentile52w": round(pct_rank, 1),
        "zScore52w": round(z, 2),
        "signal": signal,
        "interpretation": interp,
        "recentHistory": window[-8:],
    }


def _query_socrata(url: str, codes: list[str], limit: int) -> dict[str, list[dict[str, Any]]]:
    code_list = ",".join(f"'{c}'" for c in codes)
    params = {
        "$where": f"cftc_contract_market_code in({code_list})",
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": str(limit),
    }
    with httpx.Client(timeout=TIMEOUT, headers=HEADERS, limits=NO_KEEPALIVE) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        rows = r.json()

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows or []:
        code = str(row.get("cftc_contract_market_code") or "")
        if code:
            grouped[code].append(row)

    # Deduplicate by report date and sort oldest-first
    for code, items in grouped.items():
        by_date = {str(x.get("report_date_as_yyyy_mm_dd") or "")[:10]: x for x in items}
        grouped[code] = [by_date[d] for d in sorted(by_date.keys())]
    return grouped


def _build_tff_entry(code: str, rows_asc: list[dict[str, Any]], weeks: int, include_history: bool) -> dict[str, Any]:
    meta = TFF_MARKETS[code]
    lev = _analyze_series(rows_asc, "lev_money_positions_long", "lev_money_positions_short", weeks)
    am = _analyze_series(rows_asc, "asset_mgr_positions_long", "asset_mgr_positions_short", weeks)
    if not include_history:
        if lev:
            lev.pop("recentHistory", None)
        if am:
            am.pop("recentHistory", None)
    return {
        "symbol": meta["symbol"],
        "name": meta["name"],
        "cftcCode": code,
        "reportType": "TFF",
        "reportDate": (lev or am or {}).get("reportDate"),
        "leveragedFunds": lev,
        "assetManagers": am,
    }


def _build_disagg_entry(code: str, rows_asc: list[dict[str, Any]], weeks: int, include_history: bool) -> dict[str, Any]:
    meta = DISAGG_MARKETS[code]
    mm = _analyze_series(rows_asc, "m_money_positions_long_all", "m_money_positions_short_all", weeks)
    if not include_history and mm:
        mm.pop("recentHistory", None)
    return {
        "symbol": meta["symbol"],
        "name": meta["name"],
        "cftcCode": code,
        "reportType": "Disaggregated",
        "reportDate": (mm or {}).get("reportDate"),
        "managedMoney": mm,
    }


def cmd_board(weeks: int = 52) -> dict[str, Any]:
    tff_grouped = _query_socrata(TFF_DATASET, list(TFF_MARKETS.keys()), limit=(weeks + 6) * len(TFF_MARKETS))
    disagg_grouped = _query_socrata(DISAGG_DATASET, list(DISAGG_MARKETS.keys()), limit=(weeks + 6) * len(DISAGG_MARKETS))

    assets: list[dict[str, Any]] = []
    extremes: list[dict[str, Any]] = []

    for code in TFF_MARKETS:
        entry = _build_tff_entry(code, tff_grouped.get(code, []), weeks, include_history=False)
        assets.append(entry)
        for cohort_key, cohort_label in (("leveragedFunds", "Leveraged Funds"), ("assetManagers", "Asset Managers")):
            c = entry.get(cohort_key)
            if c and c["signal"] in ("EXTREME_HIGH_52W", "EXTREME_LOW_52W"):
                extremes.append({
                    "symbol": entry["symbol"],
                    "name": entry["name"],
                    "cohort": cohort_label,
                    "signal": c["signal"],
                    "interpretation": c["interpretation"],
                    "netPctOi": c["netPctOi"],
                    "percentile52w": c["percentile52w"],
                    "zScore52w": c["zScore52w"],
                    "chg1wPctOi": c["chg1wPctOi"],
                    "chg4wPctOi": c["chg4wPctOi"],
                    "reportDate": c["reportDate"],
                })

    for code in DISAGG_MARKETS:
        entry = _build_disagg_entry(code, disagg_grouped.get(code, []), weeks, include_history=False)
        assets.append(entry)
        c = entry.get("managedMoney")
        if c and c["signal"] in ("EXTREME_HIGH_52W", "EXTREME_LOW_52W"):
            extremes.append({
                "symbol": entry["symbol"],
                "name": entry["name"],
                "cohort": "Managed Money",
                "signal": c["signal"],
                "interpretation": c["interpretation"],
                "netPctOi": c["netPctOi"],
                "percentile52w": c["percentile52w"],
                "zScore52w": c["zScore52w"],
                "chg1wPctOi": c["chg1wPctOi"],
                "chg4wPctOi": c["chg4wPctOi"],
                "reportDate": c["reportDate"],
            })

    latest_date = max((a.get("reportDate") or "" for a in assets), default=None) or None
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "cftc-official-socrata",
        "latestReportDate": latest_date,
        "note": "CFTC COT publishes weekly (Tuesday positions released Friday afternoon US ET).",
        "extremesCount": len(extremes),
        "extremes": extremes,
        "assets": assets,
    }


def cmd_asset(symbol: str, weeks: int = 52) -> dict[str, Any]:
    sym = symbol.strip().upper()
    if sym not in SYMBOL_TO_META:
        raise ValueError(f"Unsupported symbol '{sym}'. Choose from: {', '.join(SYMBOL_TO_META.keys())}")
    kind, code = SYMBOL_TO_META[sym]
    if kind == "tff":
        grouped = _query_socrata(TFF_DATASET, [code], limit=weeks + 6)
        entry = _build_tff_entry(code, grouped.get(code, []), weeks, include_history=True)
    else:
        grouped = _query_socrata(DISAGG_DATASET, [code], limit=weeks + 6)
        entry = _build_disagg_entry(code, grouped.get(code, []), weeks, include_history=True)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "cftc-official-socrata",
        "asset": entry,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CFTC COT Institutional Positioning & Crowding Radar")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_b = sub.add_parser("board", help="All 8 core macro & CME BTC institutional positioning + extremes")
    p_b.add_argument("--weeks", type=int, default=52)

    p_a = sub.add_parser("asset", help="Detailed COT history for one asset")
    p_a.add_argument("--symbol", required=True, choices=list(SYMBOL_TO_META.keys()))
    p_a.add_argument("--weeks", type=int, default=52)

    args = parser.parse_args()
    data = cmd_board(args.weeks) if args.cmd == "board" else cmd_asset(args.symbol, args.weeks)
    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
