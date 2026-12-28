import {
  DEFAULT_CAPITAL_VND,
  GLOBAL_MULTI_ASSET_UNIVERSE,
  GLOBAL_QUANT_METHODS,
  HISTORICAL_CRISES,
  INVESTING_URLS,
  MARKET_SPECS,
  VN_SECTOR_WATCHLIST,
  clearMemoryCache,
  pruneMemoryCache,
} from "./market_data.js";
import { runBrowserAutoScanJS, simulate100MVndJS } from "./quant_engine.js";
import { checkMarketOpenJS, getAllMarketStatusesJS } from "./market_hours.js";

const STORAGE_KEY = "vq_pro_state_v3";
const PW_HASH_KEY = "vq_pro_pw_hash_v1";
const AUTH_SESSION_KEY = "vq_pro_auth_ok";
const MAX_ORDERS_STORED = 60;
const AUTO_LOCK_MS = 15 * 60 * 1000;

let appState = {
  cloudCache: null,
  reset_epoch: "",
  macro_intel: null,
  latest_scan: [],
  positions: [],
  orders: [],
  last_sync: "Chưa đồng bộ",
  globalFilter: "ALL",
};

let lastActivityTs = Date.now();
let booted = false;

const fmtVND = (n) => Number(n || 0).toLocaleString("vi-VN") + " đ";
const fmtNum = (n, d = 2) => Number(n || 0).toLocaleString("vi-VN", { maximumFractionDigits: d });

// Lightweight SHA-256 helper (uses Web Crypto API; falls back cleanly for non-HTTPS contexts)
async function sha256Hex(text) {
  if (window.crypto?.subtle) {
    const buf = new TextEncoder().encode(String(text));
    const digest = await window.crypto.subtle.digest("SHA-256", buf);
    return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  // Simple fallback hash for plain http:// old browsers
  let h1 = 0xdeadbeef ^ text.length;
  let h2 = 0x41c6ce57 ^ text.length;
  for (let i = 0; i < text.length; i++) {
    const ch = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return "fb_" + (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16);
}

async function getExpectedPwHash() {
  const custom = localStorage.getItem(PW_HASH_KEY);
  if (custom) return custom;
  return sha256Hex("8385");
}

function getStorageBytes() {
  let total = 0;
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i) || "";
      total += (k.length + (localStorage.getItem(k) || "").length) * 2;
    }
  } catch (_) {}
  return total;
}

function autoCleanCache(manual = false) {
  let freedBytes = 0;
  const beforeBytes = getStorageBytes();

  // 1. Remove legacy/stale keys from older schema versions (wipes old pre-reset data cleanly)
  try {
    const staleKeys = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i) || "";
      if ((k.startsWith("vietstock_quant_") || k.startsWith("vq_pro_state_")) && k !== STORAGE_KEY) {
        staleKeys.push(k);
      }
    }
    staleKeys.forEach((k) => localStorage.removeItem(k));
  } catch (_) {}

  // 2. Cap stored orders & compact scan snapshots
  if (appState.orders.length > MAX_ORDERS_STORED) {
    appState.orders = appState.orders.slice(0, MAX_ORDERS_STORED);
  }
  if (appState.latest_scan.length > 50) {
    appState.latest_scan = appState.latest_scan.slice(0, 50);
  }

  // 3. Clear in-memory OHLCV cache
  const memCleared = manual ? clearMemoryCache() : pruneMemoryCache();
  if (manual && appState.cloudCache?.ohlcv_cache) {
    // Release heavy OHLCV arrays from RAM until next fetch/reload
    appState.cloudCache.ohlcv_cache = {};
  }

  saveLocal();
  const afterBytes = getStorageBytes();
  freedBytes = Math.max(0, beforeBytes - afterBytes);
  updateCacheBadge();
  return { freedKB: (freedBytes / 1024).toFixed(1), totalKB: (afterBytes / 1024).toFixed(1), memCleared };
}

function updateCacheBadge() {
  const kb = (getStorageBytes() / 1024).toFixed(1);
  const pill = document.getElementById("cache-pill");
  if (pill) pill.textContent = `Cache: ${kb} KB`;
  const detail = document.getElementById("cache-detail");
  if (detail) {
    detail.textContent = `LocalStorage hiện dùng ${kb} KB / 5.120 KB (Tự động dọn khi mở app, sau mỗi lần quét và khi chuyển nền).`;
  }
}

function saveLocal() {
  try {
    const compactPayload = {
      latest_scan: (appState.latest_scan || []).slice(0, 48).map((s) => ({
        symbol: s.symbol, asset_class: s.asset_class, sector: s.sector, category: s.category,
        price: s.price, regime: s.regime, action: s.action, direction: s.direction,
        confidence: s.confidence, composite_score: s.composite_score,
        entry_price: s.entry_price, entry_zone_low: s.entry_zone_low, entry_zone_high: s.entry_zone_high,
        stop_loss: s.stop_loss, take_profit_1: s.take_profit_1, risk_reward: s.risk_reward,
        agreement_count: s.agreement_count, total_pillars: s.total_pillars,
        consensus_status: s.consensus_status, veto_flags: (s.veto_flags || []).slice(0, 2),
        sub_scores: s.sub_scores, data_source: s.data_source,
      })),
      positions: (appState.positions || []).slice(0, 40),
      orders: (appState.orders || []).slice(0, MAX_ORDERS_STORED),
      macro_intel: appState.macro_intel,
      reset_epoch: appState.reset_epoch || "",
      last_sync: appState.last_sync,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(compactPayload));
  } catch (_) {
    // Emergency auto-trim if browser quota exceeded
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch (__) {}
  }
  updateCacheBadge();
}

function loadLocal() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch (_) {
    return null;
  }
}

async function loadCloudState(forceReplace = false) {
  try {
    const resp = await fetch("./data/cloud_state.json?t=" + Date.now());
    if (resp.ok) {
      const cloud = await resp.json();
      appState.cloudCache = cloud;
      appState.macro_intel = cloud.macro_intel || null;
      const local = loadLocal();
      const cloudResetEpoch = cloud.reset_epoch || "";
      const needsReset = Boolean(cloudResetEpoch && local?.reset_epoch !== cloudResetEpoch);
      if (forceReplace || needsReset || !local) {
        appState.reset_epoch = cloudResetEpoch;
        appState.latest_scan = cloud.latest_scan || [];
        appState.positions = cloud.positions || [];
        appState.orders = cloud.orders || [];
        appState.last_sync = cloud.updated_at || "GitHub Cloud";
      } else {
        appState.reset_epoch = local.reset_epoch || cloudResetEpoch;
        appState.latest_scan = local.latest_scan?.length ? local.latest_scan : cloud.latest_scan || [];
        appState.positions = local.positions?.length ? local.positions : cloud.positions || [];
        appState.orders = local.orders?.length ? local.orders : cloud.orders || [];
        appState.last_sync = local.last_sync || cloud.updated_at;
      }
      saveLocal();
      const info = document.getElementById("cloud-sync-info");
      if (info) info.textContent = `Đồng bộ gần nhất: ${appState.last_sync} · Tự động dọn cache mượt mà`;
      return;
    }
  } catch (_) {}

  const local = loadLocal();
  if (local) {
    appState.latest_scan = local.latest_scan || [];
    appState.positions = local.positions || [];
    appState.orders = local.orders || [];
    appState.macro_intel = local.macro_intel || null;
    appState.last_sync = local.last_sync || "LocalStorage";
  }
}

