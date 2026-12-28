"""6-Method Global Quantitative Ensemble with Cross-Validation & Crisis/Macro Gate."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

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
    # Cross-validation audit fields
    agreement_count: int = 0
    total_pillars: int = 4
    consensus_status: str = "WATCHLIST"  # VERIFIED_ENTRY, WATCHLIST, VETOED_CONFLICT, BLOCKED_MACRO
    veto_flags: List[str] = field(default_factory=list)
    entry_zone_low: float = 0.0
    entry_zone_high: float = 0.0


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

    if drawdown_60d <= -0.15 and atr_pct > max(atr_median * 1.65, 0.028) and close < ema200:
        return MarketRegime.CRISIS_SHOCK

    if atr_pct > atr_median * 1.55:
        return MarketRegime.HIGH_VOLATILITY

    if close > ema50 >= ema200 * 0.985 and adx >= 20.0:
        return MarketRegime.BULL_TREND

    return MarketRegime.SIDEWAYS_RANGE


def score_trend_following(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 1: Turtle Donchian + Dual EMA + ADX + SuperTrend (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    close = float(row["close"])
    ema20 = float(row["ema_20"])
    ema50 = float(row["ema_50"])
    ema200 = float(row["ema_200"])
    adx = float(row["adx_14"])
    p_di = float(row["plus_di"])
    m_di = float(row["minus_di"])
    st_dir = int(row.get("supertrend_dir", 1))
    d_high = float(row["donchian_high_20"]) if pd.notna(row["donchian_high_20"]) else close
    d_low = float(row["donchian_low_20"]) if pd.notna(row["donchian_low_20"]) else close

    if close > ema20 > ema50:
        score += 24.0
        reasons.append("EMA20 > EMA50 xác nhận xu hướng tăng")
    elif close < ema20 < ema50:
        score -= 24.0
        reasons.append("EMA20 < EMA50 xác nhận xu hướng giảm")

    score += 14.0 if close > ema200 else -14.0

    if st_dir == 1:
        score += 18.0
        reasons.append("SuperTrend xác nhận cấu trúc tăng")
    else:
        score -= 18.0
        reasons.append("SuperTrend cảnh báo xu hướng giảm")

    if adx >= 22.0:
        if p_di > m_di:
            score += 22.0
            reasons.append(f"ADX={adx:.1f} (+DI > -DI) xu hướng tăng mạnh")
        else:
            score -= 22.0
            reasons.append(f"ADX={adx:.1f} (-DI > +DI) áp lực giảm mạnh")

    if close > d_high:
        score += 22.0
        reasons.append("Turtle Breakout vượt đỉnh Donchian 20 phiên")
    elif close < d_low:
        score -= 22.0
        reasons.append("Turtle Breakdown thủng đáy Donchian 20 phiên")

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_mean_reversion(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 2: Bollinger Z-Score + Wilder RSI(14) + StochRSI + VWAP (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    rsi = float(row["rsi_14"])
    prev_rsi = float(prev["rsi_14"])
    sk = float(row.get("stoch_rsi_k", 50.0))
    sd = float(row.get("stoch_rsi_d", 50.0))
    z = float(row["bb_zscore"])
    close = float(row["close"])
    vwap = float(row["vwap_20"])

    if rsi <= 32.0:
        score += 36.0
        if rsi > prev_rsi:
            score += 14.0
            reasons.append(f"RSI(14)={rsi:.1f} tạo đáy quá bán & đảo chiều lên")
        else:
            reasons.append(f"RSI(14)={rsi:.1f} vùng quá bán")
    elif rsi >= 72.0:
        score -= 36.0
        if rsi < prev_rsi:
            score -= 14.0
            reasons.append(f"RSI(14)={rsi:.1f} quá mua suy yếu")
        else:
            reasons.append(f"RSI(14)={rsi:.1f} vùng quá mua")
    elif 45.0 <= rsi <= 63.0 and rsi >= prev_rsi:
        score += 14.0

    # StochRSI timing cross
    if sk < 25.0 and sk > sd:
        score += 18.0
        reasons.append(f"StochRSI cắt lên từ vùng quá bán ({sk:.0f})")
    elif sk > 80.0 and sk < sd:
        score -= 18.0
        reasons.append(f"StochRSI cắt xuống từ vùng quá mua ({sk:.0f})")

    if z <= -1.6:
        score += 24.0
        reasons.append(f"Bollinger Z-Score={z:.2f} lệch dưới thống kê (-2σ)")
    elif z >= 1.9:
        score -= 24.0
        reasons.append(f"Bollinger Z-Score={z:.2f} căng quá dải trên (+2σ)")

    vwap_dev = (close - vwap) / max(vwap, 1e-9)
    if -0.04 <= vwap_dev <= -0.005:
        score += 12.0
    elif vwap_dev >= 0.065:
        score -= 12.0

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_momentum_volume(row: pd.Series, prev: pd.Series) -> tuple[float, List[str]]:
    """Pillar 3: MACD(12,26,9) + OBV + CMF(20) + Volume Surge (-100 to +100)."""
    score = 0.0
    reasons: List[str] = []
    macd = float(row["macd"])
    sig = float(row["macd_signal"])
    hist = float(row["macd_hist"])
    prev_hist = float(prev["macd_hist"])
    obv = float(row["obv"])
    obv_ema = float(row["obv_ema_20"])
    cmf = float(row.get("cmf_20", 0.0))
    vol_ratio = float(row["vol_ratio"])
    close = float(row["close"])
    prev_close = float(prev["close"])

    if macd > sig and hist > prev_hist:
        score += 30.0
        reasons.append("MACD cắt lên Signal & Histogram mở rộng dương")
    elif macd < sig and hist < prev_hist:
        score -= 30.0
        reasons.append("MACD cắt xuống Signal & Histogram âm")
    elif hist > 0:
        score += 12.0
    else:
        score -= 12.0

    if obv > obv_ema:
        score += 18.0
        reasons.append("OBV > EMA20 (dòng tiền tích lũy ròng)")
    else:
        score -= 16.0

    if cmf >= 0.10:
        score += 22.0
        reasons.append(f"CMF(20)=+{cmf:.2f} (dòng tiền lớn vào chủ động)")
    elif cmf <= -0.10:
        score -= 22.0
        reasons.append(f"CMF(20)={cmf:.2f} (dòng tiền phân phối ròng)")

    if vol_ratio >= 1.35:
        if close >= prev_close:
            score += 24.0
            reasons.append(f"Thanh khoản bùng nổ {vol_ratio:.2f}x TB20")
        else:
            score -= 24.0
            reasons.append(f"Áp lực bán khối lượng lớn ({vol_ratio:.2f}x)")

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_structure_timing(row: pd.Series) -> tuple[float, List[str]]:
    """Pillar 4: RSI Divergence + Squeeze Breakout + Support/Resistance Positioning."""
    score = 0.0
    reasons: List[str] = []
    close = float(row["close"])
    sup = float(row.get("support_20", close * 0.95))
    res = float(row.get("resistance_20", close * 1.05))
    bull_div = int(row.get("rsi_bull_div", 0))
    bear_div = int(row.get("rsi_bear_div", 0))
    squeeze = int(row.get("bb_squeeze", 0))

    if bull_div:
        score += 45.0
        reasons.append("Phân kỳ dương RSI (tín hiệu đảo chiều tạo đáy)")
    if bear_div:
        score -= 45.0
        reasons.append("Phân kỳ âm RSI (cảnh báo suy yếu vùng đỉnh)")

    span = max(res - sup, close * 0.01)
    pos_in_range = (close - sup) / span
    if pos_in_range <= 0.25:
        score += 25.0
        reasons.append("Giá sát vùng hỗ trợ 20 phiên (biên an toàn tốt)")
    elif pos_in_range >= 0.92:
        score -= 18.0
        reasons.append("Giá áp sát vùng kháng cự 20 phiên")

    if squeeze:
        reasons.append("Volatility Squeeze (nén biên độ chờ bứt phá lớn)")
        if close > float(row["ema_20"]):
            score += 20.0
        else:
            score -= 12.0

    return float(np.clip(score, -100.0, 100.0)), reasons


def score_value_quality(inst: InstrumentInfo) -> tuple[float, List[str]]:
    """Pillar 5: Graham-Dodd Value + Greenblatt Magic Formula (for equities)."""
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


def _compute_cross_validation(
    inst: InstrumentInfo,
    row: pd.Series,
    pillar_map: Dict[str, float],
    macro_regime: str,
) -> tuple[str, int, int, List[str]]:
    """Cross-check all independent strategy pillars and enforce hard conflict vetoes."""
    is_equity = inst.asset_class == AssetClass.VN_STOCK
    check_keys = ["trend_turtle", "mean_reversion", "momentum_flow", "structure_timing"]
    if is_equity:
        check_keys.append("value_quality")

    total = len(check_keys)
    bull_votes = sum(1 for k in check_keys if pillar_map[k] >= 12.0)
    bear_votes = sum(1 for k in check_keys if pillar_map[k] <= -12.0)
    bull_hard_conflict = sum(1 for k in check_keys if pillar_map[k] <= -42.0)
    bear_hard_conflict = sum(1 for k in check_keys if pillar_map[k] >= 42.0)

    rsi = float(row["rsi_14"])
    z = float(row["bb_zscore"])
    bear_div = int(row.get("rsi_bear_div", 0))
    bull_div = int(row.get("rsi_bull_div", 0))
    cmf = float(row.get("cmf_20", 0.0))

    veto_flags: List[str] = []

    if bull_votes >= bear_votes:
        # Candidate LONG checks
        if rsi >= 78.0 and z >= 2.2:
            veto_flags.append("Quá mua cực đại (RSI>78 & Z>+2.2σ): Chặn mua đuổi")
        if bear_div and cmf < -0.05:
            veto_flags.append("Phân kỳ âm RSI kèm CMF rút ròng: Nguy cơ đảo chiều đỉnh")
        if bull_hard_conflict >= 2:
            veto_flags.append("Xung đột mạnh giữa >= 2 trụ cột định lượng")
        if macro_regime == "CRISIS_ALERT" and is_equity:
            veto_flags.append("Báo động Vĩ mô CRISIS_ALERT: Khóa mua mới cổ phiếu")
        return "LONG", bull_votes, total, veto_flags

    # Candidate SHORT checks
    if rsi <= 22.0 and z <= -2.2:
        veto_flags.append("Quá bán cực đại (RSI<22 & Z<-2.2σ): Chặn bán đuổi")
    if bull_div and cmf > 0.05:
        veto_flags.append("Phân kỳ dương RSI kèm dòng tiền vào: Nguy cơ bẫy Short")
    if bear_hard_conflict >= 2:
        veto_flags.append("Xung đột mạnh giữa >= 2 trụ cột định lượng")
    return "SHORT", bear_votes, total, veto_flags


def evaluate_signal(
    inst: InstrumentInfo,
    df: pd.DataFrame,
    capital_vnd: float = 100_000_000.0,
    idx: int = -1,
    win_rate_prior: float = 0.54,
    macro_context: Optional[Dict[str, Any]] = None,
) -> QuantitativeSignal:
    """Run all 6 global methods + Cross-Validation Gate + Macro/Geopolitical Filter."""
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
    s_struct, r_struct = score_structure_timing(row)
    s_val, r_val = score_value_quality(inst)

    pillar_map = {
        "trend_turtle": round(s_trend, 1),
        "mean_reversion": round(s_mean, 1),
        "momentum_flow": round(s_mom, 1),
        "structure_timing": round(s_struct, 1),
        "value_quality": round(s_val, 1),
    }

    # Adaptive weights by regime & asset class
    if inst.asset_class == AssetClass.VN_STOCK:
        if regime == MarketRegime.BULL_TREND:
            weights = {"trend": 0.28, "momentum": 0.25, "mean_rev": 0.12, "struct": 0.17, "value": 0.18}
        elif regime == MarketRegime.SIDEWAYS_RANGE:
            weights = {"trend": 0.12, "momentum": 0.18, "mean_rev": 0.30, "struct": 0.20, "value": 0.20}
        else:
            weights = {"trend": 0.24, "momentum": 0.22, "mean_rev": 0.18, "struct": 0.18, "value": 0.18}
    else:
        if regime == MarketRegime.BULL_TREND:
            weights = {"trend": 0.36, "momentum": 0.28, "mean_rev": 0.16, "struct": 0.20, "value": 0.0}
        elif regime == MarketRegime.SIDEWAYS_RANGE:
            weights = {"trend": 0.16, "momentum": 0.20, "mean_rev": 0.40, "struct": 0.24, "value": 0.0}
        else:
            weights = {"trend": 0.32, "momentum": 0.28, "mean_rev": 0.20, "struct": 0.20, "value": 0.0}

    composite = (
        weights["trend"] * s_trend
        + weights["momentum"] * s_mom
        + weights["mean_rev"] * s_mean
        + weights["struct"] * s_struct
        + weights["value"] * s_val
    )

    macro_regime = str((macro_context or {}).get("macro_regime", "NEUTRAL_CAUTIOUS"))
    macro_risk_mult = float((macro_context or {}).get("risk_multiplier", 1.0))

    crisis_reasons: List[str] = []
    risk_multiplier = macro_risk_mult
    if regime == MarketRegime.CRISIS_SHOCK:
        risk_multiplier = min(risk_multiplier, 0.40)
        if inst.asset_class == AssetClass.VN_STOCK:
            composite = min(composite, -15.0)
            crisis_reasons.append("CẢNH BÁO KHỦNG HOẢNG: Khóa mua mới cổ phiếu cơ sở")
        elif inst.symbol == "XAUUSD":
            composite += 20.0
            crisis_reasons.append("CHẾ ĐỘ TRÚ ẨN: Ưu tiên Vàng (XAUUSD) trong khủng hoảng")
    elif regime == MarketRegime.HIGH_VOLATILITY:
        risk_multiplier = min(risk_multiplier, 0.65)
        crisis_reasons.append("Biến động cao (>1.55x ATR nền): Giảm quy mô vị thế")

    if macro_regime == "CRISIS_ALERT" and inst.symbol == "XAUUSD":
        composite += 15.0
        crisis_reasons.append("Vĩ mô CRISIS_ALERT: Dòng tiền trú ẩn ưu tiên Vàng")

    composite = float(np.clip(composite, -100.0, 100.0))

    # Cross-Validation Check across independent pillars
    _, agreement_count, total_pillars, veto_flags = _compute_cross_validation(
        inst, row, pillar_map, macro_regime
    )
    min_agree = 3 if macro_regime in ("RISK_ON_EXPANSION", "NEUTRAL_CAUTIOUS") else 4
    min_agree = min(min_agree, total_pillars)

    # Determine raw action then gate through cross-validation consensus
    if composite >= 40.0:
        raw_action, raw_dir = TradeAction.STRONG_BUY, "LONG"
    elif composite >= 20.0:
        raw_action, raw_dir = TradeAction.BUY, "LONG"
    elif composite <= -40.0:
        raw_action, raw_dir = TradeAction.STRONG_SELL, ("SHORT" if spec.allow_short else "FLAT")
    elif composite <= -20.0:
        raw_action, raw_dir = TradeAction.SELL, ("SHORT" if spec.allow_short else "FLAT")
    else:
        raw_action, raw_dir = TradeAction.HOLD, "FLAT"

    consensus_status = "WATCHLIST"
    if regime == MarketRegime.CRISIS_SHOCK and inst.asset_class == AssetClass.VN_STOCK:
        action, direction = TradeAction.HOLD, "FLAT"
        consensus_status = "BLOCKED_MACRO"
    elif macro_regime == "CRISIS_ALERT" and inst.asset_class == AssetClass.VN_STOCK and raw_dir == "LONG":
        action, direction = TradeAction.HOLD, "FLAT"
        consensus_status = "BLOCKED_MACRO"
    elif raw_dir != "FLAT":
        if veto_flags:
            action, direction = TradeAction.HOLD, "FLAT"
            consensus_status = "VETOED_CONFLICT"
            crisis_reasons.insert(0, f"RÀ SOÁT CHÉO TỪ CHỐI: {veto_flags[0]}")
        elif agreement_count < min_agree:
            action, direction = TradeAction.HOLD, "FLAT"
            consensus_status = "VETOED_CONFLICT"
            veto_flags.append(f"Chưa đủ đồng thuận chéo ({agreement_count}/{total_pillars}, yêu cầu >= {min_agree})")
            crisis_reasons.insert(0, f"CHỜ ĐỒNG THUẬN CHÉO ({agreement_count}/{total_pillars} phương pháp)")
        else:
            action, direction = raw_action, raw_dir
            consensus_status = "VERIFIED_ENTRY"
    else:
        action, direction = raw_action, raw_dir

    # Confidence integrates composite magnitude + cross-validation agreement bonus
    agree_ratio = agreement_count / max(total_pillars, 1)
    confidence = round(min(98.0, abs(composite) * 0.95 + agree_ratio * 28.0), 1)
    if consensus_status in ("VETOED_CONFLICT", "BLOCKED_MACRO"):
        confidence = min(confidence, 42.0)

    # Structural + ATR Hybrid Entry Zone, Stop Loss & Take Profit
    atr_stop_mult = 1.75 if inst.asset_class in (AssetClass.VN_DERIVATIVE, AssetClass.FOREX) else 2.0
    risk_dist = atr * atr_stop_mult
    sup20 = float(row.get("support_20", price - risk_dist))
    res20 = float(row.get("resistance_20", price + risk_dist * 2.0))

    entry_price = round_to_tick(price, spec.tick_size)
    entry_zone_low = round_to_tick(max(spec.tick_size, price - 0.35 * atr), spec.tick_size)
    entry_zone_high = round_to_tick(price + 0.25 * atr, spec.tick_size)

    if direction == "SHORT":
        struct_sl = max(entry_price + risk_dist * 0.85, min(res20 + 0.25 * atr, entry_price + risk_dist * 1.35))
        stop_loss = round_to_tick(struct_sl, spec.tick_size)
        actual_risk = max(abs(stop_loss - entry_price), atr * 0.8)
        tp1 = round_to_tick(max(spec.tick_size, entry_price - actual_risk * 2.0), spec.tick_size)
        tp2 = round_to_tick(max(spec.tick_size, entry_price - actual_risk * 3.2), spec.tick_size)
    else:
        struct_sl = min(entry_price - risk_dist * 0.85, max(sup20 - 0.25 * atr, entry_price - risk_dist * 1.35))
        stop_loss = round_to_tick(max(spec.tick_size, struct_sl), spec.tick_size)
        actual_risk = max(abs(entry_price - stop_loss), atr * 0.8)
        tp1 = round_to_tick(entry_price + actual_risk * 2.0, spec.tick_size)
        tp2 = round_to_tick(entry_price + actual_risk * 3.2, spec.tick_size)

    rr_ratio = round(abs(tp1 - entry_price) / max(abs(entry_price - stop_loss), 1e-9), 2)

    # Half-Kelly Position Sizing
    b_payoff = max(rr_ratio, 2.0)
    kelly_f = max(0.0, (win_rate_prior * b_payoff - (1.0 - win_rate_prior)) / b_payoff)
    risk_pct = float(np.clip(kelly_f * 0.12, 0.0075, 0.02)) * risk_multiplier
    max_risk_vnd = capital_vnd * risk_pct

    fx_to_vnd = USD_VND_RATE if spec.quote_currency == "USD" else 1.0
    risk_per_unit_vnd = max(abs(entry_price - stop_loss) * spec.contract_multiplier * fx_to_vnd, 1.0)
    margin_per_unit_vnd = max(entry_price * spec.contract_multiplier * spec.initial_margin_pct * fx_to_vnd, 1.0)

    qty_by_risk = max_risk_vnd / risk_per_unit_vnd
    qty_by_margin = (capital_vnd * 0.90) / margin_per_unit_vnd
    suggested_qty = round_to_lot(min(qty_by_risk, qty_by_margin), spec.lot_size)
    if suggested_qty == 0 and direction != "FLAT" and margin_per_unit_vnd * spec.lot_size <= capital_vnd * 0.95:
        suggested_qty = spec.lot_size

    notional_vnd = round(suggested_qty * entry_price * spec.contract_multiplier * fx_to_vnd, 0)
    margin_required_vnd = round(notional_vnd * spec.initial_margin_pct, 0)
    actual_max_risk_vnd = round(suggested_qty * risk_per_unit_vnd, 0)

    reasons = crisis_reasons + r_trend + r_struct + r_mom + r_mean + r_val
    if not reasons:
        reasons = ["Thị trường cân bằng, chờ đủ đồng thuận chéo giữa các phương pháp."]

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
        sub_scores=pillar_map,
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
        agreement_count=agreement_count,
        total_pillars=total_pillars,
        consensus_status=consensus_status,
        veto_flags=veto_flags,
        entry_zone_low=entry_zone_low,
        entry_zone_high=entry_zone_high,
    )
