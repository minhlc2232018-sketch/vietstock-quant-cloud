"""6-Method Global Quantitative Ensemble & Crisis Regime Detection Engine."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List

import numpy as np
import pandas as pd

from .config import (
    AssetClass,
    InstrumentInfo,
    MARKET_SPECS,
    USD_VND_RATE,
)


class MarketRegime(str, Enum):
    BULL_TREND = "BULL_TREND"
    SIDEWAYS_RANGE = "SIDEWAYS_RANGE"
    HIGH_VOLATILITY = "HIGH_VOLATILITY"
    CRISIS_SHOCK = "CRISIS_SHOCK"


class TradeAction(str, Enum):
    STRONG_BUY = "STRONG_BUY"
    BUY = "BUY"
    HOLD = "HOLD"
    SELL = "SELL"
    STRONG_SELL = "STRONG_SELL"


@dataclass
class QuantitativeSignal:
    symbol: str
    asset_class: AssetClass
    date: str
    price: float
    regime: MarketRegime
    action: TradeAction
    direction: str  # "LONG", "SHORT", or "FLAT"
    confidence: float  # 0 to 100
    composite_score: float  # -100 to +100
    sub_scores: Dict[str, float]
    entry_price: float
    stop_loss: float
    take_profit_1: float
    take_profit_2: float
    risk_reward: float
    suggested_qty: float
    notional_vnd: float
    margin_required_vnd: float
    max_risk_vnd: float
    reasons: List[str]


def round_to_tick(price: float, tick: float) -> float:
    if tick <= 0:
        return price
    decimals = 4 if tick < 0.01 else (2 if tick < 1 else 0)
    return round(round(price / tick) * tick, decimals)


def round_to_lot(qty: float, lot: float) -> float:
    if lot <= 0 or qty <= 0:
        return 0.0
    units = int(qty // lot)
    val = units * lot
    return round(val, 4 if lot < 1 else 0)


def detect_market_regime(df: pd.DataFrame, idx: int = -1) -> MarketRegime:
    """Classify current market bar into 4 crisis-aware regimes based on 1929-2022 patterns."""
    row = df.iloc[idx]
    window = df.iloc[max(0, len(df) + idx - 59 if idx < 0 else idx - 59) : (len(df) if idx == -1 else idx + 1)]
    atr_pct = float(row["atr_pct"])
    atr_median = float(window["atr_pct"].median()) if len(window) >= 10 else atr_pct
    drawdown_60d = float(row["drawdown_60d"])
    adx = float(row["adx_14"])
    close = float(row["close"])
    ema50 = float(row["ema_50"])
    ema200 = float(row["ema_200"])

    # Crisis Shock: sharp drawdown (>15%) + volatility spike > 1.8x baseline + below EMA200
    if drawdown_60d <= -0.15 and atr_pct > max(atr_median * 1.65, 0.028) and close < ema200:
        return MarketRegime.CRISIS_SHOCK

    # High Volatility: ATR expansion > 1.55x baseline
    if atr_pct > atr_median * 1.55:
        return MarketRegime.HIGH_VOLATILITY

    # Bull Trend: EMA structure bullish and ADX confirms trend strength
    if close > ema50 >= ema200 * 0.985 and adx >= 20.0:
        return MarketRegime.BULL_TREND

    return MarketRegime.SIDEWAYS_RANGE


def score_trend_following(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 2: Turtle Donchian + Dual EMA + ADX (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    close = float(row["close"])
    ema20 = float(row["ema_20"])
    ema50 = float(row["ema_50"])
    ema200 = float(row["ema_200"])
    adx = float(row["adx_14"])
    p_di = float(row["plus_di"])
    m_di = float(row["minus_di"])
    d_high = float(row["donchian_high_20"]) if pd.notna(row["donchian_high_20"]) else close
    d_low = float(row["donchian_low_20"]) if pd.notna(row["donchian_low_20"]) else close

    if close > ema20 > ema50:
        score += 32.0
        reasons.append("EMA20 > EMA50 xác nhận xu hướng tăng")
    elif close < ema20 < ema50:
        score -= 32.0
        reasons.append("EMA20 < EMA50 xác nhận xu hướng giảm")

    if close > ema200:
        score += 18.0
    else:
        score -= 18.0

    if adx >= 22.0:
        if p_di > m_di:
            score += 25.0
            reasons.append(f"ADX={adx:.1f} (+DI > -DI) xu hướng tăng mạnh")
        else:
            score -= 25.0
            reasons.append(f"ADX={adx:.1f} (-DI > +DI) áp lực giảm mạnh")

    if close > d_high:
        score += 25.0
        reasons.append("Turtle Breakout vượt đỉnh Donchian 20 phiên")
    elif close < d_low:
        score -= 25.0
        reasons.append("Turtle Breakdown thủng đáy Donchian 20 phiên")

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_mean_reversion(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 3: Bollinger Z-Score + Wilder RSI(14) + VWAP (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    rsi = float(row["rsi_14"])
    prev_rsi = float(prev["rsi_14"])
    z = float(row["bb_zscore"])
    close = float(row["close"])
    vwap = float(row["vwap_20"])

    if rsi <= 32.0:
        score += 45.0
        if rsi > prev_rsi:
            score += 15.0
            reasons.append(f"RSI(14)={rsi:.1f} tạo đáy quá bán và đảo chiều lên")
        else:
            reasons.append(f"RSI(14)={rsi:.1f} vùng quá bán")
    elif rsi >= 72.0:
        score -= 45.0
        if rsi < prev_rsi:
            score -= 15.0
            reasons.append(f"RSI(14)={rsi:.1f} quá mua suy yếu")
        else:
            reasons.append(f"RSI(14)={rsi:.1f} vùng quá mua")
    elif 45.0 <= rsi <= 62.0 and rsi > prev_rsi:
        score += 18.0

    if z <= -1.6:
        score += 30.0
        reasons.append(f"Bollinger Z-Score={z:.2f} lệch dưới thống kê (-2σ)")
    elif z >= 1.8:
        score -= 30.0
        reasons.append(f"Bollinger Z-Score={z:.2f} căng quá dải trên (+2σ)")

    vwap_dev = (close - vwap) / max(vwap, 1e-9)
    if -0.04 <= vwap_dev <= -0.005:
        score += 15.0
    elif vwap_dev >= 0.06:
        score -= 15.0

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_momentum_volume(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 4: MACD(12,26,9) + OBV + Volume Surge (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    macd = float(row["macd"])
    sig = float(row["macd_signal"])
    hist = float(row["macd_hist"])
    prev_hist = float(prev["macd_hist"])
    obv = float(row["obv"])
    obv_ema = float(row["obv_ema_20"])
    vol_ratio = float(row["vol_ratio"])
    close = float(row["close"])
    prev_close = float(prev["close"])

    if macd > sig and hist > prev_hist:
        score += 38.0
        reasons.append("MACD cắt lên Signal & Histogram mở rộng dương")
    elif macd < sig and hist < prev_hist:
        score -= 38.0
        reasons.append("MACD cắt xuống Signal & Histogram âm")
    elif hist > 0:
        score += 16.0
    else:
        score -= 16.0

    if obv > obv_ema:
        score += 25.0
        reasons.append("OBV > EMA20 (dòng tiền tích lũy ròng)")
    else:
        score -= 22.0

    if vol_ratio >= 1.35:
        if close >= prev_close:
            score += 30.0
            reasons.append(f"Thanh khoản bùng nổ {vol_ratio:.2f}x trung bình 20 phiên")
        else:
            score -= 30.0
            reasons.append(f"Áp lực bán khối lượng lớn ({vol_ratio:.2f}x)")

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_value_quality(inst: InstrumentInfo) -> tuple[float, List[str]]:
    """Pillar 1: Graham-Dodd Value + Greenblatt Magic Formula (for equities)."""
    if inst.asset_class != AssetClass.VN_STOCK or inst.pe_ratio <= 0:
        return 10.0, []

    score = 0.0
    reasons: List[str] = []

    if inst.pe_ratio <= 10.0:
        score += 35.0
        reasons.append(f"Định giá hấp dẫn P/E={inst.pe_ratio:.1f}x")
    elif inst.pe_ratio <= 16.0:
        score += 20.0
    elif inst.pe_ratio >= 28.0:
        score -= 15.0

    if 0 < inst.pb_ratio <= 1.5:
        score += 25.0
        reasons.append(f"P/B={inst.pb_ratio:.2f}x biên an toàn tốt")
    elif inst.pb_ratio <= 2.5:
        score += 12.0

    if inst.roe_pct >= 20.0:
        score += 30.0
        reasons.append(f"ROE={inst.roe_pct:.1f}% hiệu suất sinh lời vượt trội")
    elif inst.roe_pct >= 14.0:
        score += 18.0

    if inst.dividend_yield_pct >= 4.0:
        score += 10.0

    return float(np.clip(score, -100.0, 100.0)), reasons


def evaluate_signal(
    inst: InstrumentInfo,
    df: pd.DataFrame,
    capital_vnd: float = 100_000_000.0,
    idx: int = -1,
    win_rate_prior: float = 0.54,
) -> QuantitativeSignal:
    """Run all 6 global methods on bar `idx` and return complete execution plan."""
    pos_idx = len(df) + idx if idx < 0 else idx
    pos_idx = max(1, min(pos_idx, len(df) - 1))
    row = df.iloc[pos_idx]
    prev = df.iloc[pos_idx - 1]

    spec = MARKET_SPECS[inst.asset_class]
    price = float(row["close"])
    atr = max(float(row["atr_14"]), price * 0.005)
    regime = detect_market_regime(df, pos_idx)

    s_trend, r_trend = score_trend_following(row, prev)
    s_mean, r_mean = score_mean_reversion(row, prev)
    s_mom, r_mom = score_momentum_volume(row, prev)
    s_val, r_val = score_value_quality(inst)

    # Regime & Asset-Class Adaptive Ensemble Weights
    if inst.asset_class == AssetClass.VN_STOCK:
        if regime == MarketRegime.BULL_TREND:
            weights = {"trend": 0.35, "momentum": 0.30, "mean_rev": 0.15, "value": 0.20}
        elif regime == MarketRegime.SIDEWAYS_RANGE:
            weights = {"trend": 0.15, "momentum": 0.20, "mean_rev": 0.40, "value": 0.25}
        else:
            weights = {"trend": 0.30, "momentum": 0.25, "mean_rev": 0.25, "value": 0.20}
    else:
        if regime == MarketRegime.BULL_TREND:
            weights = {"trend": 0.45, "momentum": 0.35, "mean_rev": 0.20, "value": 0.0}
        elif regime == MarketRegime.SIDEWAYS_RANGE:
            weights = {"trend": 0.20, "momentum": 0.25, "mean_rev": 0.55, "value": 0.0}
        else:
            weights = {"trend": 0.40, "momentum": 0.35, "mean_rev": 0.25, "value": 0.0}

    composite = (
        weights["trend"] * s_trend
        + weights["momentum"] * s_mom
        + weights["mean_rev"] * s_mean
        + weights["value"] * s_val
    )

    # Crisis Regime Guard (learned from 1929, 1987, 2008, 2022)
    crisis_reasons: List[str] = []
    risk_multiplier = 1.0
    if regime == MarketRegime.CRISIS_SHOCK:
        risk_multiplier = 0.40
        if inst.asset_class == AssetClass.VN_STOCK:
            composite = min(composite, -15.0)
            crisis_reasons.append("CẢNH BÁO KHỦNG HOẢNG: Kích hoạt phòng thủ (cấm mua mới cổ phiếu cơ sở)")
        elif inst.symbol == "XAUUSD":
            composite += 20.0
            crisis_reasons.append("CHẾ ĐỘ TRÚ ẨN: Ưu tiên Vàng (XAUUSD) trong khủng hoảng")
    elif regime == MarketRegime.HIGH_VOLATILITY:
        risk_multiplier = 0.65
        crisis_reasons.append("Biến động cao (>1.55x ATR nền): Giảm 35% quy mô vị thế")

    composite = float(np.clip(composite, -100.0, 100.0))

    # Map composite score -> Action & Direction
    if composite >= 42.0:
        action = TradeAction.STRONG_BUY
        direction = "LONG"
    elif composite >= 22.0:
        action = TradeAction.BUY
        direction = "LONG"
    elif composite <= -42.0:
        action = TradeAction.STRONG_SELL
        direction = "SHORT" if spec.allow_short else "FLAT"
    elif composite <= -22.0:
        action = TradeAction.SELL
        direction = "SHORT" if spec.allow_short else "FLAT"
    else:
        action = TradeAction.HOLD
        direction = "FLAT"

    confidence = round(min(98.0, abs(composite) * 1.15 + 15.0), 1)

    # Pillar 5: ATR Dynamic Stop/Target & Fractional Kelly Sizing
    atr_stop_mult = 1.8 if inst.asset_class in (AssetClass.VN_DERIVATIVE, AssetClass.FOREX) else 2.0
    risk_dist = atr * atr_stop_mult

    if direction == "SHORT":
        entry_price = round_to_tick(price, spec.tick_size)
        stop_loss = round_to_tick(entry_price + risk_dist, spec.tick_size)
        tp1 = round_to_tick(entry_price - risk_dist * 2.0, spec.tick_size)
        tp2 = round_to_tick(entry_price - risk_dist * 3.2, spec.tick_size)
    else:
        entry_price = round_to_tick(price, spec.tick_size)
        stop_loss = round_to_tick(max(spec.tick_size, entry_price - risk_dist), spec.tick_size)
        tp1 = round_to_tick(entry_price + risk_dist * 2.0, spec.tick_size)
        tp2 = round_to_tick(entry_price + risk_dist * 3.2, spec.tick_size)

    actual_risk = abs(entry_price - stop_loss)
    rr_ratio = round(abs(tp1 - entry_price) / max(actual_risk, 1e-9), 2)

    # Half-Kelly fraction bounded to [0.75%, 2.0%] risk per trade
    b_payoff = max(rr_ratio, 2.0)
    kelly_f = max(0.0, (win_rate_prior * b_payoff - (1.0 - win_rate_prior)) / b_payoff)
    risk_pct = float(np.clip(kelly_f * 0.12, 0.0075, 0.02)) * risk_multiplier
    max_risk_vnd = capital_vnd * risk_pct

    fx_to_vnd = USD_VND_RATE if spec.quote_currency == "USD" else 1.0
    risk_per_unit_vnd = max(actual_risk * spec.contract_multiplier * fx_to_vnd, 1.0)
    margin_per_unit_vnd = max(entry_price * spec.contract_multiplier * spec.initial_margin_pct * fx_to_vnd, 1.0)

    qty_by_risk = max_risk_vnd / risk_per_unit_vnd
    # Never allocate more than 90% of capital as initial margin on one trade
    qty_by_margin = (capital_vnd * 0.90) / margin_per_unit_vnd
    raw_qty = min(qty_by_risk, qty_by_margin)
    suggested_qty = round_to_lot(raw_qty, spec.lot_size)

    # Ensure at least minimum 1 lot if capital allows and signal is actionable
    if suggested_qty == 0 and direction != "FLAT" and margin_per_unit_vnd * spec.lot_size <= capital_vnd * 0.95:
        suggested_qty = spec.lot_size

    notional_vnd = round(suggested_qty * entry_price * spec.contract_multiplier * fx_to_vnd, 0)
    margin_required_vnd = round(notional_vnd * spec.initial_margin_pct, 0)
    actual_max_risk_vnd = round(suggested_qty * risk_per_unit_vnd, 0)

    reasons = crisis_reasons + r_trend + r_mean + r_mom + r_val
    if not reasons:
        reasons = ["Thị trường cân bằng, chờ xác nhận bứt phá hoặc phân kỳ rõ nét."]

    return QuantitativeSignal(
        symbol=inst.symbol,
        asset_class=inst.asset_class,
        date=str(row["date"]),
        price=entry_price,
        regime=regime,
        action=action,
        direction=direction,
        confidence=confidence,
        composite_score=round(composite, 2),
        sub_scores={
            "trend_turtle": round(s_trend, 1),
            "mean_reversion": round(s_mean, 1),
            "momentum_flow": round(s_mom, 1),
            "value_quality": round(s_val, 1),
        },
        entry_price=entry_price,
        stop_loss=stop_loss,
        take_profit_1=tp1,
        take_profit_2=tp2,
        risk_reward=rr_ratio,
        suggested_qty=suggested_qty,
        notional_vnd=notional_vnd,
        margin_required_vnd=margin_required_vnd,
        max_risk_vnd=actual_max_risk_vnd,
        reasons=reasons[:6],
    )
