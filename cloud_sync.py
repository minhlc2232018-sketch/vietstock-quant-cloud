"""Cloud synchronization script for GitHub Actions -> GitHub Pages (`docs/data/cloud_state.json`)."""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

# Allow running both as `python -m trading_system.cloud_sync` and `python cloud_sync.py` at repo root
if __package__ in (None, ""):
    _pkg_dir = Path(__file__).resolve().parent
    if "trading_system" not in sys.modules:
        _spec = importlib.util.spec_from_file_location(
            "trading_system",
            _pkg_dir / "__init__.py",
            submodule_search_locations=[str(_pkg_dir)],
        )
        _mod = importlib.util.module_from_spec(_spec)
        sys.modules["trading_system"] = _mod
        assert _spec and _spec.loader
        _spec.loader.exec_module(_mod)
    __package__ = "trading_system"

from .config import DEFAULT_CAPITAL_VND, GLOBAL_MULTI_ASSET_UNIVERSE, VN_SECTOR_WATCHLIST
from .data_provider import MarketDataProvider
from .database import TradingDatabase
from .indicators import compute_indicators
from .macro_intel import build_macro_snapshot
from .market_hours import get_all_market_statuses
from .simulator import run_auto_scan_and_execute
from .strategies import evaluate_signal


DOCS_DATA_PATH = Path(__file__).resolve().parent / "docs" / "data" / "cloud_state.json"


def build_cloud_state(
    force_simulated: bool = False,
    reset_all: bool = False,
    prices_only: bool = False,
) -> Dict[str, Any]:
    provider = MarketDataProvider(prefer_live=not force_simulated)
    db = TradingDatabase()
    vn_tz = timezone(timedelta(hours=7))
    now_ict = datetime.now(vn_tz)
    updated_at = now_ict.strftime("%Y-%m-%d %H:%M:%S ICT")

    if reset_all:
        db.reset_all_data()

    # Step 1: Macro & geopolitical intelligence
    macro_pre = build_macro_snapshot(scan_rows=None, prefer_live=not force_simulated)

    market_statuses = get_all_market_statuses(now_ict)
    ohlcv_cache: Dict[str, Any] = {}
    sources: Dict[str, str] = {}

    if reset_all or prices_only:
        # Refresh live market prices & read-only signals WITHOUT executing any orders
        universe = VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE
        scan_rows = []
        for inst in universe:
            df, src = provider.get_ohlcv(inst.symbol, bars=200, force_simulated=force_simulated)
            ohlcv_cache[inst.symbol] = df.tail(160).to_dict(orient="records")
            sources[inst.symbol] = src
            ind = compute_indicators(df)
            sig = evaluate_signal(inst, ind, capital_vnd=DEFAULT_CAPITAL_VND, idx=-1, macro_context=macro_pre)
            m_stat = market_statuses[inst.asset_class.value]
            scan_rows.append(
                {
                    "symbol": inst.symbol,
                    "name": inst.name,
                    "asset_class": inst.asset_class.value,
                    "sector": inst.sector,
                    "category": inst.category,
                    "price": sig.price,
                    "regime": sig.regime.value,
                    "action": sig.action.value,
                    "direction": sig.direction,
                    "confidence": sig.confidence,
                    "composite_score": sig.composite_score,
                    "entry_price": sig.entry_price,
                    "entry_zone_low": sig.entry_zone_low,
                    "entry_zone_high": sig.entry_zone_high,
                    "stop_loss": sig.stop_loss,
                    "take_profit_1": sig.take_profit_1,
                    "take_profit_2": sig.take_profit_2,
                    "risk_reward": sig.risk_reward,
                    "agreement_count": sig.agreement_count,
                    "total_pillars": sig.total_pillars,
                    "consensus_status": sig.consensus_status,
                    "veto_flags": sig.veto_flags,
                    "sub_scores": sig.sub_scores,
                    "reasons": sig.reasons,
                    "data_source": src,
                    "market_open": bool(m_stat["is_open"]),
                    "market_session": str(m_stat["session_name"]),
                    "next_open": str(m_stat["next_open"]),
                }
            )
        macro_final = build_macro_snapshot(scan_rows=scan_rows, prefer_live=not force_simulated)
        prev_reset = updated_at
        if not reset_all and DOCS_DATA_PATH.exists():
            try:
                prev_reset = json.loads(DOCS_DATA_PATH.read_text(encoding="utf-8")).get("reset_epoch", updated_at)
            except Exception:
                prev_reset = updated_at
        provider.clear_cache()
        gc.collect()
        payload = {
            "reset_epoch": prev_reset,
            "updated_at": updated_at,
            "dominant_regime": macro_final["macro_regime"],
            "total_scanned": len(scan_rows),
            "blocked_out_of_hours_count": 0,
            "market_statuses": market_statuses,
            "macro_intel": macro_final,
            "latest_scan": sorted(scan_rows, key=lambda x: x["confidence"], reverse=True),
            "positions": [] if reset_all else db.get_positions(),
            "orders": [] if reset_all else db.get_orders(limit=80),
            "sources": sources,
            "ohlcv_cache": ohlcv_cache,
        }
        DOCS_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        DOCS_DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return payload

    # Full trading scan (respecting official exchange trading hours)
    scan_res = run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=55.0,
        provider=provider,
        db=db,
        force_simulated=force_simulated,
        macro_context=macro_pre,
        now_dt=now_ict,
    )
    macro_final = build_macro_snapshot(scan_rows=scan_res["scan_results"], prefer_live=not force_simulated)

    for inst in VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE:
        df, src = provider.get_ohlcv(inst.symbol, bars=200, force_simulated=force_simulated)
        ohlcv_cache[inst.symbol] = df.tail(160).to_dict(orient="records")
        sources[inst.symbol] = src

    prev_reset = updated_at
    if DOCS_DATA_PATH.exists():
        try:
            prev_reset = json.loads(DOCS_DATA_PATH.read_text(encoding="utf-8")).get("reset_epoch", updated_at)
        except Exception:
            prev_reset = updated_at

    db.prune_old_records(max_sims=100, max_orders=300)
    provider.clear_cache()
    gc.collect()

    payload = {
        "reset_epoch": prev_reset,
        "updated_at": updated_at,
        "dominant_regime": scan_res["dominant_regime"],
        "total_scanned": scan_res["total_scanned"],
        "blocked_out_of_hours_count": scan_res["blocked_out_of_hours_count"],
        "market_statuses": scan_res["market_statuses"],
        "macro_intel": macro_final,
        "latest_scan": scan_res["scan_results"],
        "positions": db.get_positions(),
        "orders": db.get_orders(limit=80),
        "sources": sources,
        "ohlcv_cache": ohlcv_cache,
    }
    DOCS_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DOCS_DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Vietstock Quant state for GitHub Pages")
    parser.add_argument("--offline", action="store_true", help="Force calibrated offline data")
    parser.add_argument("--reset", action="store_true", help="Wipe orders/positions/DB and keep fresh live price feeds")
    parser.add_argument("--prices-only", action="store_true", help="Refresh live prices & signals without executing orders")
    args = parser.parse_args()
    res = build_cloud_state(force_simulated=args.offline, reset_all=args.reset, prices_only=args.prices_only)
    from collections import Counter
    src_counts = dict(Counter(res["sources"].values()))
    print(
        f"Cloud state written -> Scanned: {res['total_scanned']} | Orders: {len(res['orders'])} | "
        f"Sources: {src_counts} | Updated: {res['updated_at']}"
    )


if __name__ == "__main__":
    main()
