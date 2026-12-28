"""Comprehensive verification suite for the Multi-Asset Quantitative Trading System."""

import asyncio
import json
from pathlib import Path

import pandas as pd
import pytest

from trading_system.config import (
    AssetClass,
    DEFAULT_CAPITAL_VND,
    GLOBAL_MULTI_ASSET_UNIVERSE,
    StockCategory,
    VN_SECTOR_WATCHLIST,
)
from trading_system.data_provider import MarketDataProvider, infer_instrument
from trading_system.database import TradingDatabase
from trading_system.indicators import compute_indicators
from trading_system.simulator import run_auto_scan_and_execute, simulate_100m_vnd
from trading_system.strategies import MarketRegime, detect_market_regime, evaluate_signal


def test_vn_sector_watchlist_has_10_sectors_3_roles_each() -> None:
    assert len(VN_SECTOR_WATCHLIST) == 30
    sectors = {}
    symbols = set()
    for inst in VN_SECTOR_WATCHLIST:
        assert inst.symbol not in symbols, f"Duplicate ticker {inst.symbol}"
        symbols.add(inst.symbol)
        sectors.setdefault(inst.sector, set()).add(inst.category)

    assert len(sectors) == 10
    expected_roles = {
        StockCategory.VALUE.value,
        StockCategory.SWING.value,
        StockCategory.PROFITABILITY.value,
    }
    for sector, roles in sectors.items():
        assert roles == expected_roles, f"Sector {sector} missing roles: {roles}"


def test_multi_asset_coverage_all_5_classes() -> None:
    all_assets = VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE
    classes = {inst.asset_class for inst in all_assets}
    assert classes == {
        AssetClass.VN_STOCK,
        AssetClass.VN_DERIVATIVE,
        AssetClass.FOREX,
        AssetClass.CRYPTO,
        AssetClass.COMMODITY,
    }


def test_crisis_regime_defense_blocks_vn_stock_buys_and_favors_gold() -> None:
    provider = MarketDataProvider(prefer_live=False)
    raw_df, _ = provider.get_ohlcv("HPG", bars=120, force_simulated=True)
    # Inject a 2008/2022-style crisis crash in the final 15 bars
    crash_df = raw_df.copy()
    for idx in range(len(crash_df) - 15, len(crash_df)):
        prev_close = float(crash_df.loc[idx - 1, "close"])
        new_close = prev_close * 0.96
        crash_df.loc[idx, "open"] = prev_close
        crash_df.loc[idx, "high"] = prev_close * 1.01
        crash_df.loc[idx, "low"] = new_close * 0.95
        crash_df.loc[idx, "close"] = new_close

    df_ind = compute_indicators(crash_df)
    regime = detect_market_regime(df_ind, -1)
    assert regime == MarketRegime.CRISIS_SHOCK

    sig_hpg = evaluate_signal(infer_instrument("HPG"), df_ind, capital_vnd=DEFAULT_CAPITAL_VND)
    assert sig_hpg.direction != "LONG"

    gold_df, _ = provider.get_ohlcv("XAUUSD", bars=120, force_simulated=True)
    gold_crash = gold_df.copy()
    for idx in range(len(gold_crash) - 15, len(gold_crash)):
        prev_close = float(gold_crash.loc[idx - 1, "close"])
        new_close = prev_close * 0.96
        gold_crash.loc[idx, "open"] = prev_close
        gold_crash.loc[idx, "high"] = prev_close * 1.01
        gold_crash.loc[idx, "low"] = new_close * 0.95
        gold_crash.loc[idx, "close"] = new_close
    gold_ind = compute_indicators(gold_crash)
    sig_gold = evaluate_signal(infer_instrument("XAUUSD"), gold_ind, capital_vnd=DEFAULT_CAPITAL_VND)
    assert sig_gold.regime == MarketRegime.CRISIS_SHOCK


