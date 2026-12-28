"""Command-line interface for the Multi-Asset Quantitative Automated Trading System."""

from __future__ import annotations

import argparse
import json
from typing import Optional

from .config import DEFAULT_CAPITAL_VND, VN_SECTOR_WATCHLIST
from .data_provider import MarketDataProvider
from .database import TradingDatabase
from .simulator import run_auto_scan_and_execute, simulate_100m_vnd


def print_watchlist() -> None:
    print("\n=== DANH MỤC 30 MÃ CỔ PHIẾU TIỀM NĂNG VIỆT NAM (10 NGÀNH x 3 TIÊU CHÍ) ===")
    current_sector = ""
    for inst in VN_SECTOR_WATCHLIST:
        if inst.sector != current_sector:
            current_sector = inst.sector
            print(f"\n[{current_sector.upper()}]")
        print(
            f"  {inst.symbol:<5} | {inst.category:<20} | P/E: {inst.pe_ratio:<5.1f} | "
            f"P/B: {inst.pb_ratio:<4.2f} | ROE: {inst.roe_pct:<5.1f}% | {inst.name}"
        )


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(
        description="Hệ thống Tự động Giao dịch & Mô phỏng Định lượng Đa tài sản"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("watchlist", help="Hiển thị danh mục 30 mã VN theo 10 ngành")

    p_sim = sub.add_parser("simulate", help="Mô phỏng giao dịch vốn 100 triệu VNĐ cho 1 mã")
    p_sim.add_argument("--symbol", required=True, help="Mã chứng khoán/phái sinh/forex/crypto/hàng hóa (vd: HPG, FPT, VN30F1M, BTCUSDT, XAUUSD)")
    p_sim.add_argument("--capital", type=float, default=DEFAULT_CAPITAL_VND, help="Vốn ban đầu (mặc định 100,000,000 VNĐ)")
    p_sim.add_argument("--bars", type=int, default=240, help="Số phiên mô phỏng")
    p_sim.add_argument("--offline", action="store_true", help="Chạy dữ liệu mô phỏng hiệu chỉnh offline")

    p_scan = sub.add_parser("autoscan", help="Quét toàn bộ danh mục đa tài sản và tự động khớp lệnh")
    p_scan.add_argument("--min-conf", type=float, default=55.0, help="Độ tin cậy tối thiểu để tự động vào lệnh")
    p_scan.add_argument("--offline", action="store_true", help="Chạy dữ liệu mô phỏng hiệu chỉnh offline")

    p_srv = sub.add_parser("serve", help="Khởi động giao diện Web Dashboard")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8050)

    args = parser.parse_args(argv)
    db = TradingDatabase()

    if args.cmd == "watchlist":
        print_watchlist()
    elif args.cmd == "simulate":
        provider = MarketDataProvider(prefer_live=not args.offline)
        res = simulate_100m_vnd(
            symbol=args.symbol,
            capital_vnd=args.capital,
            bars=args.bars,
            provider=provider,
            db=db,
            force_simulated=args.offline,
        )
        sig = res["current_signal"]
        print(f"\n=== KẾT QUẢ MÔ PHỎNG VỐN {res['initial_capital_vnd']:,.0f} VNĐ — MÃ {res['symbol']} ===")
        print(f"Tài sản: {res['name']} ({res['asset_class']}) | Nguồn dữ liệu: {res['data_source']}")
        print(f"Vốn cuối kỳ: {res['final_capital_vnd']:,.0f} VNĐ | Lợi nhuận ròng: {res['net_profit_vnd']:+,.0f} VNĐ ({res['roi_pct']:+.2f}%)")
        print(f"Số lệnh: {res['total_trades']} | Win Rate: {res['win_rate_pct']}% | Profit Factor: {res['profit_factor']} | Max DD: {res['max_drawdown_pct']}% | Sharpe: {res['sharpe_ratio']}")
        print("\n--- KHUYẾN NGHỊ ĐIỂM VÀO / ĐIỂM RA HIỆN TẠI ---")
        print(
            f"Chế độ vĩ mô: {sig['regime']} | Tín hiệu: {sig['action']} ({sig['direction']}) | Tin cậy: {sig['confidence']}%"
        )
        print(
            f"Điểm vào (Entry): {sig['entry_price']:,.2f} | Cắt lỗ (SL): {sig['stop_loss']:,.2f} | "
            f"Chốt lời 1: {sig['take_profit_1']:,.2f} | Chốt lời 2: {sig['take_profit_2']:,.2f} | R:R = 1:{sig['risk_reward']}"
        )
        print(f"Khối lượng đề xuất: {sig['suggested_qty']} | Ký quỹ/Giá trị: {sig['margin_required_vnd']:,.0f} VNĐ")
        print("Lý do định lượng:", " ; ".join(sig["reasons"]))
    elif args.cmd == "autoscan":
        provider = MarketDataProvider(prefer_live=not args.offline)
        res = run_auto_scan_and_execute(
            min_confidence=args.min_conf,
            provider=provider,
            db=db,
            force_simulated=args.offline,
        )
        print(json.dumps({
            "scanned_at": res["scanned_at"],
            "total_scanned": res["total_scanned"],
            "dominant_regime": res["dominant_regime"],
            "executed_orders_count": res["executed_orders_count"],
            "open_positions_count": res["open_positions_count"],
        }, ensure_ascii=False, indent=2))
    elif args.cmd == "serve":
        from .server import run_server

        run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
