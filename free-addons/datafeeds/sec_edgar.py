# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[socks]>=0.27.0"]
# ///
"""
SEC EDGAR Official Public API Reader (Keyless).

Covers:
- Ticker / company name -> CIK lookup
- Recent filings: 10-K, 10-Q, 8-K, 13F-HR, SC 13D/G, Form 4, DEF 14A, S-1, etc.
- Standardized US-GAAP XBRL financial facts (Revenues, Net Income, Cash, Debt, EPS, Shares)
- Direct filing HTML/text extraction (e.g., 8-K press releases, 10-Q highlights)

Usage:
  uv run --script datafeeds/sec_edgar.py filings --symbol NVDA --forms 10-K,10-Q,8-K --limit 10
  uv run --script datafeeds/sec_edgar.py filings --cik 0001067983 --forms 13F-HR --limit 5
  uv run --script datafeeds/sec_edgar.py facts --symbol AAPL
  uv run --script datafeeds/sec_edgar.py search-cik --query "Berkshire" --limit 5
  uv run --script datafeeds/sec_edgar.py read --url <sec_archive_url> --max-chars 6000
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from typing import Any

import httpx


# SEC EDGAR requires a descriptive User-Agent header with contact info.
SEC_HEADERS = {
    "User-Agent": "OpenAliceResearchDesk research@openalice.local",
    "Accept-Encoding": "gzip, deflate",
}
TIMEOUT = httpx.Timeout(20.0, connect=8.0)

DEFAULT_GAAP_CONCEPTS: dict[str, list[str]] = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ],
    "netIncome": ["NetIncomeLoss"],
    "operatingIncome": ["OperatingIncomeLoss"],
    "epsDiluted": ["EarningsPerShareDiluted"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "totalAssets": ["Assets"],
    "totalLiabilities": ["Liabilities"],
    "longTermDebt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "sharesOutstanding": ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"],
}


def _pad_cik(cik: str | int) -> str:
    digits = re.sub(r"\D", "", str(cik))
    if not digits:
        raise ValueError(f"Invalid CIK: {cik}")
    return digits.zfill(10)


def _fetch_company_tickers(client: httpx.Client) -> list[dict[str, Any]]:
    r = client.get("https://www.sec.gov/files/company_tickers.json")
    r.raise_for_status()
    data = r.json()
    return list(data.values()) if isinstance(data, dict) else []


def _resolve_cik(client: httpx.Client, symbol: str | None, cik: str | None) -> tuple[str, str | None, str | None]:
    if cik:
        return _pad_cik(cik), symbol.upper() if symbol else None, None
    if not symbol:
        raise ValueError("Provide either --symbol or --cik")
    sym_u = symbol.strip().upper()
    rows = _fetch_company_tickers(client)
    for row in rows:
        if str(row.get("ticker", "")).upper() == sym_u:
            return _pad_cik(row["cik_str"]), sym_u, row.get("title")
    raise ValueError(f"Ticker not found in SEC company_tickers.json: {sym_u}")


def cmd_search_cik(query: str, limit: int = 10) -> dict[str, Any]:
    pat = re.compile(query.strip(), re.IGNORECASE)
    with httpx.Client(timeout=TIMEOUT, headers=SEC_HEADERS) as client:
        rows = _fetch_company_tickers(client)
    matches = []
    for row in rows:
        ticker = str(row.get("ticker", ""))
        title = str(row.get("title", ""))
        if pat.search(ticker) or pat.search(title):
            matches.append({
                "cik": _pad_cik(row["cik_str"]),
                "ticker": ticker,
                "title": title,
            })
            if len(matches) >= limit:
                break
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "sec-edgar/company_tickers",
        "query": query,
        "count": len(matches),
        "results": matches,
    }


def cmd_filings(symbol: str | None, cik: str | None, forms: str | None, limit: int = 15) -> dict[str, Any]:
    form_set = {f.strip().upper() for f in forms.split(",") if f.strip()} if forms else None
    with httpx.Client(timeout=TIMEOUT, headers=SEC_HEADERS) as client:
        cik10, sym, _ = _resolve_cik(client, symbol, cik)
        r = client.get(f"https://data.sec.gov/submissions/CIK{cik10}.json")
        r.raise_for_status()
        sub = r.json()

    recent = (sub.get("filings") or {}).get("recent") or {}
    acc_list = recent.get("accessionNumber") or []
    form_list = recent.get("form") or []
    fdate_list = recent.get("filingDate") or []
    rdate_list = recent.get("reportDate") or []
    doc_list = recent.get("primaryDocument") or []
    desc_list = recent.get("primaryDocDescription") or []
    items_list = recent.get("items") or []

    cik_int = int(cik10)
    filings = []
    for i in range(len(acc_list)):
        fm = str(form_list[i]) if i < len(form_list) else ""
        if form_set and fm.upper() not in form_set:
            continue
        acc = str(acc_list[i])
        acc_nodash = acc.replace("-", "")
        doc = str(doc_list[i]) if i < len(doc_list) else ""
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}" if doc else None
        filings.append({
            "form": fm,
            "filingDate": fdate_list[i] if i < len(fdate_list) else None,
            "reportDate": rdate_list[i] if i < len(rdate_list) else None,
            "accessionNumber": acc,
            "description": desc_list[i] if i < len(desc_list) else None,
            "items": items_list[i] if i < len(items_list) else None,
            "url": url,
        })
        if len(filings) >= limit:
            break

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "sec-edgar/submissions",
        "cik": cik10,
        "entityName": sub.get("name"),
        "tickers": sub.get("tickers") or ([sym] if sym else []),
        "sic": sub.get("sic"),
        "sicDescription": sub.get("sicDescription"),
        "fiscalYearEnd": sub.get("fiscalYearEnd"),
        "count": len(filings),
        "filings": filings,
    }


def cmd_facts(symbol: str | None, cik: str | None, periods: int = 4) -> dict[str, Any]:
    with httpx.Client(timeout=TIMEOUT, headers=SEC_HEADERS) as client:
        cik10, sym, _ = _resolve_cik(client, symbol, cik)
        r = client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json")
        r.raise_for_status()
        payload = r.json()

    facts_root = payload.get("facts") or {}
    us_gaap = facts_root.get("us-gaap") or {}
    dei = facts_root.get("dei") or {}

    metrics_out: dict[str, Any] = {}
    for label, candidates in DEFAULT_GAAP_CONCEPTS.items():
        # Merge across all candidate GAAP tags so companies that switched tags (e.g. NVDA Revenue)
        # always surface their most recent annual & quarterly filings.
        annual_map: dict[str, dict[str, Any]] = {}
        quarterly_map: dict[str, dict[str, Any]] = {}
        matched_tags: list[str] = []
        chosen_unit = None

        for tag in candidates:
            node = us_gaap.get(tag) or dei.get(tag)
            if not node:
                continue
            units = node.get("units") or {}
            tag_unit = None
            entries: list[dict[str, Any]] = []
            for u_name in ("USD", "USD/shares", "shares"):
                if u_name in units and units[u_name]:
                    tag_unit = u_name
                    entries = units[u_name]
                    break
            if not entries:
                continue
            if chosen_unit is None:
                chosen_unit = tag_unit
            elif tag_unit != chosen_unit:
                continue
            matched_tags.append(tag)

            for e in entries:
                fm = str(e.get("form") or "")
                end = str(e.get("end") or "")
                filed = str(e.get("filed") or "")
                val = e.get("val")
                if not end or val is None:
                    continue
                rec = {
                    "end": end,
                    "start": e.get("start"),
                    "val": val,
                    "fy": e.get("fy"),
                    "fp": e.get("fp"),
                    "form": fm,
                    "filed": filed,
                    "tag": tag,
                }
                if fm in ("10-K", "20-F"):
                    if e.get("start"):
                        try:
                            d_days = (datetime.fromisoformat(end) - datetime.fromisoformat(str(e["start"]))).days
                            if d_days < 300:
                                continue
                        except ValueError:
                            pass
                    prev = annual_map.get(end)
                    if not prev or filed >= prev["filed"]:
                        annual_map[end] = rec
                elif fm == "10-Q":
                    if e.get("start"):
                        try:
                            d_days = (datetime.fromisoformat(end) - datetime.fromisoformat(str(e["start"]))).days
                            if d_days > 110:
                                continue
                        except ValueError:
                            pass
                    prev = quarterly_map.get(end)
                    if not prev or filed >= prev["filed"]:
                        quarterly_map[end] = rec

        if not annual_map and not quarterly_map:
            continue

        annual = [annual_map[k] for k in sorted(annual_map.keys(), reverse=True)[:periods]]
        quarterly = [quarterly_map[k] for k in sorted(quarterly_map.keys(), reverse=True)[:periods]]
        metrics_out[label] = {
            "tag": (annual[0]["tag"] if annual else quarterly[0]["tag"]),
            "matchedTags": matched_tags,
            "unit": chosen_unit,
            "annual": annual,
            "quarterly": quarterly,
        }

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "sec-edgar/companyfacts",
        "cik": cik10,
        "entityName": payload.get("entityName"),
        "symbol": sym,
        "metrics": metrics_out,
    }


def cmd_read(url: str, max_chars: int = 6000) -> dict[str, Any]:
    if not url.startswith("https://www.sec.gov/Archives/edgar/data/"):
        raise ValueError("URL must be an official https://www.sec.gov/Archives/edgar/data/... document")
    with httpx.Client(timeout=TIMEOUT, headers=SEC_HEADERS, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        raw = r.text

    # Strip script/style blocks and HTML tags into readable plain text
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    truncated = len(text) > max_chars
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "source": "sec-edgar/archive",
        "url": url,
        "totalChars": len(text),
        "truncated": truncated,
        "text": text[:max_chars],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="SEC EDGAR Official Public API Reader")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_f = sub.add_parser("filings", help="List recent SEC filings by ticker or CIK")
    p_f.add_argument("--symbol", default=None, help="US stock ticker, e.g. NVDA, AAPL")
    p_f.add_argument("--cik", default=None, help="SEC CIK (for institutions/13F, e.g. 0001067983)")
    p_f.add_argument("--forms", default="10-K,10-Q,8-K", help="Comma-separated form types, or empty for all")
    p_f.add_argument("--limit", type=int, default=15)

    p_fa = sub.add_parser("facts", help="Pull standardized US-GAAP XBRL financial facts")
    p_fa.add_argument("--symbol", default=None)
    p_fa.add_argument("--cik", default=None)
    p_fa.add_argument("--periods", type=int, default=4)

    p_sc = sub.add_parser("search-cik", help="Search SEC CIKs by company name or ticker")
    p_sc.add_argument("--query", required=True)
    p_sc.add_argument("--limit", type=int, default=10)

    p_rd = sub.add_parser("read", help="Extract plain text from an SEC Archives filing URL")
    p_rd.add_argument("--url", required=True)
    p_rd.add_argument("--max-chars", type=int, default=6000)

    args = parser.parse_args()
    if args.cmd == "filings":
        forms = args.forms if args.forms.strip() else None
        data = cmd_filings(args.symbol, args.cik, forms, args.limit)
    elif args.cmd == "facts":
        data = cmd_facts(args.symbol, args.cik, args.periods)
    elif args.cmd == "search-cik":
        data = cmd_search_cik(args.query, args.limit)
    else:
        data = cmd_read(args.url, args.max_chars)

    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
