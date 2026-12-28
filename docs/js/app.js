import {
  DEFAULT_CAPITAL_VND,
  GLOBAL_MULTI_ASSET_UNIVERSE,
  GLOBAL_QUANT_METHODS,
  HISTORICAL_CRISES,
  MARKET_SPECS,
  VN_SECTOR_WATCHLIST,
} from "./market_data.js";
import { runBrowserAutoScanJS, simulate100MVndJS } from "./quant_engine.js";

const STORAGE_KEY = "vietstock_quant_cloud_state_v1";

let appState = {
  cloudCache: null,
  latest_scan: [],
  positions: [],
  orders: [],
  last_sync: "Chưa đồng bộ",
  globalFilter: "ALL",
};

const fmtVND = (n) => Number(n || 0).toLocaleString("vi-VN") + " đ";
const fmtNum = (n, d = 2) => Number(n || 0).toLocaleString("vi-VN", { maximumFractionDigits: d });

function saveLocal() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        latest_scan: appState.latest_scan,
        positions: appState.positions,
        orders: appState.orders,
        last_sync: appState.last_sync,
      })
    );
  } catch (_) {}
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
      const local = loadLocal();
      if (forceReplace || !local || !local.orders?.length) {
        appState.latest_scan = cloud.latest_scan || [];
        appState.positions = cloud.positions || [];
        appState.orders = cloud.orders || [];
        appState.last_sync = cloud.updated_at || "GitHub Cloud";
        saveLocal();
      } else {
        appState.latest_scan = local.latest_scan || cloud.latest_scan || [];
        appState.positions = local.positions || cloud.positions || [];
        appState.orders = local.orders || cloud.orders || [];
        appState.last_sync = local.last_sync || cloud.updated_at;
      }
      document.getElementById("cloud-sync-pill").textContent = "Cloud Sync: " + appState.last_sync;
      return;
    }
  } catch (_) {}

  const local = loadLocal();
  if (local) {
    appState.latest_scan = local.latest_scan || [];
    appState.positions = local.positions || [];
    appState.orders = local.orders || [];
    appState.last_sync = local.last_sync || "LocalStorage";
  }
  document.getElementById("cloud-sync-pill").textContent = "Chế độ Web Trực tiếp";
}

function switchTab(id) {
  document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === id);
  });
  const target = document.getElementById("tab-" + id);
  if (target) target.classList.add("active");
}

function actionBadge(action) {
  if (!action) return '<span class="badge b-hold">CHƯA QUÉT</span>';
  if (action.includes("BUY")) return `<span class="badge b-buy">${action}</span>`;
  if (action.includes("SELL")) return `<span class="badge b-sell">${action}</span>`;
  return `<span class="badge b-hold">${action}</span>`;
}

function categoryBadge(cat) {
  if (cat === "Đầu tư giá trị") return `<span class="badge b-value">${cat}</span>`;
  if (cat === "Lướt sóng") return `<span class="badge b-swing">${cat}</span>`;
  return `<span class="badge b-profit">${cat}</span>`;
}

function assetClassLabel(ac) {
  const labels = {
    VN_DERIVATIVE: "Phái sinh (PS)",
    FOREX: "Ngoại hối (FX)",
    CRYPTO: "Tiền điện tử (Crypto)",
    COMMODITY: "Hàng hóa (HH)",
  };
  return labels[ac] || ac;
}

function renderAll() {
  renderOverviewKPIs();
  renderWatchlist();
  renderAutoLogs();
}

