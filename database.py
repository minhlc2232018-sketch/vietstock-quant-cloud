"""SQLite persistence and CSV export layer for automated trading and simulations."""

from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "trading_system.db"
DEFAULT_EXPORT_DIR = Path(__file__).resolve().parent / "data" / "exports"


class TradingDatabase:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.export_dir = self.db_path.parent / "exports"
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS simulations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    initial_capital_vnd REAL NOT NULL,
                    final_capital_vnd REAL NOT NULL,
                    net_profit_vnd REAL NOT NULL,
                    roi_pct REAL NOT NULL,
                    total_trades INTEGER NOT NULL,
                    win_rate_pct REAL NOT NULL,
                    profit_factor REAL NOT NULL,
                    max_drawdown_pct REAL NOT NULL,
                    sharpe_ratio REAL NOT NULL,
                    data_source TEXT NOT NULL,
                    current_signal_json TEXT NOT NULL,
                    equity_curve_json TEXT NOT NULL,
                    trades_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auto_positions (
                    symbol TEXT PRIMARY KEY,
                    asset_class TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    qty REAL NOT NULL,
                    margin_used_vnd REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit_1 REAL NOT NULL,
                    take_profit_2 REAL NOT NULL,
                    current_price REAL NOT NULL,
                    unrealized_pnl_vnd REAL NOT NULL,
                    status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    rationale TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auto_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    side TEXT NOT NULL,
                    order_type TEXT NOT NULL,
                    qty REAL NOT NULL,
                    price REAL NOT NULL,
                    notional_vnd REAL NOT NULL,
                    fee_vnd REAL NOT NULL,
                    tax_vnd REAL NOT NULL,
                    pnl_vnd REAL NOT NULL,
                    confidence REAL NOT NULL,
                    rationale TEXT NOT NULL,
                    data_source TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scan_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scanned_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    sector TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price REAL NOT NULL,
                    regime TEXT NOT NULL,
                    action TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    composite_score REAL NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit_1 REAL NOT NULL,
                    risk_reward REAL NOT NULL,
                    data_source TEXT NOT NULL
                );
                """
            )

    def save_simulation(self, sim: Dict[str, Any]) -> int:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO simulations (
                    created_at, symbol, asset_class, initial_capital_vnd, final_capital_vnd,
                    net_profit_vnd, roi_pct, total_trades, win_rate_pct, profit_factor,
                    max_drawdown_pct, sharpe_ratio, data_source, current_signal_json,
                    equity_curve_json, trades_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    sim["symbol"],
                    sim["asset_class"],
                    sim["initial_capital_vnd"],
                    sim["final_capital_vnd"],
                    sim["net_profit_vnd"],
                    sim["roi_pct"],
                    sim["total_trades"],
                    sim["win_rate_pct"],
                    sim["profit_factor"],
                    sim["max_drawdown_pct"],
                    sim["sharpe_ratio"],
                    sim["data_source"],
                    json.dumps(sim["current_signal"], ensure_ascii=False),
                    json.dumps(sim["equity_curve"], ensure_ascii=False),
                    json.dumps(sim["trades"], ensure_ascii=False),
                ),
            )
            sim_id = int(cur.lastrowid)
        self.export_tables_to_csv()
        return sim_id

    def get_simulations(self, limit: int = 25) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM simulations ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["current_signal"] = json.loads(item.pop("current_signal_json"))
            item["equity_curve"] = json.loads(item.pop("equity_curve_json"))
            item["trades"] = json.loads(item.pop("trades_json"))
            result.append(item)
        return result

    def upsert_position(self, pos: Dict[str, Any]) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO auto_positions (
                    symbol, asset_class, direction, entry_date, entry_price, qty,
                    margin_used_vnd, stop_loss, take_profit_1, take_profit_2,
                    current_price, unrealized_pnl_vnd, status, confidence, rationale, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    asset_class=excluded.asset_class,
                    direction=excluded.direction,
                    entry_date=excluded.entry_date,
                    entry_price=excluded.entry_price,
                    qty=excluded.qty,
                    margin_used_vnd=excluded.margin_used_vnd,
                    stop_loss=excluded.stop_loss,
                    take_profit_1=excluded.take_profit_1,
                    take_profit_2=excluded.take_profit_2,
                    current_price=excluded.current_price,
                    unrealized_pnl_vnd=excluded.unrealized_pnl_vnd,
                    status=excluded.status,
                    confidence=excluded.confidence,
                    rationale=excluded.rationale,
                    updated_at=excluded.updated_at
                """,
                (
                    pos["symbol"],
                    pos["asset_class"],
                    pos["direction"],
                    pos["entry_date"],
                    pos["entry_price"],
                    pos["qty"],
                    pos["margin_used_vnd"],
                    pos["stop_loss"],
                    pos["take_profit_1"],
                    pos["take_profit_2"],
                    pos["current_price"],
                    pos["unrealized_pnl_vnd"],
                    pos["status"],
                    pos["confidence"],
                    pos["rationale"],
                    now,
                ),
            )

    def get_positions(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM auto_positions WHERE status = ? ORDER BY updated_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM auto_positions ORDER BY status DESC, updated_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def record_order(self, order: Dict[str, Any]) -> int:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO auto_orders (
                    created_at, symbol, asset_class, side, order_type, qty, price,
                    notional_vnd, fee_vnd, tax_vnd, pnl_vnd, confidence, rationale, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    order["symbol"],
                    order["asset_class"],
                    order["side"],
                    order["order_type"],
                    order["qty"],
                    order["price"],
                    order["notional_vnd"],
                    order["fee_vnd"],
                    order["tax_vnd"],
                    order["pnl_vnd"],
                    order["confidence"],
                    order["rationale"],
                    order["data_source"],
                ),
            )
            return int(cur.lastrowid)

    def get_orders(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM auto_orders ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def save_scan_snapshots(self, snapshots: List[Dict[str, Any]]) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute("DELETE FROM scan_snapshots")
            conn.executemany(
                """
                INSERT INTO scan_snapshots (
                    scanned_at, symbol, asset_class, sector, category, price, regime,
                    action, direction, confidence, composite_score, entry_price,
                    stop_loss, take_profit_1, risk_reward, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        now,
                        s["symbol"],
                        s["asset_class"],
                        s["sector"],
                        s["category"],
                        s["price"],
                        s["regime"],
                        s["action"],
                        s["direction"],
                        s["confidence"],
                        s["composite_score"],
                        s["entry_price"],
                        s["stop_loss"],
                        s["take_profit_1"],
                        s["risk_reward"],
                        s["data_source"],
                    )
                    for s in snapshots
                ],
            )
        self.export_tables_to_csv()

    def get_latest_scan(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM scan_snapshots ORDER BY confidence DESC, composite_score DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def export_tables_to_csv(self) -> None:
        """Persist human-readable CSV audit logs for tracking and Excel reference."""
        exports = {
            "auto_orders.csv": "SELECT * FROM auto_orders ORDER BY id DESC",
            "auto_positions.csv": "SELECT * FROM auto_positions ORDER BY updated_at DESC",
            "watchlist_signals.csv": "SELECT * FROM scan_snapshots ORDER BY confidence DESC",
            "simulations_summary.csv": (
                "SELECT id, created_at, symbol, asset_class, initial_capital_vnd, "
                "final_capital_vnd, net_profit_vnd, roi_pct, total_trades, win_rate_pct, "
                "profit_factor, max_drawdown_pct, sharpe_ratio, data_source "
                "FROM simulations ORDER BY id DESC"
            ),
        }
        with self._connect() as conn:
            for fname, query in exports.items():
                rows = conn.execute(query).fetchall()
                out_path = self.export_dir / fname
                with out_path.open("w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    if rows:
                        writer.writerow(rows[0].keys())
                        writer.writerows([tuple(r) for r in rows])
                    else:
                        writer.writerow(["empty"])

    def prune_old_records(self, max_sims: int = 100, max_orders: int = 300) -> int:
        """Auto-cleanup old simulations/orders and VACUUM DB to prevent storage bloat."""
        deleted = 0
        with self._connect() as conn:
            cur1 = conn.execute(
                "DELETE FROM simulations WHERE id NOT IN (SELECT id FROM simulations ORDER BY id DESC LIMIT ?)",
                (max_sims,),
            )
            deleted += cur1.rowcount or 0
            cur2 = conn.execute(
                "DELETE FROM auto_orders WHERE id NOT IN (SELECT id FROM auto_orders ORDER BY id DESC LIMIT ?)",
                (max_orders,),
            )
            deleted += cur2.rowcount or 0
        if deleted > 0:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("VACUUM")
        return deleted

    def reset_all_data(self) -> None:
        """Completely wipe all trading, simulation, position, order, and scan records to start fresh."""
        with self._connect() as conn:
            conn.executescript(
                """
                DELETE FROM simulations;
                DELETE FROM auto_positions;
                DELETE FROM auto_orders;
                DELETE FROM scan_snapshots;
                DELETE FROM sqlite_sequence WHERE name IN ('simulations', 'auto_orders', 'scan_snapshots');
                """
            )
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("VACUUM")
        self.export_tables_to_csv()
