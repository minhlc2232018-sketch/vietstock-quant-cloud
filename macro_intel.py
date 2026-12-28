"""Real-time Macro, Geopolitical, and Crisis Early-Warning Intelligence Filter."""

from __future__ import annotations

import html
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

RSS_FEEDS = [
    ("EN-Macro", "https://news.google.com/rss/search?q=Federal+Reserve+OR+inflation+OR+interest+rates+OR+recession&hl=en-US&gl=US&ceid=US:en"),
    ("EN-Geo", "https://news.google.com/rss/search?q=war+OR+sanctions+OR+tariffs+OR+Middle+East+oil+markets&hl=en-US&gl=US&ceid=US:en"),
    ("VI-Macro", "https://news.google.com/rss/search?q=l%C3%A3i+su%E1%BA%A5t+OR+t%E1%BB%B7+gi%C3%A1+OR+l%E1%BA%A1m+ph%C3%A1t+OR+kh%E1%BB%A7ng+ho%E1%BA%A3ng+OR+%C4%91%E1%BB%8Ba+ch%C3%ADnh+tr%E1%BB%8B&hl=vi&gl=VN&ceid=VN:vi"),
]

# Bilingual Risk Lexicon (negative = risk-off / crisis stress, positive = growth / stimulus)
RISK_KEYWORDS: Dict[str, List[str]] = {
    "geopolitics": [
        "war", "conflict", "missile", "invasion", "strike", "sanction", "tariff", "trade war",
        "embargo", "escalat", "strait of hormuz", "taiwan", "ukraine", "middle east",
        "chiến tranh", "xung đột", "tên lửa", "cấm vận", "thuế quan", "địa chính trị", "căng thẳng",
    ],
    "credit_crisis": [
        "recession", "default", "bank failure", "bank run", "margin call", "crisis", "crash",
        "collapse", "contagion", "credit crunch", "debt crisis", "liquidity crisis", "downgrade",
        "khủng hoảng", "vỡ nợ", "phá sản", "suy thoái", "bán tháo", "giải chấp", "trái phiếu", "sụp đổ",
    ],
    "inflation_rates": [
        "rate hike", "hawkish", "inflation surge", "stagflation", "oil spike", "hot cpi",
        "higher for longer", "yield surge", "bond selloff",
        "tăng lãi suất", "lạm phát tăng", "tỷ giá tăng", "dxy tăng", "thắt chặt tiền tệ", "giá dầu tăng mạnh",
    ],
}

POSITIVE_KEYWORDS: List[str] = [
    "rate cut", "dovish", "stimulus", "easing", "gdp beats", "soft landing", "ceasefire",
    "trade deal", "record profit", "upgrade", "rally", "expansion",
    "hạ lãi suất", "giảm lãi suất", "nới lỏng", "kích thích", "nâng hạng", "tăng trưởng mạnh",
    "fdi tăng", "ngừng bắn", "thỏa thuận thương mại", "ổn định tỷ giá",
]


@dataclass
class MacroSnapshot:
    updated_at: str
    macro_source: str
    macro_regime: str  # RISK_ON_EXPANSION, NEUTRAL_CAUTIOUS, ELEVATED_STRESS, CRISIS_ALERT
    crisis_probability_score: float  # 0 to 100
    risk_multiplier: float  # 0.30 to 1.00
    pillar_scores: Dict[str, float]  # volatility_stress, fx_rate_stress, geopolitical_news, market_breadth
    indicators: Dict[str, Dict[str, Any]]
    breadth: Dict[str, float]
    directives: List[str]
    headlines: List[Dict[str, str]]
    category_counts: Dict[str, int]


def _clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def fetch_macro_proxies(timeout_sec: float = 3.5) -> tuple[Dict[str, Dict[str, Any]], bool]:
    """Fetch live VIX, DXY, US10Y, S&P500, Gold, Oil from Yahoo Finance."""
    results: Dict[str, Dict[str, Any]] = {}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    any_live = False

    for key, meta in MACRO_PROXIES.items():
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{meta['ticker']}"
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
        except Exception:
            continue

    return results, any_live


def fetch_and_score_news(timeout_sec: float = 3.5, max_items: int = 12) -> tuple[List[Dict[str, str]], Dict[str, int], float, bool]:
    """Fetch public RSS headlines and compute bilingual macro/geopolitical risk score (0-100)."""
    headlines: List[Dict[str, str]] = []
    cat_counts = {"geopolitics": 0, "credit_crisis": 0, "inflation_rates": 0, "growth_stimulus": 0}
    seen_titles: set[str] = set()
    headers = {"User-Agent": "Mozilla/5.0"}
    any_live = False

    stress_points = 0.0
    relief_points = 0.0

    for feed_tag, url in RSS_FEEDS:
        try:
            resp = requests.get(url, headers=headers, timeout=timeout_sec)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            items = root.findall(".//item")[:6]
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

    net_news_score = max(10.0, min(95.0, 35.0 + stress_points * 0.7 - relief_points * 0.65))
    return headlines[:max_items], cat_counts, round(net_news_score, 1), True


