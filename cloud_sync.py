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

from .config import GLOBAL_MULTI_ASSET_UNIVERSE, VN_SECTOR_WATCHLIST
from .data_provider import MarketDataProvider
from .database import TradingDatabase
from .macro_intel import build_macro_snapshot
from .market_hours import get_all_market_statuses
from .simulator import run_auto_scan_and_execute


DOCS_DATA_PATH = Path(__file__).resolve().parent / "docs" / "data" / "cloud_state.json"


def build_cloud_state(force_simulated: bool = False, reset_all: bool = False) -> Dict[str, Any]:
    provider = MarketDataProvider(prefer_live=not force_simulated)
    db = TradingDatabase()
    vn_tz = timezone(timedelta(hours=7))
    now_ict = datetime.now(vn_tz)

    if reset_all:
        db.reset_all_data()
        macro_clean = build_macro_snapshot(scan_rows=None, prefer_live=not force_simulated)
        payload = {
            "reset_epoch": now_ict.isoformat(),
            "updated_at": now_ict.strftime("%Y-%m-%d %H:%M:%S ICT"),
            "dominant_regime": "NEUTRAL_CAUTIOUS",
            "total_scanned": 0,
            "market_statuses": get_all_market_statuses(now_ict),
            "macro_intel": macro_clean,
            "latest_scan": [],
            "positions": [],
            "orders": [],
            "sources": {},
            "ohlcv_cache": {},
        }
        DOCS_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        DOCS_DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return payload

    # Step 1: Build live macro & geopolitical intelligence first to gate signals
    macro_pre = build_macro_snapshot(scan_rows=None, prefer_live=not force_simulated)

    # Step 2: Run 42-asset cross-validated scanner with strict exchange trading-hours gate
    scan_res = run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=55.0,
        provider=provider,
        db=db,
        force_simulated=force_simulated,
        macro_context=macro_pre,
        now_dt=now_ict,
    )

    # Step 3: Enrich macro snapshot with actual internal cross-asset breadth
    macro_final = build_macro_snapshot(
        scan_rows=scan_res["scan_results"],
        prefer_live=not force_simulated,
    )

    # Step 4: Store compact 160-bar OHLCV cache for lean web/mobile bandwidth
    ohlcv_cache: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    for inst in VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE:
        df, src = provider.get_ohlcv(inst.symbol, bars=200, force_simulated=force_simulated)
        ohlcv_cache[inst.symbol] = df.tail(160).to_dict(orient="records")
        sources[inst.symbol] = src

    # Preserve reset_epoch if present
    prev_reset = ""
    if DOCS_DATA_PATH.exists():
        try:
            prev_reset = json.loads(DOCS_DATA_PATH.read_text(encoding="utf-8")).get("reset_epoch", "")
        except Exception:
            prev_reset = ""

    db.prune_old_records(max_sims=100, max_orders=300)
    provider.clear_cache()
    gc.collect()

    updated_at = now_ict.strftime("%Y-%m-%d %H:%M:%S ICT")
    payload = {
        "reset_epoch": prev_reset or updated_at,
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
    DOCS_DATA_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Vietstock Quant state for GitHub Pages")
    parser.add_argument("--offline", action="store_true", help="Force calibrated offline data")
    parser.add_argument("--reset", action="store_true", help="Wipe all existing data and start fresh from zero")
    args = parser.parse_args()
    res = build_cloud_state(force_simulated=args.offline, reset_all=args.reset)
    if args.reset:
        print(f"ALL DATA RESET cleanly at {res['updated_at']} -> {DOCS_DATA_PATH}")
    else:
        macro = res["macro_intel"]
        print(
            f"Cloud state written to {DOCS_DATA_PATH} | Scanned: {res['total_scanned']} | "
            f"Blocked(OOH): {res['blocked_out_of_hours_count']} | "
            f"Macro: {macro['macro_regime']} ({macro['crisis_probability_score']}/100) | Updated: {res['updated_at']}"
        )


if __name__ == "__main__":
    main()
