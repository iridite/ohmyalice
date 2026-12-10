# /// script
# requires-python = ">=3.10"
# dependencies = ["yfinance>=0.2.54"]
# ///
"""
US Equity / ETF Options Chain, Black-Scholes Greeks, Analytics & OHLCV Datafeed (yfinance).

Supports two invocation modes:
1. OpenAlice Stdio JSON v1 (when invoked with no CLI args and JSON on stdin):
   - getConfig
   - getBars
   - getQuotes
   - getOptionChain (enriched with Black-Scholes Greeks & fallback IV solve)
2. Direct CLI mode for immediate shell / agent use:
   uv run --script datafeeds/us_options.py chain --symbol NVDA [--expiration YYYY-MM-DD] [--type all|call|put] [--near-atm 10]
   uv run --script datafeeds/us_options.py summary --symbol NVDA [--expirations 4] [--rate 0.04]
   uv run --script datafeeds/us_options.py bars --symbol NVDA [--resolution 1D] [--limit 60]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import yfinance as yf


RESOLUTION_TO_YF: dict[str, tuple[str, str]] = {
    "1": ("1m", "7d"),
    "5": ("5m", "60d"),
    "15": ("15m", "60d"),
    "30": ("30m", "60d"),
    "60": ("60m", "730d"),
    "240": ("60m", "730d"),
    "1D": ("1d", "max"),
    "1W": ("1wk", "max"),
}


def _clean_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _clean_int(val: Any) -> int | None:
    f = _clean_float(val)
    return int(round(f)) if f is not None else None


# ---------------- Pure-Python Black-Scholes Pricing, IV Solver & Greeks ----------------

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _bs_price(S: float, K: float, T: float, r: float, sigma: float, opt_type: str) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return max(0.0, S - K) if opt_type == "call" else max(0.0, K - S)
    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    if opt_type == "call":
        return S * _norm_cdf(d1) - K * math.exp(-r * T) * _norm_cdf(d2)
    return K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def _solve_iv(price: float, S: float, K: float, T: float, r: float, opt_type: str) -> float | None:
    if price <= 0 or S <= 0 or K <= 0 or T <= 0:
        return None
    disc_k = K * math.exp(-r * T)
    intrinsic = max(0.0, S - disc_k) if opt_type == "call" else max(0.0, disc_k - S)
    if price <= intrinsic + 1e-6:
        return None
    lo, hi = 1e-4, 5.0
    if _bs_price(S, K, T, r, hi, opt_type) < price:
        return None
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        val = _bs_price(S, K, T, r, mid, opt_type)
        if abs(val - price) < 1e-5:
            return mid
        if val < price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _bs_greeks(S: float, K: float, T: float, r: float, sigma: float, opt_type: str) -> dict[str, float | None]:
    if S <= 0 or K <= 0 or T <= 0 or sigma <= 0:
        return {"delta": None, "gamma": None, "theta": None, "vega": None, "rho": None}
    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    pdf_d1 = _norm_pdf(d1)
    disc_k = K * math.exp(-r * T)

    gamma = pdf_d1 / (S * sigma * sqrt_t)
    vega = (S * pdf_d1 * sqrt_t) / 100.0  # per 1% IV change
    if opt_type == "call":
        delta = _norm_cdf(d1)
        theta = (-(S * pdf_d1 * sigma) / (2.0 * sqrt_t) - r * disc_k * _norm_cdf(d2)) / 365.0
        rho = (K * T * math.exp(-r * T) * _norm_cdf(d2)) / 100.0
    else:
        delta = _norm_cdf(d1) - 1.0
        theta = (-(S * pdf_d1 * sigma) / (2.0 * sqrt_t) + r * disc_k * _norm_cdf(-d2)) / 365.0
        rho = (-K * T * math.exp(-r * T) * _norm_cdf(-d2)) / 100.0
    return {
        "delta": round(delta, 4),
        "gamma": round(gamma, 5),
        "theta": round(theta, 4),
        "vega": round(vega, 4),
        "rho": round(rho, 4),
    }


def _time_to_expiry_years(expiration_str: str) -> tuple[float, float]:
    # US equity options expire at 16:00 America/New_York (~21:00 UTC)
    exp_dt = datetime.strptime(expiration_str, "%Y-%m-%d").replace(hour=21, minute=0, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    dte = max((exp_dt - now).total_seconds() / 86400.0, 0.05)
    return dte, dte / 365.0


def _get_underlying_price(ticker: yf.Ticker) -> tuple[float | None, str | None]:
    price: float | None = None
    currency: str | None = None
    try:
        fi = ticker.fast_info
        price = _clean_float(getattr(fi, "last_price", None) or getattr(fi, "previous_close", None))
        currency = getattr(fi, "currency", None)
    except Exception:
        pass
    if price is None:
        try:
            hist = ticker.history(period="5d", interval="1d")
            if not hist.empty:
                price = _clean_float(hist["Close"].iloc[-1])
        except Exception:
            pass
    return price, currency


def handle_get_config() -> dict[str, Any]:
    return {
        "supported_resolutions": ["5", "15", "30", "60", "1D", "1W"],
        "supports_search": False,
        "supports_quotes": True,
        "supports_depth": False,
        "supports_options": True,
    }


def handle_get_bars(params: dict[str, Any]) -> dict[str, Any]:
    symbol = str(params.get("symbol", "")).strip()
    if not symbol:
        raise ValueError("symbol is required")
    resolution = str(params.get("resolution", "1D"))
    interval, default_period = RESOLUTION_TO_YF.get(resolution, ("1d", "1y"))
    from_sec = params.get("from")
    to_sec = params.get("to")
    count_back = int(params.get("countBack") or 0)

    ticker = yf.Ticker(symbol)
    if from_sec is not None and to_sec is not None and int(to_sec) > int(from_sec):
        start_dt = datetime.fromtimestamp(int(from_sec), tz=timezone.utc)
        end_dt = datetime.fromtimestamp(int(to_sec), tz=timezone.utc)
        df = ticker.history(start=start_dt, end=end_dt, interval=interval, auto_adjust=True)
    else:
        period = "1y" if interval in ("1d", "1wk") else default_period
        df = ticker.history(period=period, interval=interval, auto_adjust=True)

    if df is None or df.empty:
        return {"bars": [], "noData": True}

    seen: dict[int, dict[str, Any]] = {}
    for ts, row in df.iterrows():
        o = _clean_float(row.get("Open"))
        h = _clean_float(row.get("High"))
        l = _clean_float(row.get("Low"))
        c = _clean_float(row.get("Close"))
        if None in (o, h, l, c):
            continue
        assert o is not None and h is not None and l is not None and c is not None
        high = max(o, h, l, c)
        low = min(o, h, l, c)
        vol = _clean_float(row.get("Volume"))
        vol = max(0.0, vol) if vol is not None else 0.0
        dt = ts.to_pydatetime()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        t_ms = int(dt.timestamp() * 1000)
        seen[t_ms] = {
            "time": t_ms,
            "open": o,
            "high": high,
            "low": low,
            "close": c,
            "volume": vol,
            "date": dt.astimezone(timezone.utc).strftime("%Y-%m-%d"),
        }

    bars = [seen[k] for k in sorted(seen.keys())]
    if count_back > 0 and len(bars) > count_back:
        bars = bars[-count_back:]
    return {"bars": bars, "noData": len(bars) == 0}


def handle_get_quotes(params: dict[str, Any]) -> list[dict[str, Any]]:
    symbols = params.get("symbols") or []
    out: list[dict[str, Any]] = []
    for sym in symbols:
        s = str(sym).strip()
        try:
            t = yf.Ticker(s)
            fi = t.fast_info
            lp = _clean_float(getattr(fi, "last_price", None))
            pc = _clean_float(getattr(fi, "previous_close", None))
            ch = (lp - pc) if (lp is not None and pc is not None) else None
            chp = ((ch / pc) * 100.0) if (ch is not None and pc) else None
            out.append({
                "s": "ok",
                "n": s,
                "v": {
                    "lp": lp,
                    "prev_close_price": pc,
                    "ch": ch,
                    "chp": chp,
                    "open_price": _clean_float(getattr(fi, "open", None)),
                    "high_price": _clean_float(getattr(fi, "day_high", None)),
                    "low_price": _clean_float(getattr(fi, "day_low", None)),
                    "volume": _clean_int(getattr(fi, "last_volume", None)),
                },
            })
        except Exception as exc:
            out.append({"s": "error", "n": s, "v": {"errmsg": str(exc)}})
    return out


def _build_chain_contracts(
    chain: Any,
    symbol: str,
    selected_exp: str,
    underlying_price: float | None,
    risk_free_rate: float,
    option_type_filter: str = "all",
    near_atm: int | None = None,
) -> list[dict[str, Any]]:
    dte, T = _time_to_expiry_years(selected_exp)

    def _map_side(df: Any, opt_type: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        if df is None or df.empty:
            return rows
        for _, r in df.iterrows():
            strike = _clean_float(r.get("strike"))
            bid = _clean_float(r.get("bid"))
            ask = _clean_float(r.get("ask"))
            last = _clean_float(r.get("lastPrice"))
            mark = ((bid + ask) / 2.0) if (bid is not None and ask is not None and (bid > 0 or ask > 0)) else last
            raw_iv = _clean_float(r.get("impliedVolatility"))
            iv = raw_iv
            iv_source = "yahoo"

            # After-hours Yahoo often returns stale/dummy IV when bid=ask=0; cross-check against mark
            has_live_quote = (bid is not None and bid > 0) and (ask is not None and ask > 0)
            needs_solve = (iv is None) or (iv <= 0.005) or (not has_live_quote)
            if not needs_solve and underlying_price and strike and mark and mark > 0 and iv:
                model_px = _bs_price(underlying_price, strike, T, risk_free_rate, iv, opt_type)
                if abs(model_px - mark) / max(mark, 0.05) > 0.25:
                    needs_solve = True
            if needs_solve and underlying_price and strike and mark and mark > 0:
                solved = _solve_iv(mark, underlying_price, strike, T, risk_free_rate, opt_type)
                if solved is not None:
                    iv = round(solved, 5)
                    iv_source = "bs_solved"

            greeks = (
                _bs_greeks(underlying_price, strike, T, risk_free_rate, iv, opt_type)
                if (underlying_price and strike and iv and iv > 0.005)
                else {"delta": None, "gamma": None, "theta": None, "vega": None, "rho": None}
            )
            rows.append({
                "contractSymbol": str(r.get("contractSymbol", "")),
                "underlyingSymbol": symbol,
                "expiration": selected_exp,
                "dte": round(dte, 2),
                "strike": strike,
                "optionType": opt_type,
                "contractSize": 100,
                "bid": bid,
                "ask": ask,
                "mark": mark,
                "last": last,
                "volume": _clean_int(r.get("volume")),
                "openInterest": _clean_int(r.get("openInterest")),
                "impliedVolatility": round(iv, 5) if iv is not None else None,
                "ivSource": iv_source,
                "inTheMoney": bool(r.get("inTheMoney", False)),
                **greeks,
            })
        if near_atm and underlying_price is not None and len(rows) > near_atm:
            rows.sort(key=lambda x: abs((x["strike"] or 0.0) - underlying_price))
            rows = rows[:near_atm]
        rows.sort(key=lambda x: x["strike"] or 0.0)
        return rows

    contracts: list[dict[str, Any]] = []
    if option_type_filter in ("all", "call"):
        contracts.extend(_map_side(chain.calls, "call"))
    if option_type_filter in ("all", "put"):
        contracts.extend(_map_side(chain.puts, "put"))
    return contracts


def handle_get_option_chain(
    params: dict[str, Any],
    option_type_filter: str = "all",
    near_atm: int | None = None,
    risk_free_rate: float = 0.04,
) -> dict[str, Any]:
    symbol = str(params.get("symbol", "")).strip().upper()
    if not symbol:
        raise ValueError("symbol is required")

    ticker = yf.Ticker(symbol)
    expirations = list(ticker.options or [])
    if not expirations:
        raise ValueError(f"No option expirations found for {symbol}")

    requested_exp = params.get("expiration")
    selected_exp = str(requested_exp) if (requested_exp and str(requested_exp) in expirations) else expirations[0]
    underlying_price, currency = _get_underlying_price(ticker)
    chain = ticker.option_chain(selected_exp)
    contracts = _build_chain_contracts(
        chain, symbol, selected_exp, underlying_price, risk_free_rate, option_type_filter, near_atm
    )

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "yfinance+bs",
        "riskFreeRate": risk_free_rate,
        "underlyingSymbol": symbol,
        "underlyingPrice": underlying_price,
        "currency": currency or "USD",
        "expirations": expirations,
        "selectedExpiration": selected_exp,
        "contractCount": len(contracts),
        "contracts": contracts,
    }


def _run_uta_json(args: list[str], timeout: int = 10) -> Any:
    """Invoke alice-uta directly (inside Workspace) or via `openalice exec` (outside Workspace)."""
    for prefix in (["alice-uta"], ["openalice", "exec", "alice-uta"]):
        try:
            p = subprocess.run(prefix + args, capture_output=True, text=True, timeout=timeout)
            if p.returncode != 0:
                continue
            txt = p.stdout
            starts = [i for i in (txt.find("{"), txt.find("[")) if i != -1]
            if starts:
                return json.loads(txt[min(starts):])
        except Exception:
            continue
    return None


def _fetch_alpaca_quote_if_available(symbol: str) -> dict[str, Any] | None:
    """Optionally read live/IEX underlying quote via OpenAlice UTA Alpaca account (strictly read-only)."""
    try:
        accs = _run_uta_json(["account", "list"], timeout=8)
        if not isinstance(accs, list):
            return None
        alpaca = next((a for a in accs if str(a.get("id", "")).startswith("alpaca-")), None)
        if not alpaca:
            return None
        aid = f"{alpaca['id']}|{symbol.upper()}"
        qd = _run_uta_json(["contract", "quote", "--alice-id", aid], timeout=10)
        if not isinstance(qd, dict):
            return None
        return {
            "source": alpaca["id"],
            "last": _clean_float(qd.get("last")),
            "bid": _clean_float(qd.get("bid")),
            "ask": _clean_float(qd.get("ask")),
            "volume": _clean_int(qd.get("volume")),
            "timestamp": qd.get("timestamp"),
        }
    except Exception:
        return None


def _compute_expiration_analytics(
    contracts: list[dict[str, Any]],
    underlying_price: float | None,
    expiration: str,
) -> dict[str, Any]:
    calls = [c for c in contracts if c["optionType"] == "call"]
    puts = [c for c in contracts if c["optionType"] == "put"]
    call_oi = sum(c["openInterest"] or 0 for c in calls)
    put_oi = sum(c["openInterest"] or 0 for c in puts)
    call_vol = sum(c["volume"] or 0 for c in calls)
    put_vol = sum(c["volume"] or 0 for c in puts)
    dte, T = _time_to_expiry_years(expiration)

    # Max Pain: strike minimizing total option buyer intrinsic payout at expiration
    strikes = sorted({c["strike"] for c in contracts if c["strike"] is not None})
    max_pain_strike = None
    if strikes:
        best_pain = float("inf")
        for s in strikes:
            pain = 0.0
            for c in calls:
                if c["strike"] is not None and s > c["strike"]:
                    pain += (s - c["strike"]) * (c["openInterest"] or 0)
            for p in puts:
                if p["strike"] is not None and s < p["strike"]:
                    pain += (p["strike"] - s) * (p["openInterest"] or 0)
            if pain < best_pain:
                best_pain = pain
                max_pain_strike = s

    # Dealer GEX ($ per 1% spot move): +Call / -Put convention
    strike_net_gex: dict[float, float] = defaultdict(float)
    strike_call_gex: dict[float, float] = defaultdict(float)
    strike_put_gex: dict[float, float] = defaultdict(float)
    if underlying_price and underlying_price > 0:
        for c in contracts:
            k = c.get("strike")
            gm = c.get("gamma")
            oi = c.get("openInterest") or 0
            if k is None or gm is None or oi <= 0:
                continue
            gex = gm * oi * 100.0 * (underlying_price * underlying_price) * 0.01
            if c["optionType"] == "call":
                strike_net_gex[k] += gex
                strike_call_gex[k] += gex
            else:
                strike_net_gex[k] -= gex
                strike_put_gex[k] -= gex

    net_gex_usd = round(sum(strike_net_gex.values()), 2) if strike_net_gex else None
    call_wall = max(strike_call_gex.items(), key=lambda kv: kv[1]) if strike_call_gex else None
    put_wall = min(strike_put_gex.items(), key=lambda kv: kv[1]) if strike_put_gex else None

    # Zero-Gamma Flip strike nearest spot
    zero_gamma_flip = None
    if underlying_price and len(strike_net_gex) >= 2:
        s_sorted = sorted(strike_net_gex.keys())
        best_dist = float("inf")
        for s1, s2 in zip(s_sorted, s_sorted[1:]):
            g1, g2 = strike_net_gex[s1], strike_net_gex[s2]
            if (g1 <= 0 <= g2) or (g2 <= 0 <= g1):
                frac = abs(g1) / (abs(g1) + abs(g2)) if (abs(g1) + abs(g2)) > 0 else 0.5
                cross = s1 + frac * (s2 - s1)
                if abs(cross - underlying_price) < best_dist:
                    best_dist = abs(cross - underlying_price)
                    zero_gamma_flip = round(cross, 2)

    # 25-Delta Risk Reversal (RR25 = IV_25D_Call - IV_25D_Put, in vol points %)
    calls_d = [c for c in calls if c.get("delta") is not None and c.get("impliedVolatility") and c["impliedVolatility"] > 0.005]
    puts_d = [p for p in puts if p.get("delta") is not None and p.get("impliedVolatility") and p["impliedVolatility"] > 0.005]
    c25 = min(calls_d, key=lambda x: abs(x["delta"] - 0.25)) if calls_d else None
    p25 = min(puts_d, key=lambda x: abs(x["delta"] + 0.25)) if puts_d else None
    rr25_pct = round((c25["impliedVolatility"] - p25["impliedVolatility"]) * 100.0, 2) if (c25 and p25) else None

    # ATM IV & Straddle Expected Move
    atm_iv = None
    expected_move_usd = None
    expected_move_pct = None
    if underlying_price is not None and strikes:
        atm_strike = min(strikes, key=lambda s: abs(s - underlying_price))
        atm_c = next((c for c in calls if c["strike"] == atm_strike), None)
        atm_p = next((p for p in puts if p["strike"] == atm_strike), None)
        ivs = [
            x["impliedVolatility"]
            for x in (atm_c, atm_p)
            if x and x.get("impliedVolatility") and x["impliedVolatility"] > 0.005
        ]
        if ivs:
            atm_iv = round(sum(ivs) / len(ivs), 4)
            expected_move_usd = round(underlying_price * atm_iv * math.sqrt(T), 2)
            expected_move_pct = round(atm_iv * math.sqrt(T) * 100.0, 2)
        elif atm_c and atm_p and atm_c.get("mark") and atm_p.get("mark"):
            straddle = (atm_c["mark"] or 0.0) + (atm_p["mark"] or 0.0)
            expected_move_usd = round(straddle * 0.85, 2)
            expected_move_pct = round(expected_move_usd / underlying_price * 100.0, 2)

    return {
        "expiration": expiration,
        "dte": round(dte, 2),
        "callOpenInterest": call_oi,
        "putOpenInterest": put_oi,
        "putCallOiRatio": round(put_oi / call_oi, 3) if call_oi > 0 else None,
        "callVolume": call_vol,
        "putVolume": put_vol,
        "putCallVolumeRatio": round(put_vol / call_vol, 3) if call_vol > 0 else None,
        "maxPainStrike": max_pain_strike,
        "netGex1pctUsd": net_gex_usd,
        "gammaRegime": ("POSITIVE_GAMMA_PIN" if net_gex_usd >= 0 else "NEGATIVE_GAMMA_VOLATILE") if net_gex_usd is not None else None,
        "callGammaWall": {"strike": call_wall[0], "gex1pctUsd": round(call_wall[1], 2)} if call_wall else None,
        "putGammaWall": {"strike": put_wall[0], "gex1pctUsd": round(put_wall[1], 2)} if put_wall else None,
        "zeroGammaFlipStrike": zero_gamma_flip,
        "atmIv": atm_iv,
        "atmIvPct": round(atm_iv * 100.0, 2) if atm_iv is not None else None,
        "iv25dCallPct": round(c25["impliedVolatility"] * 100.0, 2) if c25 else None,
        "iv25dPutPct": round(p25["impliedVolatility"] * 100.0, 2) if p25 else None,
        "rr25SkewPct": rr25_pct,
        "expectedMoveUsd": expected_move_usd,
        "expectedMovePct": expected_move_pct,
    }


def handle_option_summary(
    symbol: str,
    num_expirations: int = 4,
    risk_free_rate: float = 0.04,
    with_alpaca_quote: bool = False,
) -> dict[str, Any]:
    sym = symbol.strip().upper()
    ticker = yf.Ticker(sym)
    expirations = list(ticker.options or [])
    if not expirations:
        raise ValueError(f"No option expirations found for {sym}")
    underlying_price, currency = _get_underlying_price(ticker)
    alpaca_quote = _fetch_alpaca_quote_if_available(sym) if with_alpaca_quote else None
    if alpaca_quote and alpaca_quote.get("last") and not underlying_price:
        underlying_price = alpaca_quote["last"]

    term_structure = []
    for exp in expirations[: max(1, num_expirations)]:
        chain = ticker.option_chain(exp)
        contracts = _build_chain_contracts(chain, sym, exp, underlying_price, risk_free_rate)
        term_structure.append(_compute_expiration_analytics(contracts, underlying_price, exp))

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "yfinance+bs" + ("+alpaca" if alpaca_quote else ""),
        "riskFreeRate": risk_free_rate,
        "underlyingSymbol": sym,
        "underlyingPrice": underlying_price,
        "alpacaQuote": alpaca_quote,
        "currency": currency or "USD",
        "totalExpirationsAvailable": len(expirations),
        "nearest": term_structure[0] if term_structure else None,
        "termStructure": term_structure,
    }


def run_stdio_v1() -> None:
    req = json.load(sys.stdin)
    method = req.get("method")
    params = req.get("params") or {}

    if method == "getConfig":
        print(json.dumps({"ok": True, "data": handle_get_config()}))
    elif method == "getBars":
        print(json.dumps({"ok": True, "data": handle_get_bars(params)}))
    elif method == "getQuotes":
        print(json.dumps({"ok": True, "data": handle_get_quotes(params)}))
    elif method == "getOptionChain":
        print(json.dumps({"ok": True, "data": handle_get_option_chain(params)}))
    else:
        print(json.dumps({"ok": False, "error": f"Unsupported method: {method}", "unsupported": True}))


def run_cli(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="US Equity/ETF Options Chain, Greeks & OHLCV (yfinance + BS)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chain = sub.add_parser("chain", help="Fetch US equity/ETF option chain with Black-Scholes Greeks")
    p_chain.add_argument("--symbol", required=True, help="Ticker symbol, e.g. NVDA, AAPL, SPY")
    p_chain.add_argument("--expiration", default=None, help="Expiration date YYYY-MM-DD (default: nearest)")
    p_chain.add_argument("--type", dest="opt_type", choices=["all", "call", "put"], default="all")
    p_chain.add_argument("--near-atm", type=int, default=None, help="Keep N strikes nearest ATM per side")
    p_chain.add_argument("--rate", type=float, default=0.04, help="Risk-free rate for BS Greeks (default 0.04)")

    p_sum = sub.add_parser("summary", help="Put/Call OI ratio, GEX, 25D Skew, Max Pain, Expected Move & IV term structure")
    p_sum.add_argument("--symbol", required=True)
    p_sum.add_argument("--expirations", type=int, default=4, help="Number of upcoming expirations to analyze")
    p_sum.add_argument("--rate", type=float, default=0.04)
    p_sum.add_argument("--with-alpaca-quote", action="store_true", help="Cross-check live quote via OpenAlice UTA Alpaca")

    p_bars = sub.add_parser("bars", help="Fetch OHLCV bars")
    p_bars.add_argument("--symbol", required=True)
    p_bars.add_argument("--resolution", default="1D", choices=list(RESOLUTION_TO_YF.keys()))
    p_bars.add_argument("--limit", type=int, default=60)

    args = parser.parse_args(argv)
    if args.cmd == "chain":
        data = handle_get_option_chain(
            {"symbol": args.symbol, "expiration": args.expiration},
            option_type_filter=args.opt_type,
            near_atm=args.near_atm,
            risk_free_rate=args.rate,
        )
        print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))
    elif args.cmd == "summary":
        data = handle_option_summary(args.symbol, args.expirations, args.rate, args.with_alpaca_quote)
        print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))
    elif args.cmd == "bars":
        now = int(time.time())
        data = handle_get_bars({
            "symbol": args.symbol,
            "resolution": args.resolution,
            "to": now,
            "countBack": args.limit,
        })
        print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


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
