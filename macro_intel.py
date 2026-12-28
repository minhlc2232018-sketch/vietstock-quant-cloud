"""Macro, Geopolitical & Crisis Early-Warning Filter (updated for late-2026 macro reality).

Integrates:
- Verified late-2026 Vietnam & US macro benchmarks (GSO/NSO, SBV, FOMC 12/2026, Trading Economics)
- Live Yahoo Finance (^VIX, DXY, ^TNX, S&P500, Gold, WTI Oil)
- Live FRED CSV (St. Louis Fed: T10Y2Y, FEDFUNDS, BAMLH0A0HYM2, UNRATE) with extended timeout
- Live World Bank REST API (clearly labeled as 2025 finalized historical baseline, NOT 2026 current)
- Live RSS feeds (VnEconomy, Kinh tế Sài Gòn, Nghiên cứu Quốc tế, Google News site-fallbacks EN/VI)
- Curated reference portals (Trading Economics, FRED, IMF, World Bank, GSO/NSO, SBV, SSI/VNDIRECT/MBS/HSC)
"""

from __future__ import annotations

import csv
import html
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests


MACRO_PROXIES = {
    "VIX": {"ticker": "^VIX", "name": "Chỉ số sợ hãi CBOE VIX", "unit": "pt"},
    "DXY": {"ticker": "DX-Y.NYB", "name": "Chỉ số USD (DXY)", "unit": "pt"},
    "US10Y": {"ticker": "^TNX", "name": "Lợi suất TPCP Mỹ 10Y", "unit": "%"},
    "SP500": {"ticker": "^GSPC", "name": "Chỉ số S&P 500", "unit": "pt"},
    "GOLD": {"ticker": "GC=F", "name": "Vàng tương lai (COMEX)", "unit": "USD"},
    "OIL": {"ticker": "CL=F", "name": "Dầu thô WTI", "unit": "USD"},
}

# Verified late-December 2026 official releases (each tagged with exact period & source!)
LATEST_MACRO_2026: Dict[str, Any] = {
    "as_of": "2026-12-28",
    "vietnam_gdp": {
        "name": "Tăng trưởng GDP Việt Nam 2026",
        "headline_value": "9.01%",
        "headline_period": "Lũy kế 9T/2026 (YoY)",
        "details": "Q1: 8.15% · Q2: 8.81% · Q3: 9.95% (bứt phá nhờ công nghiệp & xây dựng >11%)",
        "source": "Tổng cục Thống kê (NSO/GSO) & VnEconomy",
        "url": "https://www.nso.gov.vn/",
        "status": "EXPANSION",
    },
    "vietnam_cpi": {
        "name": "Lạm phát CPI Việt Nam 2026",
        "headline_value": "4.44%",
        "headline_period": "Bình quân 11T/2026 (T11 YoY: 3.14%)",
        "details": "Lạm phát cơ bản 11T: 4.19% · Đỉnh T10/2026: ~5.09% · Mục tiêu Chính phủ/NHNN: ~4.50%",
        "source": "Tổng cục Thống kê (NSO/GSO) & Trading Economics",
        "url": "https://tradingeconomics.com/vietnam/inflation-cpi",
        "status": "WATCH",
    },
    "vietnam_rates": {
        "name": "Lãi suất Việt Nam 2026",
        "headline_value": "4.50%",
        "headline_period": "Tái cấp vốn NHNN (Tái chiết khấu: 3.00%)",
        "details": "Lãi suất liên ngân hàng cuối 2026: ~8.59% (thanh khoản căng khi tín dụng >15%)",
        "source": "Ngân hàng Nhà nước (SBV) & Trading Economics",
        "url": "https://tradingeconomics.com/vietnam/interest-rate",
        "status": "TIGHTENING_LIQUIDITY",
    },
    "us_fed": {
        "name": "Lãi suất FED & Lạm phát Mỹ (12/2026)",
        "headline_value": "4.00–4.25%",
        "headline_period": "FOMC 08–09/12/2026 (+25 bps)",
        "details": "Lần tăng lãi suất thứ 2 trong năm 2026 · US CPI: ~3.7% · Core PCE dự phóng: 3.3% (mục tiêu 2.0%)",
        "source": "Federal Reserve (FOMC) & Trading Economics",
        "url": "https://www.federalreserve.gov/",
        "status": "HAWKISH",
    },
}