function switchTab(id) {
  document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn, .m-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === id);
  });
  const target = document.getElementById("tab-" + id);
  if (target) target.classList.add("active");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function actionBadge(action) {
  if (!action) return '<span class="badge b-hold">CHƯA QUÉT</span>';
  if (action.includes("BUY")) return `<span class="badge b-buy">${action}</span>`;
  if (action.includes("SELL")) return `<span class="badge b-sell">${action}</span>`;
  return `<span class="badge b-hold">HOLD (Đứng ngoài)</span>`;
}

function consensusBadge(sc) {
  if (!sc || sc.consensus_status === undefined) return '<span class="badge b-hold">—</span>';
  const ratio = `${sc.agreement_count ?? 0}/${sc.total_pillars ?? 4}`;
  if (sc.consensus_status === "VERIFIED_ENTRY") return `<span class="badge b-buy">✓ ${ratio} Đạt chuẩn</span>`;
  if (sc.consensus_status === "BLOCKED_MACRO") return `<span class="badge b-block">🛡 Vĩ mô chặn</span>`;
  if (sc.consensus_status === "VETOED_CONFLICT") return `<span class="badge b-veto">⚠ ${ratio} Xung đột</span>`;
  return `<span class="badge b-hold">○ ${ratio} Theo dõi</span>`;
}

function categoryBadge(cat) {
  if (cat === "Đầu tư giá trị") return `<span class="badge b-value">${cat}</span>`;
  if (cat === "Lướt sóng") return `<span class="badge b-swing">${cat}</span>`;
  return `<span class="badge b-profit">${cat}</span>`;
}

function assetClassLabel(ac) {
  return {
    VN_DERIVATIVE: "Phái sinh (PS)",
    FOREX: "Ngoại hối (FX)",
    CRYPTO: "Crypto",
    COMMODITY: "Hàng hóa (HH)",
  }[ac] || ac;
}

function macroBadgeClass(regime) {
  if (regime === "CRISIS_ALERT") return "danger-pill";
  if (regime === "ELEVATED_STRESS") return "warn-pill";
  if (regime === "RISK_ON_EXPANSION") return "ok-pill";
  return "";
}

function renderMarketHoursBar() {
  const bar = document.getElementById("market-hours-bar");
  if (!bar) return;
  const statuses = getAllMarketStatusesJS(new Date());
  const shortLabels = {
    VN_STOCK: "HOSE/HNX",
    VN_DERIVATIVE: "VN30F",
    FOREX: "Forex",
    COMMODITY: "Hàng hóa",
    CRYPTO: "Crypto",
  };
  const pills = Object.entries(statuses).map(([k, s]) => {
    const cls = s.is_open ? "ok-pill" : "danger-pill";
    const icon = s.is_open ? "🟢" : "⛔";
    return `<span class="status-pill ${cls}" title="${s.session_name} | ${s.hours_rule} | Mở tiếp: ${s.next_open}">${icon} ${shortLabels[k]}: ${s.is_open ? "Mở" : "Đóng"}</span>`;
  }).join("");
  const clock = statuses.VN_STOCK.checked_at_ict;
  bar.innerHTML = `<div style="font-size:11.5px; color:var(--muted); font-weight:700;">🕒 Giờ sàn (${clock}) — Chỉ khớp lệnh trong giờ quy định:</div><div style="display:flex; flex-wrap:wrap; gap:6px;">${pills}</div>`;
}

function renderAll() {
  renderMarketHoursBar();
  renderOverviewKPIs();
  renderWatchlist();
  renderMacroTab();
  renderAutoLogs();
  updateCacheBadge();
}

function renderOverviewKPIs() {
  const openPos = (appState.positions || []).filter((p) => p.status === "OPEN");
  const totalUnrl = openPos.reduce((a, b) => a + (b.unrealized_pnl_vnd || 0), 0);
  const verifiedCount = (appState.latest_scan || []).filter((s) => s.consensus_status === "VERIFIED_ENTRY").length;
  const macro = appState.macro_intel || { macro_regime: "NEUTRAL_CAUTIOUS", crisis_probability_score: 35 };

  const mPill = document.getElementById("macro-pill");
  mPill.className = "status-pill " + macroBadgeClass(macro.macro_regime);
  mPill.textContent = `Vĩ mô: ${macro.macro_regime} (${macro.crisis_probability_score}/100)`;

  document.getElementById("overview-kpis").innerHTML = `
    <div class="card card-clickable" data-jump="watchlist" style="margin-bottom:0;">
      <div class="kpi-label">Cổ phiếu VN (10 ngành)</div>
      <div class="kpi-val num">${VN_SECTOR_WATCHLIST.length} mã</div>
      <div class="kpi-sub">Đủ chuẩn đồng thuận: <strong class="pos">${verifiedCount}/42</strong> toàn hệ thống</div>
    </div>
    <div class="card card-clickable" data-jump="global" style="margin-bottom:0; border-color:rgba(34,211,238,0.4);">
      <div class="kpi-label">PS · FX · Crypto · Hàng hóa</div>
      <div class="kpi-val info num">${GLOBAL_MULTI_ASSET_UNIVERSE.length} mã →</div>
      <div class="kpi-sub">Bấm xem danh sách 2 chiều</div>
    </div>
    <div class="card card-clickable" data-jump="macro" style="margin-bottom:0;">
      <div class="kpi-label">Xác suất Khủng hoảng</div>
      <div class="kpi-val num ${macro.crisis_probability_score >= 70 ? "neg" : macro.crisis_probability_score >= 50 ? "warn" : "pos"}">${macro.crisis_probability_score}/100</div>
      <div class="kpi-sub">${macro.macro_regime}</div>
    </div>
    <div class="card card-clickable" data-jump="autologs" style="margin-bottom:0;">
      <div class="kpi-label">Auto-Bot (${openPos.length} lệnh mở)</div>
      <div class="kpi-val num ${totalUnrl >= 0 ? "pos" : "neg"}">${fmtVND(totalUnrl)}</div>
      <div class="kpi-sub">PnL tạm tính</div>
    </div>
  `;

  document.querySelectorAll(".card-clickable").forEach((c) => {
    c.addEventListener("click", () => switchTab(c.dataset.jump));
  });
}