def build_macro_snapshot(
    scan_rows: Optional[List[Dict[str, Any]]] = None,
    prefer_live: bool = True,
) -> Dict[str, Any]:
    """Combine live market gauges, geopolitical RSS headlines, and cross-asset breadth."""
    indicators: Dict[str, Dict[str, Any]] = {}
    headlines: List[Dict[str, str]] = []
    cat_counts = {"geopolitics": 0, "credit_crisis": 0, "inflation_rates": 0, "growth_stimulus": 0}
    has_macro = False
    has_news = False
    news_stress = 35.0

    if prefer_live:
        indicators, has_macro = fetch_macro_proxies()
        headlines, cat_counts, news_stress, has_news = fetch_and_score_news()

    if has_macro and has_news:
        macro_source = "live_macro_and_rss"
    elif has_macro:
        macro_source = "live_macro_only"
    elif has_news:
        macro_source = "live_rss_only"
    else:
        macro_source = "offline_baseline"

    # Pillar 1: Volatility & Fear Stress (VIX)
    vol_stress = 32.0
    if "VIX" in indicators:
        vix = indicators["VIX"]["value"]
        vix_5d = indicators["VIX"]["change_5d_pct"]
        if vix >= 35:
            vol_stress = 92.0
        elif vix >= 25:
            vol_stress = 72.0
        elif vix >= 19:
            vol_stress = 50.0
        else:
            vol_stress = 24.0
        if vix_5d > 20:
            vol_stress = min(100.0, vol_stress + 12.0)

    # Pillar 2: FX / Interest Rate / Oil Inflation Shock
    fx_rate_stress = 34.0
    if "DXY" in indicators:
        dxy_5d = indicators["DXY"]["change_5d_pct"]
        if indicators["DXY"]["value"] >= 106 or dxy_5d >= 1.5:
            fx_rate_stress += 18.0
        elif dxy_5d <= -1.0:
            fx_rate_stress -= 8.0
    if "US10Y" in indicators:
        tnx = indicators["US10Y"]["value"]
        if tnx >= 4.75:
            fx_rate_stress += 20.0
        elif tnx >= 4.35:
            fx_rate_stress += 10.0
    if "OIL" in indicators:
        if indicators["OIL"]["change_5d_pct"] >= 8.0:
            fx_rate_stress += 15.0
    fx_rate_stress = max(10.0, min(98.0, fx_rate_stress))

    # Pillar 3: Cross-Asset Internal Market Breadth (from scanned 42 assets)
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

    crisis_prob = round(
        0.30 * vol_stress + 0.25 * fx_rate_stress + 0.25 * news_stress + 0.20 * breadth_stress,
        1,
    )

    if crisis_prob >= 75.0:
        macro_regime = "CRISIS_ALERT"
        risk_mult = 0.30
        directives = [
            "BÁO ĐỘNG KHỦNG HOẢNG: Giữ >= 60% tiền mặt/tài sản thanh khoản cao.",
            "Khóa mở vị thế mua mới cổ phiếu cơ sở beta cao; ưu tiên Vàng (XAUUSD) & phòng hộ Short VN30F1M.",
            "Siết cắt lỗ cứng theo ATR & cấm trung bình giá xuống.",
        ]
    elif crisis_prob >= 55.0:
        macro_regime = "ELEVATED_STRESS"
        risk_mult = 0.55
        directives = [
            "Áp lực vĩ mô / địa chính trị gia tăng: Giảm 45% quy mô mỗi vị thế mới.",
            "Chỉ giải ngân mã có điểm đồng thuận chéo >= 4/5 trụ cột & R:R >= 2.0.",
            "Theo dõi sát VIX, DXY, lợi suất US10Y và biến động giá dầu.",
        ]
    elif crisis_prob >= 32.0:
        macro_regime = "NEUTRAL_CAUTIOUS"
        risk_mult = 0.85
        directives = [
            "Thị trường phân hóa: Ưu tiên cổ phiếu đầu ngành lợi nhuận cao / định giá rẻ.",
            "Áp dụng chốt lời từng phần 50% tại TP1 và dời cắt lỗ về hòa vốn.",
        ]
    else:
        macro_regime = "RISK_ON_EXPANSION"
        risk_mult = 1.00
        directives = [
            "Môi trường vĩ mô thuận lợi: Cho phép giải ngân chuẩn Kelly phân mảnh (tối đa 1.5%–2% rủi ro/lệnh).",
            "Ưu tiên chiến lược theo xu hướng (Trend Following) trên cổ phiếu dẫn dắt, VN30F1M và Crypto.",
        ]

    vn_tz = timezone(timedelta(hours=7))
    snap = MacroSnapshot(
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
        breadth=breadth,
        directives=directives,
        headlines=headlines,
        category_counts=cat_counts,
    )
    return asdict(snap)
