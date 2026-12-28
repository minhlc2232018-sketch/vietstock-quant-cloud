"""100M VND Single-Ticker Simulator & Multi-Asset Auto-Scanner/Executor."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import (
    ALL_INSTRUMENTS,
    AssetClass,
    DEFAULT_CAPITAL_VND,
    GLOBAL_MULTI_ASSET_UNIVERSE,
    MARKET_SPECS,
    USD_VND_RATE,
    VN_SECTOR_WATCHLIST,
)
from .data_provider import MarketDataProvider, infer_instrument
from .database import TradingDatabase
from .indicators import compute_indicators
from .market_hours import get_all_market_statuses
from .strategies import (
    MarketRegime,
    QuantitativeSignal,
    TradeAction,
    evaluate_signal,
    round_to_tick,
)


def _calc_fees_and_tax(
    asset_class: AssetClass,
    qty: float,
    price: float,
    is_exit: bool,
) -> tuple[float, float]:
    """Return (fee_vnd, tax_vnd) according to exact market microstructure rules."""
    spec = MARKET_SPECS[asset_class]
    fx = USD_VND_RATE if spec.quote_currency == "USD" else 1.0
    notional_vnd = qty * price * spec.contract_multiplier * fx

    if asset_class == AssetClass.VN_DERIVATIVE:
        fee_vnd = qty * spec.fixed_fee_per_unit_vnd
        # VN30F PIT tax formula: 0.1% * (settlement * 100,000 * qty * initial_margin / 2)
        tax_vnd = (
            spec.sell_tax_rate * (notional_vnd * spec.initial_margin_pct / 2.0)
            if is_exit
            else 0.0
        )
        return round(fee_vnd, 0), round(tax_vnd, 0)

    rate = spec.sell_fee_rate if is_exit else spec.buy_fee_rate
    fee_vnd = notional_vnd * rate
    tax_vnd = notional_vnd * spec.sell_tax_rate if is_exit else 0.0
    return round(fee_vnd, 0), round(tax_vnd, 0)


def _calc_pnl_vnd(
    asset_class: AssetClass,
    direction: str,
    entry_price: float,
    exit_price: float,
    qty: float,
) -> float:
    spec = MARKET_SPECS[asset_class]
    fx = USD_VND_RATE if spec.quote_currency == "USD" else 1.0
    diff = (exit_price - entry_price) if direction == "LONG" else (entry_price - exit_price)
    return round(diff * qty * spec.contract_multiplier * fx, 0)


def simulate_100m_vnd(
    symbol: str,
    capital_vnd: float = DEFAULT_CAPITAL_VND,
    bars: int = 240,
    provider: Optional[MarketDataProvider] = None,
    db: Optional[TradingDatabase] = None,
    force_simulated: bool = False,
) -> Dict[str, Any]:
    """Allocate 100M VND, determine entry/exit points, and simulate automated trading."""
    provider = provider or MarketDataProvider()
    db = db or TradingDatabase()
    inst = infer_instrument(symbol)
    spec = MARKET_SPECS[inst.asset_class]

    raw_df, data_source = provider.get_ohlcv(inst.symbol, bars=bars, force_simulated=force_simulated)
    df = compute_indicators(raw_df)

    cash = float(capital_vnd)
    position: Optional[Dict[str, Any]] = None
    trades: List[Dict[str, Any]] = []
    equity_curve: List[Dict[str, Any]] = []

    warmup = min(55, max(20, len(df) // 4))
    wins = 0
    losses = 0

    for i in range(warmup, len(df)):
        row = df.iloc[i]
        date_str = str(row["date"])
        high = float(row["high"])
        low = float(row["low"])
        close = float(row["close"])
        atr = max(float(row["atr_14"]), close * 0.005)

        if position is not None:
            # Enforce T+2.5 settlement for VN spot equities
            can_exit = (i - position["entry_bar"]) >= (3 if spec.settlement_days >= 2.0 else 0)
            exit_price: Optional[float] = None
            exit_reason = ""

            if position["direction"] == "LONG":
                # Update trailing stop once trade moves in favor
                trail_candidate = round_to_tick(high - atr * 2.0, spec.tick_size)
                if close > position["entry_price"] + atr and trail_candidate > position["stop_loss"]:
                    position["stop_loss"] = trail_candidate

                if can_exit:
                    if low <= position["stop_loss"]:
                        exit_price = min(position["stop_loss"], float(row["open"])) if float(row["open"]) < position["stop_loss"] else position["stop_loss"]
                        exit_reason = "Cắt lỗ / Trailing Stop (ATR)"
                    elif high >= position["take_profit_2"]:
                        exit_price = position["take_profit_2"]
                        exit_reason = "Đạt mục tiêu Chốt lời 2 (TP2)"
                    elif high >= position["take_profit_1"] and not position["tp1_hit"]:
                        # Partial scale-out 50% at TP1 and move SL to breakeven
                        half_qty = round(position["qty"] * 0.5, 4 if spec.lot_size < 1 else 0)
                        if spec.lot_size >= 1:
                            half_qty = (int(half_qty) // int(spec.lot_size)) * int(spec.lot_size)
                        if 0 < half_qty < position["qty"]:
                            tp1_px = position["take_profit_1"]
                            fee_ex, tax_ex = _calc_fees_and_tax(inst.asset_class, half_qty, tp1_px, is_exit=True)
                            gross = _calc_pnl_vnd(inst.asset_class, "LONG", position["entry_price"], tp1_px, half_qty)
                            net = gross - fee_ex - tax_ex
                            margin_rel = position["margin_used_vnd"] * (half_qty / position["qty"])
                            cash += margin_rel + net
                            position["qty"] -= half_qty
                            position["margin_used_vnd"] -= margin_rel
                            position["stop_loss"] = max(position["stop_loss"], position["entry_price"])
                            position["tp1_hit"] = True
                            if net > 0:
                                wins += 1
                            else:
                                losses += 1
                            trades.append(
                                {
                                    "direction": "LONG (Chốt 50% TP1)",
                                    "entry_date": position["entry_date"],
                                    "entry_price": position["entry_price"],
                                    "exit_date": date_str,
                                    "exit_price": tp1_px,
                                    "qty": half_qty,
                                    "gross_pnl_vnd": gross,
                                    "fees_tax_vnd": fee_ex + tax_ex,
                                    "net_pnl_vnd": round(net, 0),
                                    "roi_on_margin_pct": round(net / max(margin_rel, 1.0) * 100, 2),
                                    "reason": "Chốt lời từng phần 50% tại TP1 & dời SL về hòa vốn",
                                }
                            )

                if exit_price is None and can_exit:
                    sig_now = evaluate_signal(inst, df, cash + position["margin_used_vnd"], idx=i)
                    if sig_now.action in (TradeAction.SELL, TradeAction.STRONG_SELL):
                        exit_price = close
                        exit_reason = f"Tín hiệu đảo chiều ({sig_now.action.value})"

            else:  # SHORT position (Derivatives, Forex, Crypto, Commodities)
                trail_candidate = round_to_tick(low + atr * 2.0, spec.tick_size)
                if close < position["entry_price"] - atr and trail_candidate < position["stop_loss"]:
                    position["stop_loss"] = trail_candidate

                if high >= position["stop_loss"]:
                    exit_price = max(position["stop_loss"], float(row["open"])) if float(row["open"]) > position["stop_loss"] else position["stop_loss"]
                    exit_reason = "Cắt lỗ / Trailing Stop Short (ATR)"
                elif low <= position["take_profit_2"]:
                    exit_price = position["take_profit_2"]
                    exit_reason = "Đạt mục tiêu Chốt lời Short (TP2)"
                else:
                    sig_now = evaluate_signal(inst, df, cash + position["margin_used_vnd"], idx=i)
                    if sig_now.action in (TradeAction.BUY, TradeAction.STRONG_BUY):
                        exit_price = close
                        exit_reason = f"Tín hiệu đóng Short ({sig_now.action.value})"

            if exit_price is not None and position is not None:
                qty = position["qty"]
                fee_ex, tax_ex = _calc_fees_and_tax(inst.asset_class, qty, exit_price, is_exit=True)
                gross = _calc_pnl_vnd(inst.asset_class, position["direction"], position["entry_price"], exit_price, qty)
                net = gross - fee_ex - tax_ex - position["entry_fee_vnd"]
                cash += position["margin_used_vnd"] + gross - fee_ex - tax_ex
                if net > 0:
                    wins += 1
                else:
                    losses += 1
                trades.append(
                    {
                        "direction": position["direction"],
                        "entry_date": position["entry_date"],
                        "entry_price": position["entry_price"],
                        "exit_date": date_str,
                        "exit_price": round_to_tick(exit_price, spec.tick_size),
                        "qty": qty,
                        "gross_pnl_vnd": gross,
                        "fees_tax_vnd": fee_ex + tax_ex + position["entry_fee_vnd"],
                        "net_pnl_vnd": round(net, 0),
                        "roi_on_margin_pct": round(net / max(position["margin_used_vnd"], 1.0) * 100, 2),
                        "reason": exit_reason,
                    }
                )
                position = None

        # Entry check if flat (and not on the very last bar unless recording live signal)
        if position is None and i < len(df) - 1:
            total_trades_done = wins + losses
            prior_wr = (wins / total_trades_done) if total_trades_done >= 4 else 0.54
            sig = evaluate_signal(inst, df, cash, idx=i, win_rate_prior=prior_wr)

            if sig.direction in ("LONG", "SHORT") and sig.suggested_qty > 0 and sig.confidence >= 45.0:
                entry_fee, _ = _calc_fees_and_tax(inst.asset_class, sig.suggested_qty, sig.entry_price, is_exit=False)
                total_needed = sig.margin_required_vnd + entry_fee
                if total_needed <= cash:
                    cash -= total_needed
                    position = {
                        "direction": sig.direction,
                        "entry_bar": i,
                        "entry_date": date_str,
                        "entry_price": sig.entry_price,
                        "qty": sig.suggested_qty,
                        "margin_used_vnd": sig.margin_required_vnd,
                        "entry_fee_vnd": entry_fee,
                        "stop_loss": sig.stop_loss,
                        "take_profit_1": sig.take_profit_1,
                        "take_profit_2": sig.take_profit_2,
                        "tp1_hit": False,
                    }

        # Mark-to-market equity
        unrealized = 0.0
        locked_margin = 0.0
        if position is not None:
            locked_margin = position["margin_used_vnd"]
            unrealized = _calc_pnl_vnd(
                inst.asset_class,
                position["direction"],
                position["entry_price"],
                close,
                position["qty"],
            )
        equity_curve.append(
            {
                "date": date_str,
                "price": close,
                "equity_vnd": round(cash + locked_margin + unrealized, 0),
            }
        )

    # Close any remaining open position at final close for clear realized simulation accounting
    if position is not None:
        last_row = df.iloc[-1]
        last_close = float(last_row["close"])
        last_date = str(last_row["date"])
        qty = position["qty"]
        fee_ex, tax_ex = _calc_fees_and_tax(inst.asset_class, qty, last_close, is_exit=True)
        gross = _calc_pnl_vnd(inst.asset_class, position["direction"], position["entry_price"], last_close, qty)
        net = gross - fee_ex - tax_ex - position["entry_fee_vnd"]
        cash += position["margin_used_vnd"] + gross - fee_ex - tax_ex
        if net > 0:
            wins += 1
        else:
            losses += 1
        trades.append(
            {
                "direction": position["direction"],
                "entry_date": position["entry_date"],
                "entry_price": position["entry_price"],
                "exit_date": last_date,
                "exit_price": last_close,
                "qty": qty,
                "gross_pnl_vnd": gross,
                "fees_tax_vnd": fee_ex + tax_ex + position["entry_fee_vnd"],
                "net_pnl_vnd": round(net, 0),
                "roi_on_margin_pct": round(net / max(position["margin_used_vnd"], 1.0) * 100, 2),
                "reason": "Tất toán mô phỏng cuối kỳ (Mark-to-Market)",
            }
        )
        position = None
        if equity_curve:
            equity_curve[-1]["equity_vnd"] = round(cash, 0)

    final_capital = round(cash, 0)
    net_profit = round(final_capital - capital_vnd, 0)
    roi_pct = round(net_profit / capital_vnd * 100.0, 2)

    eq_series = pd.Series([pt["equity_vnd"] for pt in equity_curve], dtype=float)
    if len(eq_series) > 1:
        roll_max = eq_series.cummax()
        dd_series = (eq_series - roll_max) / roll_max.replace(0.0, np.nan)
        max_dd_pct = round(abs(float(dd_series.min())) * 100.0, 2)
        rets = eq_series.pct_change().dropna()
        std_ret = float(rets.std())
        sharpe = round((float(rets.mean()) / std_ret) * np.sqrt(252), 2) if std_ret > 1e-9 else 0.0
    else:
        max_dd_pct = 0.0
        sharpe = 0.0

    gross_wins = sum(t["net_pnl_vnd"] for t in trades if t["net_pnl_vnd"] > 0)
    gross_losses = abs(sum(t["net_pnl_vnd"] for t in trades if t["net_pnl_vnd"] < 0))
    profit_factor = round(gross_wins / gross_losses, 2) if gross_losses > 0 else (9.99 if gross_wins > 0 else 0.0)
    total_trades = len(trades)
    win_rate = round((sum(1 for t in trades if t["net_pnl_vnd"] > 0) / total_trades) * 100.0, 1) if total_trades > 0 else 0.0

    # Generate actionable live signal on latest bar with 100M VND capital
    current_sig = evaluate_signal(inst, df, capital_vnd=capital_vnd, idx=-1)
    current_sig_dict = asdict(current_sig)
    current_sig_dict["asset_class"] = current_sig.asset_class.value
    current_sig_dict["regime"] = current_sig.regime.value
    current_sig_dict["action"] = current_sig.action.value

    result = {
        "symbol": inst.symbol,
        "name": inst.name,
        "sector": inst.sector,
        "category": inst.category,
        "asset_class": inst.asset_class.value,
        "initial_capital_vnd": capital_vnd,
        "final_capital_vnd": final_capital,
        "net_profit_vnd": net_profit,
        "roi_pct": roi_pct,
        "total_trades": total_trades,
        "win_rate_pct": win_rate,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_dd_pct,
        "sharpe_ratio": sharpe,
        "data_source": data_source,
        "current_signal": current_sig_dict,
        "equity_curve": equity_curve[-120:],  # Keep chart crisp
        "trades": trades,
    }
    result["simulation_id"] = db.save_simulation(result)
    return result


def run_auto_scan_and_execute(
    capital_per_trade_vnd: float = DEFAULT_CAPITAL_VND,
    min_confidence: float = 55.0,
    max_open_positions: int = 12,
    provider: Optional[MarketDataProvider] = None,
    db: Optional[TradingDatabase] = None,
    force_simulated: bool = False,
    macro_context: Optional[Dict[str, Any]] = None,
    now_dt: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Scan all 42 curated assets across 5 markets and auto-execute cross-validated trades."""
    provider = provider or MarketDataProvider()
    db = db or TradingDatabase()

    universe = VN_SECTOR_WATCHLIST + GLOBAL_MULTI_ASSET_UNIVERSE
    open_positions = {p["symbol"]: p for p in db.get_positions(status="OPEN")}

    scan_rows: List[Dict[str, Any]] = []
    executed_orders: List[Dict[str, Any]] = []
    blocked_out_of_hours = 0
    regime_counts: Dict[str, int] = {r.value: 0 for r in MarketRegime}
    market_statuses = get_all_market_statuses(now_dt)

    for inst in universe:
        raw_df, data_source = provider.get_ohlcv(inst.symbol, bars=200, force_simulated=force_simulated)
        df = compute_indicators(raw_df)
        sig: QuantitativeSignal = evaluate_signal(
            inst,
            df,
            capital_vnd=capital_per_trade_vnd,
            idx=-1,
            macro_context=macro_context,
        )
        m_stat = market_statuses[inst.asset_class.value]
        is_market_open = bool(m_stat["is_open"])
        regime_counts[sig.regime.value] = regime_counts.get(sig.regime.value, 0) + 1

        snapshot = {
            "symbol": inst.symbol,
            "name": inst.name,
            "asset_class": inst.asset_class.value,
            "sector": inst.sector,
            "category": inst.category,
            "price": sig.price,
            "regime": sig.regime.value,
            "action": sig.action.value,
            "direction": sig.direction,
            "confidence": sig.confidence,
            "composite_score": sig.composite_score,
            "entry_price": sig.entry_price,
            "entry_zone_low": sig.entry_zone_low,
            "entry_zone_high": sig.entry_zone_high,
            "stop_loss": sig.stop_loss,
            "take_profit_1": sig.take_profit_1,
            "take_profit_2": sig.take_profit_2,
            "risk_reward": sig.risk_reward,
            "suggested_qty": sig.suggested_qty,
            "margin_required_vnd": sig.margin_required_vnd,
            "agreement_count": sig.agreement_count,
            "total_pillars": sig.total_pillars,
            "consensus_status": sig.consensus_status,
            "veto_flags": sig.veto_flags,
            "sub_scores": sig.sub_scores,
            "pe_ratio": inst.pe_ratio,
            "pb_ratio": inst.pb_ratio,
            "roe_pct": inst.roe_pct,
            "reasons": sig.reasons,
            "data_source": data_source,
            "market_open": is_market_open,
            "market_session": str(m_stat["session_name"]),
            "next_open": str(m_stat["next_open"]),
        }
        scan_rows.append(snapshot)

        # 1. Manage existing OPEN position
        if inst.symbol in open_positions:
            pos = open_positions[inst.symbol]
            unrealized = _calc_pnl_vnd(
                inst.asset_class,
                pos["direction"],
                pos["entry_price"],
                sig.price,
                pos["qty"],
            )
            if not is_market_open:
                # Strictly forbid closing orders outside official exchange trading hours
                pos["current_price"] = sig.price
                pos["unrealized_pnl_vnd"] = round(unrealized, 0)
                db.upsert_position(pos)
                blocked_out_of_hours += 1
                continue

            should_close = False
            close_reason = ""
            if pos["direction"] == "LONG":
                if sig.price <= pos["stop_loss"]:
                    should_close, close_reason = True, "Tự động cắt lỗ chạm Stop Loss"
                elif sig.price >= pos["take_profit_1"]:
                    should_close, close_reason = True, "Tự động chốt lời chạm TP1"
                elif sig.action in (TradeAction.SELL, TradeAction.STRONG_SELL):
                    should_close, close_reason = True, f"Tín hiệu đảo chiều ({sig.action.value})"
            else:
                if sig.price >= pos["stop_loss"]:
                    should_close, close_reason = True, "Tự động cắt lỗ Short chạm Stop Loss"
                elif sig.price <= pos["take_profit_1"]:
                    should_close, close_reason = True, "Tự động chốt lời Short chạm TP1"
                elif sig.action in (TradeAction.BUY, TradeAction.STRONG_BUY):
                    should_close, close_reason = True, f"Tín hiệu đóng vị thế Short ({sig.action.value})"

            if should_close:
                fee_ex, tax_ex = _calc_fees_and_tax(inst.asset_class, pos["qty"], sig.price, is_exit=True)
                net_pnl = unrealized - fee_ex - tax_ex
                pos.update(
                    {
                        "current_price": sig.price,
                        "unrealized_pnl_vnd": round(net_pnl, 0),
                        "status": "CLOSED",
                        "rationale": close_reason,
                    }
                )
                db.upsert_position(pos)
                del open_positions[inst.symbol]
                order = {
                    "symbol": inst.symbol,
                    "asset_class": inst.asset_class.value,
                    "side": "SELL" if pos["direction"] == "LONG" else "COVER",
                    "order_type": "AUTO_EXIT",
                    "qty": pos["qty"],
                    "price": sig.price,
                    "notional_vnd": round(sig.price * pos["qty"] * MARKET_SPECS[inst.asset_class].contract_multiplier, 0),
                    "fee_vnd": fee_ex,
                    "tax_vnd": tax_ex,
                    "pnl_vnd": round(net_pnl, 0),
                    "confidence": sig.confidence,
                    "rationale": close_reason,
                    "data_source": data_source,
                }
                db.record_order(order)
                executed_orders.append(order)
            else:
                pos["current_price"] = sig.price
                pos["unrealized_pnl_vnd"] = round(unrealized, 0)
                db.upsert_position(pos)

        # 2. Auto-enter ONLY cross-validated signals DURING official exchange trading hours
        elif (
            len(open_positions) < max_open_positions
            and sig.consensus_status == "VERIFIED_ENTRY"
            and sig.direction in ("LONG", "SHORT")
            and sig.confidence >= min_confidence
            and sig.risk_reward >= 1.8
            and sig.suggested_qty > 0
        ):
            if not is_market_open:
                blocked_out_of_hours += 1
                continue
            fee_in, _ = _calc_fees_and_tax(inst.asset_class, sig.suggested_qty, sig.entry_price, is_exit=False)
            rationale_str = f"[Đồng thuận {sig.agreement_count}/{sig.total_pillars}] " + " | ".join(sig.reasons[:3])
            pos = {
                "symbol": inst.symbol,
                "asset_class": inst.asset_class.value,
                "direction": sig.direction,
                "entry_date": sig.date,
                "entry_price": sig.entry_price,
                "qty": sig.suggested_qty,
                "margin_used_vnd": sig.margin_required_vnd,
                "stop_loss": sig.stop_loss,
                "take_profit_1": sig.take_profit_1,
                "take_profit_2": sig.take_profit_2,
                "current_price": sig.price,
                "unrealized_pnl_vnd": -fee_in,
                "status": "OPEN",
                "confidence": sig.confidence,
                "rationale": rationale_str,
            }
            db.upsert_position(pos)
            open_positions[inst.symbol] = pos
            order = {
                "symbol": inst.symbol,
                "asset_class": inst.asset_class.value,
                "side": "BUY" if sig.direction == "LONG" else "SHORT",
                "order_type": "AUTO_ENTRY",
                "qty": sig.suggested_qty,
                "price": sig.entry_price,
                "notional_vnd": sig.notional_vnd,
                "fee_vnd": fee_in,
                "tax_vnd": 0.0,
                "pnl_vnd": -fee_in,
                "confidence": sig.confidence,
                "rationale": rationale_str,
                "data_source": data_source,
            }
            db.record_order(order)
            executed_orders.append(order)

    db.save_scan_snapshots(scan_rows)

    dominant_regime = max(regime_counts.items(), key=lambda kv: kv[1])[0]
    return {
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_scanned": len(scan_rows),
        "dominant_regime": dominant_regime,
        "regime_counts": regime_counts,
        "market_statuses": market_statuses,
        "blocked_out_of_hours_count": blocked_out_of_hours,
        "executed_orders_count": len(executed_orders),
        "executed_orders": executed_orders,
        "open_positions_count": len(open_positions),
        "scan_results": sorted(scan_rows, key=lambda x: x["confidence"], reverse=True),
    }