function renderWatchlist() {
  const q = (document.getElementById("vn-search").value || "").trim().toUpperCase();
  const sec = document.getElementById("sector-filter").value;
  const cat = document.getElementById("cat-filter").value;
  const sMap = Object.fromEntries((appState.latest_scan || []).map((s) => [s.symbol, s]));

  const vnFiltered = VN_SECTOR_WATCHLIST.filter(
    (x) =>
      (sec === "ALL" || x.sector === sec) &&
      (cat === "ALL" || x.category === cat) &&
      (!q || x.symbol.includes(q) || x.name.toUpperCase().includes(q) || x.sector.toUpperCase().includes(q))
  );

  // Desktop VN table
  document.getElementById("vn-watchlist-body").innerHTML = vnFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const mOpen = checkMarketOpenJS(item.asset_class).is_open;
    const mTag = mOpen ? "" : ' <span class="badge b-block">⛔ Ngoài giờ</span>';
    const px = sc ? fmtNum(sc.price, 0) : fmtNum(item.base_price, 0);
    const levels = sc
      ? sc.action === "HOLD"
        ? `<small style="color:var(--muted)">Tham chiếu ATR: ${fmtNum(sc.entry_price, 0)} / ${fmtNum(sc.stop_loss, 0)}</small>`
        : `<span class="num">${fmtNum(sc.entry_zone_low || sc.entry_price, 0)}–${fmtNum(sc.entry_zone_high || sc.entry_price, 0)}</span><br><small>SL <span class="neg">${fmtNum(sc.stop_loss, 0)}</span> · TP <span class="pos">${fmtNum(sc.take_profit_1, 0)}</span></small>`
      : "—";
    return `
      <tr>
        <td><strong>${item.sector}</strong></td>
        <td><strong>${item.symbol}</strong><br><small style="color:var(--muted)">${item.exchange}</small></td>
        <td>${categoryBadge(item.category)}${mTag}<br><small style="color:var(--muted)">${item.name}</small></td>
        <td class="num"><strong>${px} đ</strong><br>${sc ? actionBadge(sc.action) : actionBadge(null)}</td>
        <td>${consensusBadge(sc)}</td>
        <td class="num"><small>PE ${item.pe_ratio} · PB ${item.pb_ratio}<br>ROE ${item.roe_pct}%</small></td>
        <td>${levels}</td>
        <td><button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}">Mô phỏng 100Tr</button></td>
      </tr>
    `;
  }).join("");

  // Mobile VN cards
  document.getElementById("vn-watchlist-cards").innerHTML = vnFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const px = sc ? fmtNum(sc.price, 0) : fmtNum(item.base_price, 0);
    return `
      <div class="asset-card">
        <div class="asset-card-top">
          <div>
            <strong style="font-size:15px;">${item.symbol}</strong> ${categoryBadge(item.category)}
            <div style="font-size:11px; color:var(--muted); margin-top:2px;">${item.sector} · ${item.name}</div>
          </div>
          <div style="text-align:right;" class="num">
            <strong style="font-size:15px;">${px} đ</strong>
            <div style="margin-top:2px;">${sc ? actionBadge(sc.action) : ""}</div>
          </div>
        </div>
        <div class="asset-card-grid num">
          <div><span style="color:var(--muted);">Rà soát</span><br>${consensusBadge(sc)}</div>
          <div><span style="color:var(--muted);">SL</span><br><strong class="neg">${sc ? fmtNum(sc.stop_loss, 0) : "—"}</strong></div>
          <div><span style="color:var(--muted);">TP1</span><br><strong class="pos">${sc ? fmtNum(sc.take_profit_1, 0) : "—"}</strong></div>
        </div>
        <button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}" style="justify-content:center; width:100%;">🎯 Mô phỏng 100 Triệu (${item.symbol})</button>
      </div>
    `;
  }).join("");

  const gFiltered = GLOBAL_MULTI_ASSET_UNIVERSE.filter(
    (x) => appState.globalFilter === "ALL" || x.asset_class === appState.globalFilter
  );

  // Desktop Global table
  document.getElementById("global-universe-body").innerHTML = gFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const mOpen = checkMarketOpenJS(item.asset_class).is_open;
    const mTag = mOpen ? "" : ' <span class="badge b-block">⛔ Ngoài giờ</span>';
    const srcTag = sc?.data_source ? `<br><small style="color:var(--cyan);">${sc.data_source}</small>` : "";
    const invUrl = INVESTING_URLS[item.symbol];
    const invLink = invUrl ? ` <a href="${invUrl}" target="_blank" rel="noopener noreferrer" style="font-size:11px; color:#67e8f9;">Investing ↗</a>` : "";
    const dec = item.asset_class === "FOREX" ? 4 : 2;
    const px = sc ? fmtNum(sc.price, dec) : fmtNum(item.base_price, dec);
    const levels = sc
      ? sc.action === "HOLD"
        ? `<small style="color:var(--muted)">Tham chiếu ATR: ${fmtNum(sc.entry_price, dec)}</small>`
        : `<span class="num">${fmtNum(sc.entry_price, dec)}</span><br><small>SL <span class="neg">${fmtNum(sc.stop_loss, dec)}</span> · TP <span class="pos">${fmtNum(sc.take_profit_1, dec)}</span></small>`
      : "—";
    return `
      <tr>
        <td><span class="badge b-value">${assetClassLabel(item.asset_class)}</span>${mTag}</td>
        <td><strong>${item.symbol}</strong><br><small style="color:var(--muted)">${item.exchange}</small>${invLink}</td>
        <td><strong>${item.name}</strong><br><small style="color:var(--muted)">${item.rationale}</small></td>
        <td class="num"><strong>${px}</strong>${srcTag}</td>
        <td>${sc ? actionBadge(sc.action) + " " + sc.direction : actionBadge(null)}</td>
        <td>${consensusBadge(sc)}</td>
        <td>${levels}</td>
        <td><button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}">Mô phỏng 100Tr</button></td>
      </tr>
    `;
  }).join("");

  // Mobile Global cards
  document.getElementById("global-universe-cards").innerHTML = gFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const mOpen = checkMarketOpenJS(item.asset_class).is_open;
    const mTag = mOpen ? "" : ' <span class="badge b-block">⛔ Ngoài giờ</span>';
    const invUrl = INVESTING_URLS[item.symbol];
    const invBtn = invUrl ? `<a class="btn btn-sm" href="${invUrl}" target="_blank" rel="noopener noreferrer" style="justify-content:center;">Investing ↗</a>` : "";
    const dec = item.asset_class === "FOREX" ? 4 : 2;
    const px = sc ? fmtNum(sc.price, dec) : fmtNum(item.base_price, dec);
    return `
      <div class="asset-card">
        <div class="asset-card-top">
          <div>
            <strong style="font-size:15px;">${item.symbol}</strong> <span class="badge b-value">${assetClassLabel(item.asset_class)}</span>${mTag}
            <div style="font-size:11px; color:var(--muted); margin-top:2px;">${item.name} ${sc?.data_source ? "· " + sc.data_source : ""}</div>
          </div>
          <div style="text-align:right;" class="num">
            <strong style="font-size:15px;">${px}</strong>
            <div style="margin-top:2px;">${sc ? actionBadge(sc.action) : ""}</div>
          </div>
        </div>
        <div class="asset-card-grid num">
          <div><span style="color:var(--muted);">Rà soát</span><br>${consensusBadge(sc)}</div>
          <div><span style="color:var(--muted);">SL</span><br><strong class="neg">${sc ? fmtNum(sc.stop_loss, dec) : "—"}</strong></div>
          <div><span style="color:var(--muted);">TP1</span><br><strong class="pos">${sc ? fmtNum(sc.take_profit_1, dec) : "—"}</strong></div>
        </div>
        <div style="display:flex; gap:6px;">
          <button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}" style="justify-content:center; flex:1;">🎯 Mô phỏng 100Tr</button>
          ${invBtn}
        </div>
      </div>
    `;
  }).join("");

  document.querySelectorAll(".sim-trigger").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("sim-symbol").value = btn.dataset.sym;
      switchTab("sim100m");
      handleRunSim();
    });
  });
}

