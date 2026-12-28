"""Cloud synchronization script for GitHub Actions -> GitHub Pages (`docs/data/cloud_state.json`)."""

from __future__ import annotations

import argparse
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
from .simulator import run_auto_scan_and_execute


DOCS_DATA_PATH = Path(__file__).resolve().parent / "docs" / "data" / "cloud_state.json"


def build_cloud_state(force_simulated: bool = False) -> Dict[str, Any]:
    provider = MarketDataProvider(prefer_live=not force_simulated)
    db = TradingDatabase()

    scan_res = run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=55.0,
        provider=provider,
        db=db,
        force_simulated=force_simulated,
    )

    ohlcv_cache: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    for inst in VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE:
        df, src = provider.get_ohlcv(inst.symbol, bars=240, force_simulated=force_simulated)
        ohlcv_cache[inst.symbol] = df.tail(240).to_dict(orient="records")
        sources[inst.symbol] = src

    vn_tz = timezone(timedelta(hours=7))
    updated_at = datetime.now(vn_tz).strftime("%Y-%m-%d %H:%M:%S ICT")

    payload = {
        "updated_at": updated_at,
        "dominant_regime": scan_res["dominant_regime"],
        "total_scanned": scan_res["total_scanned"],
        "latest_scan": scan_res["scan_results"],
        "positions": db.get_positions(),
        "orders": db.get_orders(limit=100),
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
    args = parser.parse_args()
    res = build_cloud_state(force_simulated=args.offline)
    print(f"Cloud state written to {DOCS_DATA_PATH} | Scanned: {res['total_scanned']} | Updated: {res['updated_at']}")


if __name__ == "__main__":
    main()
