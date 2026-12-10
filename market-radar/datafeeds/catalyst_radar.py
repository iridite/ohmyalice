#!/usr/bin/env python3
"""
Chinese & Global Financial Wire Incremental Archive + Catalyst Radar (Keyless, Stdlib-only).

Fills the Chinese/global real-time news archival gap for OpenAlice retrospectives & alerts:
- Collects and deduplicates live items into a persistent JSONL archive from:
  1. Eastmoney 7x24 kuaixun (via opencli)
  2. Sina Finance 7x24 rolling-news (via opencli)
  3. Bloomberg Markets & Economics (via opencli)
  4. CLS 7x24 Telegraph (via datafeeds/cn_market.py)
- Supports Unix-style `window` (event-study / retrospective) and `grep` queries
- Supports `scan` mode combining newly arrived high-impact headlines + prediction-market odds jumps

Usage:
  python3 datafeeds/catalyst_radar.py collect
  python3 datafeeds/catalyst_radar.py grep --pattern "美联储|CPI|BTC|央行" --lookback-hours 24 --limit 20
  python3 datafeeds/catalyst_radar.py window --from 2026-12-10 --pattern "美联储|CPI" --limit 40
  python3 datafeeds/catalyst_radar.py scan --odds-threshold 3.0
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = SCRIPT_DIR.parent
DEFAULT_ARCHIVE = WORKSPACE_ROOT / "research" / "monitors" / "cn-wire-archive.jsonl"
DEFAULT_ODDS_STATE = WORKSPACE_ROOT / "research" / "monitors" / "prediction-odds-state.json"

CST = timezone(timedelta(hours=8))

DEFAULT_HIGH_IMPACT_PATTERN = (
    r"美联储|FOMC|加息|降息|CPI|非农|PCE|日本央行|BOJ|央行|降准|LPR|"
    r"关税|制裁|战争|冲突|比特币|BTC|以太坊|ETF|英伟达|NVDA|苹果|OpenAI|"
    r"Fed\b|Powell|rate hike|rate cut|inflation|tariff|recession|Bitcoin"
)


def _run_json(cmd: list[str], timeout: int = 30) -> Any:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"exit {proc.returncode}")
    txt = proc.stdout
    starts = [i for i in (txt.find("{"), txt.find("[")) if i != -1]
    if not starts:
        raise RuntimeError(f"non-JSON stdout: {txt[:120]}")
    return json.loads(txt[min(starts):])


def _parse_time_utc(raw: str | None) -> str:
    now = datetime.now(timezone.utc)
    if not raw:
        return now.isoformat()
    s = str(raw).strip()
    # Full ISO
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        pass
    # YYYY-MM-DD HH:MM:SS (CST)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=CST).astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    # MM-DD HH:MM (Sina rolling-news, CST)
    m = re.match(r"^(\d{2})-(\d{2})\s+(\d{2}):(\d{2})$", s)
    if m:
        yr = datetime.now(CST).year
        dt = datetime(yr, int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), tzinfo=CST)
        return dt.astimezone(timezone.utc).isoformat()
    return now.isoformat()


def _item_id(source: str, title: str, content: str) -> str:
    norm = re.sub(r"\s+", " ", f"{source}|{title.strip()}|{content.strip()[:120]}").lower()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


def _collect_eastmoney() -> list[dict[str, Any]]:
    if not shutil.which("opencli"):
        return []
    res = _run_json(["opencli", "eastmoney", "kuaixun", "--limit", "30", "-f", "json"], timeout=20)
    rows = res.get("data") or []
    out = []
    for r in rows:
        title = str(r.get("title") or "").strip()
        summary = str(r.get("summary") or title).strip()
        if not title and not summary:
            continue
        out.append({
            "id": _item_id("eastmoney-kuaixun", title, summary),
            "time": _parse_time_utc(r.get("time")),
            "source": "eastmoney-kuaixun",
            "lang": "zh",
            "title": title or summary[:80],
            "content": summary,
            "url": r.get("url"),
        })
    return out


def _collect_sinafinance() -> list[dict[str, Any]]:
    if not shutil.which("opencli"):
        return []
    res = _run_json(["opencli", "sinafinance", "rolling-news", "-f", "json"], timeout=20)
    rows = res.get("data") or []
    out = []
    for r in rows[:40]:
        title = str(r.get("title") or "").strip()
        if not title:
            continue
        col = str(r.get("column") or "").strip()
        out.append({
            "id": _item_id("sinafinance", title, title),
            "time": _parse_time_utc(r.get("date")),
            "source": "sinafinance",
            "lang": "zh",
            "category": col or None,
            "title": title,
            "content": title,
            "url": r.get("url"),
        })
    return out


def _collect_bloomberg() -> list[dict[str, Any]]:
    if not shutil.which("opencli"):
        return []
    out = []
    for feed in ("markets", "economics"):
        try:
            res = _run_json(["opencli", "bloomberg", feed, "--limit", "15", "-f", "json"], timeout=20)
            for r in res.get("data") or []:
                title = str(r.get("title") or "").strip()
                summary = str(r.get("summary") or title).strip()
                if not title:
                    continue
                out.append({
                    "id": _item_id(f"bloomberg-{feed}", title, summary),
                    "time": _parse_time_utc(r.get("published") or r.get("date")),
                    "source": f"bloomberg-{feed}",
                    "lang": "en",
                    "title": title,
                    "content": summary,
                    "url": r.get("url") or r.get("link"),
                })
        except Exception:
            continue
    return out


def _collect_cls() -> list[dict[str, Any]]:
    cn_script = SCRIPT_DIR / "cn_market.py"
    if not cn_script.exists() or not shutil.which("uv"):
        return []
    res = _run_json(["uv", "run", "--script", str(cn_script), "cls-news", "--limit", "25"], timeout=35)
    rows = (res.get("data") or {}).get("items") or []
    out = []
    for r in rows:
        content = str(r.get("内容") or "").strip()
        title = str(r.get("标题") or "").strip() or content[:80]
        if not content:
            continue
        d_str = f"{r.get('发布日期', '')} {r.get('发布时间', '')}".strip()
        out.append({
            "id": _item_id("cls-telegraph", title, content),
            "time": _parse_time_utc(d_str),
            "source": "cls-telegraph",
            "lang": "zh",
            "title": title,
            "content": content,
            "url": None,
        })
    return out


def _load_archive(archive_path: Path) -> list[dict[str, Any]]:
    if not archive_path.exists():
        return []
    items = []
    with archive_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except Exception:
                continue
    return items


def cmd_collect(archive_path: Path, retention_days: int = 30) -> dict[str, Any]:
    existing = _load_archive(archive_path)
    seen_ids = {str(x.get("id")) for x in existing if x.get("id")}

    collectors = {
        "eastmoney-kuaixun": _collect_eastmoney,
        "sinafinance": _collect_sinafinance,
        "bloomberg": _collect_bloomberg,
        "cls-telegraph": _collect_cls,
    }
    fetched_counts: dict[str, int] = {}
    errors: dict[str, str] = {}
    candidates: list[dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {name: ex.submit(fn) for name, fn in collectors.items()}
        for name, fut in futs.items():
            try:
                rows = fut.result()
                fetched_counts[name] = len(rows)
                candidates.extend(rows)
            except Exception as exc:
                fetched_counts[name] = 0
                errors[name] = str(exc)[:180]

    new_items: list[dict[str, Any]] = []
    for item in candidates:
        iid = str(item.get("id"))
        if iid not in seen_ids:
            seen_ids.add(iid)
            new_items.append(item)

    new_items.sort(key=lambda x: str(x.get("time") or ""))
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
    all_items = [x for x in (existing + new_items) if str(x.get("time") or "") >= cutoff_iso]
    all_items.sort(key=lambda x: str(x.get("time") or ""))

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with archive_path.open("w", encoding="utf-8") as f:
        for it in all_items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "archivePath": str(archive_path),
        "fetchedBySource": fetched_counts,
        "addedCount": len(new_items),
        "totalArchived": len(all_items),
        "errors": errors or None,
        "newItems": new_items,
    }


def cmd_grep(
    archive_path: Path,
    pattern: str,
    lookback_hours: float = 24.0,
    source: str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    pat = re.compile(pattern, re.IGNORECASE)
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=lookback_hours)).isoformat()
    items = _load_archive(archive_path)
    matched = []
    for it in items:
        if str(it.get("time") or "") < cutoff_iso:
            continue
        if source and str(it.get("source") or "") != source:
            continue
        blob = f"{it.get('title', '')} {it.get('content', '')}"
        if pat.search(blob):
            matched.append(it)
    matched.sort(key=lambda x: str(x.get("time") or ""), reverse=True)
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "archivePath": str(archive_path),
        "pattern": pattern,
        "lookbackHours": lookback_hours,
        "totalMatches": len(matched),
        "shown": min(len(matched), limit),
        "results": matched[:limit],
    }


def cmd_window(
    archive_path: Path,
    from_str: str,
    to_str: str | None = None,
    pattern: str | None = None,
    source: str | None = None,
    limit: int = 40,
) -> dict[str, Any]:
    from_iso = _parse_time_utc(from_str if "T" in from_str or " " in from_str else f"{from_str} 00:00:00")
    to_iso = (
        _parse_time_utc(to_str if ("T" in to_str or " " in to_str) else f"{to_str} 23:59:59")
        if to_str
        else datetime.now(timezone.utc).isoformat()
    )
    pat = re.compile(pattern, re.IGNORECASE) if pattern else None
    items = _load_archive(archive_path)
    matched = []
    for it in items:
        t = str(it.get("time") or "")
        if t < from_iso or t > to_iso:
            continue
        if source and str(it.get("source") or "") != source:
            continue
        if pat and not pat.search(f"{it.get('title', '')} {it.get('content', '')}"):
            continue
        matched.append(it)
    # Oldest-first for retrospective alignment against price bars
    matched.sort(key=lambda x: str(x.get("time") or ""))
    shown = matched[:limit]
    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "archivePath": str(archive_path),
        "from": from_iso,
        "to": to_iso,
        "total": len(matched),
        "shown": len(shown),
        "omitted": max(0, len(matched) - len(shown)),
        "results": shown,
    }


def cmd_scan(
    archive_path: Path,
    odds_state_path: Path,
    pattern: str,
    odds_threshold_pp: float,
) -> dict[str, Any]:
    col = cmd_collect(archive_path)
    pat = re.compile(pattern, re.IGNORECASE)
    high_impact_new = [
        it for it in col["newItems"]
        if pat.search(f"{it.get('title', '')} {it.get('content', '')}")
    ]

    odds_result: dict[str, Any] | None = None
    pm_script = SCRIPT_DIR / "prediction_markets.py"
    if pm_script.exists() and shutil.which("uv"):
        try:
            r = _run_json(
                [
                    "uv",
                    "run",
                    "--script",
                    str(pm_script),
                    "delta",
                    "--state-file",
                    str(odds_state_path),
                    "--threshold",
                    str(odds_threshold_pp),
                ],
                timeout=45,
            )
            odds_result = r.get("data")
        except Exception as exc:
            odds_result = {"ok": False, "error": str(exc)[:180]}

    odds_triggered = bool((odds_result or {}).get("triggered"))
    triggered = odds_triggered or (len(high_impact_new) > 0 and col["totalArchived"] > col["addedCount"])

    return {
        "asOf": datetime.now(timezone.utc).isoformat(),
        "triggered": triggered,
        "wire": {
            "fetchedBySource": col["fetchedBySource"],
            "addedCount": col["addedCount"],
            "totalArchived": col["totalArchived"],
            "highImpactNewCount": len(high_impact_new),
            "highImpactNew": high_impact_new[:15],
            "errors": col["errors"],
        },
        "predictionOddsDelta": {
            "triggered": odds_triggered,
            "isBaseline": (odds_result or {}).get("isBaseline"),
            "elapsedMinutes": (odds_result or {}).get("elapsedMinutes"),
            "movers": (odds_result or {}).get("movers") or [],
            "topChanges": ((odds_result or {}).get("topChanges") or [])[:5],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CN & Global Financial Wire Archive + Catalyst Radar")
    parser.add_argument("--archive", default=str(DEFAULT_ARCHIVE), help="Path to JSONL wire archive")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_col = sub.add_parser("collect", help="Incrementally collect & deduplicate live wire items")
    p_col.add_argument("--retention-days", type=int, default=30)

    p_gr = sub.add_parser("grep", help="Search wire archive by regex and lookback hours")
    p_gr.add_argument("--pattern", required=True)
    p_gr.add_argument("--lookback-hours", type=float, default=24.0)
    p_gr.add_argument("--source", default=None)
    p_gr.add_argument("--limit", type=int, default=30)

    p_win = sub.add_parser("window", help="Date-windowed wire query (oldest-first for retrospectives)")
    p_win.add_argument("--from", dest="from_str", required=True)
    p_win.add_argument("--to", dest="to_str", default=None)
    p_win.add_argument("--pattern", default=None)
    p_win.add_argument("--source", default=None)
    p_win.add_argument("--limit", type=int, default=40)

    p_sc = sub.add_parser("scan", help="Collect wire + check high-impact keywords + prediction-market odds jumps")
    p_sc.add_argument("--pattern", default=DEFAULT_HIGH_IMPACT_PATTERN)
    p_sc.add_argument("--odds-threshold", type=float, default=3.0)
    p_sc.add_argument("--odds-state", default=str(DEFAULT_ODDS_STATE))

    args = parser.parse_args()
    arch = Path(args.archive)
    if args.cmd == "collect":
        data = cmd_collect(arch, args.retention_days)
        # Keep stdout compact for collect
        data["newItems"] = data["newItems"][-10:]
    elif args.cmd == "grep":
        data = cmd_grep(arch, args.pattern, args.lookback_hours, args.source, args.limit)
    elif args.cmd == "window":
        data = cmd_window(arch, args.from_str, args.to_str, args.pattern, args.source, args.limit)
    else:
        data = cmd_scan(arch, Path(args.odds_state), args.pattern, args.odds_threshold)

    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