@pytest.mark.parametrize("symbol", ["HPG", "VN30F1M", "EURUSD", "BTCUSDT", "XAUUSD"])
def test_simulate_100m_vnd_across_all_asset_classes(tmp_path: Path, symbol: str) -> None:
    db = TradingDatabase(tmp_path / "test_sim.db")
    provider = MarketDataProvider(prefer_live=False)
    res = simulate_100m_vnd(
        symbol=symbol,
        capital_vnd=100_000_000.0,
        bars=200,
        provider=provider,
        db=db,
        force_simulated=True,
    )
    assert res["symbol"] == symbol
    assert res["initial_capital_vnd"] == 100_000_000.0
    assert res["final_capital_vnd"] > 0
    assert res["simulation_id"] >= 1
    assert len(res["equity_curve"]) > 10
    assert res["current_signal"]["entry_price"] > 0
    assert res["current_signal"]["stop_loss"] > 0
    assert res["current_signal"]["take_profit_1"] > 0

    # Verify DB persistence & CSV export
    sims = db.get_simulations()
    assert len(sims) == 1
    assert (db.export_dir / "simulations_summary.csv").exists()


def test_auto_scan_and_execute_persists_orders_and_positions(tmp_path: Path) -> None:
    db = TradingDatabase(tmp_path / "test_scan.db")
    provider = MarketDataProvider(prefer_live=False)
    res = run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=48.0,
        provider=provider,
        db=db,
        force_simulated=True,
    )
    assert res["total_scanned"] == 42
    assert res["executed_orders_count"] >= 1
    assert len(db.get_orders()) == res["executed_orders_count"]
    assert len(db.get_positions(status="OPEN")) >= 1
    assert len(db.get_latest_scan()) == 42
    assert (db.export_dir / "auto_orders.csv").exists()
    assert (db.export_dir / "watchlist_signals.csv").exists()


def _make_request(path: str, method: str = "GET", body: bytes = b"", path_params: dict | None = None):
    from starlette.requests import Request

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
        "path_params": path_params or {},
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def test_web_api_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import trading_system.server as srv

    test_db = TradingDatabase(tmp_path / "api_test.db")
    test_provider = MarketDataProvider(prefer_live=False)
    monkeypatch.setattr(srv, "db", test_db)
    monkeypatch.setattr(srv, "provider", test_provider)

    async def _run_checks():
        r_home = await srv.index_page(_make_request("/"))
        assert r_home.status_code == 200
        assert "VIETSTOCK QUANT TERMINAL" in r_home.body.decode("utf-8")

        r_ov = await srv.api_overview(_make_request("/api/overview"))
        assert r_ov.status_code == 200
        ov = json.loads(r_ov.body.decode("utf-8"))
        assert len(ov["vn_watchlist"]) == 30
        assert len(ov["global_universe"]) == 12
        assert len(ov["crises"]) == 6
        assert len(ov["quant_methods"]) == 6

        sim_payload = json.dumps({"symbol": "FPT", "capital_vnd": 100000000, "bars": 180, "force_simulated": True}).encode("utf-8")
        r_sim = await srv.api_simulate(_make_request("/api/simulate", method="POST", body=sim_payload))
        assert r_sim.status_code == 200
        sim_data = json.loads(r_sim.body.decode("utf-8"))
        assert sim_data["symbol"] == "FPT"
        assert sim_data["initial_capital_vnd"] == 100000000

        scan_payload = json.dumps({"min_confidence": 50, "force_simulated": True}).encode("utf-8")
        r_scan = await srv.api_autoscan(_make_request("/api/autoscan", method="POST", body=scan_payload))
        assert r_scan.status_code == 200
        assert json.loads(r_scan.body.decode("utf-8"))["total_scanned"] == 42

        r_csv = await srv.api_export_csv(
            _make_request("/api/export/auto_orders.csv", path_params={"filename": "auto_orders.csv"})
        )
        assert r_csv.status_code == 200

    asyncio.run(_run_checks())
