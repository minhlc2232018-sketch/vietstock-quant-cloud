"""Comprehensive verification suite for the Multi-Asset Quantitative Trading System."""

import asyncio
import json
from pathlib import Path

from datetime import datetime, timedelta, timezone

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
from trading_system.macro_intel import build_macro_snapshot
from trading_system.market_hours import check_market_open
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


def test_upgraded_indicators_and_cross_validation_fields() -> None:
    provider = MarketDataProvider(prefer_live=False)
    raw_df, _ = provider.get_ohlcv("FPT", bars=120, force_simulated=True)
    ind = compute_indicators(raw_df)
    for col in (
        "supertrend_dir",
        "stoch_rsi_k",
        "stoch_rsi_d",
        "cmf_20",
        "bb_squeeze",
        "support_20",
        "resistance_20",
        "chandelier_long",
        "rsi_bull_div",
        "rsi_bear_div",
    ):
        assert col in ind.columns, f"Missing indicator {col}"

    sig = evaluate_signal(infer_instrument("FPT"), ind, capital_vnd=DEFAULT_CAPITAL_VND)
    assert sig.total_pillars == 5
    assert 0 <= sig.agreement_count <= sig.total_pillars
    assert sig.consensus_status in {"VERIFIED_ENTRY", "WATCHLIST", "VETOED_CONFLICT", "BLOCKED_MACRO"}
    assert sig.entry_zone_low <= sig.entry_price <= sig.entry_zone_high


def test_macro_filter_offline_no_fake_headlines_and_blocks_vn_in_crisis() -> None:
    macro = build_macro_snapshot(scan_rows=None, prefer_live=False)
    assert macro["macro_source"] == "offline_baseline"
    assert macro["headlines"] == []
    assert 0 <= macro["crisis_probability_score"] <= 100

    provider = MarketDataProvider(prefer_live=False)
    raw_df, _ = provider.get_ohlcv("HPG", bars=120, force_simulated=True)
    ind = compute_indicators(raw_df)
    crisis_ctx = {"macro_regime": "CRISIS_ALERT", "risk_multiplier": 0.30}
    sig = evaluate_signal(infer_instrument("HPG"), ind, capital_vnd=DEFAULT_CAPITAL_VND, macro_context=crisis_ctx)
    assert sig.direction != "LONG"


def test_crisis_regime_defense_blocks_vn_stock_buys_and_favors_gold() -> None:
    provider = MarketDataProvider(prefer_live=False)
    raw_df, _ = provider.get_ohlcv("HPG", bars=120, force_simulated=True)
    crash_df = raw_df.copy()
    for idx in range(len(crash_df) - 15, len(crash_df)):
        prev_close = float(crash_df.loc[idx - 1, "close"])
        new_close = prev_close * 0.96
        crash_df.loc[idx, "open"] = prev_close
        crash_df.loc[idx, "high"] = prev_close * 1.01
        crash_df.loc[idx, "low"] = new_close * 0.95
        crash_df.loc[idx, "close"] = new_close

    df_ind = compute_indicators(crash_df)
    assert detect_market_regime(df_ind, -1) == MarketRegime.CRISIS_SHOCK
    sig_hpg = evaluate_signal(infer_instrument("HPG"), df_ind, capital_vnd=DEFAULT_CAPITAL_VND)
    assert sig_hpg.direction != "LONG"
    assert sig_hpg.consensus_status == "BLOCKED_MACRO"

    gold_df, _ = provider.get_ohlcv("XAUUSD", bars=120, force_simulated=True)
    gold_crash = gold_df.copy()
    for idx in range(len(gold_crash) - 15, len(gold_crash)):
        prev_close = float(gold_crash.loc[idx - 1, "close"])
        new_close = prev_close * 0.96
        gold_crash.loc[idx, "open"] = prev_close
        gold_crash.loc[idx, "high"] = prev_close * 1.01
        gold_crash.loc[idx, "low"] = new_close * 0.95
        gold_crash.loc[idx, "close"] = new_close
    sig_gold = evaluate_signal(infer_instrument("XAUUSD"), compute_indicators(gold_crash), capital_vnd=DEFAULT_CAPITAL_VND)
    assert sig_gold.regime == MarketRegime.CRISIS_SHOCK