function renderOverviewKPIs() {
  const openPos = (appState.positions || []).filter((p) => p.status === "OPEN");
  const totalUnrl = openPos.reduce((a, b) => a + (b.unrealized_pnl_vnd || 0), 0);
  const regimes = {};
  (appState.latest_scan || []).forEach((s) => { regimes[s.regime] = (regimes[s.regime] || 0) + 1; });
  const topRegime = Object.entries(regimes).sort((a, b) => b[1] - a[1])[0]?.[0] || "SIDEWAYS_RANGE";
  document.getElementById("regime-pill").textContent = "Chế độ Vĩ mô: " + topRegime;

  document.getElementById("overview-kpis").innerHTML = `
    <div class="card card-clickable" data-jump="watchlist" style="margin-bottom:0;">
      <div class="kpi-label">Cổ phiếu Việt Nam (Bấm để xem)</div>
      <div class="kpi-val">${VN_SECTOR_WATCHLIST.length} mã (10 ngành)</div>
    </div>
    <div class="card card-clickable" data-jump="global" style="margin-bottom:0; border-color:rgba(6,182,212,0.45);">
      <div class="kpi-label">Đa tài sản Toàn cầu (Bấm để mở danh sách)</div>
      <div class="kpi-val info">${GLOBAL_MULTI_ASSET_UNIVERSE.length} mã (PS · FX · Crypto · HH) →</div>
    </div>
    <div class="card card-clickable" data-jump="autologs" style="margin-bottom:0;">
      <div class="kpi-label">Vị thế Tự động Đang mở</div>
      <div class="kpi-val">${openPos.length} lệnh</div>
    </div>
    <div class="card card-clickable" data-jump="autologs" style="margin-bottom:0;">
      <div class="kpi-label">Lãi/Lỗ Tạm tính Auto-Bot</div>
      <div class="kpi-val ${totalUnrl >= 0 ? "pos" : "neg"}">${fmtVND(totalUnrl)}</div>
    </div>
  `;

  document.querySelectorAll(".card-clickable").forEach((card) => {
    card.addEventListener("click", () => switchTab(card.dataset.jump));
  });
}

