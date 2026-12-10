#!/usr/bin/env python3
"""
Unified Cross-Asset, Derivatives Microstructure & Catalyst Market Radar (Strictly Read-Only).

One-shot stateful scanner designed for low-noise scheduled runs (e.g. every 2h):
1. Incrementally archives Chinese + global real-time wire (`datafeeds/catalyst_radar.py collect`).
2. Checks liquid prediction-market probability jumps (`datafeeds/prediction_markets.py delta`).
3. Evaluates cross-asset macro & Fed net liquidity regime (`datafeeds/cross_asset_regime.py snapshot`).
4. Evaluates crypto microstructure (`datafeeds/crypto_positioning.py dashboard --symbol BTC`):
   - 4-venue OI & weighted funding, 30d funding z-score extremes, Deribit GEX regime & 25D skew,
     3-venue orderbook depth imbalance, stablecoin 7d/30d supply shifts, Fear & Greed extremes.
5. Evaluates IBIT & QQQ options structure + Alpaca live quote cross-check (`datafeeds/us_options.py summary`).
6. Persists state in `research/monitors/market-radar-state.json` with 12h per-signal cooldowns so
   unchanged conditions exit with `"triggered": false` (zero Inbox spam).
"""

from __future__ import annotations

import concurrent.futures
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DATAFEEDS_DIR = WORKSPACE_ROOT / "datafeeds"
STATE_PATH = WORKSPACE_ROOT / "research" / "monitors" / "market-radar-state.json"
COOLDOWN_HOURS = 12.0


def _run_json(cmd: list[str], timeout: int = 60) -> Any:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(WORKSPACE_ROOT))
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:220] or f"exit {proc.returncode}")
    txt = proc.stdout
    starts = [i for i in (txt.find("{"), txt.find("[")) if i != -1]
    if not starts:
        raise RuntimeError(f"non-JSON stdout: {txt[:120]}")
    return json.loads(txt[min(starts):])


def _load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cooldown_active(cooldowns: dict[str, str], key: str, now: datetime) -> bool:
    last_iso = cooldowns.get(key)
    if not last_iso:
        return False
    try:
        elapsed_h = (now - datetime.fromisoformat(last_iso)).total_seconds() / 3600.0
        return elapsed_h < COOLDOWN_HOURS
    except Exception:
        return False


