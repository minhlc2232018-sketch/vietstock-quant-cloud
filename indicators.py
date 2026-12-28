"""Institutional technical, structural, and statistical indicators (pure NumPy/Pandas)."""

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
    n = len(out)

    # 1. Moving Averages
    out["ema_9"] = close.ewm(span=9, adjust=False).mean()
    out["ema_20"] = close.ewm(span=20, adjust=False).mean()
    out["ema_50"] = close.ewm(span=50, adjust=False).mean()
    out["ema_200"] = close.ewm(span=200, adjust=False).mean()
    out["sma_20"] = close.rolling(20, min_periods=1).mean()
    out["sma_50"] = close.rolling(50, min_periods=1).mean()

    # 2. RSI(14) Wilder smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out["rsi_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # 3. Stochastic RSI(14, 3, 3) for precise swing timing
    rsi_min = out["rsi_14"].rolling(14, min_periods=5).min()
    rsi_max = out["rsi_14"].rolling(14, min_periods=5).max()
    stoch_raw = ((out["rsi_14"] - rsi_min) / (rsi_max - rsi_min).replace(0.0, np.nan)) * 100.0
    out["stoch_rsi_k"] = stoch_raw.rolling(3, min_periods=1).mean().fillna(50.0)
    out["stoch_rsi_d"] = out["stoch_rsi_k"].rolling(3, min_periods=1).mean().fillna(50.0)

    # 4. MACD(12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    out["macd"] = ema12 - ema26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    # 5. Bollinger Bands(20, 2.0) + Z-score
    bb_mid = close.rolling(20, min_periods=5).mean()
    bb_std = close.rolling(20, min_periods=5).std().replace(0.0, np.nan)
    out["bb_mid"] = bb_mid
    out["bb_upper"] = bb_mid + 2.0 * bb_std
    out["bb_lower"] = bb_mid - 2.0 * bb_std
    out["bb_zscore"] = ((close - bb_mid) / bb_std).fillna(0.0)

    # 6. ATR(14) & ATR%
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

    # 7. Keltner Channel(20, 1.5*ATR) & Squeeze Detection (TTM Squeeze proxy)
    kc_mid = out["ema_20"]
    kc_upper = kc_mid + 1.5 * out["atr_14"]
    kc_lower = kc_mid - 1.5 * out["atr_14"]
    out["bb_squeeze"] = ((out["bb_upper"] < kc_upper) & (out["bb_lower"] > kc_lower)).astype(int)

    # 8. SuperTrend(ATR 10, mult 3.0) for dynamic trend confirmation & trailing stops
    atr_10 = tr.ewm(alpha=1.0 / 10.0, min_periods=10, adjust=False).mean().bfill()
    hl2 = (high + low) / 2.0
    upper_basic = (hl2 + 3.0 * atr_10).to_numpy()
    lower_basic = (hl2 - 3.0 * atr_10).to_numpy()
    close_arr = close.to_numpy()

    final_upper = upper_basic.copy()
    final_lower = lower_basic.copy()
    st_dir = np.ones(n, dtype=int)
    st_line = np.empty(n, dtype=float)
    st_line[0] = final_lower[0]

    for i in range(1, n):
        final_upper[i] = (
            upper_basic[i]
            if (upper_basic[i] < final_upper[i - 1] or close_arr[i - 1] > final_upper[i - 1])
            else final_upper[i - 1]
        )
        final_lower[i] = (
            lower_basic[i]
            if (lower_basic[i] > final_lower[i - 1] or close_arr[i - 1] < final_lower[i - 1])
            else final_lower[i - 1]
        )
        if st_dir[i - 1] == 1:
            if close_arr[i] < final_lower[i]:
                st_dir[i] = -1
                st_line[i] = final_upper[i]
            else:
                st_dir[i] = 1
                st_line[i] = final_lower[i]
        else:
            if close_arr[i] > final_upper[i]:
                st_dir[i] = 1
                st_line[i] = final_lower[i]
            else:
                st_dir[i] = -1
                st_line[i] = final_upper[i]

    out["supertrend"] = st_line
    out["supertrend_dir"] = st_dir

    # 9. ADX(14) & +DI / -DI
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

    # 10. Donchian Channel & Structural Support/Resistance (no look-ahead via shift(1))
    out["donchian_high_20"] = high.rolling(20, min_periods=5).max().shift(1)
    out["donchian_low_20"] = low.rolling(20, min_periods=5).min().shift(1)
    out["donchian_low_10"] = low.rolling(10, min_periods=3).min().shift(1)
    out["support_20"] = low.rolling(20, min_periods=5).min().shift(1).fillna(low)
    out["resistance_20"] = high.rolling(20, min_periods=5).max().shift(1).fillna(high)

    # Chandelier Exit (22-bar, 2.8*ATR)
    out["chandelier_long"] = high.rolling(22, min_periods=5).max() - 2.8 * out["atr_14"]
    out["chandelier_short"] = low.rolling(22, min_periods=5).min() + 2.8 * out["atr_14"]

    # 11. Volume Flow: OBV, CMF(20), & Volume Ratio
    direction = np.sign(close.diff().fillna(0.0))
    out["obv"] = (direction * volume).cumsum()
    out["obv_ema_20"] = out["obv"].ewm(span=20, adjust=False).mean()
    vol_sma20 = volume.rolling(20, min_periods=5).mean().replace(0.0, np.nan)
    out["vol_ratio"] = (volume / vol_sma20).fillna(1.0)

    hl_span = (high - low).replace(0.0, np.nan)
    mf_multiplier = (((close - low) - (high - close)) / hl_span).fillna(0.0)
    mf_vol = mf_multiplier * volume
    out["cmf_20"] = (
        mf_vol.rolling(20, min_periods=5).sum() / volume.rolling(20, min_periods=5).sum().replace(0.0, np.nan)
    ).fillna(0.0).clip(-1.0, 1.0)

    # 12. Rolling 20-bar VWAP proxy
    typical_price = (high + low + close) / 3.0
    tp_vol = (typical_price * volume).rolling(20, min_periods=5).sum()
    vol_sum = volume.rolling(20, min_periods=5).sum().replace(0.0, np.nan)
    out["vwap_20"] = (tp_vol / vol_sum).fillna(close)

    # 13. RSI Divergence Proxy (last 5 bars vs prior 10 bars, no look-ahead)
    recent_low = close.rolling(5, min_periods=1).min()
    prior_low = close.shift(5).rolling(12, min_periods=3).min()
    recent_rsi_low = out["rsi_14"].rolling(5, min_periods=1).min()
    prior_rsi_low = out["rsi_14"].shift(5).rolling(12, min_periods=3).min()
    out["rsi_bull_div"] = ((recent_low < prior_low * 0.995) & (recent_rsi_low > prior_rsi_low + 2.5)).astype(int)

    recent_high = close.rolling(5, min_periods=1).max()
    prior_high = close.shift(5).rolling(12, min_periods=3).max()
    recent_rsi_high = out["rsi_14"].rolling(5, min_periods=1).max()
    prior_rsi_high = out["rsi_14"].shift(5).rolling(12, min_periods=3).max()
    out["rsi_bear_div"] = ((recent_high > prior_high * 1.005) & (recent_rsi_high < prior_rsi_high - 2.5)).astype(int)

    # 14. Rolling 60-day peak & drawdown (for Crisis Regime Detection)
    roll_peak = close.rolling(60, min_periods=10).max()
    out["drawdown_60d"] = ((close - roll_peak) / roll_peak.replace(0.0, np.nan)).fillna(0.0)

    return out
