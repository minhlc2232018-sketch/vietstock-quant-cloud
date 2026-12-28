"""Market data provider with Vietstock Finance integration and calibrated simulation fallback."""

from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from .config import (
    ALL_INSTRUMENTS,
    AssetClass,
    InstrumentInfo,
    MARKET_SPECS,
)


def infer_instrument(symbol: str) -> InstrumentInfo:
    """Resolve a symbol from the curated universe or infer its asset class dynamically."""
    clean = symbol.strip().upper()
    if clean in ALL_INSTRUMENTS:
        return ALL_INSTRUMENTS[clean]

    if clean.startswith("VN30F"):
        return InstrumentInfo(
            symbol=clean,
            name=f"Hợp đồng tương lai {clean}",
            asset_class=AssetClass.VN_DERIVATIVE,
            sector="Phái sinh VN30",
            category="Long/Short T+0",
            exchange="HNX-DERIV",
            base_price=1_345.0,
            daily_vol=0.014,
            beta=1.15,
        )
    if clean.endswith("USDT") or clean in {"BTC", "ETH", "SOL", "BNB", "XRP"}:
        sym = clean if clean.endswith("USDT") else f"{clean}USDT"
        return InstrumentInfo(
            symbol=sym,
            name=f"Crypto {sym}",
            asset_class=AssetClass.CRYPTO,
            sector="Tiền điện tử",
            category="Crypto Spot",
            exchange="BINANCE-SPOT",
            base_price=100.0,
            daily_vol=0.038,
            beta=2.0,
            binance_symbol=sym,
        )
    if clean in {"XAUUSD", "XAGUSD", "WTI", "BRENT", "GOLD", "OIL"}:
        return InstrumentInfo(
            symbol=clean,
            name=f"Hàng hóa {clean}",
            asset_class=AssetClass.COMMODITY,
            sector="Hàng hóa",
            category="Commodity",
            exchange="COMMODITY-GLOBAL",
            base_price=2_640.0 if "XAU" in clean or "GOLD" in clean else 72.0,
            daily_vol=0.015,
            beta=0.3,
        )
    if len(clean) == 6 and clean[:3].isalpha() and clean[3:].isalpha() and any(
        ccy in clean for ccy in ("USD", "EUR", "JPY", "GBP", "AUD", "CHF", "CAD")
    ):
        return InstrumentInfo(
            symbol=clean,
            name=f"Cặp ngoại hối {clean[:3]}/{clean[3:]}",
            asset_class=AssetClass.FOREX,
            sector="Ngoại hối",
            category="Forex",
            exchange="FX-INTERBANK",
            base_price=150.0 if "JPY" in clean else 1.10,
            daily_vol=0.006,
            beta=0.4,
        )

    # Default: Vietnam stock ticker (3 uppercase letters)
    return InstrumentInfo(
        symbol=clean,
        name=f"Cổ phiếu {clean}",
        asset_class=AssetClass.VN_STOCK,
        sector="Thị trường Việt Nam",
        category="Cổ phiếu tùy chọn",
        exchange="HOSE",
        base_price=25_000.0,
        daily_vol=0.022,
        pe_ratio=14.0,
        pb_ratio=1.6,
        roe_pct=14.0,
        debt_to_equity=0.7,
        beta=1.1,
        yahoo_ticker=f"{clean}.VN",
    )


