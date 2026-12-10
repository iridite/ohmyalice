# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0", "yfinance>=0.2.54", "pandas>=2.0.0"]
# ///
"""
Cross-Asset Macro, Fed Net Liquidity, Volatility Structure & Correlation Regime Radar.

Combines:
1. Fed Net Liquidity & Credit/Financial Stress (FRED via local key or TraderHub CLI fallback):
   - Net Liquidity ($B) = WALCL ($M)/1000 - WTREGEN ($M)/1000 - RRPONTSYD ($B)
   - HY OAS (BAMLH0A0HYM2), 10Y Real Yield (DFII10), St. Louis Financial Stress (STLFSI4), 10Y-2Y (T10Y2Y)
2. Cross-Asset Volatility, FX Carry & Risk Appetite (yfinance):
   - ^VIX vs ^VIX3M (term structure ratio > 1.0 = backwardation stress)
   - DXY (DX-Y.NYB), USDJPY (JPY=X carry unwind monitor), ^TNX
   - HYG/LQD credit ratio, QQQ, SPY, IWM, GLD, BTC-USD, IBIT
3. Rolling 30d & 60d Log-Return Correlations:
   - BTC vs QQQ, BTC vs GLD, BTC vs DXY, BTC vs USDJPY
4. Deterministic Multi-Factor Regime Scorer:
   - liquidityRegime, volRegime, creditRegime, carryRegime, btcBetaRegime, overallRegime

Usage:
  uv run --script datafeeds/cross_asset_regime.py snapshot
  uv run --script datafeeds/cross_asset_regime.py liquidity --weeks 16
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import yfinance as yf


TIMEOUT = httpx.Timeout(8.0, connect=4.0)
NO_KEEPALIVE = httpx.Limits(max_keepalive_connections=0, max_connections=8)
HEADERS = {"User-Agent": "OpenAliceResearchDesk/1.0"}


def _clean_float(val: Any) -> float | None:
    if val is None or val == "" or val == ".":
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _discover_fred_key() -> str | None:
    env_k = os.environ.get("FRED_API_KEY", "").strip()
    if env_k:
        return env_k
    for p in (
        Path.home() / ".openalice" / "provider-keys.json",
        Path.home() / ".openalice-trader" / "provider-keys.json",
    ):
        try:
            if p.exists():
                k = str(json.loads(p.read_text()).get("fred") or "").strip()
                if k:
                    return k
        except Exception:
            continue
    return None


def _fetch_fred_series(
    series_id: str,
    limit: int = 30,
    api_key: str | None = None,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Fetch latest N valid observations (oldest-first) via FRED API (no SOCKS keep-alive hang) or TraderHub fallback."""
    if api_key:
        try:
            with httpx.Client(timeout=TIMEOUT, headers=HEADERS, limits=NO_KEEPALIVE) as c:
                r = c.get(
                    "https://api.stlouisfed.org/fred/series/observations",
                    params={
                        "series_id": series_id,
                        "api_key": api_key,
                        "file_type": "json",
                        "sort_order": "desc",
                        "limit": limit + 10,
                    },
                )
                r.raise_for_status()
                obs = r.json().get("observations") or []
                rows = []
                for o in obs:
                    v = _clean_float(o.get("value"))
                    if v is not None:
                        rows.append({"date": str(o["date"]), "value": v})
                rows.reverse()
                if rows:
                    return rows[-limit:]
        except Exception:
            pass

    # Fallback: keyless TraderHub CLI (direct or via openalice exec)
    for prefix in (["traderhub"], ["openalice", "exec", "traderhub"]):
        try:
            proc = subprocess.run(
                prefix + ["economy", "fred-series", "--symbol", series_id, "--limit", str(limit)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                txt = proc.stdout
                s = txt.find("[")
                if s != -1:
                    arr = json.loads(txt[s:])
                    rows = []
                    for item in arr:
                        v = _clean_float(item.get(series_id))
                        if v is not None and item.get("date"):
                            rows.append({"date": str(item["date"]), "value": v})
                    rows.sort(key=lambda x: x["date"])
                    if rows:
                        return rows[-limit:]
        except Exception:
            continue
    return []


def _series_delta(rows: list[dict[str, Any]], lookback: int) -> float | None:
    if len(rows) <= lookback:
        return None
    return round(rows[-1]["value"] - rows[-1 - lookback]["value"], 4)


def compute_fed_liquidity(weeks: int = 16, client: httpx.Client | None = None) -> dict[str, Any]:
    api_key = _discover_fred_key()
    own = client is None
    c = client or httpx.Client(timeout=TIMEOUT, headers=HEADERS)
    try:
        walcl = _fetch_fred_series("WALCL", weeks + 2, api_key, c)
        tga = _fetch_fred_series("WTREGEN", weeks + 2, api_key, c)
        rrp = _fetch_fred_series("RRPONTSYD", weeks * 6, api_key, c)
    finally:
        if own:
            c.close()

    tga_map = {r["date"]: r["value"] for r in tga}
    rrp_dates = [r["date"] for r in rrp]
    rrp_map = {r["date"]: r["value"] for r in rrp}

    def _nearest_rrp(target_date: str) -> float | None:
        if target_date in rrp_map:
            return rrp_map[target_date]
        older = [d for d in rrp_dates if d <= target_date]
        return rrp_map[older[-1]] if older else None

    history = []
    for row in walcl:
        d = row["date"]
        tga_m = tga_map.get(d)
        rrp_b = _nearest_rrp(d)
        if tga_m is None or rrp_b is None:
            continue
        walcl_b = row["value"] / 1000.0
        tga_b = tga_m / 1000.0
        net_liq_b = walcl_b - tga_b - rrp_b
        history.append({
            "date": d,
            "walclBn": round(walcl_b, 2),
            "tgaBn": round(tga_b, 2),
            "rrpBn": round(rrp_b, 2),
            "netLiquidityBn": round(net_liq_b, 2),
        })

    latest = history[-1] if history else None
    delta_1w = round(history[-1]["netLiquidityBn"] - history[-2]["netLiquidityBn"], 2) if len(history) >= 2 else None
    delta_4w = round(history[-1]["netLiquidityBn"] - history[-5]["netLiquidityBn"], 2) if len(history) >= 5 else None
    delta_13w = round(history[-1]["netLiquidityBn"] - history[-14]["netLiquidityBn"], 2) if len(history) >= 14 else None

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "fred_direct" if api_key else "traderhub_fred",
        "units": "USD Billions (WALCL/1000 - WTREGEN/1000 - RRPONTSYD)",
        "latest": latest,
        "latestDailyRrp": rrp[-1] if rrp else None,
        "delta1wBn": delta_1w,
        "delta4wBn": delta_4w,
        "delta13wBn": delta_13w,
        "history": history[-weeks:],
    }


def _fetch_fred_stress(api_key: str | None, client: httpx.Client | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    specs = {
        "hyOasPct": ("BAMLH0A0HYM2", 25, 20),
        "realYield10yPct": ("DFII10", 25, 20),
        "financialStressIdx": ("STLFSI4", 12, 4),
        "yieldCurve10y2yPct": ("T10Y2Y", 25, 20),
    }
    own = client is None
    c = client or httpx.Client(timeout=TIMEOUT, headers=HEADERS)
    try:
        for key, (sid, lim, lb) in specs.items():
            rows = _fetch_fred_series(sid, lim, api_key, c)
            if rows:
                out[key] = {
                    "seriesId": sid,
                    "date": rows[-1]["date"],
                    "value": round(rows[-1]["value"], 4),
                    "changeLookback": _series_delta(rows, min(lb, len(rows) - 1)) if len(rows) > 1 else None,
                    "lookbackObs": min(lb, len(rows) - 1),
                }
            else:
                out[key] = None
    finally:
        if own:
            c.close()
    return out


def _fetch_market_cross_section() -> tuple[dict[str, Any], dict[str, pd.Series]]:
    tickers = {
        "vix": "^VIX",
        "vix3m": "^VIX3M",
        "dxy": "DX-Y.NYB",
        "usdjpy": "JPY=X",
        "tnx": "^TNX",
        "hyg": "HYG",
        "lqd": "LQD",
        "qqq": "QQQ",
        "spy": "SPY",
        "iwm": "IWM",
        "gld": "GLD",
        "btc": "BTC-USD",
        "ibit": "IBIT",
    }
    sym_list = list(tickers.values())
    raw = yf.download(sym_list, period="120d", interval="1d", progress=False, auto_adjust=True, threads=True, timeout=10)
    close_df = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw

    stats: dict[str, Any] = {}
    series_map: dict[str, pd.Series] = {}

    for alias, sym in tickers.items():
        if sym not in close_df.columns:
            stats[alias] = None
            continue
        s = close_df[sym].dropna()
        if s.empty:
            stats[alias] = None
            continue
        # Normalize index to YYYY-MM-DD for cross-asset alignment
        s_norm = s.copy()
        s_norm.index = pd.to_datetime(s_norm.index).strftime("%Y-%m-%d")
        s_norm = s_norm[~s_norm.index.duplicated(keep="last")]
        series_map[alias] = s_norm

        last = float(s_norm.iloc[-1])
        chg_1d = ((last / float(s_norm.iloc[-2]) - 1.0) * 100.0) if len(s_norm) >= 2 else None
        chg_5d = ((last / float(s_norm.iloc[-6]) - 1.0) * 100.0) if len(s_norm) >= 6 else None
        chg_20d = ((last / float(s_norm.iloc[-21]) - 1.0) * 100.0) if len(s_norm) >= 21 else None
        ma20 = float(s_norm.tail(20).mean()) if len(s_norm) >= 20 else None
        ma50 = float(s_norm.tail(50).mean()) if len(s_norm) >= 50 else None
        stats[alias] = {
            "symbol": sym,
            "date": str(s_norm.index[-1]),
            "close": round(last, 4),
            "chg1dPct": round(chg_1d, 2) if chg_1d is not None else None,
            "chg5dPct": round(chg_5d, 2) if chg_5d is not None else None,
            "chg20dPct": round(chg_20d, 2) if chg_20d is not None else None,
            "vsMa20Pct": round((last / ma20 - 1.0) * 100.0, 2) if ma20 else None,
            "vsMa50Pct": round((last / ma50 - 1.0) * 100.0, 2) if ma50 else None,
        }

    # Derived structural ratios
    derived: dict[str, Any] = {}
    if stats.get("vix") and stats.get("vix3m") and stats["vix3m"]["close"]:
        ratio = stats["vix"]["close"] / stats["vix3m"]["close"]
        derived["vixTermRatio"] = round(ratio, 4)
        derived["vixBackwardation"] = ratio > 1.0

    if "hyg" in series_map and "lqd" in series_map:
        aligned = pd.concat([series_map["hyg"], series_map["lqd"]], axis=1, join="inner")
        aligned.columns = ["hyg", "lqd"]
        if len(aligned) >= 21:
            r_series = aligned["hyg"] / aligned["lqd"]
            cur = float(r_series.iloc[-1])
            derived["hygLqdRatio"] = round(cur, 4)
            derived["hygLqdChg5dPct"] = round((cur / float(r_series.iloc[-6]) - 1.0) * 100.0, 2)
            derived["hygLqdChg20dPct"] = round((cur / float(r_series.iloc[-21]) - 1.0) * 100.0, 2)

    if "qqq" in series_map and "iwm" in series_map:
        aligned = pd.concat([series_map["qqq"], series_map["iwm"]], axis=1, join="inner")
        aligned.columns = ["qqq", "iwm"]
        if len(aligned) >= 21:
            r_series = aligned["qqq"] / aligned["iwm"]
            cur = float(r_series.iloc[-1])
            derived["qqqIwmChg20dPct"] = round((cur / float(r_series.iloc[-21]) - 1.0) * 100.0, 2)

    return {"assets": stats, "derived": derived}, series_map


def _rolling_corr(a: pd.Series | None, b: pd.Series | None, window: int) -> float | None:
    if a is None or b is None:
        return None
    df = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(df) < window + 1:
        return None
    rets = df.apply(lambda col: col.map(math.log)).diff().dropna().tail(window)
    if len(rets) < max(10, window // 2):
        return None
    c = float(rets.iloc[:, 0].corr(rets.iloc[:, 1]))
    return None if (math.isnan(c) or math.isinf(c)) else round(c, 3)


def _classify_regime(
    liquidity: dict[str, Any],
    stress: dict[str, Any],
    market: dict[str, Any],
    corrs: dict[str, Any],
) -> dict[str, Any]:
    drivers: list[str] = []
    risk_score = 0  # positive = risk-on, negative = risk-off/stress

    # 1. Liquidity regime
    d4w = liquidity.get("delta4wBn")
    if d4w is None:
        liq_regime = "UNKNOWN"
    elif d4w >= 50.0:
        liq_regime = "EXPANDING"
        risk_score += 2
        drivers.append(f"Fed Net Liquidity 4w +{d4w:.1f}B (expanding)")
    elif d4w <= -50.0:
        liq_regime = "SQUEEZE"
        risk_score -= 2
        drivers.append(f"Fed Net Liquidity 4w {d4w:.1f}B (contracting)")
    else:
        liq_regime = "NEUTRAL"
        drivers.append(f"Fed Net Liquidity 4w {d4w:+.1f}B (neutral)")

    # 2. Volatility regime
    vix = (market["assets"].get("vix") or {}).get("close")
    vix_ratio = market["derived"].get("vixTermRatio")
    if vix_ratio is not None and vix_ratio > 1.0:
        vol_regime = "BACKWARDATION_STRESS"
        risk_score -= 3
        drivers.append(f"VIX/VIX3M={vix_ratio:.3f} (>1.0 backwardation stress, VIX={vix})")
    elif vix is not None and vix >= 22.0:
        vol_regime = "ELEVATED"
        risk_score -= 1
        drivers.append(f"VIX={vix:.2f} (elevated, term ratio={vix_ratio})")
    elif vix is not None:
        vol_regime = "CALM"
        risk_score += 1
        drivers.append(f"VIX={vix:.2f} (contango, term ratio={vix_ratio})")
    else:
        vol_regime = "UNKNOWN"

    # 3. Credit regime
    hy_oas = (stress.get("hyOasPct") or {}).get("value")
    hy_chg = (stress.get("hyOasPct") or {}).get("changeLookback")
    hyg_lqd_20d = market["derived"].get("hygLqdChg20dPct")
    if (hy_oas is not None and hy_oas >= 4.5) or (hy_chg is not None and hy_chg >= 0.6):
        credit_regime = "STRESSED"
        risk_score -= 2
        drivers.append(f"HY OAS={hy_oas}% (20d {hy_chg:+.2f}pp, credit stress)")
    elif (hy_chg is not None and hy_chg >= 0.25) or (hyg_lqd_20d is not None and hyg_lqd_20d <= -1.0):
        credit_regime = "WIDENING"
        risk_score -= 1
        drivers.append(f"HY OAS={hy_oas}% (widening, HYG/LQD 20d {hyg_lqd_20d}%)")
    else:
        credit_regime = "TIGHT"
        risk_score += 1
        if hy_oas is not None:
            drivers.append(f"HY OAS={hy_oas}% (contained)")

    # 4. Yen carry unwind watch
    jpy_5d = (market["assets"].get("usdjpy") or {}).get("chg5dPct")
    jpy_20d = (market["assets"].get("usdjpy") or {}).get("chg20dPct")
    if (jpy_5d is not None and jpy_5d <= -2.5) or (jpy_20d is not None and jpy_20d <= -4.5):
        carry_regime = "CARRY_UNWIND_ALERT"
        risk_score -= 2
        drivers.append(f"USDJPY 5d={jpy_5d}% / 20d={jpy_20d}% (yen carry unwind risk)")
    elif (jpy_5d is not None and jpy_5d <= -1.2) or (jpy_20d is not None and jpy_20d <= -2.5):
        carry_regime = "YEN_STRENGTHENING_WATCH"
        risk_score -= 1
        drivers.append(f"USDJPY 5d={jpy_5d}% / 20d={jpy_20d}% (yen strengthening watch)")
    else:
        carry_regime = "STABLE"

    # 5. BTC correlation regime
    c_qqq = corrs.get("btcVsQqq30d")
    c_gld = corrs.get("btcVsGld30d")
    if c_qqq is not None and c_qqq >= 0.45:
        btc_beta = "HIGH_BETA_TECH"
    elif c_gld is not None and c_gld >= 0.4 and (c_qqq is None or c_gld > c_qqq + 0.15):
        btc_beta = "GOLD_HEDGE"
    else:
        btc_beta = "DECOUPLED"

    # Overall composite label
    if vol_regime == "BACKWARDATION_STRESS" or risk_score <= -4:
        overall = "RISK_OFF_STRESS"
    elif carry_regime == "CARRY_UNWIND_ALERT":
        overall = "CARRY_UNWIND_RISK"
    elif liq_regime == "SQUEEZE" and risk_score < 0:
        overall = "LIQUIDITY_SQUEEZE"
    elif risk_score >= 2:
        overall = "RISK_ON"
    else:
        overall = "CAUTIOUS_MIXED"

    return {
        "overallRegime": overall,
        "riskScore": risk_score,
        "liquidityRegime": liq_regime,
        "volRegime": vol_regime,
        "creditRegime": credit_regime,
        "carryRegime": carry_regime,
        "btcBetaRegime": btc_beta,
        "drivers": drivers,
    }


def cmd_snapshot() -> dict[str, Any]:
    api_key = _discover_fred_key()
    with httpx.Client(timeout=TIMEOUT, headers=HEADERS) as client:
        liquidity = compute_fed_liquidity(weeks=16, client=client)
        stress = _fetch_fred_stress(api_key, client=client)
    market, series_map = _fetch_market_cross_section()

    corrs = {
        "btcVsQqq30d": _rolling_corr(series_map.get("btc"), series_map.get("qqq"), 30),
        "btcVsQqq60d": _rolling_corr(series_map.get("btc"), series_map.get("qqq"), 60),
        "btcVsGld30d": _rolling_corr(series_map.get("btc"), series_map.get("gld"), 30),
        "btcVsDxy30d": _rolling_corr(series_map.get("btc"), series_map.get("dxy"), 30),
        "btcVsUsdjpy30d": _rolling_corr(series_map.get("btc"), series_map.get("usdjpy"), 30),
    }
    regime = _classify_regime(liquidity, stress, market, corrs)

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "regime": regime,
        "fedLiquidity": {k: v for k, v in liquidity.items() if k != "history"},
        "fredStress": stress,
        "market": market,
        "correlations": corrs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-Asset Macro, Liquidity & Regime Radar")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("snapshot", help="Full cross-asset macro, liquidity, vol structure & regime snapshot")

    p_liq = sub.add_parser("liquidity", help="Fed Net Liquidity weekly history")
    p_liq.add_argument("--weeks", type=int, default=16)

    args = parser.parse_args()
    if args.cmd == "liquidity":
        data = compute_fed_liquidity(weeks=args.weeks)
    else:
        data = cmd_snapshot()
    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