function renderWatchlist() {
  const sec = document.getElementById("sector-filter").value;
  const cat = document.getElementById("cat-filter").value;
  const sMap = Object.fromEntries((appState.latest_scan || []).map((s) => [s.symbol, s]));

  const vnFiltered = VN_SECTOR_WATCHLIST.filter(
    (x) => (sec === "ALL" || x.sector === sec) && (cat === "ALL" || x.category === cat)
  );

  document.getElementById("vn-watchlist-body").innerHTML = vnFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const px = sc ? fmtNum(sc.price, 0) : fmtNum(item.base_price, 0);
    const sigHtml = sc ? `${actionBadge(sc.action)} <small style="color:var(--muted)">(${sc.confidence}%)</small>` : actionBadge(null);
    const levels = sc ? `${fmtNum(sc.entry_price, 0)} / <span class="neg">${fmtNum(sc.stop_loss, 0)}</span> / <span class="pos">${fmtNum(sc.take_profit_1, 0)}</span>` : "—";
    return `
      <tr>
        <td><strong>${item.sector}</strong></td>
        <td><strong>${item.symbol}</strong><br><small style="color:var(--muted)">${item.exchange}</small></td>
        <td>${categoryBadge(item.category)}<br><small style="color:var(--muted)">${item.name}</small></td>
        <td>${px} đ<br>${sigHtml}</td>
        <td>${item.pe_ratio}x</td>
        <td>${item.pb_ratio}x</td>
        <td>${item.roe_pct}%</td>
        <td>${levels}</td>
        <td><button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}">Mô phỏng 100Tr</button></td>
      </tr>
    `;
  }).join("");

  const globalFiltered = GLOBAL_MULTI_ASSET_UNIVERSE.filter(
    (x) => appState.globalFilter === "ALL" || x.asset_class === appState.globalFilter
  );

  document.getElementById("global-universe-body").innerHTML = globalFiltered.map((item) => {
    const sc = sMap[item.symbol];
    const dec = item.asset_class === "FOREX" ? 4 : 2;
    const px = sc ? fmtNum(sc.price, dec) : fmtNum(item.base_price, dec);
    const levels = sc ? `${fmtNum(sc.entry_price, dec)} / <span class="neg">${fmtNum(sc.stop_loss, dec)}</span> / <span class="pos">${fmtNum(sc.take_profit_1, dec)}</span>` : "—";
    return `
      <tr>
        <td><span class="badge b-value">${assetClassLabel(item.asset_class)}</span></td>
        <td><strong>${item.symbol}</strong><br><small style="color:var(--muted)">${item.exchange}</small></td>
        <td><strong>${item.name}</strong><br><small style="color:var(--muted)">${item.rationale}</small></td>
        <td>${px}</td>
        <td>${sc ? actionBadge(sc.action) + " " + sc.direction + ` <small style="color:var(--muted)">(${sc.confidence}%)</small>` : actionBadge(null)}</td>
        <td>${levels}</td>
        <td>${sc ? "1:" + sc.risk_reward : "—"}</td>
        <td><button class="btn btn-primary btn-sm sim-trigger" data-sym="${item.symbol}">Mô phỏng 100Tr</button></td>
      </tr>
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

async function handleRunSim() {
  const symbol = document.getElementById("sim-symbol").value.trim().toUpperCase() || "HPG";
  const cap = Number(document.getElementById("sim-capital").value || DEFAULT_CAPITAL_VND);
  const bars = Number(document.getElementById("sim-bars").value || 240);

  const data = await simulate100MVndJS(symbol, cap, bars, appState.cloudCache);
  document.getElementById("sim-output").style.display = "block";
  const pnlCls = data.net_profit_vnd >= 0 ? "pos" : "neg";

  document.getElementById("sim-kpis").innerHTML = `
    <div class="card"><div class="kpi-label">Mã & Nguồn dữ liệu</div><div class="kpi-val">${data.symbol} <small style="font-size:12px; color:var(--cyan)">(${data.data_source})</small></div></div>
    <div class="card"><div class="kpi-label">Vốn Cuối kỳ</div><div class="kpi-val ${pnlCls}">${fmtVND(data.final_capital_vnd)}</div></div>
    <div class="card"><div class="kpi-label">Lợi nhuận Ròng (ROI)</div><div class="kpi-val ${pnlCls}">${data.net_profit_vnd >= 0 ? "+" : ""}${fmtVND(data.net_profit_vnd)} (${data.roi_pct}%)</div></div>
    <div class="card"><div class="kpi-label">Win Rate / Profit Factor</div><div class="kpi-val">${data.win_rate_pct}% / PF ${data.profit_factor}</div></div>
    <div class="card"><div class="kpi-label">Max Drawdown</div><div class="kpi-val warn">-${data.max_drawdown_pct}%</div></div>
  `;

  const sig = data.current_signal;
  document.getElementById("sim-signal-card").innerHTML = `
    <h3 style="font-size:15px; margin-bottom:10px;">Kế hoạch Điểm Vào / Điểm Ra Hiện tại (${fmtVND(cap)})</h3>
    <p style="margin-bottom:8px;">Chế độ: <strong>${sig.regime}</strong> · Khuyến nghị: ${actionBadge(sig.action)} <strong>${sig.direction}</strong> (${sig.confidence}%)</p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px; font-size:13px;">
      <div>Điểm vào: <strong>${fmtNum(sig.entry_price)}</strong></div>
      <div>Cắt lỗ (SL): <strong class="neg">${fmtNum(sig.stop_loss)}</strong></div>
      <div>Chốt lời 1: <strong class="pos">${fmtNum(sig.take_profit_1)}</strong></div>
      <div>Chốt lời 2: <strong class="pos">${fmtNum(sig.take_profit_2)}</strong></div>
      <div>Khối lượng: <strong>${sig.suggested_qty}</strong></div>
      <div>R:R: <strong>1 : ${sig.risk_reward}</strong></div>
    </div>
    <p style="font-size:12px; color:var(--muted);"><strong>Điểm thành phần:</strong> Trend ${sig.sub_scores.trend_turtle} | MeanRev ${sig.sub_scores.mean_reversion} | Momentum ${sig.sub_scores.momentum_flow} | Value ${sig.sub_scores.value_quality}</p>
    <ul style="margin-top:8px; padding-left:18px; font-size:12px; color:#cbd5e1;">
      ${sig.reasons.map((r) => `<li>${r}</li>`).join("")}
    </ul>
  `;

  const box = document.getElementById("equity-chart");
  const curve = data.equity_curve || [];
  if (curve.length) {
    const w = 620, h = 210, pad = 20;
    const vals = curve.map((c) => c.equity_vnd);
    const minV = Math.min(...vals), maxV = Math.max(...vals);
    const span = Math.max(maxV - minV, 1);
    const pts = curve.map((c, idx) => {
      const x = pad + (idx / Math.max(curve.length - 1, 1)) * (w - 2 * pad);
      const y = h - pad - ((c.equity_vnd - minV) / span) * (h - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    const color = vals[vals.length - 1] >= vals[0] ? "#10b981" : "#ef4444";
    box.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="100%"><polyline fill="none" stroke="${color}" stroke-width="2.5" points="${pts}" /><text x="${pad}" y="16" fill="#93a4c3" font-size="11">Max: ${fmtVND(maxV)} | Min: ${fmtVND(minV)}</text></svg>`;
  }

  document.getElementById("sim-trades-body").innerHTML = (data.trades || []).map((t) => `
    <tr>
      <td><strong>${t.direction}</strong></td><td>${t.entry_date}</td><td>${fmtNum(t.entry_price)}</td>
      <td>${t.exit_date}</td><td>${fmtNum(t.exit_price)}</td><td>${t.qty}</td>
      <td>${fmtVND(t.fees_tax_vnd)}</td>
      <td class="${t.net_pnl_vnd >= 0 ? "pos" : "neg"}"><strong>${t.net_pnl_vnd >= 0 ? "+" : ""}${fmtVND(t.net_pnl_vnd)}</strong></td>
      <td>${t.reason}</td>
    </tr>
  `).join("") || '<tr><td colspan="9" style="color:var(--muted);">Chưa phát sinh lệnh đóng trong giai đoạn này.</td></tr>';
}