def test_cache_and_db_auto_cleanup(tmp_path: Path) -> None:
    provider = MarketDataProvider(prefer_live=False, max_cache_entries=3)
    for sym in ("HPG", "FPT", "VCB", "MBB", "SSI"):
        provider.get_ohlcv(sym, bars=80, force_simulated=True)
    assert len(provider._cache) <= 3
    assert provider.clear_cache() <= 3
    assert len(provider._cache) == 0

    db = TradingDatabase(tmp_path / "prune.db")
    for i in range(6):
        db.record_order(
            {
                "symbol": "HPG",
                "asset_class": "VN_STOCK",
                "side": "BUY",
                "order_type": "AUTO_ENTRY",
                "qty": 100,
                "price": 28000,
                "notional_vnd": 2800000,
                "fee_vnd": 4200,
                "tax_vnd": 0,
                "pnl_vnd": 0,
                "confidence": 65,
                "rationale": f"test {i}",
                "data_source": "test",
            }
        )
    deleted = db.prune_old_records(max_sims=2, max_orders=3)
    assert deleted == 3
    assert len(db.get_orders()) == 3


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
    assert res["current_signal"]["consensus_status"] in {"VERIFIED_ENTRY", "WATCHLIST", "VETOED_CONFLICT", "BLOCKED_MACRO"}


def test_crypto_and_commodity_live_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    import pandas as pd

    sample_df = pd.DataFrame(
        {
            "date": [f"2026-10-{i:02d}" for i in range(1, 31)] + [f"2026-11-{i:02d}" for i in range(1, 31)],
            "open": [100.0] * 60,
            "high": [102.0] * 60,
            "low": [98.0] * 60,
            "close": [101.0] * 60,
            "volume": [1000.0] * 60,
        }
    )

    provider = MarketDataProvider(prefer_live=True)
    # Force Binance hosts to return None (simulating HTTP 451 geo-block on US GitHub runners)
    monkeypatch.setattr(provider, "_fetch_binance_host", lambda *a, **k: None)
    monkeypatch.setattr(provider, "_fetch_coinbase", lambda *a, **k: sample_df.copy())
    df_c, src_c = provider.get_ohlcv("BTCUSDT", bars=100)
    assert src_c == "coinbase_live"
    assert len(df_c) == 60

    # Force Yahoo to return None for Gold -> must fall back to Stooq
    provider2 = MarketDataProvider(prefer_live=True)
    monkeypatch.setattr(provider2, "_fetch_yahoo", lambda *a, **k: None)
    monkeypatch.setattr(provider2, "_fetch_stooq", lambda *a, **k: sample_df.copy())
    df_g, src_g = provider2.get_ohlcv("XAUUSD", bars=100)
    assert src_g == "stooq_live"
    assert len(df_g) == 60


    # Verify _fetch_yahoo handles Python list volume with None values (pandas 3.x ndarray regression)
    class _FakeResp:
        status_code = 200

        def json(self):
            return {
                "chart": {
                    "result": [
                        {
                            "timestamp": [1730000000 + i * 86400 for i in range(65)],
                            "indicators": {
                                "quote": [
                                    {
                                        "open": [2600.0] * 65,
                                        "high": [2610.0] * 65,
                                        "low": [2590.0] * 65,
                                        "close": [2605.0] * 65,
                                        "volume": [None if i == 0 else 1200 for i in range(65)],
                                    }
                                ]
                            },
                        }
                    ]
                }
            }

    provider3 = MarketDataProvider(prefer_live=True)
    monkeypatch.setattr(provider3._session, "get", lambda *a, **k: _FakeResp())
    df_y, src_y = provider3.get_ohlcv("XAUUSD", bars=100)
    assert src_y == "yahoo_live"
    assert len(df_y) == 65
    assert float(df_y["volume"].iloc[0]) == 0.0