FRED_SERIES = {
    "T10Y2Y": {"name": "Đường cong Lợi suất Mỹ (10Y–2Y)", "unit": "%", "desc": "Âm (<0%) cảnh báo nguy cơ suy thoái"},
    "FEDFUNDS": {"name": "Lãi suất Điều hành FED", "unit": "%", "desc": "Thắt chặt hay nới lỏng tiền tệ toàn cầu"},
    "BAMLH0A0HYM2": {"name": "Chênh lệch Tín dụng High-Yield", "unit": "%", "desc": ">4.5% cảnh báo stress nợ doanh nghiệp"},
    "UNRATE": {"name": "Tỷ lệ Thất nghiệp Mỹ", "unit": "%", "desc": "Chỉ báo chu kỳ lao động (Sahm Rule)"},
}

RSS_FEEDS = [
    ("VnEconomy", "https://vneconomy.vn/rss/tai-chinh.rss"),
    ("VnEconomy (GN)", "https://news.google.com/rss/search?q=site:vneconomy.vn+(GDP+OR+CPI+OR+l%E1%BA%A1m+ph%C3%A1t+OR+l%C3%A3i+su%E1%BA%A5t+OR+v%C4%A9+m%C3%B4)&hl=vi&gl=VN&ceid=VN:vi"),
    ("Kinh tế Sài Gòn", "https://thesaigontimes.vn/feed/"),
    ("Kinh tế SG (GN)", "https://news.google.com/rss/search?q=site:thesaigontimes.vn+(kinh+t%E1%BA%BF+OR+l%C3%A3i+su%E1%BA%A5t+OR+l%E1%BA%A1m+ph%C3%A1t+OR+t%E1%BB%B7+gi%C3%A1)&hl=vi&gl=VN&ceid=VN:vi"),
    ("Nghiên cứu Quốc tế", "https://nghiencuuquocte.org/feed/"),
    ("EN-Macro", "https://news.google.com/rss/search?q=Federal+Reserve+OR+inflation+OR+interest+rates+OR+recession&hl=en-US&gl=US&ceid=US:en"),
    ("EN-Geo", "https://news.google.com/rss/search?q=war+OR+sanctions+OR+tariffs+OR+Middle+East+oil+markets&hl=en-US&gl=US&ceid=US:en"),
    ("VI-Macro", "https://news.google.com/rss/search?q=(GDP+OR+CPI+OR+l%E1%BA%A1m+ph%C3%A1t+OR+NHNN)+Vi%E1%BB%87t+Nam+2026&hl=vi&gl=VN&ceid=VN:vi"),
]

MACRO_REFERENCE_PORTALS: Dict[str, List[Dict[str, str]]] = {
    "global_original": [
        {"name": "Trading Economics", "url": "https://tradingeconomics.com/calendar", "desc": "Lịch kinh tế CPI, GDP, lãi suất, PMI gần 200 quốc gia"},
        {"name": "FRED (St. Louis Fed)", "url": "https://fred.stlouisfed.org/", "desc": "Kho số liệu vĩ mô Mỹ chuẩn xác & miễn phí"},
        {"name": "IMF (WEO)", "url": "https://www.imf.org/en/Publications/WEO", "desc": "Báo cáo triển vọng kinh tế toàn cầu & nợ công"},
        {"name": "World Bank Data", "url": "https://data.worldbank.org/", "desc": "Số liệu lịch sử hoàn tất GDP, lạm phát, thương mại thế giới"},
        {"name": "Investing.com Calendar", "url": "https://www.investing.com/economic-calendar/", "desc": "Lịch công bố tin vĩ mô & hợp đồng hàng hóa"},
    ],
    "vietnam_trusted": [
        {"name": "Cục Thống kê (NSO/GSO)", "url": "https://www.nso.gov.vn/", "desc": "Số liệu chính thống GDP, CPI, XNK Việt Nam"},
        {"name": "Ngân hàng Nhà nước (SBV)", "url": "https://www.sbv.gov.vn/", "desc": "Tỷ giá trung tâm, OMO & lãi suất điều hành"},
        {"name": "VnEconomy", "url": "https://vneconomy.vn/", "desc": "Phân tích sâu vĩ mô, tài khóa & doanh nghiệp"},
        {"name": "Kinh tế Sài Gòn", "url": "https://thesaigontimes.vn/", "desc": "Bình luận chính sách kinh tế & đầu tư"},
        {"name": "Nghiên cứu Quốc tế", "url": "https://nghiencuuquocte.org/", "desc": "Biên dịch địa chính trị (Foreign Affairs, The Diplomat)"},
    ],
    "broker_research": [
        {"name": "SSI Research", "url": "https://www.ssi.com.vn/khach-hang-ca-nhan/bao-cao-phan-tich", "desc": "Báo cáo vĩ mô & chiến lược thị trường hàng tháng"},
        {"name": "VNDIRECT Research", "url": "https://www.vndirect.com.vn/danh-muc-bai-viet/phan-tich-vi-mo/", "desc": "Cập nhật vĩ mô, lãi suất & ngành trọng điểm"},
        {"name": "MBS Research", "url": "https://www.mbs.com.vn/vi/phan-tich-dau-tu/", "desc": "Báo cáo vĩ mô định kỳ & triển vọng cổ phiếu"},
        {"name": "HSC Research", "url": "https://www.hsc.com.vn/", "desc": "Phân tích vĩ mô chuyên sâu góc nhìn tổ chức"},
    ],
}