function renderScoreBar(label, value) {
  const pct = Math.min(100, Math.abs(value));
  const color = value >= 12 ? "#10b981" : value <= -12 ? "#f43f5e" : "#64748b";
  return `
    <div class="bar-row">
      <span style="color:var(--muted);">${label}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%; background:${color};"></div></div>
      <strong class="num" style="color:${color}; text-align:right;">${value > 0 ? "+" : ""}${value}</strong>
    </div>
  `;
}

async function handleRunSim() {
  const symbol = document.getElementById("sim-symbol").value.trim().toUpperCase() || "HPG";
  const cap = Number(document.getElementById("sim-capital").value || DEFAULT_CAPITAL_VND);
  const bars = Number(document.getElementById("sim-bars").value || 240);

  const data = await simulate100MVndJS(symbol, cap, bars, appState.cloudCache);
  document.getElementById("sim-output").style.display = "block";
  const pnlCls = data.net_profit_vnd >= 0 ? "pos" : "neg";

  document.getElementById("sim-kpis").innerHTML = `
    <div class="card" style="margin-bottom:0;"><div class="kpi-label">Mã & Nguồn</div><div class="kpi-val">${data.symbol}</div><div class="kpi-sub info">${data.data_source}</div></div>
    <div class="card" style="margin-bottom:0;"><div class="kpi-label">Vốn Cuối kỳ</div><div class="kpi-val num ${pnlCls}">${fmtVND(data.final_capital_vnd)}</div></div>
    <div class="card" style="margin-bottom:0;"><div class="kpi-label">Lãi / Lỗ Ròng</div><div class="kpi-val num ${pnlCls}">${data.net_profit_vnd >= 0 ? "+" : ""}${data.roi_pct}%</div><div class="kpi-sub num">${fmtVND(data.net_profit_vnd)}</div></div>
    <div class="card" style="margin-bottom:0;"><div class="kpi-label">Win Rate / MaxDD</div><div class="kpi-val num">${data.win_rate_pct}% / <span class="warn">-${data.max_drawdown_pct}%</span></div><div class="kpi-sub">PF ${data.profit_factor} (${data.total_trades} lệnh)</div></div>
  `;

  const sig = data.current_signal;
  const isHold = sig.action === "HOLD";
  const headerTxt = isHold
    ? `<div style="padding:8px 10px; border-radius:9px; background:rgba(245,158,11,0.14); border:1px solid rgba(245,158,11,0.3); font-size:12px; margin-bottom:10px;">⚠ <strong>Chưa đạt điểm vào tối ưu (HOLD)</strong> — Các mốc giá bên dưới chỉ là tham chiếu kỹ thuật ATR, hệ thống không ép mua ngay.</div>`
    : `<div style="padding:8px 10px; border-radius:9px; background:rgba(16,185,129,0.14); border:1px solid rgba(16,185,129,0.3); font-size:12px; margin-bottom:10px;">✓ <strong>Đạt chuẩn Rà soát chéo (${sig.agreement_count}/${sig.total_pillars})</strong> — Sẵn sàng thực thi ${sig.direction}.</div>`;

  const s = sig.sub_scores;
  document.getElementById("sim-signal-card").innerHTML = `
    <h3 style="font-size:14.5px; margin-bottom:8px;">Rà soát Chéo 5 Trụ cột & Điểm Vào/Ra</h3>
    ${headerTxt}
    <p style="font-size:12px; margin-bottom:8px;">${actionBadge(sig.action)} ${consensusBadge(sig)} <small style="color:var(--muted);">Tin cậy ${sig.confidence}% · ${sig.regime}</small></p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:7px; margin-bottom:10px; font-size:12.5px;" class="num">
      <div>Vùng vào: <strong>${fmtNum(sig.entry_zone_low)}–${fmtNum(sig.entry_zone_high)}</strong></div>
      <div>Cắt lỗ (SL): <strong class="neg">${fmtNum(sig.stop_loss)}</strong></div>
      <div>Chốt lời 1: <strong class="pos">${fmtNum(sig.take_profit_1)}</strong></div>
      <div>Chốt lời 2: <strong class="pos">${fmtNum(sig.take_profit_2)}</strong></div>
      <div>KL đề xuất: <strong>${sig.suggested_qty}</strong></div>
      <div>Tỷ lệ R:R: <strong>1 : ${sig.risk_reward}</strong></div>
    </div>
    ${renderScoreBar("Xu hướng/ST", s.trend_turtle)}
    ${renderScoreBar("Hồi quy/Stoch", s.mean_reversion)}
    ${renderScoreBar("Dòng tiền/CMF", s.momentum_flow)}
    ${renderScoreBar("Cấu trúc/Phân kỳ", s.structure_timing)}
    ${renderScoreBar("Giá trị/ROE", s.value_quality)}
    ${(sig.veto_flags || []).length ? `<p style="font-size:11.5px; color:#fcd34d; margin-top:6px;"><strong>Cờ chặn:</strong> ${sig.veto_flags.join(" · ")}</p>` : ""}
    <ul style="margin-top:8px; padding-left:18px; font-size:11.5px; color:#cbd5e1;">
      ${sig.reasons.map((r) => `<li>${r}</li>`).join("")}
    </ul>
  `;

  const box = document.getElementById("equity-chart");
  const curve = data.equity_curve || [];
  if (curve.length) {
    const w = 620, h = 210, pad = 22;
    const vals = curve.map((c) => c.equity_vnd);
    const minV = Math.min(...vals), maxV = Math.max(...vals);
    const span = Math.max(maxV - minV, 1);
    const pts = curve.map((c, idx) => {
      const x = pad + (idx / Math.max(curve.length - 1, 1)) * (w - 2 * pad);
      const y = h - pad - ((c.equity_vnd - minV) / span) * (h - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    const color = vals[vals.length - 1] >= vals[0] ? "#10b981" : "#f43f5e";
    box.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="100%"><polyline fill="none" stroke="${color}" stroke-width="2.6" points="${pts}" /><text x="${pad}" y="15" fill="#94a3b8" font-size="11">Cao nhất: ${fmtVND(maxV)} | Thấp nhất: ${fmtVND(minV)}</text></svg>`;
  }

  document.getElementById("sim-trades-body").innerHTML = (data.trades || []).map((t) => `
    <tr>
      <td><strong>${t.direction}</strong></td><td>${t.entry_date}</td><td class="num">${fmtNum(t.entry_price)}</td>
      <td>${t.exit_date}</td><td class="num">${fmtNum(t.exit_price)}</td><td class="num">${t.qty}</td>
      <td class="num">${fmtVND(t.fees_tax_vnd)}</td>
      <td class="num ${t.net_pnl_vnd >= 0 ? "pos" : "neg"}"><strong>${t.net_pnl_vnd >= 0 ? "+" : ""}${fmtVND(t.net_pnl_vnd)}</strong></td>
      <td>${t.reason}</td>
    </tr>
  `).join("") || '<tr><td colspan="9" style="color:var(--muted);">Không có phiên nào đạt đủ đồng thuận chéo để vào lệnh.</td></tr>';

  document.getElementById("sim-trades-cards").innerHTML = (data.trades || []).map((t) => `
    <div class="asset-card">
      <div class="asset-card-top">
        <strong>${t.direction}</strong>
        <strong class="num ${t.net_pnl_vnd >= 0 ? "pos" : "neg"}">${t.net_pnl_vnd >= 0 ? "+" : ""}${fmtVND(t.net_pnl_vnd)}</strong>
      </div>
      <div style="font-size:11.5px; color:var(--muted);" class="num">${t.entry_date} (${fmtNum(t.entry_price)}) → ${t.exit_date} (${fmtNum(t.exit_price)}) · KL ${t.qty}</div>
      <div style="font-size:11px;">${t.reason}</div>
    </div>
  `).join("") || '<div style="font-size:12px; color:var(--muted);">Không có lệnh khớp trong giai đoạn này.</div>';

  pruneMemoryCache();
}

function renderMacroTab() {
  const m = appState.macro_intel || {
    macro_source: "offline_baseline",
    macro_regime: "NEUTRAL_CAUTIOUS",
    crisis_probability_score: 35,
    risk_multiplier: 0.85,
    pillar_scores: { volatility_stress: 35, fx_rate_stress: 35, geopolitical_news: 35, market_breadth: 35 },
    indicators: {},
    directives: ["Chưa có dữ liệu vĩ mô trực tuyến — áp dụng quản trị rủi ro thận trọng."],
    headlines: [],
  };

  const score = m.crisis_probability_score || 0;
  const angle = -90 + (score / 100) * 180;
  const gColor = score >= 75 ? "#f43f5e" : score >= 55 ? "#f59e0b" : score >= 32 ? "#38bdf8" : "#10b981";

  document.getElementById("macro-gauge-card").innerHTML = `
    <h3 style="font-size:15px; margin-bottom:8px;">Đồng hồ Cảnh báo Khủng hoảng Toàn cầu</h3>
    <div style="text-align:center;">
      <svg viewBox="0 0 220 125" style="max-width:260px; width:100%;">
        <path d="M 20 110 A 90 90 0 0 1 200 110" fill="none" stroke="rgba(148,163,184,0.2)" stroke-width="16" stroke-linecap="round"/>
        <path d="M 20 110 A 90 90 0 0 1 200 110" fill="none" stroke="${gColor}" stroke-width="16" stroke-linecap="round"
              stroke-dasharray="${(score / 100) * 283} 283"/>
        <g transform="translate(110,110) rotate(${angle})">
          <line x1="0" y1="0" x2="0" y2="-70" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
          <circle cx="0" cy="0" r="6" fill="#fff"/>
        </g>
        <text x="110" y="96" text-anchor="middle" fill="${gColor}" font-size="24" font-weight="800">${score}</text>
      </svg>
      <div style="margin-top:4px;"><span class="status-pill ${macroBadgeClass(m.macro_regime)}">${m.macro_regime}</span></div>
      <div style="font-size:11.5px; color:var(--muted); margin-top:6px;">Hệ số phân bổ rủi ro: <strong>${Math.round((m.risk_multiplier || 1) * 100)}%</strong> · Nguồn: ${m.macro_source}</div>
    </div>
  `;

  const ps = m.pillar_scores || {};
  document.getElementById("macro-directives-card").innerHTML = `
    <h3 style="font-size:15px; margin-bottom:10px;">Cấu trúc Áp lực & Chỉ thị Hành động</h3>
    ${renderScoreBar("Sợ hãi VIX", ps.volatility_stress || 0)}
    ${renderScoreBar("FX/Lãi suất/Dầu", ps.fx_rate_stress || 0)}
    ${renderScoreBar("Tin địa chính trị", ps.geopolitical_news || 0)}
    ${renderScoreBar("Độ rộng TT", ps.market_breadth || 0)}
    <ul style="margin-top:10px; padding-left:18px; font-size:12px; color:#cbd5e1;">
      ${(m.directives || []).map((d) => `<li>${d}</li>`).join("")}
    </ul>
  `;

  const indEntries = Object.entries(m.indicators || {});
  document.getElementById("macro-indicators-grid").innerHTML = indEntries.length
    ? indEntries.map(([k, v]) => `
        <div class="macro-tile">
          <div style="font-size:11px; color:var(--muted);">${v.name} (${k})</div>
          <div style="font-size:19px; font-weight:800;" class="num">${v.value} <small style="font-size:11px; color:var(--muted);">${v.unit}</small></div>
          <div style="font-size:11.5px;" class="num">
            1D: <span class="${v.change_1d_pct >= 0 ? "pos" : "neg"}">${v.change_1d_pct >= 0 ? "+" : ""}${v.change_1d_pct}%</span> ·
            5D: <span class="${v.change_5d_pct >= 0 ? "pos" : "neg"}">${v.change_5d_pct >= 0 ? "+" : ""}${v.change_5d_pct}%</span>
          </div>
        </div>
      `).join("")
    : '<p style="font-size:12px; color:var(--muted);">Chưa tải được chỉ báo VIX/DXY/US10Y (chạy GitHub Actions Cloud Cron để cập nhật dữ liệu thực tế).</p>';

  const news = m.headlines || [];
  document.getElementById("macro-news-list").innerHTML = news.length
    ? news.map((n) => `
        <div class="news-item">
          <div style="display:flex; justify-content:space-between; gap:8px; align-items:center;">
            <span class="badge ${n.sentiment === "RISK_OFF" ? "b-sell" : n.sentiment === "RISK_ON" ? "b-buy" : "b-hold"}">${n.sentiment}</span>
            <small style="color:var(--muted);">${n.source} · ${n.published || ""}</small>
          </div>
          <a href="${n.link}" target="_blank" rel="noopener noreferrer">${n.title}</a>
        </div>
      `).join("")
    : '<p style="font-size:12px; color:var(--muted);">Chế độ ngoại tuyến — chưa có tin tức RSS trực tuyến. Hệ thống không tự tạo tin giả.</p>';

  // Latest verified 2026 Vietnam & US Macro Cards (Growth, Inflation, Interest Rates)
  const m26 = m.latest_macro_2026 || {};
  const m26Grid = document.getElementById("macro-2026-grid");
  if (m26Grid) {
    const items = [m26.vietnam_gdp, m26.vietnam_cpi, m26.vietnam_rates, m26.us_fed].filter(Boolean);
    const badgeColor = (st) => st === "EXPANSION" ? "b-buy" : (st === "HAWKISH" || st === "TIGHTENING_LIQUIDITY") ? "b-sell" : "b-veto";
    m26Grid.innerHTML = items.length
      ? items.map((x) => `
          <a href="${x.url}" target="_blank" rel="noopener noreferrer" class="macro-tile" style="text-decoration:none; color:inherit; display:block;">
            <div style="display:flex; justify-content:space-between; gap:6px; align-items:center;">
              <span style="font-size:11px; color:var(--muted); font-weight:700;">${x.name}</span>
              <span class="badge ${badgeColor(x.status)}">${x.status}</span>
            </div>
            <div style="font-size:21px; font-weight:800; margin:4px 0;" class="num info">${x.headline_value}</div>
            <div style="font-size:11.5px; color:#e2e8f0; font-weight:600;">${x.headline_period}</div>
            <div style="font-size:11px; color:var(--muted); margin-top:4px;">${x.details}</div>
            <div style="font-size:10.5px; color:#67e8f9; margin-top:4px;">Nguồn: ${x.source} ↗</div>
          </a>
        `).join("")
      : '<p style="font-size:12px; color:var(--muted);">Chờ đồng bộ số liệu vĩ mô 2026 mới nhất.</p>';
  }

  // FRED interactive mini sparklines
  const fredEntries = Object.values(m.fred_data || {});
  const fredGrid = document.getElementById("fred-charts-grid");
  if (fredGrid) {
    fredGrid.innerHTML = fredEntries.length
      ? fredEntries.map((f) => {
          const hist = f.history || [];
          const mn = Math.min(...hist), mx = Math.max(...hist);
          const sp = Math.max(mx - mn, 0.01);
          const pts = hist.map((v, idx) => {
            const x = (idx / Math.max(hist.length - 1, 1)) * 160;
            const y = 40 - ((v - mn) / sp) * 34;
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          }).join(" ");
          const stroke = (f.id === "T10Y2Y" && f.value < 0) || (f.id === "BAMLH0A0HYM2" && f.value >= 4.5) ? "#f43f5e" : "#22d3ee";
          return `
            <div class="macro-tile">
              <div style="display:flex; justify-content:space-between; align-items:center;">
                <strong style="font-size:12px;">${f.id}</strong>
                <a href="${f.url}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px; color:#67e8f9;">FRED ↗</a>
              </div>
              <div style="font-size:11px; color:var(--muted); margin:2px 0;">${f.name}</div>
              <div style="font-size:18px; font-weight:800;" class="num">${f.value}${f.unit} <small style="font-size:10px; color:var(--muted);">(${f.date})</small></div>
              <svg viewBox="0 0 160 44" style="width:100%; height:44px; margin-top:4px;">
                <polyline fill="none" stroke="${stroke}" stroke-width="2" points="${pts}" />
              </svg>
              <div style="font-size:10.5px; color:var(--muted);">${f.desc}</div>
            </div>
          `;
        }).join("")
      : `<p style="font-size:12px; color:var(--muted);">Trạng thái FRED: ${m.fred_status || "chờ đồng bộ"}. <a href="https://fred.stlouisfed.org/" target="_blank" rel="noopener noreferrer" style="color:#67e8f9;">Mở fred.stlouisfed.org ↗</a></p>`;
  }

  // World Bank finalized historical baseline (explicitly labeled as 2025 baseline)
  const wbEntries = Object.values(m.worldbank_baseline_2025 || m.worldbank_data || {});
  const wbGrid = document.getElementById("worldbank-grid");
  if (wbGrid) {
    wbGrid.innerHTML = wbEntries.map((w) => `
      <div class="macro-tile" style="opacity:0.86;">
        <div style="font-size:10.5px; color:var(--amber);">Nền lịch sử World Bank · Năm ${w.year}</div>
        <div style="font-size:12px; font-weight:600; margin:2px 0;">${w.name}</div>
        <div style="font-size:17px; font-weight:800;" class="num">${w.value}${w.unit}</div>
      </div>
    `).join("");
  }

  // Curated Reference Portals
  const portals = m.reference_portals || {
    global_original: [
      { name: "Trading Economics", url: "https://tradingeconomics.com/calendar", desc: "Lịch kinh tế CPI, GDP, lãi suất, PMI gần 200 quốc gia" },
      { name: "FRED (St. Louis Fed)", url: "https://fred.stlouisfed.org/", desc: "Kho dữ liệu vĩ mô Mỹ chuẩn xác & miễn phí" },
      { name: "IMF (WEO)", url: "https://www.imf.org/en/Publications/WEO", desc: "Triển vọng kinh tế toàn cầu & nợ công" },
      { name: "World Bank Data", url: "https://data.worldbank.org/", desc: "Dữ liệu GDP, lạm phát, thương mại thế giới" },
    ],
    vietnam_trusted: [
      { name: "Tổng cục Thống kê (GSO)", url: "https://www.gso.gov.vn/", desc: "GDP, CPI, XNK Việt Nam chính thống" },
      { name: "Ngân hàng Nhà nước (SBV)", url: "https://www.sbv.gov.vn/", desc: "Tỷ giá trung tâm & điều hành tiền tệ" },
      { name: "VnEconomy", url: "https://vneconomy.vn/", desc: "Phân tích sâu vĩ mô & tài khóa" },
      { name: "Kinh tế Sài Gòn", url: "https://thesaigontimes.vn/", desc: "Bình luận chính sách kinh tế" },
      { name: "Nghiên cứu Quốc tế", url: "https://nghiencuuquocte.org/", desc: "Phân tích địa chính trị chuyên sâu" },
    ],
    broker_research: [
      { name: "SSI Research", url: "https://www.ssi.com.vn/khach-hang-ca-nhan/bao-cao-phan-tich", desc: "Báo cáo vĩ mô hàng tháng" },
      { name: "VNDIRECT Research", url: "https://www.vndirect.com.vn/danh-muc-bai-viet/phan-tich-vi-mo/", desc: "Cập nhật vĩ mô & ngành" },
      { name: "MBS Research", url: "https://www.mbs.com.vn/vi/phan-tich-dau-tu/", desc: "Báo cáo chiến lược định kỳ" },
      { name: "HSC Research", url: "https://www.hsc.com.vn/", desc: "Góc nhìn phân tích tổ chức" },
    ],
  };
  const pGroup = (title, items) => `
    <div style="margin-bottom:12px;">
      <div style="font-size:12px; font-weight:700; color:var(--cyan); margin-bottom:6px;">${title}</div>
      <div class="macro-grid" style="margin-bottom:0;">
        ${(items || []).map((p) => `
          <a href="${p.url}" target="_blank" rel="noopener noreferrer" class="macro-tile" style="text-decoration:none; color:inherit; display:block;">
            <strong style="font-size:12.5px; color:#fff;">${p.name} ↗</strong>
            <div style="font-size:11px; color:var(--muted); margin-top:3px;">${p.desc}</div>
          </a>
        `).join("")}
      </div>
    </div>
  `;
  const portalsEl = document.getElementById("macro-portals-grid");
  if (portalsEl) {
    portalsEl.innerHTML =
      pGroup("Dữ liệu Kinh tế Vĩ mô Gốc (Toàn cầu)", portals.global_original) +
      pGroup("Nguồn Tiếng Việt Uy tín & Địa chính trị", portals.vietnam_trusted) +
      pGroup("Báo cáo Vĩ mô CTCK Việt Nam", portals.broker_research);
  }
}

async function handleAutoScan() {
  const res = await runBrowserAutoScanJS(appState.positions, appState.cloudCache, 55, new Date());
  appState.latest_scan = res.scan_results;
  appState.positions = res.positions;
  appState.orders = [...res.new_orders, ...(appState.orders || [])].slice(0, MAX_ORDERS_STORED);
  appState.last_sync = res.scanned_at + " (Web)";
  autoCleanCache(false);
  renderAll();
  const verified = res.scan_results.filter((s) => s.consensus_status === "VERIFIED_ENTRY").length;
  alert(
    `Đã rà soát chéo ${res.scan_results.length} tài sản!\n` +
    `Đạt chuẩn đồng thuận: ${verified} mã\n` +
    `Khớp lệnh mới (trong giờ sàn): ${res.new_orders.length} lệnh\n` +
    `Bỏ qua do ngoài giờ giao dịch: ${res.blocked_out_of_hours_count} lượt`
  );
}

function renderAutoLogs() {
  const posList = appState.positions || [];
  document.getElementById("positions-body").innerHTML = posList.map((p) => `
    <tr>
      <td><span class="badge ${p.status === "OPEN" ? "b-buy" : "b-hold"}">${p.status}</span></td>
      <td><strong>${p.symbol}</strong></td><td>${p.asset_class}</td><td>${p.direction}</td><td class="num">${p.qty}</td>
      <td class="num">${fmtNum(p.entry_price)}</td><td class="num">${fmtNum(p.current_price)}</td>
      <td class="num"><span class="neg">${fmtNum(p.stop_loss)}</span> / <span class="pos">${fmtNum(p.take_profit_1)}</span></td>
      <td class="num ${p.unrealized_pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(p.unrealized_pnl_vnd)}</td>
      <td class="num">${p.confidence}%</td><td><small>${p.rationale}</small></td>
    </tr>
  `).join("") || '<tr><td colspan="11" style="color:var(--muted);">Chưa có vị thế tự động.</td></tr>';

  document.getElementById("positions-cards").innerHTML = posList.map((p) => `
    <div class="asset-card">
      <div class="asset-card-top">
        <div><strong>${p.symbol}</strong> <span class="badge ${p.status === "OPEN" ? "b-buy" : "b-hold"}">${p.status} · ${p.direction}</span></div>
        <strong class="num ${p.unrealized_pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(p.unrealized_pnl_vnd)}</strong>
      </div>
      <div style="font-size:11.5px; color:var(--muted);" class="num">KL ${p.qty} · Vào ${fmtNum(p.entry_price)} · SL ${fmtNum(p.stop_loss)} / TP ${fmtNum(p.take_profit_1)}</div>
      <div style="font-size:11px;">${p.rationale}</div>
    </div>
  `).join("") || '<div style="font-size:12px; color:var(--muted);">Chưa có vị thế.</div>';

  const ordList = appState.orders || [];
  document.getElementById("orders-body").innerHTML = ordList.map((o) => `
    <tr>
      <td><small>${o.created_at}</small></td><td><strong>${o.symbol}</strong></td><td>${o.order_type}</td>
      <td>${actionBadge(o.side)}</td><td class="num">${o.qty}</td><td class="num">${fmtNum(o.price)}</td>
      <td class="num">${fmtVND((o.fee_vnd || 0) + (o.tax_vnd || 0))}</td>
      <td class="num ${o.pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(o.pnl_vnd)}</td>
      <td><small>${o.data_source}</small></td><td><small>${o.rationale}</small></td>
    </tr>
  `).join("") || '<tr><td colspan="10" style="color:var(--muted);">Chưa có lệnh tự động.</td></tr>';

  document.getElementById("orders-cards").innerHTML = ordList.map((o) => `
    <div class="asset-card">
      <div class="asset-card-top">
        <div><strong>${o.symbol}</strong> ${actionBadge(o.side)}</div>
        <strong class="num ${o.pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(o.pnl_vnd)}</strong>
      </div>
      <div style="font-size:11px; color:var(--muted);">${o.created_at} · KL ${o.qty} @ ${fmtNum(o.price)}</div>
      <div style="font-size:11px;">${o.rationale}</div>
    </div>
  `).join("") || '<div style="font-size:12px; color:var(--muted);">Chưa có lệnh.</div>';
}

function downloadCsv(filename, rows) {
  if (!rows?.length) { alert("Chưa có dữ liệu để xuất."); return; }
  const keys = Object.keys(rows[0]);
  const csv = [
    keys.join(","),
    ...rows.map((r) => keys.map((k) => `"${String(r[k] ?? "").replace(/"/g, '""')}"`).join(",")),
  ].join("\n");
  const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8;" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

function initStaticSections() {
  const sectors = [...new Set(VN_SECTOR_WATCHLIST.map((x) => x.sector))];
  document.getElementById("sector-filter").innerHTML =
    '<option value="ALL">Tất cả 10 ngành</option>' + sectors.map((s) => `<option value="${s}">${s}</option>`).join("");

  document.getElementById("crises-grid").innerHTML = HISTORICAL_CRISES.map((c) => `
    <div class="card" style="margin-bottom:0; background:var(--panel-2);">
      <div style="display:flex; justify-content:space-between; gap:8px; margin-bottom:6px;">
        <strong>${c.year}: ${c.name}</strong><span class="badge b-sell">${c.peak_to_trough}</span>
      </div>
      <p style="font-size:12px; color:var(--muted); margin-bottom:6px;"><strong>Nguyên nhân:</strong> ${c.root_cause}</p>
      <p style="font-size:12px; color:#67e8f9;"><strong>Phòng thủ:</strong> ${c.system_defense_rule}</p>
    </div>
  `).join("");

  document.getElementById("methods-list").innerHTML = GLOBAL_QUANT_METHODS.map((m) => `
    <div class="card" style="margin-bottom:0; background:var(--panel-2);">
      <strong style="display:block; margin-bottom:5px; font-size:13px;">${m.name}</strong>
      <p style="font-size:12px; color:var(--muted);">${m.usage}</p>
    </div>
  `).join("");

  document.getElementById("specs-body").innerHTML = Object.values(MARKET_SPECS).map((s) => `
    <tr>
      <td><strong>${s.display_name}</strong></td><td>${s.lot_size}</td>
      <td>${(s.initial_margin_pct * 100).toFixed(1)}%</td><td>T+${s.settlement_days}</td>
      <td>${s.allow_short ? '<span class="pos">Có</span>' : "Không"}</td>
      <td>${(s.buy_fee_rate * 100).toFixed(3)}% / ${(s.sell_tax_rate * 100).toFixed(2)}%</td>
    </tr>
  `).join("");
}

function lockApp() {
  sessionStorage.removeItem(AUTH_SESSION_KEY);
  localStorage.removeItem(AUTH_SESSION_KEY);
  document.getElementById("app-shell").style.display = "none";
  document.getElementById("lock-screen").style.display = "flex";
  document.getElementById("pin-input").value = "";
  document.getElementById("lock-error").textContent = "";
}

async function unlockSuccess(remember) {
  sessionStorage.setItem(AUTH_SESSION_KEY, "1");
  if (remember) localStorage.setItem(AUTH_SESSION_KEY, "1");
  document.getElementById("lock-screen").style.display = "none";
  document.getElementById("app-shell").style.display = "block";
  lastActivityTs = Date.now();
  if (!booted) {
    booted = true;
    await bootApp();
  }
}

async function attemptUnlock() {
  const input = document.getElementById("pin-input").value.trim();
  const errEl = document.getElementById("lock-error");
  if (!input) {
    errEl.textContent = "Vui lòng nhập mật khẩu.";
    return;
  }
  const [enteredHash, expectedHash] = await Promise.all([sha256Hex(input), getExpectedPwHash()]);
  if (enteredHash === expectedHash) {
    errEl.textContent = "";
    await unlockSuccess(document.getElementById("remember-login").checked);
  } else {
    errEl.textContent = "Mật khẩu không đúng. Vui lòng thử lại!";
    document.getElementById("pin-input").value = "";
  }
}

async function bootApp() {
  initStaticSections();
  autoCleanCache(false);

  document.querySelectorAll(".tab-btn, .m-tab").forEach((b) => {
    b.addEventListener("click", () => switchTab(b.dataset.tab));
  });
  document.querySelectorAll("#global-filter-bar .btn-filter").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#global-filter-bar .btn-filter").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      appState.globalFilter = b.dataset.asset;
      renderWatchlist();
    });
  });

  document.getElementById("vn-search").addEventListener("input", renderWatchlist);
  document.getElementById("sector-filter").addEventListener("change", renderWatchlist);
  document.getElementById("cat-filter").addEventListener("change", renderWatchlist);
  document.getElementById("btn-run-sim").addEventListener("click", handleRunSim);
  document.getElementById("btn-autoscan").addEventListener("click", handleAutoScan);
  document.getElementById("btn-lock").addEventListener("click", lockApp);

  const runManualClean = () => {
    const stats = autoCleanCache(true);
    alert(`Đã dọn sạch bộ nhớ đệm!\nRAM giải phóng: ${stats.memCleared} mục · Storage hiện tại: ${stats.totalKB} KB (đã dọn ${stats.freedKB} KB).`);
  };
  document.getElementById("btn-clean-cache").addEventListener("click", runManualClean);
  document.getElementById("btn-clean-cache-2").addEventListener("click", runManualClean);

  document.getElementById("btn-sync-cloud").addEventListener("click", async () => {
    await loadCloudState(true);
    autoCleanCache(false);
    renderAll();
    alert("Đã đồng bộ dữ liệu mới nhất từ GitHub Cloud!");
  });
  document.getElementById("btn-reset-all").addEventListener("click", () => {
    if (!confirm("Xóa toàn bộ vị thế, lệnh đã khớp và lịch sử quét trên trình duyệt để bắt đầu mới từ 0?")) return;
    appState.latest_scan = [];
    appState.positions = [];
    appState.orders = [];
    appState.last_sync = "Đã làm mới sạch (0 lệnh)";
    autoCleanCache(true);
    renderAll();
    alert("Đã xóa sạch toàn bộ dữ liệu để bắt đầu mới từ đầu!");
  });
  document.getElementById("btn-export-orders").addEventListener("click", () => downloadCsv("auto_orders.csv", appState.orders));
  document.getElementById("btn-export-positions").addEventListener("click", () => downloadCsv("auto_positions.csv", appState.positions));

  document.getElementById("btn-change-pw").addEventListener("click", async () => {
    const oldPw = document.getElementById("pw-old").value.trim();
    const newPw = document.getElementById("pw-new").value.trim();
    const msg = document.getElementById("pw-change-msg");
    if (!newPw || newPw.length < 4) { msg.style.color = "#f43f5e"; msg.textContent = "Mật khẩu mới tối thiểu 4 ký tự."; return; }
    const [oh, eh] = await Promise.all([sha256Hex(oldPw), getExpectedPwHash()]);
    if (oh !== eh) { msg.style.color = "#f43f5e"; msg.textContent = "Mật khẩu cũ không đúng."; return; }
    localStorage.setItem(PW_HASH_KEY, await sha256Hex(newPw));
    document.getElementById("pw-old").value = "";
    document.getElementById("pw-new").value = "";
    msg.style.color = "#10b981";
    msg.textContent = "Đã đổi mật khẩu thành công!";
  });

  document.getElementById("btn-reset-pw").addEventListener("click", () => {
    localStorage.removeItem(PW_HASH_KEY);
    alert("Đã khôi phục mật khẩu mặc định: 8385");
  });

  // Auto-clean cache when user switches away on mobile/desktop + auto-lock inactivity
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) autoCleanCache(false);
  });
  ["click", "touchstart", "keydown"].forEach((ev) => {
    document.addEventListener(ev, () => { lastActivityTs = Date.now(); }, { passive: true });
  });
  setInterval(() => {
    renderMarketHoursBar();
    if (Date.now() - lastActivityTs > AUTO_LOCK_MS && document.getElementById("app-shell").style.display === "block") {
      lockApp();
    }
  }, 60_000);

  await loadCloudState(false);
  renderAll();
}

// Wire lock screen immediately before rendering app
function initAuth() {
  const pinInput = document.getElementById("pin-input");
  document.getElementById("btn-toggle-pw").addEventListener("click", () => {
    pinInput.type = pinInput.type === "password" ? "text" : "password";
  });
  pinInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") attemptUnlock();
  });
  document.querySelectorAll("#pin-pad .pad-key").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = btn.dataset.key;
      if (k === "C") pinInput.value = pinInput.value.slice(0, -1);
      else if (k === "OK") attemptUnlock();
      else if (pinInput.value.length < 16) pinInput.value += k;
    });
  });

  if (sessionStorage.getItem(AUTH_SESSION_KEY) === "1" || localStorage.getItem(AUTH_SESSION_KEY) === "1") {
    unlockSuccess(false);
  }
}

initAuth();