async function handleAutoScan() {
  const res = await runBrowserAutoScanJS(appState.positions, appState.cloudCache, 55);
  appState.latest_scan = res.scan_results;
  appState.positions = res.positions;
  appState.orders = [...res.new_orders, ...(appState.orders || [])].slice(0, 100);
  appState.last_sync = res.scanned_at + " (Web)";
  saveLocal();
  renderAll();
  alert(`Đã quét ${res.scan_results.length} tài sản trực tiếp trên trình duyệt! Khớp mới ${res.new_orders.length} lệnh.`);
}

function renderAutoLogs() {
  document.getElementById("positions-body").innerHTML = (appState.positions || []).map((p) => `
    <tr>
      <td><span class="badge ${p.status === "OPEN" ? "b-buy" : "b-hold"}">${p.status}</span></td>
      <td><strong>${p.symbol}</strong></td><td>${p.asset_class}</td><td>${p.direction}</td><td>${p.qty}</td>
      <td>${fmtNum(p.entry_price)}</td><td>${fmtNum(p.current_price)}</td>
      <td><span class="neg">${fmtNum(p.stop_loss)}</span> / <span class="pos">${fmtNum(p.take_profit_1)}</span></td>
      <td class="${p.unrealized_pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(p.unrealized_pnl_vnd)}</td>
      <td>${p.confidence}%</td><td><small>${p.rationale}</small></td>
    </tr>
  `).join("") || '<tr><td colspan="11" style="color:var(--muted);">Chưa có vị thế tự động.</td></tr>';

  document.getElementById("orders-body").innerHTML = (appState.orders || []).map((o) => `
    <tr>
      <td>${o.created_at}</td><td><strong>${o.symbol}</strong></td><td>${o.order_type}</td>
      <td>${actionBadge(o.side)}</td><td>${o.qty}</td><td>${fmtNum(o.price)}</td>
      <td>${fmtVND((o.fee_vnd || 0) + (o.tax_vnd || 0))}</td>
      <td class="${o.pnl_vnd >= 0 ? "pos" : "neg"}">${fmtVND(o.pnl_vnd)}</td>
      <td><small>${o.data_source}</small></td><td><small>${o.rationale}</small></td>
    </tr>
  `).join("") || '<tr><td colspan="10" style="color:var(--muted);">Chưa có lệnh tự động.</td></tr>';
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
}

