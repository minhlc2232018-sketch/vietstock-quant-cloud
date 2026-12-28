"""Institutional technical and statistical indicators (pure NumPy/Pandas)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Attach standard institutional indicators without look-ahead bias."""
    out = df.copy()
    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    volume = out["volume"].astype(float)

    # Moving Averages
    out["ema_9"] = close.ewm(span=9, adjust=False).mean()
    out["ema_20"] = close.ewm(span=20, adjust=False).mean()
    out["ema_50"] = close.ewm(span=50, adjust=False).mean()
    out["ema_200"] = close.ewm(span=200, adjust=False).mean()
    out["sma_20"] = close.rolling(20, min_periods=1).mean()
    out["sma_50"] = close.rolling(50, min_periods=1).mean()

    # RSI(14) Wilder smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out["rsi_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # MACD(12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    out["macd"] = ema12 - ema26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    # Bollinger Bands(20, 2.0) + Z-score
    bb_mid = close.rolling(20, min_periods=5).mean()
    bb_std = close.rolling(20, min_periods=5).std().replace(0.0, np.nan)
    out["bb_mid"] = bb_mid
    out["bb_upper"] = bb_mid + 2.0 * bb_std
    out["bb_lower"] = bb_mid - 2.0 * bb_std
    out["bb_zscore"] = ((close - bb_mid) / bb_std).fillna(0.0)

    # ATR(14) & ATR%
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    out["atr_14"] = tr.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean().bfill()
    out["atr_pct"] = (out["atr_14"] / close.replace(0.0, np.nan)).fillna(0.015)

    # ADX(14) & +DI / -DI
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    atr_safe = out["atr_14"].replace(0.0, np.nan)
    plus_di = 100.0 * pd.Series(plus_dm, index=out.index).ewm(alpha=1.0 / 14.0, adjust=False).mean() / atr_safe
    minus_di = 100.0 * pd.Series(minus_dm, index=out.index).ewm(alpha=1.0 / 14.0, adjust=False).mean() / atr_safe
    dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)).fillna(0.0)
    out["plus_di"] = plus_di.fillna(20.0)
    out["minus_di"] = minus_di.fillna(20.0)
    out["adx_14"] = dx.ewm(alpha=1.0 / 14.0, adjust=False).mean().fillna(20.0)

    # Donchian Channel (Turtle Trading 20-day high / 10-day low)
    out["donchian_high_20"] = high.rolling(20, min_periods=5).max().shift(1)
    out["donchian_low_20"] = low.rolling(20, min_periods=5).min().shift(1)
    out["donchian_low_10"] = low.rolling(10, min_periods=3).min().shift(1)

    # Volume Flow: OBV & Volume Ratio
    direction = np.sign(close.diff().fillna(0.0))
    out["obv"] = (direction * volume).cumsum()
    out["obv_ema_20"] = out["obv"].ewm(span=20, adjust=False).mean()
    vol_sma20 = volume.rolling(20, min_periods=5).mean().replace(0.0, np.nan)
    out["vol_ratio"] = (volume / vol_sma20).fillna(1.0)

    # Rolling 20-bar VWAP proxy
    typical_price = (high + low + close) / 3.0
    tp_vol = (typical_price * volume).rolling(20, min_periods=5).sum()
    vol_sum = volume.rolling(20, min_periods=5).sum().replace(0.0, np.nan)
    out["vwap_20"] = (tp_vol / vol_sum).fillna(close)

    # Rolling 60-day peak & drawdown (for Crisis Regime Detection)
    roll_peak = close.rolling(60, min_periods=10).max()
    out["drawdown_60d"] = ((close - roll_peak) / roll_peak.replace(0.0, np.nan)).fillna(0.0)

    return out
