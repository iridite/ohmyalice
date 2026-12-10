# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0"]
# ///
"""
Prediction Markets Implied Probabilities (Polymarket + Kalshi, Keyless Public APIs).

Sources (public, keyless, read-only):
- Polymarket Gamma API (gamma-api.polymarket.com)
- Kalshi Public Trade API v2 (api.elections.kalshi.com/trade-api/v2)

Usage:
  uv run --script datafeeds/prediction_markets.py trending --limit 10
  uv run --script datafeeds/prediction_markets.py search --query "Fed|FOMC|rate" --limit 10
  uv run --script datafeeds/prediction_markets.py macro --limit 12
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any

import httpx


TIMEOUT = httpx.Timeout(15.0, connect=6.0)
HEADERS = {"User-Agent": "OpenAliceResearchDesk/1.0"}


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _parse_json_list(raw: Any) -> list[Any]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            v = json.loads(raw)
            return v if isinstance(v, list) else []
        except Exception:
            return []
    return []


def _format_polymarket_event(ev: dict[str, Any], max_markets: int = 5) -> dict[str, Any]:
    markets_out = []
    for m in ev.get("markets") or []:
        if m.get("closed"):
            continue
        outcomes = _parse_json_list(m.get("outcomes"))
        prices = [_f(p) for p in _parse_json_list(m.get("outcomePrices"))]
        probs: dict[str, float] = {}
        for o, p in zip(outcomes, prices):
            if p is not None:
                probs[str(o)] = round(p * 100.0, 2)
        yes_prob = probs.get("Yes")
        if yes_prob is None and probs:
            yes_prob = next(iter(probs.values()))
        markets_out.append({
            "question": m.get("groupItemTitle") or m.get("question"),
            "yesProbPct": yes_prob,
            "outcomesPct": probs,
            "volume24hUsd": round(_f(m.get("volume24hr")) or 0.0, 2),
            "volumeTotalUsd": round(_f(m.get("volumeNum")) or _f(m.get("volume")) or 0.0, 2),
            "liquidityUsd": round(_f(m.get("liquidityNum")) or _f(m.get("liquidity")) or 0.0, 2),
        })
    markets_out.sort(key=lambda x: (x["yesProbPct"] or 0.0, x["volumeTotalUsd"]), reverse=True)
    slug = ev.get("slug") or ""
    return {
        "venue": "polymarket",
        "id": str(ev.get("id") or ""),
        "title": ev.get("title"),
        "slug": slug,
        "url": f"https://polymarket.com/event/{slug}" if slug else None,
        "endDate": ev.get("endDate"),
        "volume24hUsd": round(_f(ev.get("volume24hr")) or 0.0, 2),
        "volumeTotalUsd": round(_f(ev.get("volume")) or 0.0, 2),
        "liquidityUsd": round(_f(ev.get("liquidity")) or 0.0, 2),
        "markets": markets_out[:max_markets],
    }


def _kalshi_prob_pct(m: dict[str, Any]) -> float | None:
    # Kalshi v2 returns either *_dollars (0.00-1.00 string/float) or integer cents (0-100)
    yb_d = _f(m.get("yes_bid_dollars"))
    ya_d = _f(m.get("yes_ask_dollars"))
    lp_d = _f(m.get("last_price_dollars"))
    if yb_d is not None and ya_d is not None and (yb_d > 0 or ya_d > 0):
        return round(((yb_d + ya_d) / 2.0) * 100.0, 2)
    if lp_d is not None and lp_d > 0:
        return round(lp_d * 100.0, 2)

    yb = _f(m.get("yes_bid"))
    ya = _f(m.get("yes_ask"))
    lp = _f(m.get("last_price"))
    if yb is not None and ya is not None and (yb > 0 or ya > 0):
        return round((yb + ya) / 2.0, 2)
    if lp is not None and lp > 0:
        return round(lp, 2)
    return None


def _format_kalshi_event(ev: dict[str, Any], max_markets: int = 5) -> dict[str, Any]:
    markets_out = []
    tot_vol_24h = 0.0
    tot_vol = 0.0
    tot_oi = 0.0
    for m in ev.get("markets") or []:
        if m.get("status") not in (None, "active", "open"):
            continue
        v24 = _f(m.get("volume_24h")) or _f(m.get("volume_24h_fp")) or 0.0
        vtot = _f(m.get("volume")) or _f(m.get("volume_fp")) or 0.0
        oi = _f(m.get("open_interest")) or _f(m.get("open_interest_fp")) or 0.0
        tot_vol_24h += v24
        tot_vol += vtot
        tot_oi += oi
        prob = _kalshi_prob_pct(m)
        markets_out.append({
            "ticker": m.get("ticker"),
            "question": m.get("yes_sub_title") or m.get("subtitle") or m.get("title"),
            "yesProbPct": prob,
            "volume24hContracts": round(v24, 2),
            "volumeTotalContracts": round(vtot, 2),
            "openInterestContracts": round(oi, 2),
            "closeTime": m.get("close_time"),
        })
    markets_out.sort(key=lambda x: (x["volumeTotalContracts"], x["yesProbPct"] or 0.0), reverse=True)
    ticker = ev.get("event_ticker") or ""
    return {
        "venue": "kalshi",
        "id": ticker,
        "category": ev.get("category"),
        "title": ev.get("title"),
        "subTitle": ev.get("sub_title"),
        "url": f"https://kalshi.com/markets/{ticker.lower()}" if ticker else None,
        "volume24hContracts": round(tot_vol_24h, 2),
        "volumeTotalContracts": round(tot_vol, 2),
        "openInterestContracts": round(tot_oi, 2),
        "markets": markets_out[:max_markets],
    }


async def _fetch_polymarket_events(client: httpx.AsyncClient, limit: int = 40) -> list[dict[str, Any]]:
    r = await client.get(
        "https://gamma-api.polymarket.com/events",
        params={"active": "true", "closed": "false", "limit": limit, "order": "volume24hr", "ascending": "false"},
    )
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, list) else []


async def _search_polymarket(client: httpx.AsyncClient, query: str, limit: int = 20) -> list[dict[str, Any]]:
    # Try Polymarket public-search endpoint first, fallback to active events regex filter
    terms = [t.strip() for t in re.split(r"[|,]+", query) if t.strip()]
    results: dict[str, dict[str, Any]] = {}
    for term in terms[:4]:
        try:
            r = await client.get(
                "https://gamma-api.polymarket.com/public-search",
                params={"q": term, "limit_per_type": min(limit, 20), "events_status": "active"},
            )
            if r.status_code == 200:
                payload = r.json()
                for ev in payload.get("events") or []:
                    if not ev.get("closed"):
                        results[str(ev.get("id"))] = ev
        except Exception:
            continue
    if results:
        evs = list(results.values())
        evs.sort(key=lambda e: _f(e.get("volume24hr")) or 0.0, reverse=True)
        return evs[:limit]

    # Fallback: scan top 100 active events
    all_evs = await _fetch_polymarket_events(client, limit=100)
    pat = re.compile(query, re.IGNORECASE)
    return [e for e in all_evs if pat.search(f"{e.get('title', '')} {e.get('description', '')}")][:limit]


async def _fetch_kalshi_events(client: httpx.AsyncClient, pages: int = 2, per_page: int = 100) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(pages):
        params: dict[str, Any] = {"status": "open", "with_nested_markets": "true", "limit": per_page}
        if cursor:
            params["cursor"] = cursor
        r = await client.get("https://api.elections.kalshi.com/trade-api/v2/events", params=params)
        r.raise_for_status()
        payload = r.json()
        batch = payload.get("events") or []
        events.extend(batch)
        cursor = payload.get("cursor")
        if not cursor or not batch:
            break
    return events


async def cmd_trending(limit: int, venue: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        poly_events: list[dict[str, Any]] = []
        kalshi_events: list[dict[str, Any]] = []
        errors: dict[str, str] = {}

        tasks = {}
        if venue in ("all", "polymarket"):
            tasks["polymarket"] = _fetch_polymarket_events(client, limit=limit)
        if venue in ("all", "kalshi"):
            tasks["kalshi"] = _fetch_kalshi_events(client, pages=2, per_page=100)

        done = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for k, res in zip(tasks.keys(), done):
            if isinstance(res, Exception):
                errors[k] = str(res)
            elif k == "polymarket":
                poly_events = [_format_polymarket_event(e) for e in res][:limit]
            elif k == "kalshi":
                formatted = [_format_kalshi_event(e) for e in res]
                formatted = [e for e in formatted if e["markets"]]
                formatted.sort(key=lambda e: (e["volume24hContracts"], e["volumeTotalContracts"]), reverse=True)
                kalshi_events = formatted[:limit]

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "polymarket": poly_events,
        "kalshi": kalshi_events,
        "errors": errors or None,
    }


async def cmd_search(query: str, limit: int, venue: str) -> dict[str, Any]:
    pat = re.compile(query, re.IGNORECASE)
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
        poly_out: list[dict[str, Any]] = []
        kalshi_out: list[dict[str, Any]] = []
        errors: dict[str, str] = {}

        tasks = {}
        if venue in ("all", "polymarket"):
            tasks["polymarket"] = _search_polymarket(client, query, limit=limit)
        if venue in ("all", "kalshi"):
            tasks["kalshi"] = _fetch_kalshi_events(client, pages=3, per_page=100)

        done = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for k, res in zip(tasks.keys(), done):
            if isinstance(res, Exception):
                errors[k] = str(res)
            elif k == "polymarket":
                poly_out = [_format_polymarket_event(e) for e in res][:limit]
            elif k == "kalshi":
                matched = []
                for e in res:
                    blob = f"{e.get('title', '')} {e.get('sub_title', '')} {e.get('category', '')} {e.get('event_ticker', '')}"
                    if pat.search(blob):
                        fe = _format_kalshi_event(e)
                        if fe["markets"]:
                            matched.append(fe)
                matched.sort(key=lambda e: (e["volume24hContracts"], e["volumeTotalContracts"]), reverse=True)
                kalshi_out = matched[:limit]

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "query": query,
        "polymarket": poly_out,
        "kalshi": kalshi_out,
        "errors": errors or None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket + Kalshi Implied Probabilities")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_tr = sub.add_parser("trending", help="Top active events by 24h volume")
    p_tr.add_argument("--limit", type=int, default=10)
    p_tr.add_argument("--venue", choices=["all", "polymarket", "kalshi"], default="all")

    p_se = sub.add_parser("search", help="Search events across Polymarket & Kalshi (supports regex '|')")
    p_se.add_argument("--query", required=True, help="Keyword or regex, e.g. 'Fed|FOMC|Bitcoin'")
    p_se.add_argument("--limit", type=int, default=10)
    p_se.add_argument("--venue", choices=["all", "polymarket", "kalshi"], default="all")

    p_ma = sub.add_parser("macro", help="Curated macro / Fed / recession / tariff / BTC probability board")
    p_ma.add_argument("--limit", type=int, default=12)
    p_ma.add_argument("--venue", choices=["all", "polymarket", "kalshi"], default="all")

    args = parser.parse_args()
    if args.cmd == "trending":
        data = asyncio.run(cmd_trending(args.limit, args.venue))
    elif args.cmd == "search":
        data = asyncio.run(cmd_search(args.query, args.limit, args.venue))
    else:
        data = asyncio.run(cmd_search("Fed|FOMC|recession|CPI|tariff|Bitcoin|rate cut|rate hike", args.limit, args.venue))

    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