def test_official_exchange_trading_hours_gate(tmp_path: Path) -> None:
    ict = timezone(timedelta(hours=7))

    # Monday 2026-12-28 08:25 ICT: VN Stock & VN30F CLOSED; FX/Commodity/Crypto OPEN
    mon_0825 = datetime(2026, 12, 28, 8, 25, tzinfo=ict)
    assert check_market_open(AssetClass.VN_STOCK, mon_0825)["is_open"] is False
    assert check_market_open(AssetClass.VN_DERIVATIVE, mon_0825)["is_open"] is False
    assert check_market_open(AssetClass.FOREX, mon_0825)["is_open"] is True
    assert check_market_open(AssetClass.COMMODITY, mon_0825)["is_open"] is True
    assert check_market_open(AssetClass.CRYPTO, mon_0825)["is_open"] is True

    # Monday 08:50 ICT: VN30F ATO open, HOSE/HNX still closed until 09:00
    mon_0850 = datetime(2026, 12, 28, 8, 50, tzinfo=ict)
    assert check_market_open(AssetClass.VN_DERIVATIVE, mon_0850)["is_open"] is True
    assert check_market_open(AssetClass.VN_STOCK, mon_0850)["is_open"] is False

    # Monday 12:00 ICT: Lunch break CLOSED for VN Stock & VN30F
    mon_1200 = datetime(2026, 12, 28, 12, 0, tzinfo=ict)
    assert check_market_open(AssetClass.VN_STOCK, mon_1200)["is_open"] is False
    assert check_market_open(AssetClass.VN_DERIVATIVE, mon_1200)["is_open"] is False

    # Monday 10:00 ICT: VN Stock & VN30F OPEN
    mon_1000 = datetime(2026, 12, 28, 10, 0, tzinfo=ict)
    assert check_market_open(AssetClass.VN_STOCK, mon_1000)["is_open"] is True
    assert check_market_open(AssetClass.VN_DERIVATIVE, mon_1000)["is_open"] is True

    # Tuesday 05:30 ICT: CME Commodity daily maintenance break
    tue_0530 = datetime(2026, 12, 29, 5, 30, tzinfo=ict)
    assert check_market_open(AssetClass.COMMODITY, tue_0530)["is_open"] is False

    # Saturday 10:00 ICT: Everything CLOSED except Crypto 24/7
    sat_1000 = datetime(2026, 12, 26, 10, 0, tzinfo=ict)
    assert check_market_open(AssetClass.VN_STOCK, sat_1000)["is_open"] is False
    assert check_market_open(AssetClass.VN_DERIVATIVE, sat_1000)["is_open"] is False
    assert check_market_open(AssetClass.FOREX, sat_1000)["is_open"] is False
    assert check_market_open(AssetClass.COMMODITY, sat_1000)["is_open"] is False
    assert check_market_open(AssetClass.CRYPTO, sat_1000)["is_open"] is True

    # Verify auto-scan executes ZERO non-crypto orders on Saturday
    db = TradingDatabase(tmp_path / "sat_scan.db")
    provider = MarketDataProvider(prefer_live=False)
    run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=30.0,
        provider=provider,
        db=db,
        force_simulated=True,
        now_dt=sat_1000,
    )
    for o in db.get_orders():
        assert o["asset_class"] == "CRYPTO", f"Order executed while exchange closed: {o}"

    # Verify reset_all_data completely wipes tables
    db.reset_all_data()
    assert db.get_orders() == []
    assert db.get_positions() == []
    assert db.get_latest_scan() == []
    assert db.get_simulations() == []


def test_auto_scan_and_execute_persists_orders_and_positions(tmp_path: Path) -> None:
    db = TradingDatabase(tmp_path / "test_scan.db")
    provider = MarketDataProvider(prefer_live=False)
    ict = timezone(timedelta(hours=7))
    res = run_auto_scan_and_execute(
        capital_per_trade_vnd=100_000_000.0,
        min_confidence=48.0,
        provider=provider,
        db=db,
        force_simulated=True,
        now_dt=datetime(2026, 12, 28, 10, 0, tzinfo=ict),
    )
    assert res["total_scanned"] == 42
    assert len(db.get_latest_scan()) == 42
    for row in res["scan_results"]:
        assert "consensus_status" in row
        assert "agreement_count" in row


def _make_request(
    path: str,
    method: str = "GET",
    body: bytes = b"",
    path_params: dict | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
):
    from starlette.requests import Request

    req_headers = headers if headers is not None else [(b"content-type", b"application/json")]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": req_headers,
        "path_params": path_params or {},
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def test_web_api_auth_8385_and_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import trading_system.server as srv

    test_db = TradingDatabase(tmp_path / "api_test.db")
    test_provider = MarketDataProvider(prefer_live=False)
    monkeypatch.setattr(srv, "db", test_db)
    monkeypatch.setattr(srv, "provider", test_provider)

    auth_headers = [(b"content-type", b"application/json"), (b"x-app-password", b"8385")]

    async def _run_checks():
        # Unauthenticated blocked with 401
        r_unauth = await srv.api_overview(_make_request("/api/overview"))
        assert r_unauth.status_code == 401

        # Wrong password rejected
        r_bad_pw = await srv.api_login(_make_request("/api/login", method="POST", body=b'{"password":"0000"}'))
        assert r_bad_pw.status_code == 401

        # Default password 8385 accepted
        r_ok_pw = await srv.api_login(_make_request("/api/login", method="POST", body=b'{"password":"8385"}'))
        assert r_ok_pw.status_code == 200

        # Authorized overview & simulate & cache clear
        r_ov = await srv.api_overview(_make_request("/api/overview", headers=auth_headers))
        assert r_ov.status_code == 200
        ov = json.loads(r_ov.body.decode("utf-8"))
        assert len(ov["vn_watchlist"]) == 30
        assert len(ov["global_universe"]) == 12
        assert "macro_intel" in ov

        sim_payload = json.dumps({"symbol": "FPT", "capital_vnd": 100000000, "bars": 180, "force_simulated": True}).encode("utf-8")
        r_sim = await srv.api_simulate(_make_request("/api/simulate", method="POST", body=sim_payload, headers=auth_headers))
        assert r_sim.status_code == 200
        assert json.loads(r_sim.body.decode("utf-8"))["symbol"] == "FPT"

        r_clr = await srv.api_clear_cache(_make_request("/api/cache/clear", method="POST", headers=auth_headers))
        assert r_clr.status_code == 200

    asyncio.run(_run_checks())
