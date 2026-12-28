"""Starlette Web API & Dashboard server with password auth (default: 8385) and auto cache cleanup."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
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
from .macro_intel import build_macro_snapshot
from .simulator import run_auto_scan_and_execute, simulate_100m_vnd


STATIC_DIR = Path(__file__).resolve().parent / "static"
provider = MarketDataProvider(prefer_live=True)
db = TradingDatabase()

APP_PASSWORD = os.environ.get("TRADING_APP_PASSWORD", "8385")
_SESSION_SECRET = os.environ.get("TRADING_SESSION_SECRET") or secrets.token_hex(32)
COOKIE_NAME = "vq_session"


def _make_token(pw: str) -> str:
    return hmac.new(_SESSION_SECRET.encode("utf-8"), pw.encode("utf-8"), hashlib.sha256).hexdigest()


def _is_authenticated(request: Request) -> bool:
    cookie_tok = request.cookies.get(COOKIE_NAME, "")
    header_tok = request.headers.get("X-App-Password", "")
    expected_tok = _make_token(APP_PASSWORD)
    if cookie_tok and hmac.compare_digest(cookie_tok, expected_tok):
        return True
    if header_tok and hmac.compare_digest(header_tok, APP_PASSWORD):
        return True
    return False


async def index_page(request: Request) -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


async def api_login(request: Request) -> JSONResponse:
    try:
        body: Dict[str, Any] = await request.json()
    except Exception:
        body = {}
    pw = str(body.get("password", ""))
    if not hmac.compare_digest(pw, APP_PASSWORD):
        return JSONResponse({"ok": False, "error": "Mật khẩu không đúng."}, status_code=401)
    resp = JSONResponse({"ok": True})
    resp.set_cookie(COOKIE_NAME, _make_token(APP_PASSWORD), httponly=True, samesite="lax", max_age=86400)
    return resp


async def api_logout(request: Request) -> JSONResponse:
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME)
    return resp


async def api_auth_check(request: Request) -> JSONResponse:
    return JSONResponse({"authenticated": _is_authenticated(request)})


async def api_overview(request: Request) -> JSONResponse:
    if not _is_authenticated(request):
        return JSONResponse({"error": "Yêu cầu đăng nhập."}, status_code=401)

    vn_list = [{**asdict(inst), "asset_class": inst.asset_class.value} for inst in VN_SECTOR_WATCHLIST]
    global_list = [{**asdict(inst), "asset_class": inst.asset_class.value} for inst in GLOBAL_MULTI_ASSET_UNIVERSE]
    specs = {k.value: {**asdict(v), "asset_class": v.asset_class.value} for k, v in MARKET_SPECS.items()}
    latest_scan = db.get_latest_scan()
    macro_intel = build_macro_snapshot(scan_rows=latest_scan, prefer_live=provider.prefer_live)

    return JSONResponse(
        {
            "vn_watchlist": vn_list,
            "global_universe": global_list,
            "market_specs": specs,
            "crises": [asdict(c) for c in HISTORICAL_CRISES],
            "quant_methods": GLOBAL_QUANT_METHODS,
            "macro_intel": macro_intel,
            "latest_scan": latest_scan,
            "positions": db.get_positions(),
            "orders": db.get_orders(limit=50),
            "simulations": db.get_simulations(limit=15),
        }
    )


async def api_simulate(request: Request) -> JSONResponse:
    if not _is_authenticated(request):
        return JSONResponse({"error": "Yêu cầu đăng nhập."}, status_code=401)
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
    if not _is_authenticated(request):
        return JSONResponse({"error": "Yêu cầu đăng nhập."}, status_code=401)
    try:
        body: Dict[str, Any] = await request.json()
    except Exception:
        body = {}

    capital = float(body.get("capital_per_trade_vnd", DEFAULT_CAPITAL_VND))
    min_conf = float(body.get("min_confidence", 55.0))
    force_sim = bool(body.get("force_simulated", False))

    macro_pre = build_macro_snapshot(scan_rows=None, prefer_live=(provider.prefer_live and not force_sim))
    res = run_auto_scan_and_execute(
        capital_per_trade_vnd=capital,
        min_confidence=min_conf,
        provider=provider,
        db=db,
        force_simulated=force_sim,
        macro_context=macro_pre,
    )
    macro_final = build_macro_snapshot(scan_rows=res["scan_results"], prefer_live=(provider.prefer_live and not force_sim))
    return JSONResponse(
        {
            **res,
            "macro_intel": macro_final,
            "positions": db.get_positions(),
            "orders": db.get_orders(limit=50),
        }
    )


async def api_clear_cache(request: Request) -> JSONResponse:
    if not _is_authenticated(request):
        return JSONResponse({"error": "Yêu cầu đăng nhập."}, status_code=401)
    cleared = provider.clear_cache()
    pruned = db.prune_old_records(max_sims=100, max_orders=300)
    return JSONResponse({"ok": True, "cleared_cache_entries": cleared, "pruned_db_rows": pruned})


async def api_export_csv(request: Request) -> FileResponse | JSONResponse:
    if not _is_authenticated(request):
        return JSONResponse({"error": "Yêu cầu đăng nhập."}, status_code=401)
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
        Route("/api/login", api_login, methods=["POST"]),
        Route("/api/logout", api_logout, methods=["POST"]),
        Route("/api/auth/check", api_auth_check, methods=["GET"]),
        Route("/api/overview", api_overview, methods=["GET"]),
        Route("/api/simulate", api_simulate, methods=["POST"]),
        Route("/api/autoscan", api_autoscan, methods=["POST"]),
        Route("/api/cache/clear", api_clear_cache, methods=["POST"]),
        Route("/api/export/{filename}", api_export_csv, methods=["GET"]),
    ]
)


def run_server(host: str = "127.0.0.1", port: int = 8050) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
