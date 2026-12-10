# /// script
# requires-python = ">=3.10"
# dependencies = ["akshare>=1.20.46", "pandas>=2.0.0"]
# ///
"""
China Market Deep Data & 7x24 Financial Telegraph Datafeed (AKShare).

Supports two invocation modes:
1. OpenAlice Stdio JSON v1 (when invoked with no CLI args and JSON on stdin):
   - getConfig
   - getBars (A-share forward-adjusted daily/weekly bars)
2. Direct CLI mode for immediate shell / agent use:
   uv run --script datafeeds/cn_market.py cls-news [--limit 20]
   uv run --script datafeeds/cn_market.py macro [--indicator cpi|pmi|lpr|m2] [--limit 12]
   uv run --script datafeeds/cn_market.py fund-flow --symbol 600519 [--limit 10]
   uv run --script datafeeds/cn_market.py bars --symbol 600519 [--resolution 1D] [--limit 30]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

import akshare as ak
import pandas as pd


def _clean_val(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (float, int)):
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
        return val
    if hasattr(val, "isoformat"):
        return val.isoformat()
    s = str(val)
    return None if s in ("nan", "NaT", "None") else s


def _df_to_records(df: pd.DataFrame, limit: int | None = None, tail: bool = False) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    sub = df.tail(limit) if (limit and tail) else (df.head(limit) if limit else df)
    out: list[dict[str, Any]] = []
    for _, row in sub.iterrows():
        out.append({str(k): _clean_val(v) for k, v in row.items()})
    return out


def _normalize_a_code(symbol: str) -> str:
    digits = re.sub(r"\D", "", symbol.strip())
    if len(digits) != 6:
        raise ValueError(f"Expected 6-digit CN A-share code, got: {symbol}")
    return digits


def _infer_market(code: str) -> str:
    if code.startswith(("6", "9")):
        return "sh"
    if code.startswith(("0", "2", "3")):
        return "sz"
    return "bj"


def handle_get_config() -> dict[str, Any]:
    return {
        "supported_resolutions": ["1D", "1W"],
        "supports_search": False,
        "supports_quotes": False,
        "supports_depth": False,
        "supports_options": False,
    }


def handle_get_bars(params: dict[str, Any]) -> dict[str, Any]:
    code = _normalize_a_code(str(params.get("symbol", "")))
    resolution = str(params.get("resolution", "1D"))
    period = "weekly" if resolution == "1W" else "daily"
    count_back = int(params.get("countBack") or 0)

    to_sec = params.get("to")
    from_sec = params.get("from")
    end_dt = datetime.fromtimestamp(int(to_sec), tz=timezone.utc) if to_sec else datetime.now(timezone.utc)
    if from_sec:
        start_dt = datetime.fromtimestamp(int(from_sec), tz=timezone.utc)
    else:
        days = max(90, count_back * (10 if period == "weekly" else 2)) if count_back else 365
        start_dt = end_dt - timedelta(days=days)

    df = ak.stock_zh_a_hist_em(
        symbol=code,
        period=period,
        start_date=start_dt.strftime("%Y%m%d"),
        end_date=end_dt.strftime("%Y%m%d"),
        adjust="qfq",
    )
    if df is None or df.empty:
        return {"bars": [], "noData": True}

    seen: dict[int, dict[str, Any]] = {}
    for _, row in df.iterrows():
        date_str = str(row["日期"])[:10]
        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        t_ms = int(dt.timestamp() * 1000)
        o = float(row["开盘"])
        h = float(row["最高"])
        l = float(row["最低"])
        c = float(row["收盘"])
        vol = max(0.0, float(row["成交量"]))
        seen[t_ms] = {
            "time": t_ms,
            "open": o,
            "high": max(o, h, l, c),
            "low": min(o, h, l, c),
            "close": c,
            "volume": vol,
            "date": date_str,
        }

    bars = [seen[k] for k in sorted(seen.keys())]
    if count_back > 0 and len(bars) > count_back:
        bars = bars[-count_back:]
    return {"bars": bars, "noData": len(bars) == 0}


def handle_cls_news(limit: int = 20) -> dict[str, Any]:
    df = ak.stock_news_global_cls(symbol="全部")
    items = list(reversed(_df_to_records(df, limit=limit, tail=True)))
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "akshare/cls",
        "count": len(items),
        "items": items,
    }


def handle_macro(indicator: str, limit: int = 12) -> dict[str, Any]:
    fn_map = {
        "cpi": ("macro_china_cpi", ak.macro_china_cpi),
        "pmi": ("macro_china_pmi", ak.macro_china_pmi),
        "lpr": ("interest_rate_lpr_em", ak.interest_rate_lpr_em),
        "m2": ("macro_china_money_supply_em", ak.macro_china_money_supply_em),
    }
    if indicator not in fn_map:
        raise ValueError(f"Unsupported indicator: {indicator}")
    name, fn = fn_map[indicator]
    df = fn()
    # Most AKShare macro tables are oldest-first; check if first row is older than last row
    tail = True
    if not df.empty and len(df) > 1:
        first_val = str(df.iloc[0, 0])
        last_val = str(df.iloc[-1, 0])
        if first_val > last_val:
            tail = False
    records = _df_to_records(df, limit=limit, tail=tail)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": f"akshare/{name}",
        "indicator": indicator,
        "count": len(records),
        "records": records,
    }


def handle_fund_flow(symbol: str, limit: int = 10) -> dict[str, Any]:
    code = _normalize_a_code(symbol)
    market = _infer_market(code)
    df = ak.stock_fund_flow_individual_hist_em(symbol=code, market=market)
    records = _df_to_records(df, limit=limit, tail=True)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "akshare/eastmoney-fund-flow",
        "symbol": code,
        "market": market,
        "count": len(records),
        "records": records,
    }


def run_stdio_v1() -> None:
    req = json.load(sys.stdin)
    method = req.get("method")
    params = req.get("params") or {}

    if method == "getConfig":
        print(json.dumps({"ok": True, "data": handle_get_config()}))
    elif method == "getBars":
        print(json.dumps({"ok": True, "data": handle_get_bars(params)}))
    else:
        print(json.dumps({"ok": False, "error": f"Unsupported method: {method}", "unsupported": True}))


def run_cli(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="China Market Deep Data & CLS 7x24 News (AKShare)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cls = sub.add_parser("cls-news", help="Fetch CLS 7x24 Chinese financial telegraphs")
    p_cls.add_argument("--limit", type=int, default=20)

    p_macro = sub.add_parser("macro", help="Fetch China macro indicators")
    p_macro.add_argument("--indicator", choices=["cpi", "pmi", "lpr", "m2"], default="pmi")
    p_macro.add_argument("--limit", type=int, default=12)

    p_ff = sub.add_parser("fund-flow", help="Fetch individual A-share capital flow")
    p_ff.add_argument("--symbol", required=True, help="6-digit A-share code, e.g. 600519")
    p_ff.add_argument("--limit", type=int, default=10)

    p_bars = sub.add_parser("bars", help="Fetch A-share forward-adjusted OHLCV bars")
    p_bars.add_argument("--symbol", required=True)
    p_bars.add_argument("--resolution", default="1D", choices=["1D", "1W"])
    p_bars.add_argument("--limit", type=int, default=30)

    args = parser.parse_args(argv)
    if args.cmd == "cls-news":
        print(json.dumps({"ok": True, "data": handle_cls_news(args.limit)}, ensure_ascii=False))
    elif args.cmd == "macro":
        print(json.dumps({"ok": True, "data": handle_macro(args.indicator, args.limit)}, ensure_ascii=False))
    elif args.cmd == "fund-flow":
        print(json.dumps({"ok": True, "data": handle_fund_flow(args.symbol, args.limit)}, ensure_ascii=False))
    elif args.cmd == "bars":
        print(
            json.dumps(
                {"ok": True, "data": handle_get_bars({"symbol": args.symbol, "resolution": args.resolution, "countBack": args.limit})},
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            run_cli(sys.argv[1:])
        else:
            run_stdio_v1()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