function initStaticSections() {
  const sectors = [...new Set(VN_SECTOR_WATCHLIST.map((x) => x.sector))];
  document.getElementById("sector-filter").innerHTML =
    '<option value="ALL">Tất cả 10 ngành</option>' + sectors.map((s) => `<option value="${s}">${s}</option>`).join("");

  document.getElementById("crises-grid").innerHTML = HISTORICAL_CRISES.map((c) => `
    <div class="card" style="margin-bottom:0; background:var(--panel-2);">
      <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
        <strong>${c.year}: ${c.name}</strong><span class="badge b-sell">${c.peak_to_trough}</span>
      </div>
      <p style="font-size:12px; color:var(--muted); margin-bottom:6px;"><strong>Nguyên nhân:</strong> ${c.root_cause}</p>
      <p style="font-size:12px; color:#67e8f9;"><strong>Quy tắc phòng thủ:</strong> ${c.system_defense_rule}</p>
    </div>
  `).join("");

  document.getElementById("methods-list").innerHTML = GLOBAL_QUANT_METHODS.map((m) => `
    <div class="card" style="margin-bottom:0; background:var(--panel-2);">
      <strong style="display:block; margin-bottom:6px;">${m.name}</strong>
      <p style="font-size:12px; color:var(--muted);">${m.usage}</p>
    </div>
  `).join("");

  document.getElementById("specs-body").innerHTML = Object.values(MARKET_SPECS).map((s) => `
    <tr>
      <td><strong>${s.display_name}</strong></td><td>${s.lot_size}</td>
      <td>${(s.initial_margin_pct * 100).toFixed(1)}%</td><td>T+${s.settlement_days}</td>
      <td>${s.allow_short ? '<span class="pos">Có (2 chiều)</span>' : "Không"}</td>
      <td>Phí ${(s.buy_fee_rate * 100).toFixed(3)}% / Thuế ${(s.sell_tax_rate * 100).toFixed(2)}%</td>
    </tr>
  `).join("");
}

async function boot() {
  initStaticSections();
  document.querySelectorAll(".tab-btn").forEach((b) => {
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
  document.getElementById("sector-filter").addEventListener("change", renderWatchlist);
  document.getElementById("cat-filter").addEventListener("change", renderWatchlist);
  document.getElementById("btn-run-sim").addEventListener("click", handleRunSim);
  document.getElementById("btn-autoscan").addEventListener("click", handleAutoScan);
  document.getElementById("btn-sync-cloud").addEventListener("click", async () => {
    await loadCloudState(true);
    renderAll();
    alert("Đã nạp lại dữ liệu mới nhất từ GitHub Cloud!");
  });
  document.getElementById("btn-export-orders").addEventListener("click", () => downloadCsv("auto_orders.csv", appState.orders));
  document.getElementById("btn-export-positions").addEventListener("click", () => downloadCsv("auto_positions.csv", appState.positions));

  await loadCloudState(false);
  if (!appState.latest_scan.length) {
    const res = await runBrowserAutoScanJS(appState.positions, appState.cloudCache, 55);
    appState.latest_scan = res.scan_results;
    appState.positions = res.positions;
    appState.orders = res.new_orders;
    saveLocal();
  }
  renderAll();
}

boot();
