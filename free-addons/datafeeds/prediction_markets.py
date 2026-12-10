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
from pathlib import Path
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


async def cmd_delta(
    query: str,
    limit: int,
    venue: str,
    state_file: str,
    threshold_pp: float,
    update_state: bool = True,
    min_poly_vol: float = 25000.0,
    min_kalshi_vol: float = 5000.0,
) -> dict[str, Any]:
    """Compare live odds against previous saved snapshot and surface material liquid probability jumps."""
    live = await cmd_search(query, limit, venue)
    now_iso = live["asOf"]
    now_dt = datetime.fromisoformat(now_iso)
    state_path = Path(state_file)

    prev_state: dict[str, Any] = {}
    if state_path.exists():
        try:
            prev_state = json.loads(state_path.read_text())
        except Exception:
            prev_state = {}

    prev_ts = prev_state.get("asOf")
    prev_map: dict[str, dict[str, Any]] = prev_state.get("markets") or {}
    elapsed_min = None
    if prev_ts:
        try:
            elapsed_min = round((now_dt - datetime.fromisoformat(prev_ts)).total_seconds() / 60.0, 1)
        except Exception:
            elapsed_min = None

    current_map: dict[str, dict[str, Any]] = {}
    comparisons: list[dict[str, Any]] = []
    movers: list[dict[str, Any]] = []

    for ev in (live.get("polymarket") or []) + (live.get("kalshi") or []):
        ev_venue = ev.get("venue")
        ev_id = ev.get("id")
        ev_title = ev.get("title")
        for idx, m in enumerate(ev.get("markets") or []):
            prob = m.get("yesProbPct")
            if prob is None:
                continue
            # Filter out illiquid far-dated ghost contracts that create noisy bid-ask jumps
            if ev_venue == "polymarket":
                vol_tot = _f(m.get("volumeTotalUsd")) or 0.0
                vol_24h = _f(m.get("volume24hUsd")) or 0.0
                is_liquid = (vol_tot >= min_poly_vol) or (vol_24h >= 1000.0)
            else:
                vol_tot = _f(m.get("volumeTotalContracts")) or 0.0
                vol_24h = _f(m.get("volume24hContracts")) or 0.0
                is_liquid = (vol_tot >= min_kalshi_vol) or (vol_24h >= 100.0)
            if not is_liquid:
                continue

            q_label = m.get("question") or f"m{idx}"
            m_key = f"{ev_venue}:{ev_id}:{m.get('ticker') or q_label}"
            entry = {
                "key": m_key,
                "venue": ev_venue,
                "eventTitle": ev_title,
                "question": q_label,
                "yesProbPct": prob,
                "vol24h": vol_24h,
                "volTotal": vol_tot,
                "url": ev.get("url"),
                "asOf": now_iso,
            }
            current_map[m_key] = entry

            prev = prev_map.get(m_key)
            if prev and prev.get("yesProbPct") is not None:
                delta_pp = round(prob - float(prev["yesProbPct"]), 2)
                comp = {
                    **entry,
                    "prevYesProbPct": float(prev["yesProbPct"]),
                    "deltaPp": delta_pp,
                    "elapsedMinutes": elapsed_min,
                }
                comparisons.append(comp)
                if abs(delta_pp) >= threshold_pp:
                    movers.append(comp)

    movers.sort(key=lambda x: abs(x["deltaPp"]), reverse=True)
    comparisons.sort(key=lambda x: abs(x["deltaPp"]), reverse=True)

    is_baseline = not bool(prev_map)
    if update_state:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        # Merge so different queries share history without wiping unrelated keys
        merged = {**prev_map, **current_map}
        state_path.write_text(json.dumps({"asOf": now_iso, "markets": merged}, ensure_ascii=False, indent=2))

    return {
        "asOf": now_iso,
        "prevAsOf": prev_ts,
        "elapsedMinutes": elapsed_min,
        "isBaseline": is_baseline,
        "stateFile": str(state_path),
        "thresholdPp": threshold_pp,
        "trackedNow": len(current_map),
        "comparedCount": len(comparisons),
        "triggered": len(movers) > 0,
        "movers": movers,
        "topChanges": comparisons[:10],
        "errors": live.get("errors"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket + Kalshi Implied Probabilities & Odds Delta")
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

    p_de = sub.add_parser("delta", help="Track probability jumps vs previous saved snapshot")
    p_de.add_argument("--query", default="Fed|FOMC|recession|CPI|tariff|Bitcoin|rate cut|rate hike")
    p_de.add_argument("--limit", type=int, default=15)
    p_de.add_argument("--venue", choices=["all", "polymarket", "kalshi"], default="all")
    p_de.add_argument("--state-file", default="research/monitors/prediction-odds-state.json")
    p_de.add_argument("--threshold", type=float, default=3.0, help="Alert threshold in percentage points (default 3.0)")
    p_de.add_argument("--no-save", action="store_true", help="Do not overwrite state file")

    args = parser.parse_args()
    if args.cmd == "trending":
        data = asyncio.run(cmd_trending(args.limit, args.venue))
    elif args.cmd == "search":
        data = asyncio.run(cmd_search(args.query, args.limit, args.venue))
    elif args.cmd == "delta":
        data = asyncio.run(cmd_delta(args.query, args.limit, args.venue, args.state_file, args.threshold, not args.no_save))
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
