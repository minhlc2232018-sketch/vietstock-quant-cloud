"""Official exchange trading-hours gatekeeper (prevents out-of-hours order execution)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from .config import AssetClass


ICT = timezone(timedelta(hours=7))

# Fixed major Vietnam public holidays (MM-DD) where HOSE/HNX are closed
VN_FIXED_HOLIDAYS_MMDD = {
    "01-01",  # Tết Dương lịch
    "04-30",  # Giải phóng miền Nam
    "05-01",  # Quốc tế Lao động
    "09-02",  # Quốc khánh
}


def _to_utc_and_ict(now_dt: Optional[datetime]) -> tuple[datetime, datetime]:
    if now_dt is None:
        utc_now = datetime.now(timezone.utc)
    elif now_dt.tzinfo is None:
        utc_now = now_dt.replace(tzinfo=ICT).astimezone(timezone.utc)
    else:
        utc_now = now_dt.astimezone(timezone.utc)
    return utc_now, utc_now.astimezone(ICT)


def check_market_open(
    asset_class: AssetClass | str,
    now_dt: Optional[datetime] = None,
) -> Dict[str, object]:
    """Return strict exchange session status for the given asset class."""
    ac = asset_class.value if isinstance(asset_class, AssetClass) else str(asset_class).upper()
    utc_now, ict_now = _to_utc_and_ict(now_dt)

    wd_ict = ict_now.weekday()  # 0=Mon .. 6=Sun
    hhmm_ict = ict_now.hour * 60 + ict_now.minute
    mmdd_ict = ict_now.strftime("%m-%d")
    vn_time_str = ict_now.strftime("%H:%M ICT")

    wd_utc = utc_now.weekday()
    hhmm_utc = utc_now.hour * 60 + utc_now.minute

    if ac == AssetClass.CRYPTO.value:
        return {
            "asset_class": ac,
            "is_open": True,
            "session_name": "Mở cửa 24/7 (Binance Spot)",
            "hours_rule": "00:00–24:00 (cả tuần)",
            "next_open": "Đang mở",
            "checked_at_ict": vn_time_str,
        }

    if ac == AssetClass.VN_STOCK.value:
        if wd_ict >= 5:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Đóng cửa cuối tuần (HOSE/HNX)",
                "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
                "next_open": "Thứ 2 lúc 09:00 ICT",
                "checked_at_ict": vn_time_str,
            }
        if mmdd_ict in VN_FIXED_HOLIDAYS_MMDD:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Nghỉ lễ chính thức Việt Nam",
                "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
                "next_open": "Ngày làm việc kế tiếp 09:00 ICT",
                "checked_at_ict": vn_time_str,
            }
        if 9 * 60 <= hhmm_ict <= 11 * 60 + 30:
            sub = "ATO" if hhmm_ict < 9 * 60 + 15 else "Liên tục sáng"
            return {
                "asset_class": ac,
                "is_open": True,
                "session_name": f"HOSE/HNX Phiên sáng ({sub})",
                "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
                "next_open": "Đang mở",
                "checked_at_ict": vn_time_str,
            }
        if 11 * 60 + 30 < hhmm_ict < 13 * 60:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Nghỉ trưa HOSE/HNX (11:30–13:00)",
                "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
                "next_open": "13:00 ICT",
                "checked_at_ict": vn_time_str,
            }
        if 13 * 60 <= hhmm_ict <= 14 * 60 + 45:
            sub = "ATC" if hhmm_ict >= 14 * 60 + 30 else "Liên tục chiều"
            return {
                "asset_class": ac,
                "is_open": True,
                "session_name": f"HOSE/HNX Phiên chiều ({sub})",
                "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
                "next_open": "Đang mở",
                "checked_at_ict": vn_time_str,
            }
        nxt = "09:00 ICT hôm nay" if hhmm_ict < 9 * 60 else ("Thứ 2 lúc 09:00 ICT" if wd_ict == 4 else "09:00 ICT ngày mai")
        return {
            "asset_class": ac,
            "is_open": False,
            "session_name": "Ngoài giờ giao dịch HOSE/HNX",
            "hours_rule": "T2–T6: 09:00–11:30 & 13:00–14:45 ICT",
            "next_open": nxt,
            "checked_at_ict": vn_time_str,
        }

    if ac == AssetClass.VN_DERIVATIVE.value:
        if wd_ict >= 5:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Đóng cửa cuối tuần (HNX Phái sinh)",
                "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
                "next_open": "Thứ 2 lúc 08:45 ICT",
                "checked_at_ict": vn_time_str,
            }
        if mmdd_ict in VN_FIXED_HOLIDAYS_MMDD:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Nghỉ lễ chính thức Việt Nam",
                "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
                "next_open": "Ngày làm việc kế tiếp 08:45 ICT",
                "checked_at_ict": vn_time_str,
            }
        if 8 * 60 + 45 <= hhmm_ict <= 11 * 60 + 30:
            sub = "ATO" if hhmm_ict < 9 * 60 else "Liên tục sáng"
            return {
                "asset_class": ac,
                "is_open": True,
                "session_name": f"VN30F Phiên sáng ({sub})",
                "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
                "next_open": "Đang mở",
                "checked_at_ict": vn_time_str,
            }
        if 11 * 60 + 30 < hhmm_ict < 13 * 60:
            return {
                "asset_class": ac,
                "is_open": False,
                "session_name": "Nghỉ trưa Phái sinh (11:30–13:00)",
                "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
                "next_open": "13:00 ICT",
                "checked_at_ict": vn_time_str,
            }
        if 13 * 60 <= hhmm_ict <= 14 * 60 + 45:
            sub = "ATC" if hhmm_ict >= 14 * 60 + 30 else "Liên tục chiều"
            return {
                "asset_class": ac,
                "is_open": True,
                "session_name": f"VN30F Phiên chiều ({sub})",
                "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
                "next_open": "Đang mở",
                "checked_at_ict": vn_time_str,
            }
        nxt = "08:45 ICT hôm nay" if hhmm_ict < 8 * 60 + 45 else ("Thứ 2 lúc 08:45 ICT" if wd_ict == 4 else "08:45 ICT ngày mai")
        return {
            "asset_class": ac,
            "is_open": False,
            "session_name": "Ngoài giờ giao dịch VN30F",
            "hours_rule": "T2–T6: 08:45–11:30 & 13:00–14:45 ICT",
            "next_open": nxt,
            "checked_at_ict": vn_time_str,
        }

    if ac == AssetClass.FOREX.value:
        # Global Interbank FX: Sun 22:00 UTC -> Fri 22:00 UTC (Mon 05:00 ICT -> Sat 05:00 ICT)
        is_closed = (wd_utc == 5) or (wd_utc == 4 and hhmm_utc >= 22 * 60) or (wd_utc == 6 and hhmm_utc < 22 * 60)
        return {
            "asset_class": ac,
            "is_open": not is_closed,
            "session_name": "Ngoại hối 24/5 (Mở cửa)" if not is_closed else "Đóng cửa cuối tuần Forex",
            "hours_rule": "T2 05:00 ICT – T7 05:00 ICT",
            "next_open": "Đang mở" if not is_closed else "Thứ 2 lúc 05:00 ICT",
            "checked_at_ict": vn_time_str,
        }

    if ac == AssetClass.COMMODITY.value:
        # CME Globex (Gold/Silver/WTI): Sun 23:00 UTC -> Fri 22:00 UTC, daily break 22:00-23:00 UTC (05:00-06:00 ICT)
        weekend_closed = (wd_utc == 5) or (wd_utc == 4 and hhmm_utc >= 22 * 60) or (wd_utc == 6 and hhmm_utc < 23 * 60)
        daily_break = (not weekend_closed) and (22 * 60 <= hhmm_utc < 23 * 60)
        is_open = not weekend_closed and not daily_break
        if weekend_closed:
            sname, nxt = "Đóng cửa cuối tuần (COMEX/NYMEX)", "Thứ 2 lúc 06:00 ICT"
        elif daily_break:
            sname, nxt = "Nghỉ bảo trì CME (05:00–06:00 ICT)", "06:00 ICT"
        else:
            sname, nxt = "Hàng hóa COMEX/NYMEX (Mở cửa)", "Đang mở"
        return {
            "asset_class": ac,
            "is_open": is_open,
            "session_name": sname,
            "hours_rule": "T2 06:00–T7 05:00 ICT (nghỉ 05:00–06:00)",
            "next_open": nxt,
            "checked_at_ict": vn_time_str,
        }

    return {
        "asset_class": ac,
        "is_open": False,
        "session_name": "Không xác định lịch giao dịch",
        "hours_rule": "",
        "next_open": "Chờ xác minh",
        "checked_at_ict": vn_time_str,
    }


def get_all_market_statuses(now_dt: Optional[datetime] = None) -> Dict[str, Dict[str, object]]:
    return {ac.value: check_market_open(ac, now_dt) for ac in AssetClass}
