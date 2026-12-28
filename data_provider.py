"""Market data provider with Vietstock, Binance Vision, Coinbase, Kraken, Yahoo & Stooq fallbacks."""

from __future__ import annotations

import hashlib
import io
import time
from datetime import datetime, timedelta, timezone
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

COINBASE_PRODUCTS = {
    "BTCUSDT": "BTC-USD",
    "ETHUSDT": "ETH-USD",
    "SOLUSDT": "SOL-USD",
}

KRAKEN_PAIRS = {
    "BTCUSDT": "XXBTZUSD",
    "ETHUSDT": "XETHZUSD",
    "SOLUSDT": "SOLUSD",
}

STOOQ_SYMBOLS = {
    "XAUUSD": "xauusd",
    "XAGUSD": "xagusd",
    "WTI": "cl.f",
    "EURUSD": "eurusd",
    "USDJPY": "usdjpy",
    "GBPUSD": "gbpusd",
    "AUDUSD": "audusd",
}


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
        base = sym.replace("USDT", "")
        return InstrumentInfo(
            symbol=sym,
            name=f"Crypto {sym}",
            asset_class=AssetClass.CRYPTO,
            sector="Tiền điện tử",
            category="Crypto Spot",
            exchange="BINANCE/COINBASE",
            base_price=100.0,
            daily_vol=0.038,
            beta=2.0,
            yahoo_ticker=f"{base}-USD",
            binance_symbol=sym,
        )
    if clean in {"XAUUSD", "XAGUSD", "WTI", "BRENT", "GOLD", "OIL"}:
        yt = "GC=F" if ("XAU" in clean or "GOLD" in clean) else ("SI=F" if "XAG" in clean else "CL=F")
        return InstrumentInfo(
            symbol=clean,
            name=f"Hàng hóa {clean}",
            asset_class=AssetClass.COMMODITY,
            sector="Hàng hóa",
            category="Commodity",
            exchange="COMEX/NYMEX",
            base_price=2_640.0 if yt == "GC=F" else (31.0 if yt == "SI=F" else 72.0),
            daily_vol=0.015,
            beta=0.3,
            yahoo_ticker=yt,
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
            yahoo_ticker=f"{clean}=X",
        )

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
    """Multi-provider live OHLCV fetcher with bounded LRU/TTL RAM cache and offline fallback."""

    def __init__(self, timeout_sec: float = 4.0, prefer_live: bool = True, max_cache_entries: int = 48) -> None:
        self.timeout_sec = timeout_sec
        self.prefer_live = prefer_live
        self.max_cache_entries = max_cache_entries
        self._cache: Dict[Tuple[str, int], Tuple[pd.DataFrame, str, float]] = {}
        self._session = requests.Session()
        self._ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

    def prune_cache(self, ttl_sec: float = 180.0) -> int:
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
        self.prune_cache()
        inst = infer_instrument(symbol)
        cache_key = (inst.symbol, bars)
        now_ts = time.time()

        if not force_simulated and cache_key in self._cache:
            cached_df, cached_src, ts = self._cache[cache_key]
            if now_ts - ts < 180:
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
        """Multi-provider live waterfall matching global/Investing.com benchmarks."""
        if inst.asset_class in (AssetClass.VN_STOCK, AssetClass.VN_DERIVATIVE):
            df = self._fetch_vietstock_tv(inst.symbol, bars)
            if df is not None and len(df) >= 60:
                return df, "vietstock_live"
            if inst.yahoo_ticker:
                df_y = self._fetch_yahoo(inst.yahoo_ticker, bars)
                if df_y is not None and len(df_y) >= 60:
                    return df_y, "yahoo_live"
            return None

        if inst.asset_class == AssetClass.CRYPTO:
            sym = inst.binance_symbol or inst.symbol
            # 1. Binance Vision public market-data endpoint (no US geo-block)
            df_bv = self._fetch_binance_host("https://data-api.binance.vision/api/v3/klines", sym, bars)
            if df_bv is not None and len(df_bv) >= 60:
                return df_bv, "binance_vision_live"
            # 2. Primary Binance API
            df_b = self._fetch_binance_host("https://api.binance.com/api/v3/klines", sym, bars)
            if df_b is not None and len(df_b) >= 60:
                return df_b, "binance_live"
            # 3. Coinbase Exchange public OHLCV
            cb_prod = COINBASE_PRODUCTS.get(sym)
            if cb_prod:
                df_cb = self._fetch_coinbase(cb_prod, bars)
                if df_cb is not None and len(df_cb) >= 60:
                    return df_cb, "coinbase_live"
            # 4. Kraken public OHLCV
            kr_pair = KRAKEN_PAIRS.get(sym)
            if kr_pair:
                df_kr = self._fetch_kraken(kr_pair, bars)
                if df_kr is not None and len(df_kr) >= 60:
                    return df_kr, "kraken_live"
            # 5. Yahoo Finance (BTC-USD / ETH-USD / SOL-USD)
            if inst.yahoo_ticker:
                df_y = self._fetch_yahoo(inst.yahoo_ticker, bars)
                if df_y is not None and len(df_y) >= 60:
                    return df_y, "yahoo_live"
            return None

        # Commodities (Gold GC=F, WTI CL=F, Silver SI=F) & Forex (EURUSD=X, etc.)
        if inst.yahoo_ticker:
            df_y = self._fetch_yahoo(inst.yahoo_ticker, bars)
            if df_y is not None and len(df_y) >= 60:
                return df_y, "yahoo_live"
        stooq_sym = STOOQ_SYMBOLS.get(inst.symbol)
        if stooq_sym:
            df_st = self._fetch_stooq(stooq_sym, bars)
            if df_st is not None and len(df_st) >= 60:
                return df_st, "stooq_live"
        return None

    def _fetch_vietstock_tv(self, symbol: str, bars: int) -> Optional[pd.DataFrame]:
        try:
            end_ts = int(time.time())
            start_ts = end_ts - int(bars * 1.6 * 86400)
            headers = {
                "User-Agent": self._ua,
                "Referer": "https://finance.vietstock.vn/",
                "Origin": "https://finance.vietstock.vn",
            }
            resp = self._session.get(
                "https://api.vietstock.vn/tvnew/history",
                params={"symbol": symbol, "resolution": "D", "from": start_ts, "to": end_ts},
                headers=headers,
                timeout=self.timeout_sec,
            )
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
            if symbol in ALL_INSTRUMENTS and ALL_INSTRUMENTS[symbol].asset_class == AssetClass.VN_STOCK:
                if not df.empty and df["close"].median() < 1000:
                    for col in ("open", "high", "low", "close"):
                        df[col] = df[col] * 1000.0
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _fetch_binance_host(self, url: str, symbol: str, bars: int) -> Optional[pd.DataFrame]:
        try:
            resp = self._session.get(
                url,
                params={"symbol": symbol, "interval": "1d", "limit": min(bars, 1000)},
                headers={"User-Agent": self._ua},
                timeout=self.timeout_sec,
            )
            if resp.status_code != 200:
                return None
            rows = resp.json()
            if not isinstance(rows, list) or not rows:
                return None
            df = pd.DataFrame(
                [
                    {
                        "date": datetime.fromtimestamp(r[0] / 1000, tz=timezone.utc).strftime("%Y-%m-%d"),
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

    def _fetch_coinbase(self, product_id: str, bars: int) -> Optional[pd.DataFrame]:
        """Coinbase returns up to 300 daily candles: [time, low, high, open, close, volume]."""
        try:
            resp = self._session.get(
                f"https://api.exchange.coinbase.com/products/{product_id}/candles",
                params={"granularity": 86400},
                headers={"User-Agent": self._ua},
                timeout=self.timeout_sec,
            )
            if resp.status_code != 200:
                return None
            rows = resp.json()
            if not isinstance(rows, list) or not rows:
                return None
            rows_sorted = sorted(rows, key=lambda r: r[0])
            df = pd.DataFrame(
                [
                    {
                        "date": datetime.fromtimestamp(r[0], tz=timezone.utc).strftime("%Y-%m-%d"),
                        "open": float(r[3]),
                        "high": float(r[2]),
                        "low": float(r[1]),
                        "close": float(r[4]),
                        "volume": float(r[5]),
                    }
                    for r in rows_sorted
                ]
            )
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _fetch_kraken(self, pair: str, bars: int) -> Optional[pd.DataFrame]:
        """Kraken daily OHLC: [time, open, high, low, close, vwap, volume, count]."""
        try:
            resp = self._session.get(
                "https://api.kraken.com/0/public/OHLC",
                params={"pair": pair, "interval": 1440},
                headers={"User-Agent": self._ua},
                timeout=self.timeout_sec,
            )
            if resp.status_code != 200:
                return None
            payload = resp.json()
            if payload.get("error"):
                return None
            res = payload.get("result", {})
            key = next((k for k in res if k != "last"), None)
            if not key:
                return None
            df = pd.DataFrame(
                [
                    {
                        "date": datetime.fromtimestamp(r[0], tz=timezone.utc).strftime("%Y-%m-%d"),
                        "open": float(r[1]),
                        "high": float(r[2]),
                        "low": float(r[3]),
                        "close": float(r[4]),
                        "volume": float(r[6]),
                    }
                    for r in res[key]
                ]
            )
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _fetch_yahoo(self, ticker: str, bars: int) -> Optional[pd.DataFrame]:
        rng = "2y" if bars > 200 else "1y"
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            try:
                resp = self._session.get(
                    f"https://{host}/v8/finance/chart/{ticker}",
                    params={"range": rng, "interval": "1d"},
                    headers={"User-Agent": self._ua},
                    timeout=self.timeout_sec,
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()
                res = data["chart"]["result"][0]
                ts_list = res["timestamp"]
                quote = res["indicators"]["quote"][0]
                vols = quote.get("volume") or [0] * len(ts_list)
                df = pd.DataFrame(
                    {
                        "date": pd.to_datetime(ts_list, unit="s").strftime("%Y-%m-%d"),
                        "open": pd.Series(pd.to_numeric(quote["open"], errors="coerce")),
                        "high": pd.Series(pd.to_numeric(quote["high"], errors="coerce")),
                        "low": pd.Series(pd.to_numeric(quote["low"], errors="coerce")),
                        "close": pd.Series(pd.to_numeric(quote["close"], errors="coerce")),
                        "volume": pd.Series(pd.to_numeric(vols, errors="coerce")).fillna(0.0),
                    }
                ).dropna(subset=["open", "high", "low", "close"])
                if not df.empty:
                    return df.tail(bars).reset_index(drop=True)
            except Exception:
                continue
        return None

    def _fetch_stooq(self, stooq_symbol: str, bars: int) -> Optional[pd.DataFrame]:
        """Public daily CSV OHLCV endpoint for Gold, Silver, WTI, and Forex."""
        try:
            resp = self._session.get(
                "https://stooq.com/q/d/l/",
                params={"s": stooq_symbol, "i": "d"},
                headers={"User-Agent": self._ua},
                timeout=self.timeout_sec,
            )
            if resp.status_code != 200 or "Date,Open,High,Low,Close" not in resp.text:
                return None
            raw = pd.read_csv(io.StringIO(resp.text))
            if raw.empty:
                return None
            df = pd.DataFrame(
                {
                    "date": raw["Date"].astype(str),
                    "open": pd.to_numeric(raw["Open"], errors="coerce"),
                    "high": pd.to_numeric(raw["High"], errors="coerce"),
                    "low": pd.to_numeric(raw["Low"], errors="coerce"),
                    "close": pd.to_numeric(raw["Close"], errors="coerce"),
                    "volume": pd.to_numeric(raw["Volume"], errors="coerce").fillna(0.0) if "Volume" in raw.columns else 0.0,
                }
            ).dropna(subset=["open", "high", "low", "close"])
            return df.tail(bars).reset_index(drop=True)
        except Exception:
            return None

    def _generate_calibrated_ohlcv(self, inst: InstrumentInfo, bars: int) -> pd.DataFrame:
        digest = hashlib.sha256(inst.symbol.encode("utf-8")).hexdigest()
        seed = int(digest[:8], 16)
        rng = np.random.default_rng(seed)

        spec = MARKET_SPECS[inst.asset_class]
        daily_vol = inst.daily_vol
        base_price = inst.base_price

        t = np.arange(bars, dtype=float)
        cycle_phase = (seed % 360) * np.pi / 180.0
        macro_wave = 0.0008 * np.sin(2 * np.pi * t / 75.0 + cycle_phase)
        swing_wave = 0.0012 * np.sin(2 * np.pi * t / 28.0 + cycle_phase * 1.7)
        drift = 0.00045 if inst.category in ("Dẫn đầu lợi nhuận", "Safe Haven / Trú ẩn", "Crypto Benchmark") else 0.00025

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

        scale_factor = base_price / float(np.median(closes[-40:]))
        closes = closes * scale_factor

        opens = np.roll(closes, 1)
        opens[0] = closes[0] * (1.0 - returns[0] * 0.5)
        opens[1:] = closes[:-1] * (1.0 + rng.normal(0.0, daily_vol * 0.18, size=bars - 1))

        spread = np.abs(rng.normal(daily_vol * 0.65, daily_vol * 0.28, size=bars))
        highs = np.maximum(opens, closes) * (1.0 + spread)
        lows = np.minimum(opens, closes) * (1.0 - spread * 0.95)

        tick = spec.tick_size
        decimals = 4 if tick < 0.01 else (2 if tick < 1 else 0)
        opens = np.round(np.round(opens / tick) * tick, decimals)
        highs = np.round(np.round(highs / tick) * tick, decimals)
        lows = np.round(np.round(lows / tick) * tick, decimals)
        closes = np.round(np.round(closes / tick) * tick, decimals)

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