RISK_KEYWORDS: Dict[str, List[str]] = {
    "geopolitics": [
        "war", "conflict", "missile", "invasion", "strike", "sanction", "tariff", "trade war",
        "embargo", "escalat", "strait of hormuz", "taiwan", "ukraine", "middle east",
        "chiến tranh", "xung đột", "tên lửa", "cấm vận", "thuế quan", "địa chính trị", "căng thẳng", "mỹ trung",
    ],
    "credit_crisis": [
        "recession", "default", "bank failure", "bank run", "margin call", "crisis", "crash",
        "collapse", "contagion", "credit crunch", "debt crisis", "liquidity crisis", "downgrade",
        "khủng hoảng", "vỡ nợ", "phá sản", "suy thoái", "bán tháo", "giải chấp", "trái phiếu", "sụp đổ", "nợ xấu",
    ],
    "inflation_rates": [
        "rate hike", "hawkish", "inflation surge", "stagflation", "oil spike", "hot cpi",
        "higher for longer", "yield surge", "bond selloff",
        "tăng lãi suất", "lạm phát tăng", "tỷ giá tăng", "dxy tăng", "thắt chặt tiền tệ", "giá dầu tăng mạnh", "hút ròng",
    ],
}

POSITIVE_KEYWORDS: List[str] = [
    "rate cut", "dovish", "stimulus", "easing", "gdp beats", "soft landing", "ceasefire",
    "trade deal", "record profit", "upgrade", "rally", "expansion",
    "hạ lãi suất", "giảm lãi suất", "nới lỏng", "kích thích", "nâng hạng", "tăng trưởng mạnh",
    "fdi tăng", "ngừng bắn", "thỏa thuận thương mại", "ổn định tỷ giá", "bơm ròng", "xuất siêu",
]


@dataclass
class MacroSnapshot:
    updated_at: str
    macro_source: str
    macro_regime: str
    crisis_probability_score: float
    risk_multiplier: float
    pillar_scores: Dict[str, float]
    indicators: Dict[str, Dict[str, Any]]
    latest_macro_2026: Dict[str, Any]
    fred_data: Dict[str, Dict[str, Any]]
    fred_status: str
    worldbank_baseline_2025: Dict[str, Dict[str, Any]]
    breadth: Dict[str, float]
    directives: List[str]
    headlines: List[Dict[str, str]]
    category_counts: Dict[str, int]
    reference_portals: Dict[str, List[Dict[str, str]]]


def _clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def fetch_macro_proxies(timeout_sec: float = 4.5) -> tuple[Dict[str, Dict[str, Any]], bool]:
    results: Dict[str, Dict[str, Any]] = {}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    any_live = False

    for key, meta in MACRO_PROXIES.items():
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            try:
                url = f"https://{host}/v8/finance/chart/{meta['ticker']}"
                resp = requests.get(url, params={"range": "1mo", "interval": "1d"}, headers=headers, timeout=timeout_sec)
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                res = payload["chart"]["result"][0]
                closes = [c for c in res["indicators"]["quote"][0].get("close", []) if c is not None]
                if len(closes) >= 2:
                    latest = float(closes[-1])
                    prev_5d = float(closes[-6]) if len(closes) >= 6 else float(closes[0])
                    prev_1d = float(closes[-2])
                    results[key] = {
                        "name": meta["name"],
                        "ticker": meta["ticker"],
                        "unit": meta["unit"],
                        "value": round(latest, 2),
                        "change_1d_pct": round((latest - prev_1d) / max(abs(prev_1d), 1e-9) * 100.0, 2),
                        "change_5d_pct": round((latest - prev_5d) / max(abs(prev_5d), 1e-9) * 100.0, 2),
                    }
                    any_live = True
                    break
            except Exception:
                continue

    return results, any_live


