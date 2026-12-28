/**
 * Official exchange trading-hours gatekeeper (browser/mobile real-time twin).
 * Orders are strictly blocked outside regulated exchange hours.
 */

const VN_FIXED_HOLIDAYS_MMDD = new Set(["01-01", "04-30", "05-01", "09-02"]);

function getIctParts(dateObj = new Date()) {
  const ictMs = dateObj.getTime() + 7 * 3600 * 1000;
  const ict = new Date(ictMs);
  const wd = ict.getUTCDay(); // 0=Sun..6=Sat
  const hh = ict.getUTCHours();
  const mm = ict.getUTCMinutes();
  const mmdd = `${String(ict.getUTCMonth() + 1).padStart(2, "0")}-${String(ict.getUTCDate()).padStart(2, "0")}`;
  const vnTime = `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")} ICT`;
  return { wd, hhmm: hh * 60 + mm, mmdd, vnTime };
}

function getUtcParts(dateObj = new Date()) {
  return {
    wd: dateObj.getUTCDay(), // 0=Sun..6=Sat
    hhmm: dateObj.getUTCHours() * 60 + dateObj.getUTCMinutes(),
  };
}

export function checkMarketOpenJS(assetClass, nowDate = new Date()) {
  const ac = String(assetClass || "").toUpperCase();
  const ict = getIctParts(nowDate);
  const utc = getUtcParts(nowDate);

  if (ac === "CRYPTO") {
    return { asset_class: ac, is_open: true, session_name: "Mở 24/7 (Binance)", hours_rule: "24/7", next_open: "Đang mở", checked_at_ict: ict.vnTime };
  }

  if (ac === "VN_STOCK") {
    const isWeekend = ict.wd === 0 || ict.wd === 6;
    if (isWeekend) return { asset_class: ac, is_open: false, session_name: "Đóng cuối tuần (HOSE/HNX)", hours_rule: "T2–T6: 09:00–11:30 & 13:00–14:45", next_open: "T2 09:00 ICT", checked_at_ict: ict.vnTime };
    if (VN_FIXED_HOLIDAYS_MMDD.has(ict.mmdd)) return { asset_class: ac, is_open: false, session_name: "Nghỉ lễ VN", hours_rule: "T2–T6: 09:00–11:30 & 13:00–14:45", next_open: "Ngày LV tiếp 09:00 ICT", checked_at_ict: ict.vnTime };
    if (ict.hhmm >= 540 && ict.hhmm <= 690) return { asset_class: ac, is_open: true, session_name: ict.hhmm < 555 ? "HOSE/HNX ATO" : "HOSE/HNX Phiên sáng", hours_rule: "09:00–11:30 & 13:00–14:45", next_open: "Đang mở", checked_at_ict: ict.vnTime };
    if (ict.hhmm > 690 && ict.hhmm < 780) return { asset_class: ac, is_open: false, session_name: "Nghỉ trưa HOSE/HNX", hours_rule: "09:00–11:30 & 13:00–14:45", next_open: "13:00 ICT", checked_at_ict: ict.vnTime };
    if (ict.hhmm >= 780 && ict.hhmm <= 885) return { asset_class: ac, is_open: true, session_name: ict.hhmm >= 870 ? "HOSE/HNX ATC" : "HOSE/HNX Phiên chiều", hours_rule: "09:00–11:30 & 13:00–14:45", next_open: "Đang mở", checked_at_ict: ict.vnTime };
    const nxt = ict.hhmm < 540 ? "09:00 ICT hôm nay" : ict.wd === 5 ? "T2 09:00 ICT" : "09:00 ICT ngày mai";
    return { asset_class: ac, is_open: false, session_name: "Ngoài giờ HOSE/HNX", hours_rule: "09:00–11:30 & 13:00–14:45", next_open: nxt, checked_at_ict: ict.vnTime };
  }

  if (ac === "VN_DERIVATIVE") {
    const isWeekend = ict.wd === 0 || ict.wd === 6;
    if (isWeekend) return { asset_class: ac, is_open: false, session_name: "Đóng cuối tuần (VN30F)", hours_rule: "T2–T6: 08:45–11:30 & 13:00–14:45", next_open: "T2 08:45 ICT", checked_at_ict: ict.vnTime };
    if (VN_FIXED_HOLIDAYS_MMDD.has(ict.mmdd)) return { asset_class: ac, is_open: false, session_name: "Nghỉ lễ VN", hours_rule: "T2–T6: 08:45–11:30 & 13:00–14:45", next_open: "Ngày LV tiếp 08:45 ICT", checked_at_ict: ict.vnTime };
    if (ict.hhmm >= 525 && ict.hhmm <= 690) return { asset_class: ac, is_open: true, session_name: ict.hhmm < 540 ? "VN30F ATO" : "VN30F Phiên sáng", hours_rule: "08:45–11:30 & 13:00–14:45", next_open: "Đang mở", checked_at_ict: ict.vnTime };
    if (ict.hhmm > 690 && ict.hhmm < 780) return { asset_class: ac, is_open: false, session_name: "Nghỉ trưa VN30F", hours_rule: "08:45–11:30 & 13:00–14:45", next_open: "13:00 ICT", checked_at_ict: ict.vnTime };
    if (ict.hhmm >= 780 && ict.hhmm <= 885) return { asset_class: ac, is_open: true, session_name: ict.hhmm >= 870 ? "VN30F ATC" : "VN30F Phiên chiều", hours_rule: "08:45–11:30 & 13:00–14:45", next_open: "Đang mở", checked_at_ict: ict.vnTime };
    const nxt = ict.hhmm < 525 ? "08:45 ICT hôm nay" : ict.wd === 5 ? "T2 08:45 ICT" : "08:45 ICT ngày mai";
    return { asset_class: ac, is_open: false, session_name: "Ngoài giờ VN30F", hours_rule: "08:45–11:30 & 13:00–14:45", next_open: nxt, checked_at_ict: ict.vnTime };
  }

  if (ac === "FOREX") {
    const closed = utc.wd === 6 || (utc.wd === 5 && utc.hhmm >= 1320) || (utc.wd === 0 && utc.hhmm < 1320);
    return { asset_class: ac, is_open: !closed, session_name: closed ? "Đóng cuối tuần Forex" : "Forex 24/5 (Mở)", hours_rule: "T2 05:00 – T7 05:00 ICT", next_open: closed ? "T2 05:00 ICT" : "Đang mở", checked_at_ict: ict.vnTime };
  }

  if (ac === "COMMODITY") {
    const wkClosed = utc.wd === 6 || (utc.wd === 5 && utc.hhmm >= 1320) || (utc.wd === 0 && utc.hhmm < 1380);
    const brk = !wkClosed && utc.hhmm >= 1320 && utc.hhmm < 1380;
    const open = !wkClosed && !brk;
    return {
      asset_class: ac,
      is_open: open,
      session_name: wkClosed ? "Đóng cuối tuần COMEX" : brk ? "Bảo trì CME (05–06h)" : "COMEX/NYMEX (Mở)",
      hours_rule: "T2 06:00 – T7 05:00 ICT",
      next_open: wkClosed ? "T2 06:00 ICT" : brk ? "06:00 ICT" : "Đang mở",
      checked_at_ict: ict.vnTime,
    };
  }

  return { asset_class: ac, is_open: false, session_name: "Ngoài giờ", hours_rule: "", next_open: "Chờ mở cửa", checked_at_ict: ict.vnTime };
}

export function getAllMarketStatusesJS(nowDate = new Date()) {
  return {
    VN_STOCK: checkMarketOpenJS("VN_STOCK", nowDate),
    VN_DERIVATIVE: checkMarketOpenJS("VN_DERIVATIVE", nowDate),
    FOREX: checkMarketOpenJS("FOREX", nowDate),
    COMMODITY: checkMarketOpenJS("COMMODITY", nowDate),
    CRYPTO: checkMarketOpenJS("CRYPTO", nowDate),
  };
}
