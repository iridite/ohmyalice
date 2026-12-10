# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0"]
# ///
"""
Crypto Derivatives Positioning, Orderbook Depth, Funding Z-Score, Deribit GEX/Skew,
Stablecoin Liquidity & Sentiment (Keyless Public APIs).

Sources (all public, keyless, read-only):
- Binance Futures (fapi.binance.com): Funding, 30d Funding History, OI, Mark/Index, Depth, Global L/S Ratio
- OKX (www.okx.com): Funding, OI, Mark/Index, Depth (exact ctVal normalized)
- Bybit (api.bybit.com): Funding, OI, Mark/Index, Depth
- Hyperliquid (api.hyperliquid.xyz): 1h Funding, OI, Mark/Oracle
- Deribit (www.deribit.com): Full live option chain -> Dealer GEX, Call/Put Walls, Max Pain, 25D Skew
- DefiLlama (stablecoins.llama.fi, api.llama.fi): Stablecoin supply flows & protocol fees
- Alternative.me (api.alternative.me): Crypto Fear & Greed Index

Usage:
  uv run --script datafeeds/crypto_positioning.py perp --symbol BTC
  uv run --script datafeeds/crypto_positioning.py depth --symbol BTC
  uv run --script datafeeds/crypto_positioning.py funding-regime --symbol BTC --days 30
  uv run --script datafeeds/crypto_positioning.py deribit-gex --symbol BTC --expirations 4
  uv run --script datafeeds/crypto_positioning.py stablecoins --limit 10
  uv run --script datafeeds/crypto_positioning.py fees --limit 15
  uv run --script datafeeds/crypto_positioning.py fng --limit 7
  uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx


TIMEOUT = httpx.Timeout(15.0, connect=6.0)
HEADERS = {"User-Agent": "OpenAliceResearchDesk/1.0"}


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _basis_bps(mark: float | None, index: float | None) -> float | None:
    if mark is None or index is None or index == 0:
        return None
    return round((mark - index) / index * 10000.0, 2)


def _norm_base(symbol: str) -> str:
    return symbol.strip().upper().replace("USDT", "").replace("-SWAP", "").replace("/USDT", "")


# ---------------- Pure-Python Black-Scholes helpers (for Deribit GEX & 25D Skew) ----------------

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _bs_delta_gamma(S: float, K: float, T: float, sigma: float, opt_type: str) -> tuple[float | None, float | None]:
    if S <= 0 or K <= 0 or T <= 0 or sigma <= 0:
        return None, None
    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * sigma * sigma * T) / (sigma * sqrt_t)
    gamma = _norm_pdf(d1) / (S * sigma * sqrt_t)
    delta = _norm_cdf(d1) if opt_type == "C" else (_norm_cdf(d1) - 1.0)
    return delta, gamma


# ---------------- 4-Venue Perp Positioning ----------------

async def _fetch_binance_perp(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    sym = f"{base}USDT"
    try:
        r_prem, r_oi, r_ls = await asyncio.gather(
            client.get("https://fapi.binance.com/fapi/v1/premiumIndex", params={"symbol": sym}),
            client.get("https://fapi.binance.com/fapi/v1/openInterest", params={"symbol": sym}),
            client.get(
                "https://fapi.binance.com/futures/data/globalLongShortAccountRatio",
                params={"symbol": sym, "period": "1h", "limit": 1},
            ),
        )
        r_prem.raise_for_status()
        prem = r_prem.json()
        mark = _f(prem.get("markPrice"))
        index = _f(prem.get("indexPrice"))
        fr = _f(prem.get("lastFundingRate"))
        oi_coins = _f(r_oi.json().get("openInterest")) if r_oi.status_code == 200 else None
        oi_usd = (oi_coins * mark) if (oi_coins is not None and mark is not None) else None
        ls_data = r_ls.json() if r_ls.status_code == 200 else []
        ls_row = ls_data[-1] if isinstance(ls_data, list) and ls_data else {}
        la = _f(ls_row.get("longAccount"))
        return {
            "venue": "binance",
            "symbol": sym,
            "ok": True,
            "markPrice": mark,
            "indexPrice": index,
            "basisBps": _basis_bps(mark, index),
            "fundingIntervalHours": 8,
            "fundingRate": fr,
            "fundingAnnualPct": round(fr * 3 * 365 * 100, 3) if fr is not None else None,
            "openInterestCoins": oi_coins,
            "openInterestUsd": round(oi_usd, 2) if oi_usd is not None else None,
            "globalLongShortRatio": _f(ls_row.get("longShortRatio")),
            "longAccountPct": round(la * 100, 2) if la is not None else None,
        }
    except Exception as exc:
        return {"venue": "binance", "symbol": sym, "ok": False, "error": str(exc)}


async def _fetch_okx_perp(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    inst = f"{base}-USDT-SWAP"
    try:
        r_fr, r_oi, r_tk, r_mp, r_idx = await asyncio.gather(
            client.get("https://www.okx.com/api/v5/public/funding-rate", params={"instId": inst}),
            client.get("https://www.okx.com/api/v5/public/open-interest", params={"instType": "SWAP", "instId": inst}),
            client.get("https://www.okx.com/api/v5/market/ticker", params={"instId": inst}),
            client.get("https://www.okx.com/api/v5/public/mark-price", params={"instType": "SWAP", "instId": inst}),
            client.get("https://www.okx.com/api/v5/market/index-tickers", params={"instId": f"{base}-USDT"}),
        )
        fr_rows = r_fr.json().get("data") or []
        oi_rows = r_oi.json().get("data") or []
        tk_rows = r_tk.json().get("data") or []
        mp_rows = r_mp.json().get("data") or []
        idx_rows = r_idx.json().get("data") or []
        if not fr_rows and not oi_rows:
            raise ValueError(f"No OKX SWAP data for {inst}")
        fr_row = fr_rows[0] if fr_rows else {}
        oi_row = oi_rows[0] if oi_rows else {}
        tk_row = tk_rows[0] if tk_rows else {}

        fr = _f(fr_row.get("fundingRate"))
        mark = _f(mp_rows[0].get("markPx")) if mp_rows else _f(tk_row.get("last"))
        index = _f(idx_rows[0].get("idxPx")) if idx_rows else None
        oi_coins = _f(oi_row.get("oiCcy"))
        oi_usd = _f(oi_row.get("oiUsd"))
        if oi_usd is None and oi_coins is not None and mark is not None:
            oi_usd = oi_coins * mark

        return {
            "venue": "okx",
            "symbol": inst,
            "ok": True,
            "markPrice": mark,
            "indexPrice": index,
            "basisBps": _basis_bps(mark, index),
            "fundingIntervalHours": 8,
            "fundingRate": fr,
            "fundingAnnualPct": round(fr * 3 * 365 * 100, 3) if fr is not None else None,
            "openInterestCoins": oi_coins,
            "openInterestUsd": round(oi_usd, 2) if oi_usd is not None else None,
        }
    except Exception as exc:
        return {"venue": "okx", "symbol": inst, "ok": False, "error": str(exc)}


async def _fetch_bybit_perp(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    sym = f"{base}USDT"
    try:
        r = await client.get("https://api.bybit.com/v5/market/tickers", params={"category": "linear", "symbol": sym})
        r.raise_for_status()
        rows = (r.json().get("result") or {}).get("list") or []
        if not rows:
            raise ValueError(f"No Bybit linear ticker for {sym}")
        row = rows[0]
        mark = _f(row.get("markPrice"))
        index = _f(row.get("indexPrice"))
        fr = _f(row.get("fundingRate"))
        oi_coins = _f(row.get("openInterest"))
        oi_usd = _f(row.get("openInterestValue"))
        return {
            "venue": "bybit",
            "symbol": sym,
            "ok": True,
            "markPrice": mark,
            "indexPrice": index,
            "basisBps": _basis_bps(mark, index),
            "fundingIntervalHours": 8,
            "fundingRate": fr,
            "fundingAnnualPct": round(fr * 3 * 365 * 100, 3) if fr is not None else None,
            "openInterestCoins": oi_coins,
            "openInterestUsd": round(oi_usd, 2) if oi_usd is not None else None,
        }
    except Exception as exc:
        return {"venue": "bybit", "symbol": sym, "ok": False, "error": str(exc)}


async def _fetch_hyperliquid_perp(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    try:
        r = await client.post("https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"})
        r.raise_for_status()
        payload = r.json()
        universe = (payload[0] or {}).get("universe") or []
        ctxs = payload[1] or []
        match_idx = next((i for i, u in enumerate(universe) if str(u.get("name", "")).upper() == base), None)
        if match_idx is None or match_idx >= len(ctxs):
            raise ValueError(f"{base} not found in Hyperliquid universe")
        ctx = ctxs[match_idx]
        mark = _f(ctx.get("markPx"))
        index = _f(ctx.get("oraclePx"))
        fr_1h = _f(ctx.get("funding"))
        oi_coins = _f(ctx.get("openInterest"))
        oi_usd = (oi_coins * mark) if (oi_coins is not None and mark is not None) else None
        return {
            "venue": "hyperliquid",
            "symbol": base,
            "ok": True,
            "markPrice": mark,
            "indexPrice": index,
            "basisBps": _basis_bps(mark, index),
            "fundingIntervalHours": 1,
            "fundingRate": fr_1h,
            "fundingAnnualPct": round(fr_1h * 24 * 365 * 100, 3) if fr_1h is not None else None,
            "openInterestCoins": oi_coins,
            "openInterestUsd": round(oi_usd, 2) if oi_usd is not None else None,
            "volume24hUsd": _f(ctx.get("dayNtlVlm")),
        }
    except Exception as exc:
        return {"venue": "hyperliquid", "symbol": base, "ok": False, "error": str(exc)}


async def get_perp_positioning(symbol: str) -> dict[str, Any]:
    base = _norm_base(symbol)
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        venues = await asyncio.gather(
            _fetch_binance_perp(client, base),
            _fetch_okx_perp(client, base),
            _fetch_bybit_perp(client, base),
            _fetch_hyperliquid_perp(client, base),
        )
    ok_venues = [v for v in venues if v.get("ok")]
    total_oi = sum(v["openInterestUsd"] for v in ok_venues if v.get("openInterestUsd") is not None)
    weighted_num = sum(
        v["openInterestUsd"] * v["fundingAnnualPct"]
        for v in ok_venues
        if v.get("openInterestUsd") is not None and v.get("fundingAnnualPct") is not None
    )
    weighted_den = sum(
        v["openInterestUsd"]
        for v in ok_venues
        if v.get("openInterestUsd") is not None and v.get("fundingAnnualPct") is not None
    )
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "symbol": base,
        "summary": {
            "venuesOk": len(ok_venues),
            "venuesTotal": len(venues),
            "totalOpenInterestUsd": round(total_oi, 2),
            "oiWeightedFundingAnnualPct": round(weighted_num / weighted_den, 3) if weighted_den > 0 else None,
        },
        "venues": venues,
    }


# ---------------- 3-Venue Orderbook Depth Imbalance & Liquidity Walls ----------------

def _analyze_book(venue: str, bids: list[tuple[float, float]], asks: list[tuple[float, float]]) -> dict[str, Any]:
    if not bids or not asks:
        return {"venue": venue, "ok": False, "error": "empty book"}
    best_bid = bids[0][0]
    best_ask = asks[0][0]
    mid = (best_bid + best_ask) / 2.0
    spread_bps = round((best_ask - best_bid) / mid * 10000.0, 2) if mid > 0 else None

    bands: dict[str, Any] = {}
    for pct in (0.5, 1.0, 2.0):
        lo = mid * (1.0 - pct / 100.0)
        hi = mid * (1.0 + pct / 100.0)
        b_usd = sum(px * qty for px, qty in bids if px >= lo)
        a_usd = sum(px * qty for px, qty in asks if px <= hi)
        imb = (b_usd - a_usd) / (b_usd + a_usd) if (b_usd + a_usd) > 0 else 0.0
        bands[f"band_{pct}pct"] = {
            "bidUsd": round(b_usd, 2),
            "askUsd": round(a_usd, 2),
            "imbalance": round(imb, 4),
        }

    # Largest individual walls within +/-2%
    bid_2 = [(px, px * qty) for px, qty in bids if px >= mid * 0.98]
    ask_2 = [(px, px * qty) for px, qty in asks if px <= mid * 1.02]
    max_bid_wall = max(bid_2, key=lambda x: x[1]) if bid_2 else None
    max_ask_wall = max(ask_2, key=lambda x: x[1]) if ask_2 else None

    bid_span_pct = round((mid - bids[-1][0]) / mid * 100.0, 3) if mid > 0 else None
    ask_span_pct = round((asks[-1][0] - mid) / mid * 100.0, 3) if mid > 0 else None

    return {
        "venue": venue,
        "ok": True,
        "midPrice": round(mid, 4),
        "spreadBps": spread_bps,
        "levels": {"bids": len(bids), "asks": len(asks)},
        "bookSpanPct": {"bid": bid_span_pct, "ask": ask_span_pct},
        "bands": bands,
        "topBidWall2pct": {"price": max_bid_wall[0], "usd": round(max_bid_wall[1], 2)} if max_bid_wall else None,
        "topAskWall2pct": {"price": max_ask_wall[0], "usd": round(max_ask_wall[1], 2)} if max_ask_wall else None,
    }


async def _fetch_binance_depth(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    try:
        r = await client.get("https://fapi.binance.com/fapi/v1/depth", params={"symbol": f"{base}USDT", "limit": 500})
        r.raise_for_status()
        d = r.json()
        bids = [(float(p), float(q)) for p, q in d.get("bids") or []]
        asks = [(float(p), float(q)) for p, q in d.get("asks") or []]
        return _analyze_book("binance", bids, asks)
    except Exception as exc:
        return {"venue": "binance", "ok": False, "error": str(exc)}


async def _fetch_okx_depth(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    inst = f"{base}-USDT-SWAP"
    try:
        r_inst, r_bk = await asyncio.gather(
            client.get("https://www.okx.com/api/v5/public/instruments", params={"instType": "SWAP", "instId": inst}),
            client.get("https://www.okx.com/api/v5/market/books", params={"instId": inst, "sz": "200"}),
        )
        inst_rows = r_inst.json().get("data") or []
        ct_val = _f(inst_rows[0].get("ctVal")) if inst_rows else 1.0
        ct_val = ct_val if (ct_val and ct_val > 0) else 1.0
        bk_rows = r_bk.json().get("data") or []
        if not bk_rows:
            raise ValueError(f"No OKX depth for {inst}")
        bk = bk_rows[0]
        bids = [(float(row[0]), float(row[1]) * ct_val) for row in bk.get("bids") or []]
        asks = [(float(row[0]), float(row[1]) * ct_val) for row in bk.get("asks") or []]
        res = _analyze_book("okx", bids, asks)
        res["ctVal"] = ct_val
        return res
    except Exception as exc:
        return {"venue": "okx", "ok": False, "error": str(exc)}


async def _fetch_bybit_depth(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    try:
        r = await client.get(
            "https://api.bybit.com/v5/market/orderbook",
            params={"category": "linear", "symbol": f"{base}USDT", "limit": 200},
        )
        r.raise_for_status()
        res = r.json().get("result") or {}
        bids = [(float(p), float(q)) for p, q in res.get("b") or []]
        asks = [(float(p), float(q)) for p, q in res.get("a") or []]
        return _analyze_book("bybit", bids, asks)
    except Exception as exc:
        return {"venue": "bybit", "ok": False, "error": str(exc)}


async def get_orderbook_depth(symbol: str) -> dict[str, Any]:
    base = _norm_base(symbol)
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        venues = await asyncio.gather(
            _fetch_binance_depth(client, base),
            _fetch_okx_depth(client, base),
            _fetch_bybit_depth(client, base),
        )
    ok_v = [v for v in venues if v.get("ok")]
    agg: dict[str, Any] = {}
    for band in ("band_0.5pct", "band_1.0pct", "band_2.0pct"):
        b_tot = sum(v["bands"][band]["bidUsd"] for v in ok_v)
        a_tot = sum(v["bands"][band]["askUsd"] for v in ok_v)
        imb = (b_tot - a_tot) / (b_tot + a_tot) if (b_tot + a_tot) > 0 else 0.0
        agg[band] = {
            "bidUsd": round(b_tot, 2),
            "askUsd": round(a_tot, 2),
            "imbalance": round(imb, 4),
        }
    imb_1 = agg["band_1.0pct"]["imbalance"]
    bias = "BID_HEAVY_SUPPORT" if imb_1 >= 0.15 else ("ASK_HEAVY_RESISTANCE" if imb_1 <= -0.15 else "BALANCED")
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "symbol": base,
        "aggregate": {
            "venuesOk": len(ok_v),
            "bias1pct": bias,
            **agg,
        },
        "venues": venues,
    }


# ---------------- 30-Day Funding Rate Z-Score & Percentile ----------------

async def get_funding_regime(symbol: str, days: int = 30) -> dict[str, Any]:
    base = _norm_base(symbol)
    limit = min(max(days * 3, 9), 300)
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        r = await client.get(
            "https://fapi.binance.com/fapi/v1/fundingRate",
            params={"symbol": f"{base}USDT", "limit": limit},
        )
        r.raise_for_status()
        rows = r.json()
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"No Binance funding history for {base}USDT")

    ann_rates = [float(x["fundingRate"]) * 3 * 365 * 100.0 for x in rows]
    latest = ann_rates[-1]
    mean = sum(ann_rates) / len(ann_rates)
    var = sum((x - mean) ** 2 for x in ann_rates) / max(len(ann_rates), 1)
    std = math.sqrt(var)
    z = ((latest - mean) / std) if std > 1e-9 else 0.0
    pct_rank = sum(1 for x in ann_rates if x <= latest) / len(ann_rates) * 100.0
    neg_pct = sum(1 for x in ann_rates if x < 0) / len(ann_rates) * 100.0

    if z <= -1.5 or pct_rank <= 10.0 or latest <= -10.0:
        state = "CROWDED_SHORT_SQUEEZE_WATCH"
    elif z >= 1.5 or pct_rank >= 90.0 or latest >= 30.0:
        state = "CROWDED_LONG_OVERHEATED"
    else:
        state = "NEUTRAL"

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "binance-futures/fundingRate",
        "symbol": base,
        "windowPeriods": len(ann_rates),
        "windowDaysApprox": round(len(ann_rates) / 3.0, 1),
        "latestAnnualPct": round(latest, 3),
        "meanAnnualPct": round(mean, 3),
        "stdAnnualPct": round(std, 3),
        "minAnnualPct": round(min(ann_rates), 3),
        "maxAnnualPct": round(max(ann_rates), 3),
        "zScore": round(z, 3),
        "percentile": round(pct_rank, 1),
        "negativePeriodsPct": round(neg_pct, 1),
        "regime": state,
    }


# ---------------- Deribit Options GEX, Gamma Walls, Max Pain & 25D Skew ----------------

_DERIBIT_OPT_RE = re.compile(r"^([A-Z]+)-(\d{1,2}[A-Z]{3}\d{2})-(\d+(?:\.\d+)?)-([CP])$")


def _parse_deribit_expiry(exp_str: str) -> datetime | None:
    try:
        # Deribit options expire at 08:00 UTC
        return datetime.strptime(exp_str, "%d%b%y").replace(hour=8, minute=0, tzinfo=timezone.utc)
    except ValueError:
        return None


async def get_deribit_gex(symbol: str = "BTC", num_expirations: int = 4) -> dict[str, Any]:
    currency = _norm_base(symbol)
    if currency not in ("BTC", "ETH"):
        raise ValueError("Deribit full option chain supports BTC and ETH")

    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        r = await client.get(
            "https://www.deribit.com/api/v2/public/get_book_summary_by_currency",
            params={"currency": currency, "kind": "option"},
        )
        r.raise_for_status()
        items = r.json().get("result") or []

    now = datetime.now(timezone.utc)
    by_exp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    spot_candidates: list[float] = []

    for it in items:
        name = str(it.get("instrument_name") or "")
        m = _DERIBIT_OPT_RE.match(name)
        if not m:
            continue
        _, exp_raw, strike_s, right = m.groups()
        exp_dt = _parse_deribit_expiry(exp_raw)
        if not exp_dt:
            continue
        dte = (exp_dt - now).total_seconds() / 86400.0
        if dte <= 0.02:
            continue
        S = _f(it.get("underlying_price")) or _f(it.get("estimated_delivery_price"))
        K = _f(strike_s)
        oi = _f(it.get("open_interest")) or 0.0
        iv_pct = _f(it.get("mark_iv"))
        if not S or not K or oi <= 0:
            continue
        spot_candidates.append(S)
        sigma = (iv_pct / 100.0) if (iv_pct and iv_pct > 0) else 0.0
        T = dte / 365.0
        delta, gamma = _bs_delta_gamma(S, K, T, sigma, right) if sigma > 0 else (None, None)
        # Dealer GEX ($ per 1% spot move): +Call / -Put convention
        gex_1pct = (gamma * oi * (S * S) * 0.01) if gamma is not None else 0.0
        if right == "P":
            gex_1pct = -gex_1pct

        exp_iso = exp_dt.strftime("%Y-%m-%d")
        by_exp[exp_iso].append({
            "instrument": name,
            "expiration": exp_iso,
            "dte": dte,
            "strike": K,
            "right": right,
            "spot": S,
            "oi": oi,
            "ivPct": iv_pct,
            "delta": delta,
            "gamma": gamma,
            "gex1pctUsd": gex_1pct,
        })

    if not by_exp:
        raise ValueError(f"No active Deribit options parsed for {currency}")

    spot_ref = sorted(spot_candidates)[len(spot_candidates) // 2]

    # Aggregate net GEX by strike across ALL active expirations
    strike_net_gex: dict[float, float] = defaultdict(float)
    strike_call_gex: dict[float, float] = defaultdict(float)
    strike_put_gex: dict[float, float] = defaultdict(float)
    total_call_oi = 0.0
    total_put_oi = 0.0

    for rows in by_exp.values():
        for row in rows:
            k = row["strike"]
            g = row["gex1pctUsd"]
            strike_net_gex[k] += g
            if row["right"] == "C":
                strike_call_gex[k] += g
                total_call_oi += row["oi"]
            else:
                strike_put_gex[k] += g  # negative
                total_put_oi += row["oi"]

    total_net_gex = sum(strike_net_gex.values())
    call_wall = max(strike_call_gex.items(), key=lambda kv: kv[1]) if strike_call_gex else None
    put_wall = min(strike_put_gex.items(), key=lambda kv: kv[1]) if strike_put_gex else None

    # Find zero-gamma flip level nearest current spot
    sorted_strikes = sorted(strike_net_gex.keys())
    zero_gamma_level = None
    best_dist = float("inf")
    for s1, s2 in zip(sorted_strikes, sorted_strikes[1:]):
        g1, g2 = strike_net_gex[s1], strike_net_gex[s2]
        if (g1 <= 0 <= g2) or (g2 <= 0 <= g1):
            frac = abs(g1) / (abs(g1) + abs(g2)) if (abs(g1) + abs(g2)) > 0 else 0.5
            cross = s1 + frac * (s2 - s1)
            if abs(cross - spot_ref) < best_dist:
                best_dist = abs(cross - spot_ref)
                zero_gamma_level = round(cross, 2)

    # Per-expiration breakdown (top N nearest expirations with material OI)
    exp_summaries = []
    for exp_iso in sorted(by_exp.keys()):
        rows = by_exp[exp_iso]
        c_oi = sum(r["oi"] for r in rows if r["right"] == "C")
        p_oi = sum(r["oi"] for r in rows if r["right"] == "P")
        if (c_oi + p_oi) < 50:
            continue
        net_gex = sum(r["gex1pctUsd"] for r in rows)
        dte = rows[0]["dte"]

        # Max pain for this expiry
        strikes = sorted({r["strike"] for r in rows})
        max_pain = None
        best_pain = float("inf")
        for s in strikes:
            pain = 0.0
            for r in rows:
                if r["right"] == "C" and s > r["strike"]:
                    pain += (s - r["strike"]) * r["oi"]
                elif r["right"] == "P" and s < r["strike"]:
                    pain += (r["strike"] - s) * r["oi"]
            if pain < best_pain:
                best_pain = pain
                max_pain = s

        # ATM IV & 25-Delta Risk Reversal (RR25 = IV_25D_Call - IV_25D_Put)
        calls_d = [r for r in rows if r["right"] == "C" and r["delta"] is not None and r["ivPct"]]
        puts_d = [r for r in rows if r["right"] == "P" and r["delta"] is not None and r["ivPct"]]
        c25 = min(calls_d, key=lambda r: abs(r["delta"] - 0.25)) if calls_d else None
        p25 = min(puts_d, key=lambda r: abs(r["delta"] + 0.25)) if puts_d else None
        atm_c = min(calls_d, key=lambda r: abs(r["delta"] - 0.50)) if calls_d else None
        rr25 = round(c25["ivPct"] - p25["ivPct"], 2) if (c25 and p25) else None

        exp_summaries.append({
            "expiration": exp_iso,
            "dte": round(dte, 2),
            "callOiCoins": round(c_oi, 2),
            "putOiCoins": round(p_oi, 2),
            "putCallOiRatio": round(p_oi / c_oi, 3) if c_oi > 0 else None,
            "netGex1pctUsd": round(net_gex, 2),
            "maxPainStrike": max_pain,
            "atmIvPct": round(atm_c["ivPct"], 2) if atm_c else None,
            "iv25dCallPct": round(c25["ivPct"], 2) if c25 else None,
            "iv25dPutPct": round(p25["ivPct"], 2) if p25 else None,
            "rr25SkewPct": rr25,
        })
        if len(exp_summaries) >= num_expirations:
            break

    return {
        "asOf": now.isoformat(),
        "source": "deribit/public-options+bs",
        "currency": currency,
        "spotRef": round(spot_ref, 2),
        "convention": "Dealer GEX per 1% spot move (+Call / -Put); RR25 = IV(25D Call) - IV(25D Put)",
        "aggregate": {
            "totalContractsParsed": sum(len(v) for v in by_exp.values()),
            "totalCallOiCoins": round(total_call_oi, 2),
            "totalPutOiCoins": round(total_put_oi, 2),
            "putCallOiRatio": round(total_put_oi / total_call_oi, 3) if total_call_oi > 0 else None,
            "totalNetGex1pctUsd": round(total_net_gex, 2),
            "gammaRegime": "POSITIVE_GAMMA_PIN" if total_net_gex >= 0 else "NEGATIVE_GAMMA_VOLATILE",
            "callGammaWall": {"strike": call_wall[0], "gex1pctUsd": round(call_wall[1], 2)} if call_wall else None,
            "putGammaWall": {"strike": put_wall[0], "gex1pctUsd": round(put_wall[1], 2)} if put_wall else None,
            "zeroGammaFlipStrike": zero_gamma_level,
        },
        "expirations": exp_summaries,
    }


# ---------------- Stablecoins, Protocol Fees & Fear & Greed ----------------

async def get_stablecoins(limit: int = 10) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        r = await client.get("https://stablecoins.llama.fi/stablecoins", params={"includePrices": "false"})
        r.raise_for_status()
        assets = r.json().get("peggedAssets") or []

    rows = []
    tot_now = tot_1d = tot_7d = tot_30d = 0.0
    for a in assets:
        cur = _f((a.get("circulating") or {}).get("peggedUSD")) or 0.0
        d1 = _f((a.get("circulatingPrevDay") or {}).get("peggedUSD")) or cur
        d7 = _f((a.get("circulatingPrevWeek") or {}).get("peggedUSD")) or cur
        d30 = _f((a.get("circulatingPrevMonth") or {}).get("peggedUSD")) or cur
        if cur <= 0:
            continue
        tot_now += cur
        tot_1d += d1
        tot_7d += d7
        tot_30d += d30
        rows.append({
            "symbol": a.get("symbol"),
            "name": a.get("name"),
            "pegMechanism": a.get("pegMechanism"),
            "circulatingUsd": round(cur, 2),
            "change1dUsd": round(cur - d1, 2),
            "change7dUsd": round(cur - d7, 2),
            "change7dPct": round((cur - d7) / d7 * 100, 3) if d7 > 0 else None,
            "change30dUsd": round(cur - d30, 2),
            "change30dPct": round((cur - d30) / d30 * 100, 3) if d30 > 0 else None,
        })
    rows.sort(key=lambda x: x["circulatingUsd"], reverse=True)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "defillama/stablecoins",
        "total": {
            "circulatingUsd": round(tot_now, 2),
            "change1dUsd": round(tot_now - tot_1d, 2),
            "change1dPct": round((tot_now - tot_1d) / tot_1d * 100, 3) if tot_1d > 0 else None,
            "change7dUsd": round(tot_now - tot_7d, 2),
            "change7dPct": round((tot_now - tot_7d) / tot_7d * 100, 3) if tot_7d > 0 else None,
            "change30dUsd": round(tot_now - tot_30d, 2),
            "change30dPct": round((tot_now - tot_30d) / tot_30d * 100, 3) if tot_30d > 0 else None,
        },
        "top": rows[:limit],
    }


async def get_protocol_fees(limit: int = 15) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        r = await client.get(
            "https://api.llama.fi/overview/fees",
            params={"excludeTotalDataChart": "true", "excludeTotalDataChartBreakdown": "true"},
        )
        r.raise_for_status()
        data = r.json()
    protocols = []
    for p in data.get("protocols") or []:
        f24 = _f(p.get("total24h"))
        if f24 is None or f24 <= 0:
            continue
        protocols.append({
            "name": p.get("name"),
            "category": p.get("category"),
            "fees24hUsd": round(f24, 2),
            "fees7dUsd": round(_f(p.get("total7d")) or 0.0, 2),
            "fees30dUsd": round(_f(p.get("total30d")) or 0.0, 2),
            "change1dPct": _f(p.get("change_1d")),
            "change7dPct": _f(p.get("change_7d")),
        })
    protocols.sort(key=lambda x: x["fees24hUsd"], reverse=True)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "defillama/fees",
        "total24hUsd": round(_f(data.get("total24h")) or 0.0, 2),
        "total7dUsd": round(_f(data.get("total7d")) or 0.0, 2),
        "top": protocols[:limit],
    }


async def get_fear_and_greed(limit: int = 7) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        r = await client.get("https://api.alternative.me/fng/", params={"limit": limit})
        r.raise_for_status()
        items = r.json().get("data") or []
    records = []
    for it in items:
        ts = int(it["timestamp"]) if it.get("timestamp") else 0
        records.append({
            "date": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d") if ts else None,
            "value": int(it["value"]) if it.get("value") is not None else None,
            "classification": it.get("value_classification"),
        })
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "alternative.me/fng",
        "latest": records[0] if records else None,
        "history": records,
    }


async def get_dashboard(symbol: str) -> dict[str, Any]:
    base = _norm_base(symbol)
    tasks: list[Any] = [
        get_perp_positioning(base),
        get_orderbook_depth(base),
        get_funding_regime(base, days=30),
        get_stablecoins(limit=5),
        get_fear_and_greed(limit=3),
    ]
    if base in ("BTC", "ETH"):
        tasks.append(get_deribit_gex(base, num_expirations=3))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    perp, depth, funding_reg, stables, fng = results[:5]
    deribit = results[5] if len(results) > 5 else None

    def _safe(obj: Any) -> Any:
        return {"ok": False, "error": str(obj)} if isinstance(obj, Exception) else obj

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "symbol": base,
        "perp": _safe(perp),
        "orderbookDepth": _safe(depth),
        "fundingRegime30d": _safe(funding_reg),
        "deribitOptionsGex": _safe(deribit) if deribit is not None else None,
        "stablecoins": _safe(stables),
        "fearAndGreed": _safe(fng),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Crypto Positioning, Depth, Funding Z-Score, Deribit GEX & Sentiment")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_perp = sub.add_parser("perp", help="Multi-venue perp funding, OI, basis & L/S ratio")
    p_perp.add_argument("--symbol", default="BTC")

    p_dep = sub.add_parser("depth", help="3-venue orderbook depth imbalance (+/-0.5%%, 1%%, 2%%) & liquidity walls")
    p_dep.add_argument("--symbol", default="BTC")

    p_fr = sub.add_parser("funding-regime", help="30-day Binance funding rate z-score & percentile")
    p_fr.add_argument("--symbol", default="BTC")
    p_fr.add_argument("--days", type=int, default=30)

    p_gex = sub.add_parser("deribit-gex", help="Deribit live options GEX, Gamma Walls, Max Pain & 25D Skew")
    p_gex.add_argument("--symbol", default="BTC", choices=["BTC", "ETH"])
    p_gex.add_argument("--expirations", type=int, default=4)

    p_st = sub.add_parser("stablecoins", help="DefiLlama stablecoin total supply & 1d/7d/30d flows")
    p_st.add_argument("--limit", type=int, default=10)

    p_fees = sub.add_parser("fees", help="DefiLlama top protocol 24h/7d fees")
    p_fees.add_argument("--limit", type=int, default=15)

    p_fng = sub.add_parser("fng", help="Crypto Fear & Greed Index")
    p_fng.add_argument("--limit", type=int, default=7)

    p_dash = sub.add_parser("dashboard", help="Full combined crypto microstructure dashboard")
    p_dash.add_argument("--symbol", default="BTC")

    args = parser.parse_args()
    if args.cmd == "perp":
        data = asyncio.run(get_perp_positioning(args.symbol))
    elif args.cmd == "depth":
        data = asyncio.run(get_orderbook_depth(args.symbol))
    elif args.cmd == "funding-regime":
        data = asyncio.run(get_funding_regime(args.symbol, args.days))
    elif args.cmd == "deribit-gex":
        data = asyncio.run(get_deribit_gex(args.symbol, args.expirations))
    elif args.cmd == "stablecoins":
        data = asyncio.run(get_stablecoins(args.limit))
    elif args.cmd == "fees":
        data = asyncio.run(get_protocol_fees(args.limit))
    elif args.cmd == "fng":
        data = asyncio.run(get_fear_and_greed(args.limit))
    else:
        data = asyncio.run(get_dashboard(args.symbol))
    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