class MarketDataProvider:
    """Fetches live OHLCV data from Vietstock/Binance/Yahoo with calibrated offline fallback."""

    def __init__(self, timeout_sec: float = 3.5, prefer_live: bool = True, max_cache_entries: int = 48) -> None:
        self.timeout_sec = timeout_sec
        self.prefer_live = prefer_live
        self.max_cache_entries = max_cache_entries
        self._cache: Dict[Tuple[str, int], Tuple[pd.DataFrame, str, float]] = {}
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://finance.vietstock.vn/",
                "Origin": "https://finance.vietstock.vn",
            }
        )

    def prune_cache(self, ttl_sec: float = 180.0) -> int:
        """Evict expired and oldest cached DataFrames to keep RAM footprint bounded."""
        now_ts = time.time()
        expired = [k for k, (_, _, ts) in self._cache.items() if now_ts - ts >= ttl_sec]
        for k in expired:
            self._cache.pop(k, None)
        removed = len(expired)
        if len(self._cache) > self.max_cache_entries:
            ordered = sorted(self._cache.items(), key=lambda kv: kv[1][2])
            excess = len(self._cache) - self.max_cache_entries
            for k, _ in ordered[:excess]:
                self._cache.pop(k, None)
                removed += 1
        return removed

    def clear_cache(self) -> int:
        count = len(self._cache)
        self._cache.clear()
        return count

    def get_ohlcv(
        self,
        symbol: str,
        bars: int = 240,
        force_simulated: bool = False,
    ) -> Tuple[pd.DataFrame, str]:
        """Return (DataFrame[date, open, high, low, close, volume], data_source)."""
        self.prune_cache()
        inst = infer_instrument(symbol)
        cache_key = (inst.symbol, bars)
        now_ts = time.time()

        if not force_simulated and cache_key in self._cache:
            cached_df, cached_src, ts = self._cache[cache_key]
            if now_ts - ts < 180:  # 3-minute memory cache
                return cached_df.copy(), cached_src

        if self.prefer_live and not force_simulated:
            live_result = self._try_fetch_live(inst, bars)
            if live_result is not None:
                df_live, src = live_result
                self._cache[cache_key] = (df_live.copy(), src, now_ts)
                self.prune_cache()
                return df_live, src

        df_sim = self._generate_calibrated_ohlcv(inst, bars)
        src = "calibrated_simulation"
        self._cache[cache_key] = (df_sim.copy(), src, now_ts)
        self.prune_cache()
        return df_sim, src

    def _try_fetch_live(self, inst: InstrumentInfo, bars: int) -> Optional[Tuple[pd.DataFrame, str]]:
        """Attempt live public endpoints without failing if offline/blocked."""
        if inst.asset_class in (AssetClass.VN_STOCK, AssetClass.VN_DERIVATIVE):
            df = self._fetch_vietstock_tv(inst.symbol, bars)
            if df is not None and len(df) >= 60:
                return df, "vietstock_live"
            if inst.yahoo_ticker:
                df_y = self._fetch_yahoo(inst.yahoo_ticker, bars)
                if df_y is not None and len(df_y) >= 60:
                    return df_y, "yahoo_live"
        elif inst.asset_class == AssetClass.CRYPTO:
            sym = inst.binance_symbol or inst.symbol
            df_b = self._fetch_binance(sym, bars)
            if df_b is not None and len(df_b) >= 60:
                return df_b, "binance_live"
        elif inst.yahoo_ticker:
            df_y = self._fetch_yahoo(inst.yahoo_ticker, bars)
            if df_y is not None and len(df_y) >= 60:
                return df_y, "yahoo_live"
        return None

    def _fetch_vietstock_tv(self, symbol: str, bars: int) -> Optional[pd.DataFrame]:
        """Query Vietstock's TradingView-compatible public history endpoint."""
        try:
            end_ts = int(time.time())
            start_ts = end_ts - int(bars * 1.6 * 86400)
            url = "https://api.vietstock.vn/tvnew/history"
            params = {
                "symbol": symbol,
                "resolution": "D",
                "from": start_ts,
                "to": end_ts,
            }
            resp = self._session.get(url, params=params, timeout=self.timeout_sec)
            if resp.status_code != 200:
                return None
            payload = resp.json()
            if payload.get("s") != "ok" or not payload.get("t"):
                return None
            df = pd.DataFrame(
                {
                    "date": pd.to_datetime(payload["t"], unit="s").strftime("%Y-%m-%d"),
                    "open": pd.to_numeric(payload["o"], errors="coerce"),
                    "high": pd.to_numeric(payload["h"], errors="coerce"),
                    "low": pd.to_numeric(payload["l"], errors="coerce"),
                    "close": pd.to_numeric(payload["c"], errors="coerce"),
                    "volume": pd.to_numeric(payload["v"], errors="coerce"),
                }
            ).dropna()
            # Vietstock TV sometimes reports VN stock prices in thousands (e.g. 27.9 -> 27,900)
            if symbol in ALL_INSTRUMENTS and ALL_INSTRUMENTS[symbol].asset_class == AssetClass.VN_STOCK:
                if not df.empty and df["close"].median() < 1000:
                    for col in ("open", "high", "low", "close"):
                        df[col] = df[col] * 1000.0
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _fetch_binance(self, symbol: str, bars: int) -> Optional[pd.DataFrame]:
        try:
            url = "https://api.binance.com/api/v3/klines"
            params = {"symbol": symbol, "interval": "1d", "limit": min(bars, 1000)}
            resp = self._session.get(url, params=params, timeout=self.timeout_sec)
            if resp.status_code != 200:
                return None
            rows = resp.json()
            if not isinstance(rows, list) or not rows:
                return None
            df = pd.DataFrame(
                [
                    {
                        "date": datetime.utcfromtimestamp(r[0] / 1000).strftime("%Y-%m-%d"),
                        "open": float(r[1]),
                        "high": float(r[2]),
                        "low": float(r[3]),
                        "close": float(r[4]),
                        "volume": float(r[5]),
                    }
                    for r in rows
                ]
            )
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _fetch_yahoo(self, ticker: str, bars: int) -> Optional[pd.DataFrame]:
        try:
            rng = "2y" if bars > 200 else "1y"
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
            params = {"range": rng, "interval": "1d"}
            resp = self._session.get(url, params=params, timeout=self.timeout_sec)
            if resp.status_code != 200:
                return None
            data = resp.json()
            res = data["chart"]["result"][0]
            ts_list = res["timestamp"]
            quote = res["indicators"]["quote"][0]
            df = pd.DataFrame(
                {
                    "date": pd.to_datetime(ts_list, unit="s").strftime("%Y-%m-%d"),
                    "open": quote["open"],
                    "high": quote["high"],
                    "low": quote["low"],
                    "close": quote["close"],
                    "volume": quote.get("volume", [0] * len(ts_list)),
                }
            ).dropna()
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _generate_calibrated_ohlcv(self, inst: InstrumentInfo, bars: int) -> pd.DataFrame:
        """Generate realistic multi-regime OHLCV bars calibrated to instrument microstructure."""
        digest = hashlib.sha256(inst.symbol.encode("utf-8")).hexdigest()
        seed = int(digest[:8], 16)
        rng = np.random.default_rng(seed)

        spec = MARKET_SPECS[inst.asset_class]
        daily_vol = inst.daily_vol
        base_price = inst.base_price

        # Build multi-cycle market structure (accumulation -> trend -> pullback -> breakout)
        # so quantitative strategies have rich realistic setups across the universe.
        t = np.arange(bars, dtype=float)
        cycle_phase = (seed % 360) * np.pi / 180.0
        macro_wave = 0.0008 * np.sin(2 * np.pi * t / 75.0 + cycle_phase)
        swing_wave = 0.0012 * np.sin(2 * np.pi * t / 28.0 + cycle_phase * 1.7)
        drift = 0.00045 if inst.category in ("Dẫn đầu lợi nhuận", "Safe Haven / Trú ẩn", "Crypto Benchmark") else 0.00025

        # Inject occasional volatility clusters & breakouts
        shocks = np.zeros(bars)
        for idx in range(30, bars, 45):
            shocks[idx : min(idx + 4, bars)] = rng.normal(0.0, daily_vol * 0.85, size=min(4, bars - idx))

        noise = rng.normal(0.0, daily_vol, size=bars)
        returns = drift + macro_wave + swing_wave + noise + shocks

        if spec.daily_limit_pct > 0:
            returns = np.clip(returns, -spec.daily_limit_pct * 0.95, spec.daily_limit_pct * 0.95)

        closes = np.empty(bars, dtype=float)
        closes[0] = base_price * 0.88
        for i in range(1, bars):
            closes[i] = max(closes[i - 1] * (1.0 + returns[i]), spec.tick_size)

        # Normalize final price near base_price scale while preserving realistic dynamics
        scale_factor = base_price / float(np.median(closes[-40:]))
        closes = closes * scale_factor

        opens = np.roll(closes, 1)
        opens[0] = closes[0] * (1.0 - returns[0] * 0.5)
        opens[1:] = closes[:-1] * (1.0 + rng.normal(0.0, daily_vol * 0.18, size=bars - 1))

        spread = np.abs(rng.normal(daily_vol * 0.65, daily_vol * 0.28, size=bars))
        highs = np.maximum(opens, closes) * (1.0 + spread)
        lows = np.minimum(opens, closes) * (1.0 - spread * 0.95)

        # Round to market tick size
        tick = spec.tick_size
        decimals = 4 if tick < 0.01 else (2 if tick < 1 else 0)
        opens = np.round(np.round(opens / tick) * tick, decimals)
        highs = np.round(np.round(highs / tick) * tick, decimals)
        lows = np.round(np.round(lows / tick) * tick, decimals)
        closes = np.round(np.round(closes / tick) * tick, decimals)

        # Ensure high >= max(open, close) and low <= min(open, close)
        highs = np.maximum(highs, np.maximum(opens, closes))
        lows = np.minimum(lows, np.minimum(opens, closes))

        base_vol = 2_500_000 if inst.asset_class == AssetClass.VN_STOCK else (
            180_000 if inst.asset_class == AssetClass.VN_DERIVATIVE else 45_000
        )
        vol_mult = 1.0 + 18.0 * np.abs(returns) + np.abs(rng.normal(0, 0.35, size=bars))
        volumes = np.round(base_vol * vol_mult, 2)

        end_date = datetime(2026, 12, 28)
        if inst.asset_class == AssetClass.CRYPTO:
            dates = [(end_date - timedelta(days=bars - 1 - i)).strftime("%Y-%m-%d") for i in range(bars)]
        else:
            b_dates = pd.bdate_range(end=end_date, periods=bars)
            dates = [d.strftime("%Y-%m-%d") for d in b_dates]

        return pd.DataFrame(
            {
                "date": dates,
                "open": opens,
                "high": highs,
                "low": lows,
                "close": closes,
                "volume": volumes,
            }
        )