def fetch_fred_series(timeout_sec: float = 9.0) -> tuple[Dict[str, Dict[str, Any]], bool, str]:
    """Fetch official St. Louis Fed public CSV data with diagnostic status."""
    results: Dict[str, Dict[str, Any]] = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,*/*",
    }
    any_live = False
    errors: List[str] = []

    for sid, meta in FRED_SERIES.items():
        try:
            url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
            resp = requests.get(url, headers=headers, timeout=timeout_sec)
            if resp.status_code != 200:
                errors.append(f"{sid}:HTTP{resp.status_code}")
                continue
            rows = []
            reader = csv.reader(io.StringIO(resp.text))
            next(reader, None)
            for r in reader:
                if len(r) >= 2 and r[1] not in ("", "."):
                    try:
                        rows.append((r[0], float(r[1])))
                    except ValueError:
                        continue
            if len(rows) >= 2:
                tail = rows[-24:]
                latest_date, latest_val = tail[-1]
                prev_val = tail[-2][1]
                results[sid] = {
                    "id": sid,
                    "name": meta["name"],
                    "unit": meta["unit"],
                    "desc": meta["desc"],
                    "date": latest_date,
                    "value": round(latest_val, 2),
                    "prev_value": round(prev_val, 2),
                    "history": [round(v, 2) for _, v in tail],
                    "url": f"https://fred.stlouisfed.org/series/{sid}",
                }
                any_live = True
            else:
                errors.append(f"{sid}:EMPTY")
        except Exception as exc:
            errors.append(f"{sid}:{type(exc).__name__}")

    status = "ok" if any_live else ("unavailable:" + ",".join(errors) if errors else "offline")
    return results, any_live, status


def fetch_worldbank_baseline(timeout_sec: float = 4.5) -> tuple[Dict[str, Dict[str, Any]], bool]:
    """Fetch finalized annual World Bank benchmarks (explicitly labeled as historical baseline)."""
    queries = {
        "VN_GDP": ("VNM", "NY.GDP.MKTP.KD.ZG", "GDP Việt Nam (nền lịch sử)", "%"),
        "VN_CPI": ("VNM", "FP.CPI.TOTL.ZG", "CPI Việt Nam (nền lịch sử)", "%"),
        "WORLD_GDP": ("WLD", "NY.GDP.MKTP.KD.ZG", "GDP Toàn cầu (nền lịch sử)", "%"),
    }
    results: Dict[str, Dict[str, Any]] = {}
    any_live = False

    for key, (country, indicator, name, unit) in queries.items():
        try:
            url = f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"
            resp = requests.get(url, params={"format": "json", "per_page": 6}, timeout=timeout_sec)
            if resp.status_code != 200:
                continue
            payload = resp.json()
            if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
                continue
            valid = [x for x in payload[1] if x.get("value") is not None]
            if valid:
                latest = valid[0]
                results[key] = {
                    "name": name,
                    "unit": unit,
                    "year": str(latest.get("date", "")),
                    "value": round(float(latest["value"]), 2),
                }
                any_live = True
        except Exception:
            continue

    return results, any_live


def fetch_and_score_news(timeout_sec: float = 4.5, max_items: int = 20) -> tuple[List[Dict[str, str]], Dict[str, int], float, bool]:
    headlines: List[Dict[str, str]] = []
    cat_counts = {"geopolitics": 0, "credit_crisis": 0, "inflation_rates": 0, "growth_stimulus": 0}
    seen_titles: set[str] = set()
    headers = {"User-Agent": "Mozilla/5.0"}
    any_live = False
    stress_points = 0.0
    relief_points = 0.0

    for feed_tag, url in RSS_FEEDS:
        if len(headlines) >= max_items:
            break
        try:
            resp = requests.get(url, headers=headers, timeout=timeout_sec)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            items = root.findall(".//item")[:3]
            if items:
                any_live = True
            for item in items:
                title = _clean_text(item.findtext("title") or "")
                link = (item.findtext("link") or "").strip()
                pub = _clean_text(item.findtext("pubDate") or "")
                if not title or title.lower() in seen_titles:
                    continue
                seen_titles.add(title.lower())
                low = title.lower()

                matched_cats: List[str] = []
                for cat, kws in RISK_KEYWORDS.items():
                    hits = sum(1 for kw in kws if kw in low)
                    if hits > 0:
                        cat_counts[cat] += 1
                        stress_points += min(hits, 2) * (10.0 if cat == "credit_crisis" else 7.0)
                        matched_cats.append(cat)

                pos_hits = sum(1 for kw in POSITIVE_KEYWORDS if kw in low)
                if pos_hits > 0:
                    cat_counts["growth_stimulus"] += 1
                    relief_points += min(pos_hits, 2) * 6.0
                    matched_cats.append("growth_stimulus")

                sentiment = "RISK_OFF" if any(c in matched_cats for c in ("geopolitics", "credit_crisis", "inflation_rates")) else (
                    "RISK_ON" if "growth_stimulus" in matched_cats else "NEUTRAL"
                )
                headlines.append(
                    {
                        "source": feed_tag,
                        "title": title[:160],
                        "link": link,
                        "published": pub[:25],
                        "sentiment": sentiment,
                    }
                )
                if len(headlines) >= max_items:
                    break
        except Exception:
            continue

    if not any_live:
        return [], cat_counts, 35.0, False

    net_news_score = max(10.0, min(95.0, 35.0 + stress_points * 0.6 - relief_points * 0.6))
    return headlines[:max_items], cat_counts, round(net_news_score, 1), True


def build_macro_snapshot(
    scan_rows: Optional[List[Dict[str, Any]]] = None,
    prefer_live: bool = True,
) -> Dict[str, Any]:
    indicators: Dict[str, Dict[str, Any]] = {}
    fred_data: Dict[str, Dict[str, Any]] = {}
    fred_status = "offline"
    wb_data: Dict[str, Dict[str, Any]] = {}
    headlines: List[Dict[str, str]] = []
    cat_counts = {"geopolitics": 0, "credit_crisis": 0, "inflation_rates": 0, "growth_stimulus": 0}
    has_macro = has_fred = has_wb = has_news = False
    news_stress = 35.0

    if prefer_live:
        indicators, has_macro = fetch_macro_proxies()
        fred_data, has_fred, fred_status = fetch_fred_series()
        wb_data, has_wb = fetch_worldbank_baseline()
        headlines, cat_counts, news_stress, has_news = fetch_and_score_news()

    live_parts = []
    if has_macro:
        live_parts.append("yahoo")
    if has_fred:
        live_parts.append("fred")
    if has_wb:
        live_parts.append("wb2025")
    if has_news:
        live_parts.append("rss")
    macro_source = "live_" + "_".join(live_parts) if live_parts else "offline_baseline"

    # Pillar 1: Volatility & Credit Stress (VIX + FRED High-Yield Spread)
    vol_stress = 32.0
    if "VIX" in indicators:
        vix = indicators["VIX"]["value"]
        vix_5d = indicators["VIX"]["change_5d_pct"]
        vol_stress = 92.0 if vix >= 35 else (72.0 if vix >= 25 else (50.0 if vix >= 19 else 24.0))
        if vix_5d > 20:
            vol_stress = min(100.0, vol_stress + 12.0)
    if "BAMLH0A0HYM2" in fred_data:
        hy = fred_data["BAMLH0A0HYM2"]["value"]
        if hy >= 6.0:
            vol_stress = min(100.0, vol_stress + 25.0)
        elif hy >= 4.5:
            vol_stress = min(100.0, vol_stress + 14.0)

    # Pillar 2: FX / Rate / Inflation Pressure (incorporating late-2026 hawkish FOMC & VN CPI/interbank)
    fx_rate_stress = 44.0  # Baseline reflects FOMC Dec-2026 hike to 4.00-4.25% & VN 11M CPI 4.44% near 4.5% cap
    if "DXY" in indicators and (indicators["DXY"]["value"] >= 106 or indicators["DXY"]["change_5d_pct"] >= 1.5):
        fx_rate_stress += 14.0
    if "US10Y" in indicators:
        tnx = indicators["US10Y"]["value"]
        fx_rate_stress += 16.0 if tnx >= 4.75 else (8.0 if tnx >= 4.35 else 0.0)
    if "OIL" in indicators and indicators["OIL"]["change_5d_pct"] >= 8.0:
        fx_rate_stress += 12.0
    if "T10Y2Y" in fred_data and fred_data["T10Y2Y"]["value"] < 0:
        fx_rate_stress += 16.0
    fx_rate_stress = max(10.0, min(98.0, fx_rate_stress))

    # Pillar 3: Internal Cross-Asset Breadth
    breadth = {"pct_crisis": 0.0, "pct_high_vol": 0.0, "pct_bearish": 0.0, "pct_bullish": 0.0}
    breadth_stress = 35.0
    if scan_rows:
        total = max(len(scan_rows), 1)
        n_crisis = sum(1 for r in scan_rows if r.get("regime") == "CRISIS_SHOCK")
        n_hv = sum(1 for r in scan_rows if r.get("regime") == "HIGH_VOLATILITY")
        n_bear = sum(1 for r in scan_rows if float(r.get("composite_score", 0)) <= -20.0)
        n_bull = sum(1 for r in scan_rows if float(r.get("composite_score", 0)) >= 20.0)
        breadth = {
            "pct_crisis": round(n_crisis / total * 100.0, 1),
            "pct_high_vol": round(n_hv / total * 100.0, 1),
            "pct_bearish": round(n_bear / total * 100.0, 1),
            "pct_bullish": round(n_bull / total * 100.0, 1),
        }
        breadth_stress = max(
            10.0,
            min(98.0, 22.0 + breadth["pct_crisis"] * 2.2 + breadth["pct_high_vol"] * 0.7 + breadth["pct_bearish"] * 0.65 - breadth["pct_bullish"] * 0.25),
        )

    crisis_prob = round(0.28 * vol_stress + 0.27 * fx_rate_stress + 0.25 * news_stress + 0.20 * breadth_stress, 1)

    if crisis_prob >= 75.0:
        macro_regime, risk_mult = "CRISIS_ALERT", 0.30
        directives = [
            "BÁO ĐỘNG KHỦNG HOẢNG: Giữ >= 60% tiền mặt/tài sản thanh khoản cao.",
            "Khóa mở vị thế mua mới cổ phiếu cơ sở beta cao; ưu tiên Vàng (XAUUSD) & phòng hộ Short VN30F1M.",
            "Siết cắt lỗ cứng theo ATR & cấm trung bình giá xuống.",
        ]
    elif crisis_prob >= 55.0:
        macro_regime, risk_mult = "ELEVATED_STRESS", 0.55
        directives = [
            "Áp lực vĩ mô / lãi suất tăng (FOMC 4.00–4.25%, CPI VN 11T 4.44%, liên ngân hàng ~8.59%): Giảm 45% quy mô lệnh mới.",
            "Chỉ giải ngân mã có đồng thuận chéo >= 4/5 trụ cột & R:R >= 2.0.",
            "Theo dõi sát VIX, DXY, US10Y, tỷ giá USD/VND và thanh khoản liên ngân hàng.",
        ]
    elif crisis_prob >= 32.0:
        macro_regime, risk_mult = "NEUTRAL_CAUTIOUS", 0.85
        directives = [
            "Tăng trưởng VN rất mạnh (9T/2026: +9.01%), nhưng CPI 11T sát trần 4.5% (4.44%) & FED nâng lãi suất lên 4.00–4.25%.",
            "Ưu tiên cổ phiếu hưởng lợi sản xuất/xuất khẩu/ngân hàng chất lượng cao, hạn chế đòn bẩy quá mức.",
            "Áp dụng chốt lời từng phần 50% tại TP1 và dời cắt lỗ về hòa vốn.",
        ]
    else:
        macro_regime, risk_mult = "RISK_ON_EXPANSION", 1.00
        directives = [
            "Môi trường vĩ mô thuận lợi: Giải ngân chuẩn Kelly phân mảnh (1.5%–2% rủi ro/lệnh).",
            "Ưu tiên chiến lược theo xu hướng (Trend Following) trên cổ phiếu dẫn dắt, VN30F1M và Crypto.",
        ]

    vn_tz = timezone(timedelta(hours=7))
    return asdict(
        MacroSnapshot(
            updated_at=datetime.now(vn_tz).strftime("%Y-%m-%d %H:%M:%S ICT"),
            macro_source=macro_source,
            macro_regime=macro_regime,
            crisis_probability_score=crisis_prob,
            risk_multiplier=risk_mult,
            pillar_scores={
                "volatility_stress": round(vol_stress, 1),
                "fx_rate_stress": round(fx_rate_stress, 1),
                "geopolitical_news": round(news_stress, 1),
                "market_breadth": round(breadth_stress, 1),
            },
            indicators=indicators,
            latest_macro_2026=LATEST_MACRO_2026,
            fred_data=fred_data,
            fred_status=fred_status,
            worldbank_baseline_2025=wb_data,
            breadth=breadth,
            directives=directives,
            headlines=headlines,
            category_counts=cat_counts,
            reference_portals=MACRO_REFERENCE_PORTALS,
        )
    )
