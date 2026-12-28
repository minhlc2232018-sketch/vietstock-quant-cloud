"""Starlette Web API & Dashboard server for the Multi-Asset Quantitative Trading System."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.routing import Route

from .config import (
    DEFAULT_CAPITAL_VND,
    GLOBAL_MULTI_ASSET_UNIVERSE,
    GLOBAL_QUANT_METHODS,
    HISTORICAL_CRISES,
    MARKET_SPECS,
    VN_SECTOR_WATCHLIST,
)
from .data_provider import MarketDataProvider
from .database import TradingDatabase
from .simulator import run_auto_scan_and_execute, simulate_100m_vnd


STATIC_DIR = Path(__file__).resolve().parent / "static"
provider = MarketDataProvider(prefer_live=True)
db = TradingDatabase()


async def index_page(request: Request) -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


async def api_overview(request: Request) -> JSONResponse:
    vn_list = []
    for inst in VN_SECTOR_WATCHLIST:
        d = asdict(inst)
        d["asset_class"] = inst.asset_class.value
        vn_list.append(d)

    global_list = []
    for inst in GLOBAL_MULTI_ASSET_UNIVERSE:
        d = asdict(inst)
        d["asset_class"] = inst.asset_class.value
        global_list.append(d)

    specs = {}
    for k, v in MARKET_SPECS.items():
        sd = asdict(v)
        sd["asset_class"] = v.asset_class.value
        specs[k.value] = sd

    return JSONResponse(
        {
            "vn_watchlist": vn_list,
            "global_universe": global_list,
            "market_specs": specs,
            "crises": [asdict(c) for c in HISTORICAL_CRISES],
            "quant_methods": GLOBAL_QUANT_METHODS,
            "latest_scan": db.get_latest_scan(),
            "positions": db.get_positions(),
            "orders": db.get_orders(limit=50),
            "simulations": db.get_simulations(limit=15),
        }
    )


async def api_simulate(request: Request) -> JSONResponse:
    try:
        body: Dict[str, Any] = await request.json()
    except Exception:
        body = {}

    symbol = str(body.get("symbol", "HPG")).strip().upper()
    if not symbol:
        return JSONResponse({"error": "Vui lòng nhập mã giao dịch hợp lệ."}, status_code=400)

    capital_vnd = float(body.get("capital_vnd", DEFAULT_CAPITAL_VND))
    bars = int(body.get("bars", 240))
    force_sim = bool(body.get("force_simulated", False))

    result = simulate_100m_vnd(
        symbol=symbol,
        capital_vnd=capital_vnd,
        bars=max(90, min(bars, 500)),
        provider=provider,
        db=db,
        force_simulated=force_sim,
    )
    return JSONResponse(result)


async def api_autoscan(request: Request) -> JSONResponse:
    try:
        body: Dict[str, Any] = await request.json()
    except Exception:
        body = {}

    capital = float(body.get("capital_per_trade_vnd", DEFAULT_CAPITAL_VND))
    min_conf = float(body.get("min_confidence", 55.0))
    force_sim = bool(body.get("force_simulated", False))

    res = run_auto_scan_and_execute(
        capital_per_trade_vnd=capital,
        min_confidence=min_conf,
        provider=provider,
        db=db,
        force_simulated=force_sim,
    )
    return JSONResponse(
        {
            **res,
            "positions": db.get_positions(),
            "orders": db.get_orders(limit=50),
        }
    )


async def api_export_csv(request: Request) -> FileResponse | JSONResponse:
    filename = request.path_params["filename"]
    safe_name = Path(filename).name
    target = db.export_dir / safe_name
    if not target.exists():
        db.export_tables_to_csv()
    if not target.exists():
        return JSONResponse({"error": "Không tìm thấy tệp xuất."}, status_code=404)
    return FileResponse(path=str(target), filename=safe_name, media_type="text/csv")


app = Starlette(
    routes=[
        Route("/", index_page, methods=["GET"]),
        Route("/api/overview", api_overview, methods=["GET"]),
        Route("/api/simulate", api_simulate, methods=["POST"]),
        Route("/api/autoscan", api_autoscan, methods=["POST"]),
        Route("/api/export/{filename}", api_export_csv, methods=["GET"]),
    ]
)


def run_server(host: str = "127.0.0.1", port: int = 8050) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