def main() -> None:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    prev = _load_state()
    cooldowns: dict[str, str] = dict(prev.get("cooldowns") or {})
    is_baseline = not bool(prev)

    jobs: dict[str, list[str]] = {
        "wire": ["python3", str(DATAFEEDS_DIR / "catalyst_radar.py"), "collect"],
        "odds": [
            "uv", "run", "--script", str(DATAFEEDS_DIR / "prediction_markets.py"),
            "delta", "--threshold", "5.0", "--limit", "15",
        ],
        "regime": ["uv", "run", "--script", str(DATAFEEDS_DIR / "cross_asset_regime.py"), "snapshot"],
        "crypto": ["uv", "run", "--script", str(DATAFEEDS_DIR / "crypto_positioning.py"), "dashboard", "--symbol", "BTC"],
        "ibit_opt": [
            "uv", "run", "--script", str(DATAFEEDS_DIR / "us_options.py"),
            "summary", "--symbol", "IBIT", "--expirations", "2", "--with-alpaca-quote",
        ],
    }

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {k: ex.submit(_run_json, cmd, 75) for k, cmd in jobs.items()}
        for k, fut in futs.items():
            try:
                res = fut.result()
                if isinstance(res, dict) and res.get("ok") is False:
                    errors[k] = str(res.get("error") or "returned ok=false")
                else:
                    results[k] = res.get("data") if isinstance(res, dict) and "data" in res else res
            except Exception as exc:
                errors[k] = str(exc)[:220]

    triggers: list[dict[str, Any]] = []

    def _emit(sig_key: str, severity: str, category: str, detail: str, payload: Any = None) -> None:
        if is_baseline or _cooldown_active(cooldowns, sig_key, now):
            return
        cooldowns[sig_key] = now_iso
        triggers.append({
            "key": sig_key,
            "severity": severity,
            "category": category,
            "detail": detail,
            "payload": payload,
        })

    # 1. Cross-asset macro & liquidity triggers
    regime_data = results.get("regime") or {}
    reg = regime_data.get("regime") or {}
    prev_overall = (prev.get("lastSnapshot") or {}).get("overallRegime")
    cur_overall = reg.get("overallRegime")
    if prev_overall and cur_overall and cur_overall != prev_overall:
        _emit(
            f"regime_flip:{cur_overall}",
            "high",
            "cross_asset_regime",
            f"Cross-asset regime flipped {prev_overall} -> {cur_overall} (riskScore={reg.get('riskScore')})",
            {"prev": prev_overall, "current": cur_overall, "drivers": reg.get("drivers")},
        )
    if (regime_data.get("market") or {}).get("derived", {}).get("vixBackwardation") is True:
        vix_r = regime_data["market"]["derived"].get("vixTermRatio")
        vix_px = (regime_data["market"].get("assets") or {}).get("vix", {}).get("close")
        _emit(
            "vix_backwardation",
            "high",
            "volatility_stress",
            f"VIX term structure inverted (VIX/VIX3M={vix_r}, VIX={vix_px})",
            {"vix": vix_px, "vixTermRatio": vix_r},
        )
    if reg.get("carryRegime") == "CARRY_UNWIND_ALERT":
        jpy = (regime_data.get("market") or {}).get("assets", {}).get("usdjpy")
        _emit("yen_carry_unwind", "high", "fx_carry", f"USDJPY sharp drop — carry unwind alert ({jpy})", jpy)

    # 2. Crypto microstructure triggers
    crypto_data = results.get("crypto") or {}
    fr = crypto_data.get("fundingRegime30d") or {}
    fr_z = fr.get("zScore")
    if isinstance(fr_z, (int, float)) and (fr_z <= -1.8 or fr_z >= 2.0):
        _emit(
            f"btc_funding_extreme:{'short' if fr_z < 0 else 'long'}",
            "medium",
            "crypto_positioning",
            f"BTC 30d funding extreme: latest={fr.get('latestAnnualPct')}% ann (z={fr_z}, pct={fr.get('percentile')}%)",
            fr,
        )

    gex_agg = (crypto_data.get("deribitOptionsGex") or {}).get("aggregate") or {}
    prev_gex_reg = (prev.get("lastSnapshot") or {}).get("deribitGammaRegime")
    cur_gex_reg = gex_agg.get("gammaRegime")
    if prev_gex_reg and cur_gex_reg and cur_gex_reg != prev_gex_reg:
        _emit(
            f"deribit_gex_flip:{cur_gex_reg}",
            "medium",
            "options_microstructure",
            f"Deribit BTC Gamma regime flipped {prev_gex_reg} -> {cur_gex_reg} (netGEX=${gex_agg.get('totalNetGex1pctUsd')}, flip={gex_agg.get('zeroGammaFlipStrike')})",
            gex_agg,
        )

    fng_val = ((crypto_data.get("fearAndGreed") or {}).get("latest") or {}).get("value")
    if isinstance(fng_val, int) and (fng_val <= 10 or fng_val >= 85):
        prev_fng = (prev.get("lastSnapshot") or {}).get("fngValue")
        if prev_fng is None or abs(fng_val - prev_fng) >= 5:
            _emit(
                f"fng_extreme:{'fear' if fng_val <= 10 else 'greed'}",
                "medium",
                "sentiment",
                f"Crypto Fear & Greed extreme shift: {prev_fng} -> {fng_val}",
                (crypto_data.get("fearAndGreed") or {}).get("latest"),
            )

    # 3. Liquid prediction-market probability jumps (>= 5pp)
    odds_data = results.get("odds") or {}
    for mv in (odds_data.get("movers") or [])[:5]:
        mkey = f"odds_jump:{mv.get('key')}"
        _emit(
            mkey,
            "high",
            "prediction_market",
            f"[{mv.get('venue')}] {mv.get('eventTitle')} / {mv.get('question')}: {mv.get('prevYesProbPct')}% -> {mv.get('yesProbPct')}% ({mv.get('deltaPp'):+.2f}pp)",
            mv,
        )

    # Persist compact latest snapshot
    ibit_near = (results.get("ibit_opt") or {}).get("nearest") or {}
    snapshot_summary = {
        "asOf": now_iso,
        "overallRegime": cur_overall,
        "riskScore": reg.get("riskScore"),
        "vixTermRatio": (regime_data.get("market") or {}).get("derived", {}).get("vixTermRatio"),
        "fedNetLiquidityBn": ((regime_data.get("fedLiquidity") or {}).get("latest") or {}).get("netLiquidityBn"),
        "btcTotalOiUsd": ((crypto_data.get("perp") or {}).get("summary") or {}).get("totalOpenInterestUsd"),
        "btcFundingAnnualPct": ((crypto_data.get("perp") or {}).get("summary") or {}).get("oiWeightedFundingAnnualPct"),
        "btcFundingZ30d": fr_z,
        "deribitGammaRegime": cur_gex_reg,
        "deribitZeroGammaFlip": gex_agg.get("zeroGammaFlipStrike"),
        "fngValue": fng_val,
        "ibitAlpacaLast": ((results.get("ibit_opt") or {}).get("alpacaQuote") or {}).get("last"),
        "ibitMaxPain": ibit_near.get("maxPainStrike"),
        "ibitRr25SkewPct": ibit_near.get("rr25SkewPct"),
        "wireArchivedTotal": (results.get("wire") or {}).get("totalArchived"),
        "wireAdded": (results.get("wire") or {}).get("addedCount"),
    }

    _save_state({
        "asOf": now_iso,
        "lastSnapshot": snapshot_summary,
        "cooldowns": cooldowns,
    })

    print(json.dumps({
        "ok": True,
        "asOf": now_iso,
        "isBaseline": is_baseline,
        "triggered": len(triggers) > 0,
        "triggerCount": len(triggers),
        "triggers": triggers,
        "snapshot": snapshot_summary,
        "errors": errors or None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
