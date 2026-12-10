# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0"]
# ///
"""
Crypto Derivatives Positioning, Stablecoin Liquidity & Sentiment (Keyless Public APIs).

Sources (all public, keyless, read-only):
- Binance Futures (fapi.binance.com): Funding, OI, Mark/Index, Global Long/Short Ratio
- OKX (www.okx.com): Funding, OI, Mark/Index
- Bybit (api.bybit.com): Funding, OI, Mark/Index
- Hyperliquid (api.hyperliquid.xyz): 1h Funding, OI, Mark/Oracle
- DefiLlama (stablecoins.llama.fi, api.llama.fi): Stablecoin supply flows & protocol fees
- Alternative.me (api.alternative.me): Crypto Fear & Greed Index

Usage:
  uv run --script datafeeds/crypto_positioning.py perp --symbol BTC
  uv run --script datafeeds/crypto_positioning.py stablecoins --limit 10
  uv run --script datafeeds/crypto_positioning.py fees --limit 15
  uv run --script datafeeds/crypto_positioning.py fng --limit 7
  uv run --script datafeeds/crypto_positioning.py dashboard --symbol BTC
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from typing import Any

import httpx


TIMEOUT = httpx.Timeout(12.0, connect=6.0)
HEADERS = {"User-Agent": "OpenAliceResearchDesk/1.0"}


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _basis_bps(mark: float | None, index: float | None) -> float | None:
    if mark is None or index is None or index == 0:
        return None
    return round((mark - index) / index * 10000.0, 2)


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
            "longAccountPct": round(_f(ls_row.get("longAccount")) * 100, 2) if _f(ls_row.get("longAccount")) is not None else None,
        }
    except Exception as exc:
        return {"venue": "binance", "symbol": sym, "ok": False, "error": str(exc)}


async def _fetch_okx_perp(client: httpx.AsyncClient, base: str) -> dict[str, Any]:
    inst = f"{base}-USDT-SWAP"
    try:
        r_fr, r_oi, r_tk = await asyncio.gather(
            client.get("https://www.okx.com/api/v5/public/funding-rate", params={"instId": inst}),
            client.get("https://www.okx.com/api/v5/public/open-interest", params={"instType": "SWAP", "instId": inst}),
            client.get("https://www.okx.com/api/v5/market/ticker", params={"instId": inst}),
        )
        fr_rows = r_fr.json().get("data") or []
        oi_rows = r_oi.json().get("data") or []
        tk_rows = r_tk.json().get("data") or []
        if not fr_rows and not oi_rows:
            raise ValueError(f"No OKX SWAP data for {inst}")
        fr_row = fr_rows[0] if fr_rows else {}
        oi_row = oi_rows[0] if oi_rows else {}
        tk_row = tk_rows[0] if tk_rows else {}

        fr = _f(fr_row.get("fundingRate"))
        mark = _f(tk_row.get("last"))
        oi_coins = _f(oi_row.get("oiCcy"))
        oi_usd = _f(oi_row.get("oiUsd"))
        if oi_usd is None and oi_coins is not None and mark is not None:
            oi_usd = oi_coins * mark

        # Also fetch mark/index price explicitly for accurate basis
        r_mp = await client.get("https://www.okx.com/api/v5/public/mark-price", params={"instType": "SWAP", "instId": inst})
        mp_rows = r_mp.json().get("data") or []
        if mp_rows and _f(mp_rows[0].get("markPx")) is not None:
            mark = _f(mp_rows[0].get("markPx"))
        r_idx = await client.get("https://www.okx.com/api/v5/market/index-tickers", params={"instId": f"{base}-USDT"})
        idx_rows = r_idx.json().get("data") or []
        index = _f(idx_rows[0].get("idxPx")) if idx_rows else None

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
    base = symbol.strip().upper().replace("USDT", "").replace("-SWAP", "").replace("/USDT", "")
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
    perp, stables, fng = await asyncio.gather(
        get_perp_positioning(symbol),
        get_stablecoins(limit=5),
        get_fear_and_greed(limit=3),
    )
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "symbol": perp["symbol"],
        "perp": perp,
        "stablecoins": stables,
        "fearAndGreed": fng,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Crypto Positioning, Stablecoin Flows & Sentiment")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_perp = sub.add_parser("perp", help="Multi-venue perp funding, OI, basis & L/S ratio")
    p_perp.add_argument("--symbol", default="BTC", help="Base asset, e.g. BTC, ETH, SOL")

    p_st = sub.add_parser("stablecoins", help="DefiLlama stablecoin total supply & 1d/7d/30d flows")
    p_st.add_argument("--limit", type=int, default=10)

    p_fees = sub.add_parser("fees", help="DefiLlama top protocol 24h/7d fees")
    p_fees.add_argument("--limit", type=int, default=15)

    p_fng = sub.add_parser("fng", help="Crypto Fear & Greed Index")
    p_fng.add_argument("--limit", type=int, default=7)

    p_dash = sub.add_parser("dashboard", help="Combined perp + stablecoins + Fear & Greed snapshot")
    p_dash.add_argument("--symbol", default="BTC")

    args = parser.parse_args()
    if args.cmd == "perp":
        data = asyncio.run(get_perp_positioning(args.symbol))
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
