/**
 * Pure JavaScript 6-Method Quantitative Ensemble + Cross-Validation Engine
 * + Macro/Geopolitical Filter Gate + Structural ATR Entry/Exit Optimization
 */

import {
  DEFAULT_CAPITAL_VND,
  GLOBAL_MULTI_ASSET_UNIVERSE,
  MARKET_SPECS,
  USD_VND_RATE,
  VN_SECTOR_WATCHLIST,
  fetchOhlcvWeb,
  inferInstrument,
  pruneMemoryCache,
} from "./market_data.js";
import { checkMarketOpenJS, getAllMarketStatusesJS } from "./market_hours.js";

function emaArray(values, span) {
  const k = 2 / (span + 1);
  const out = new Array(values.length);
  out[0] = values[0];
  for (let i = 1; i < values.length; i++) {
    out[i] = values[i] * k + out[i - 1] * (1 - k);
  }
  return out;
}

function wilderArray(values, period) {
  const alpha = 1 / period;
  const out = new Array(values.length);
  out[0] = values[0];
  for (let i = 1; i < values.length; i++) {
    out[i] = values[i] * alpha + out[i - 1] * (1 - alpha);
  }
  return out;
}

function smaArray(values, window) {
  const out = new Array(values.length);
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= window) sum -= values[i - window];
    out[i] = sum / Math.min(i + 1, window);
  }
  return out;
}

export function computeIndicatorsJS(rows) {
  const n = rows.length;
  const close = rows.map((r) => r.close);
  const high = rows.map((r) => r.high);
  const low = rows.map((r) => r.low);
  const vol = rows.map((r) => r.volume);

  const ema20 = emaArray(close, 20);
  const ema50 = emaArray(close, 50);
  const ema200 = emaArray(close, 200);
  const ema12 = emaArray(close, 12);
  const ema26 = emaArray(close, 26);
  const macd = ema12.map((v, i) => v - ema26[i]);
  const macdSig = emaArray(macd, 9);
  const macdHist = macd.map((v, i) => v - macdSig[i]);

  // RSI(14) Wilder
  const rsi = new Array(n).fill(50);
  let avgG = 0, avgL = 0;
  for (let i = 1; i < n; i++) {
    const diff = close[i] - close[i - 1];
    const g = diff > 0 ? diff : 0;
    const l = diff < 0 ? -diff : 0;
    if (i <= 14) {
      avgG += g / 14;
      avgL += l / 14;
      if (i === 14) rsi[i] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    } else {
      avgG = (avgG * 13 + g) / 14;
      avgL = (avgL * 13 + l) / 14;
      rsi[i] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    }
  }

  // StochRSI(14, 3, 3)
  const stochRaw = new Array(n).fill(50);
  for (let i = 4; i < n; i++) {
    const s = rsi.slice(Math.max(0, i - 13), i + 1);
    const mn = Math.min(...s), mx = Math.max(...s);
    stochRaw[i] = mx - mn > 1e-9 ? ((rsi[i] - mn) / (mx - mn)) * 100 : 50;
  }
  const stochK = smaArray(stochRaw, 3);
  const stochD = smaArray(stochK, 3);

  // Bollinger Bands (20, 2) + Z-score
  const bbMid = smaArray(close, 20);
  const bbUpper = new Array(n).fill(0);
  const bbLower = new Array(n).fill(0);
  const bbZ = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    const start = Math.max(0, i - 19);
    const slice = close.slice(start, i + 1);
    const mean = bbMid[i];
    const variance = slice.reduce((acc, v) => acc + (v - mean) ** 2, 0) / Math.max(1, slice.length - 1);
    const std = Math.sqrt(variance);
    bbUpper[i] = mean + 2 * std;
    bbLower[i] = mean - 2 * std;
    bbZ[i] = i >= 4 && std > 1e-9 ? (close[i] - mean) / std : 0;
  }

  // TR, ATR(14), ATR(10), ADX(14)
  const tr = new Array(n).fill(0);
  const pDM = new Array(n).fill(0);
  const mDM = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    if (i === 0) tr[i] = high[i] - low[i];
    else {
      tr[i] = Math.max(high[i] - low[i], Math.abs(high[i] - close[i - 1]), Math.abs(low[i] - close[i - 1]));
      const up = high[i] - high[i - 1];
      const down = low[i - 1] - low[i];
      pDM[i] = up > down && up > 0 ? up : 0;
      mDM[i] = down > up && down > 0 ? down : 0;
    }
  }
  const atr = wilderArray(tr, 14);
  const atr10 = wilderArray(tr, 10);
  const sPDM = wilderArray(pDM, 14);
  const sMDM = wilderArray(mDM, 14);
  const plusDI = sPDM.map((v, i) => (atr[i] > 0 ? (100 * v) / atr[i] : 20));
  const minusDI = sMDM.map((v, i) => (atr[i] > 0 ? (100 * v) / atr[i] : 20));
  const dx = plusDI.map((p, i) => (p + minusDI[i] > 0 ? (100 * Math.abs(p - minusDI[i])) / (p + minusDI[i]) : 0));
  const adx = wilderArray(dx, 14);

  // SuperTrend(10, 3.0)
  const fUpper = new Array(n);
  const fLower = new Array(n);
  const stDir = new Array(n).fill(1);
  for (let i = 0; i < n; i++) {
    const hl2 = (high[i] + low[i]) / 2;
    const ub = hl2 + 3 * atr10[i];
    const lb = hl2 - 3 * atr10[i];
    if (i === 0) {
      fUpper[i] = ub;
      fLower[i] = lb;
    } else {
      fUpper[i] = ub < fUpper[i - 1] || close[i - 1] > fUpper[i - 1] ? ub : fUpper[i - 1];
      fLower[i] = lb > fLower[i - 1] || close[i - 1] < fLower[i - 1] ? lb : fLower[i - 1];
      if (stDir[i - 1] === 1) stDir[i] = close[i] < fLower[i] ? -1 : 1;
      else stDir[i] = close[i] > fUpper[i] ? 1 : -1;
    }
  }

  // OBV & CMF(20)
  const obv = new Array(n).fill(0);
  const mfVol = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    if (i > 0) {
      const dir = close[i] > close[i - 1] ? 1 : close[i] < close[i - 1] ? -1 : 0;
      obv[i] = obv[i - 1] + dir * vol[i];
    }
    const span = high[i] - low[i];
    mfVol[i] = span > 1e-9 ? (((close[i] - low[i]) - (high[i] - close[i])) / span) * vol[i] : 0;
  }
  const obvEma = emaArray(obv, 20);
  const volSma = smaArray(vol, 20);

  return rows.map((r, i) => {
    const dStart = Math.max(0, i - 20);
    const dHigh = i > 0 ? Math.max(...high.slice(dStart, i)) : high[i];
    const dLow = i > 0 ? Math.min(...low.slice(dStart, i)) : low[i];

    const vStart = Math.max(0, i - 19);
    let tpVol = 0, vSum = 0, cmfSum = 0;
    for (let j = vStart; j <= i; j++) {
      tpVol += ((high[j] + low[j] + close[j]) / 3) * vol[j];
      vSum += vol[j];
      cmfSum += mfVol[j];
    }
    const vwap = vSum > 0 ? tpVol / vSum : close[i];
    const cmf = vSum > 0 ? Math.max(-1, Math.min(1, cmfSum / vSum)) : 0;
    const peak60 = Math.max(...close.slice(Math.max(0, i - 59), i + 1));

    const kcUp = ema20[i] + 1.5 * atr[i];
    const kcLo = ema20[i] - 1.5 * atr[i];
    const bbSqueeze = bbUpper[i] < kcUp && bbLower[i] > kcLo ? 1 : 0;

    // RSI Divergence proxy (no look-ahead)
    let bullDiv = 0, bearDiv = 0;
    if (i >= 16) {
      const recL = Math.min(...close.slice(i - 4, i + 1));
      const priL = Math.min(...close.slice(i - 16, i - 4));
      const recRL = Math.min(...rsi.slice(i - 4, i + 1));
      const priRL = Math.min(...rsi.slice(i - 16, i - 4));
      if (recL < priL * 0.995 && recRL > priRL + 2.5) bullDiv = 1;

      const recH = Math.max(...close.slice(i - 4, i + 1));
      const priH = Math.max(...close.slice(i - 16, i - 4));
      const recRH = Math.max(...rsi.slice(i - 4, i + 1));
      const priRH = Math.max(...rsi.slice(i - 16, i - 4));
      if (recH > priH * 1.005 && recRH < priRH - 2.5) bearDiv = 1;
    }

    return {
      ...r,
      ema_20: ema20[i],
      ema_50: ema50[i],
      ema_200: ema200[i],
      rsi_14: rsi[i],
      stoch_rsi_k: stochK[i],
      stoch_rsi_d: stochD[i],
      macd: macd[i],
      macd_signal: macdSig[i],
      macd_hist: macdHist[i],
      bb_zscore: bbZ[i],
      bb_squeeze: bbSqueeze,
      atr_14: Math.max(atr[i], close[i] * 0.005),
      atr_pct: close[i] > 0 ? atr[i] / close[i] : 0.015,
      supertrend_dir: stDir[i],
      adx_14: adx[i],
      plus_di: plusDI[i],
      minus_di: minusDI[i],
      donchian_high_20: dHigh,
      donchian_low_20: dLow,
      support_20: dLow,
      resistance_20: dHigh,
      obv: obv[i],
      obv_ema_20: obvEma[i],
      cmf_20: cmf,
      vol_ratio: volSma[i] > 0 ? vol[i] / volSma[i] : 1,
      vwap_20: vwap,
      rsi_bull_div: bullDiv,
      rsi_bear_div: bearDiv,
      drawdown_60d: peak60 > 0 ? (close[i] - peak60) / peak60 : 0,
    };
  });
}

function roundTick(price, tick) {
  if (tick <= 0) return price;
  const dec = tick < 0.01 ? 4 : tick < 1 ? 2 : 0;
  return Number((Math.round(price / tick) * tick).toFixed(dec));
}

function roundLot(qty, lot) {
  if (lot <= 0 || qty <= 0) return 0;
  const units = Math.floor(qty / lot);
  return Number((units * lot).toFixed(lot < 1 ? 4 : 0));
}

export function detectRegimeJS(ind, idx) {
  const row = ind[idx];
  const win = ind.slice(Math.max(0, idx - 59), idx + 1).map((x) => x.atr_pct).sort((a, b) => a - b);
  const atrMed = win.length ? win[Math.floor(win.length / 2)] : row.atr_pct;

  if (row.drawdown_60d <= -0.15 && row.atr_pct > Math.max(atrMed * 1.65, 0.028) && row.close < row.ema_200) {
    return "CRISIS_SHOCK";
  }
  if (row.atr_pct > atrMed * 1.55) return "HIGH_VOLATILITY";
  if (row.close > row.ema_50 && row.ema_50 >= row.ema_200 * 0.985 && row.adx_14 >= 20) return "BULL_TREND";
  return "SIDEWAYS_RANGE";
}

export function evaluateSignalJS(inst, ind, capitalVnd = DEFAULT_CAPITAL_VND, idx = ind.length - 1, winRatePrior = 0.54, macroContext = null) {
  const i = Math.max(1, Math.min(idx, ind.length - 1));
  const row = ind[i];
  const prev = ind[i - 1];
  const spec = MARKET_SPECS[inst.asset_class];
  const price = row.close;
  const atr = Math.max(row.atr_14, price * 0.005);
  const regime = detectRegimeJS(ind, i);

  // Pillar 1: Trend + SuperTrend
  let sTrend = 0; const rTrend = [];
  if (row.close > row.ema_20 && row.ema_20 > row.ema_50) { sTrend += 24; rTrend.push("EMA20 > EMA50 xác nhận xu hướng tăng"); }
  else if (row.close < row.ema_20 && row.ema_20 < row.ema_50) { sTrend -= 24; rTrend.push("EMA20 < EMA50 xác nhận xu hướng giảm"); }
  sTrend += row.close > row.ema_200 ? 14 : -14;
  if (row.supertrend_dir === 1) { sTrend += 18; rTrend.push("SuperTrend xác nhận cấu trúc tăng"); }
  else { sTrend -= 18; rTrend.push("SuperTrend cảnh báo xu hướng giảm"); }
  if (row.adx_14 >= 22) {
    if (row.plus_di > row.minus_di) { sTrend += 22; rTrend.push(`ADX=${row.adx_14.toFixed(1)} (+DI > -DI) xu hướng mạnh`); }
    else { sTrend -= 22; rTrend.push(`ADX=${row.adx_14.toFixed(1)} (-DI > +DI) áp lực giảm`); }
  }
  if (row.close > row.donchian_high_20) { sTrend += 22; rTrend.push("Turtle Breakout vượt đỉnh Donchian 20"); }
  else if (row.close < row.donchian_low_20) { sTrend -= 22; rTrend.push("Turtle Breakdown thủng đáy Donchian 20"); }
  sTrend = Math.max(-100, Math.min(100, sTrend));

  // Pillar 2: Mean Reversion + StochRSI
  let sMean = 0; const rMean = [];
  if (row.rsi_14 <= 32) { sMean += row.rsi_14 > prev.rsi_14 ? 50 : 36; rMean.push(`RSI(14)=${row.rsi_14.toFixed(1)} quá bán`); }
  else if (row.rsi_14 >= 72) { sMean -= row.rsi_14 < prev.rsi_14 ? 50 : 36; rMean.push(`RSI(14)=${row.rsi_14.toFixed(1)} quá mua`); }
  else if (row.rsi_14 >= 45 && row.rsi_14 <= 63 && row.rsi_14 >= prev.rsi_14) sMean += 14;
  if (row.stoch_rsi_k < 25 && row.stoch_rsi_k > row.stoch_rsi_d) { sMean += 18; rMean.push(`StochRSI cắt lên (${row.stoch_rsi_k.toFixed(0)})`); }
  else if (row.stoch_rsi_k > 80 && row.stoch_rsi_k < row.stoch_rsi_d) { sMean -= 18; rMean.push(`StochRSI cắt xuống (${row.stoch_rsi_k.toFixed(0)})`); }
  if (row.bb_zscore <= -1.6) { sMean += 24; rMean.push(`Bollinger Z=${row.bb_zscore.toFixed(2)} (-2σ)`); }
  else if (row.bb_zscore >= 1.9) { sMean -= 24; rMean.push(`Bollinger Z=${row.bb_zscore.toFixed(2)} (+2σ)`); }
  const vwapDev = (row.close - row.vwap_20) / Math.max(row.vwap_20, 1e-9);
  if (vwapDev >= -0.04 && vwapDev <= -0.005) sMean += 12;
  else if (vwapDev >= 0.065) sMean -= 12;
  sMean = Math.max(-100, Math.min(100, sMean));

  // Pillar 3: Momentum + OBV + CMF(20)
  let sMom = 0; const rMom = [];
  if (row.macd > row.macd_signal && row.macd_hist > prev.macd_hist) { sMom += 30; rMom.push("MACD cắt lên & Histogram dương"); }
  else if (row.macd < row.macd_signal && row.macd_hist < prev.macd_hist) { sMom -= 30; rMom.push("MACD cắt xuống & Histogram âm"); }
  else sMom += row.macd_hist > 0 ? 12 : -12;
  if (row.obv > row.obv_ema_20) { sMom += 18; rMom.push("OBV > EMA20 (tích lũy)"); } else sMom -= 16;
  if (row.cmf_20 >= 0.1) { sMom += 22; rMom.push(`CMF=+${row.cmf_20.toFixed(2)} (tiền lớn vào)`); }
  else if (row.cmf_20 <= -0.1) { sMom -= 22; rMom.push(`CMF=${row.cmf_20.toFixed(2)} (phân phối ròng)`); }
  if (row.vol_ratio >= 1.35) {
    if (row.close >= prev.close) { sMom += 24; rMom.push(`Thanh khoản bùng nổ ${row.vol_ratio.toFixed(2)}x`); }
    else { sMom -= 24; rMom.push(`Áp lực bán lớn ${row.vol_ratio.toFixed(2)}x`); }
  }
  sMom = Math.max(-100, Math.min(100, sMom));

  // Pillar 4: Structural Timing (Divergence + Squeeze + S/R)
  let sStruct = 0; const rStruct = [];
  if (row.rsi_bull_div) { sStruct += 45; rStruct.push("Phân kỳ dương RSI (tạo đáy)"); }
  if (row.rsi_bear_div) { sStruct -= 45; rStruct.push("Phân kỳ âm RSI (cảnh báo đỉnh)"); }
  const rngSpan = Math.max(row.resistance_20 - row.support_20, row.close * 0.01);
  const posInRng = (row.close - row.support_20) / rngSpan;
  if (posInRng <= 0.25) { sStruct += 25; rStruct.push("Sát vùng hỗ trợ 20 phiên"); }
  else if (posInRng >= 0.92) { sStruct -= 18; rStruct.push("Sát vùng kháng cự 20 phiên"); }
  if (row.bb_squeeze) {
    rStruct.push("Volatility Squeeze (chờ bứt phá)");
    sStruct += row.close > row.ema_20 ? 20 : -12;
  }
  sStruct = Math.max(-100, Math.min(100, sStruct));

  // Pillar 5: Value & Quality
  let sVal = 10; const rVal = [];
  if (inst.asset_class === "VN_STOCK" && inst.pe_ratio > 0) {
    sVal = 0;
    if (inst.pe_ratio <= 10) { sVal += 35; rVal.push(`P/E=${inst.pe_ratio}x hấp dẫn`); }
    else if (inst.pe_ratio <= 16) sVal += 20;
    else if (inst.pe_ratio >= 28) sVal -= 15;
    if (inst.pb_ratio > 0 && inst.pb_ratio <= 1.5) { sVal += 25; rVal.push(`P/B=${inst.pb_ratio}x an toàn`); }
    else if (inst.pb_ratio <= 2.5) sVal += 12;
    if (inst.roe_pct >= 20) { sVal += 30; rVal.push(`ROE=${inst.roe_pct}% vượt trội`); }
    else if (inst.roe_pct >= 14) sVal += 18;
    if (inst.dividend_yield_pct >= 4) sVal += 10;
  }

  const isEquity = inst.asset_class === "VN_STOCK";
  let w = { t: 0.28, m: 0.25, mr: 0.12, st: 0.17, v: 0.18 };
  if (isEquity) {
    if (regime === "SIDEWAYS_RANGE") w = { t: 0.12, m: 0.18, mr: 0.30, st: 0.20, v: 0.20 };
    else if (regime !== "BULL_TREND") w = { t: 0.24, m: 0.22, mr: 0.18, st: 0.18, v: 0.18 };
  } else {
    if (regime === "BULL_TREND") w = { t: 0.36, m: 0.28, mr: 0.16, st: 0.20, v: 0 };
    else if (regime === "SIDEWAYS_RANGE") w = { t: 0.16, m: 0.20, mr: 0.40, st: 0.24, v: 0 };
    else w = { t: 0.32, m: 0.28, mr: 0.20, st: 0.20, v: 0 };
  }

  let composite = w.t * sTrend + w.m * sMom + w.mr * sMean + w.st * sStruct + w.v * sVal;
  const macroRegime = macroContext?.macro_regime || "NEUTRAL_CAUTIOUS";
  let riskMult = Number(macroContext?.risk_multiplier ?? 1.0);
  const rCrisis = [];

  if (regime === "CRISIS_SHOCK") {
    riskMult = Math.min(riskMult, 0.4);
    if (isEquity) { composite = Math.min(composite, -15); rCrisis.push("CẢNH BÁO KHỦNG HOẢNG: Khóa mua mới cổ phiếu"); }
    else if (inst.symbol === "XAUUSD") { composite += 20; rCrisis.push("TRÚ ẨN: Ưu tiên Vàng (XAUUSD)"); }
  } else if (regime === "HIGH_VOLATILITY") {
    riskMult = Math.min(riskMult, 0.65);
    rCrisis.push("Biến động cao: Giảm quy mô vị thế");
  }
  if (macroRegime === "CRISIS_ALERT" && inst.symbol === "XAUUSD") {
    composite += 15; rCrisis.push("Vĩ mô CRISIS_ALERT: Ưu tiên Vàng");
  }
  composite = Math.max(-100, Math.min(100, composite));

  const subScores = {
    trend_turtle: Number(sTrend.toFixed(1)),
    mean_reversion: Number(sMean.toFixed(1)),
    momentum_flow: Number(sMom.toFixed(1)),
    structure_timing: Number(sStruct.toFixed(1)),
    value_quality: Number(sVal.toFixed(1)),
  };

  // Cross-validation across independent pillars
  const keys = isEquity
    ? ["trend_turtle", "mean_reversion", "momentum_flow", "structure_timing", "value_quality"]
    : ["trend_turtle", "mean_reversion", "momentum_flow", "structure_timing"];
  const totalPillars = keys.length;
  const bullVotes = keys.filter((k) => subScores[k] >= 12).length;
  const bearVotes = keys.filter((k) => subScores[k] <= -12).length;
  const bullHard = keys.filter((k) => subScores[k] <= -42).length;
  const bearHard = keys.filter((k) => subScores[k] >= 42).length;

  const vetoFlags = [];
  let agreeCount = bullVotes;
  if (bullVotes >= bearVotes) {
    if (row.rsi_14 >= 78 && row.bb_zscore >= 2.2) vetoFlags.push("Quá mua cực đại (RSI>78 & Z>+2.2σ)");
    if (row.rsi_bear_div && row.cmf_20 < -0.05) vetoFlags.push("Phân kỳ âm RSI kèm CMF rút ròng");
    if (bullHard >= 2) vetoFlags.push("Xung đột mạnh giữa >= 2 phương pháp");
    if (macroRegime === "CRISIS_ALERT" && isEquity) vetoFlags.push("Báo động Vĩ mô CRISIS_ALERT khóa mua cổ phiếu");
  } else {
    agreeCount = bearVotes;
    if (row.rsi_14 <= 22 && row.bb_zscore <= -2.2) vetoFlags.push("Quá bán cực đại (RSI<22 & Z<-2.2σ)");
    if (row.rsi_bull_div && row.cmf_20 > 0.05) vetoFlags.push("Phân kỳ dương RSI kèm tiền vào");
    if (bearHard >= 2) vetoFlags.push("Xung đột mạnh giữa >= 2 phương pháp");
  }

  let minAgree = ["RISK_ON_EXPANSION", "NEUTRAL_CAUTIOUS"].includes(macroRegime) ? 3 : 4;
  minAgree = Math.min(minAgree, totalPillars);

  let rawAction = "HOLD", rawDir = "FLAT";
  if (composite >= 40) { rawAction = "STRONG_BUY"; rawDir = "LONG"; }
  else if (composite >= 20) { rawAction = "BUY"; rawDir = "LONG"; }
  else if (composite <= -40) { rawAction = "STRONG_SELL"; rawDir = spec.allow_short ? "SHORT" : "FLAT"; }
  else if (composite <= -20) { rawAction = "SELL"; rawDir = spec.allow_short ? "SHORT" : "FLAT"; }

  let action = rawAction, direction = rawDir, consensusStatus = "WATCHLIST";
  if (regime === "CRISIS_SHOCK" && isEquity) {
    action = "HOLD"; direction = "FLAT"; consensusStatus = "BLOCKED_MACRO";
  } else if (macroRegime === "CRISIS_ALERT" && isEquity && rawDir === "LONG") {
    action = "HOLD"; direction = "FLAT"; consensusStatus = "BLOCKED_MACRO";
  } else if (rawDir !== "FLAT") {
    if (vetoFlags.length) {
      action = "HOLD"; direction = "FLAT"; consensusStatus = "VETOED_CONFLICT";
      rCrisis.unshift("RÀ SOÁT CHÉO TỪ CHỐI: " + vetoFlags[0]);
    } else if (agreeCount < minAgree) {
      action = "HOLD"; direction = "FLAT"; consensusStatus = "VETOED_CONFLICT";
      vetoFlags.push(`Chưa đủ đồng thuận (${agreeCount}/${totalPillars}, cần >= ${minAgree})`);
      rCrisis.unshift(`CHỜ ĐỒNG THUẬN (${agreeCount}/${totalPillars} phương pháp)`);
    } else {
      consensusStatus = "VERIFIED_ENTRY";
    }
  }

  let confidence = Number(Math.min(98, Math.abs(composite) * 0.95 + (agreeCount / totalPillars) * 28).toFixed(1));
  if (["VETOED_CONFLICT", "BLOCKED_MACRO"].includes(consensusStatus)) confidence = Math.min(confidence, 42);

  // Structural + ATR hybrid SL/TP & entry zone
  const atrMult = ["VN_DERIVATIVE", "FOREX"].includes(inst.asset_class) ? 1.75 : 2.0;
  const riskDist = atr * atrMult;
  const entry = roundTick(price, spec.tick_size);
  const entryLow = roundTick(Math.max(spec.tick_size, price - 0.35 * atr), spec.tick_size);
  const entryHigh = roundTick(price + 0.25 * atr, spec.tick_size);

  let stopLoss, tp1, tp2;
  if (direction === "SHORT") {
    const sSL = Math.max(entry + riskDist * 0.85, Math.min(row.resistance_20 + 0.25 * atr, entry + riskDist * 1.35));
    stopLoss = roundTick(sSL, spec.tick_size);
    const actR = Math.max(Math.abs(stopLoss - entry), atr * 0.8);
    tp1 = roundTick(Math.max(spec.tick_size, entry - actR * 2.0), spec.tick_size);
    tp2 = roundTick(Math.max(spec.tick_size, entry - actR * 3.2), spec.tick_size);
  } else {
    const sSL = Math.min(entry - riskDist * 0.85, Math.max(row.support_20 - 0.25 * atr, entry - riskDist * 1.35));
    stopLoss = roundTick(Math.max(spec.tick_size, sSL), spec.tick_size);
    const actR = Math.max(Math.abs(entry - stopLoss), atr * 0.8);
    tp1 = roundTick(entry + actR * 2.0, spec.tick_size);
    tp2 = roundTick(entry + actR * 3.2, spec.tick_size);
  }

  const rr = Number((Math.abs(tp1 - entry) / Math.max(Math.abs(entry - stopLoss), 1e-9)).toFixed(2));
  const bPayoff = Math.max(rr, 2.0);
  const kelly = Math.max(0, (winRatePrior * bPayoff - (1 - winRatePrior)) / bPayoff);
  const riskPct = Math.max(0.0075, Math.min(0.02, kelly * 0.12)) * riskMult;
  const fx = spec.quote_currency === "USD" ? USD_VND_RATE : 1;
  const riskPerUnit = Math.max(Math.abs(entry - stopLoss) * spec.contract_multiplier * fx, 1);
  const marginPerUnit = Math.max(entry * spec.contract_multiplier * spec.initial_margin_pct * fx, 1);

  let qty = roundLot(Math.min((capitalVnd * riskPct) / riskPerUnit, (capitalVnd * 0.9) / marginPerUnit), spec.lot_size);
  if (qty === 0 && direction !== "FLAT" && marginPerUnit * spec.lot_size <= capitalVnd * 0.95) qty = spec.lot_size;

  const notional = Math.round(qty * entry * spec.contract_multiplier * fx);
  const marginReq = Math.round(notional * spec.initial_margin_pct);

  return {
    symbol: inst.symbol,
    asset_class: inst.asset_class,
    date: row.date,
    price: entry,
    regime,
    action,
    direction,
    confidence,
    composite_score: Number(composite.toFixed(2)),
    sub_scores: subScores,
    entry_price: entry,
    entry_zone_low: entryLow,
    entry_zone_high: entryHigh,
    stop_loss: stopLoss,
    take_profit_1: tp1,
    take_profit_2: tp2,
    risk_reward: rr,
    suggested_qty: qty,
    notional_vnd: notional,
    margin_required_vnd: marginReq,
    agreement_count: agreeCount,
    total_pillars: totalPillars,
    consensus_status: consensusStatus,
    veto_flags: vetoFlags,
    reasons: [...rCrisis, ...rTrend, ...rStruct, ...rMom, ...rMean, ...rVal].slice(0, 6),
  };
}

export function calcFeesTaxJS(assetClass, qty, price, isExit) {
  const spec = MARKET_SPECS[assetClass];
  const fx = spec.quote_currency === "USD" ? USD_VND_RATE : 1;
  const notional = qty * price * spec.contract_multiplier * fx;
  if (assetClass === "VN_DERIVATIVE") {
    const fee = Math.round(qty * spec.fixed_fee_per_unit_vnd);
    const tax = isExit ? Math.round(spec.sell_tax_rate * ((notional * spec.initial_margin_pct) / 2)) : 0;
    return [fee, tax];
  }
  const fee = Math.round(notional * (isExit ? spec.sell_fee_rate : spec.buy_fee_rate));
  const tax = isExit ? Math.round(notional * spec.sell_tax_rate) : 0;
  return [fee, tax];
}

export function calcPnlVndJS(assetClass, direction, entry, exit, qty) {
  const spec = MARKET_SPECS[assetClass];
  const fx = spec.quote_currency === "USD" ? USD_VND_RATE : 1;
  const diff = direction === "LONG" ? exit - entry : entry - exit;
  return Math.round(diff * qty * spec.contract_multiplier * fx);
}

export async function simulate100MVndJS(symbol, capitalVnd = DEFAULT_CAPITAL_VND, bars = 240, cloudCache = null) {
  const inst = inferInstrument(symbol);
  const spec = MARKET_SPECS[inst.asset_class];
  const macroCtx = cloudCache?.macro_intel || null;
  const { rows, source } = await fetchOhlcvWeb(inst.symbol, bars, cloudCache);
  const ind = computeIndicatorsJS(rows);

  let cash = Number(capitalVnd);
  let pos = null;
  const trades = [];
  const equityCurve = [];
  let wins = 0, losses = 0;
  const warmup = Math.min(55, Math.max(20, Math.floor(ind.length / 4)));

  for (let i = warmup; i < ind.length; i++) {
    const row = ind[i];
    const atr = Math.max(row.atr_14, row.close * 0.005);

    if (pos) {
      const canExit = i - pos.entry_bar >= (spec.settlement_days >= 2 ? 3 : 0);
      let exitPx = null, reason = "";

      if (pos.direction === "LONG") {
        const trail = roundTick(row.high - atr * 2, spec.tick_size);
        if (row.close > pos.entry_price + atr && trail > pos.stop_loss) pos.stop_loss = trail;
        if (canExit) {
          if (row.low <= pos.stop_loss) {
            exitPx = row.open < pos.stop_loss ? row.open : pos.stop_loss;
            reason = "Cắt lỗ / Trailing Stop (ATR)";
          } else if (row.high >= pos.take_profit_2) {
            exitPx = pos.take_profit_2;
            reason = "Đạt mục tiêu Chốt lời 2 (TP2)";
          } else if (row.high >= pos.take_profit_1 && !pos.tp1_hit) {
            const halfQty = spec.lot_size >= 1
              ? Math.floor((pos.qty * 0.5) / spec.lot_size) * spec.lot_size
              : Number((pos.qty * 0.5).toFixed(4));
            if (halfQty > 0 && halfQty < pos.qty) {
              const [fEx, tEx] = calcFeesTaxJS(inst.asset_class, halfQty, pos.take_profit_1, true);
              const gross = calcPnlVndJS(inst.asset_class, "LONG", pos.entry_price, pos.take_profit_1, halfQty);
              const net = gross - fEx - tEx;
              const mRel = pos.margin_used_vnd * (halfQty / pos.qty);
              cash += mRel + net;
              pos.qty -= halfQty;
              pos.margin_used_vnd -= mRel;
              pos.stop_loss = Math.max(pos.stop_loss, pos.entry_price);
              pos.tp1_hit = true;
              if (net > 0) wins++; else losses++;
              trades.push({
                direction: "LONG (50% TP1)", entry_date: pos.entry_date, entry_price: pos.entry_price,
                exit_date: row.date, exit_price: pos.take_profit_1, qty: halfQty,
                fees_tax_vnd: fEx + tEx, net_pnl_vnd: Math.round(net),
                reason: "Chốt lời 50% TP1 & dời SL hòa vốn",
              });
            }
          }
          if (exitPx === null) {
            const sNow = evaluateSignalJS(inst, ind, cash + pos.margin_used_vnd, i, 0.54, macroCtx);
            if (["SELL", "STRONG_SELL"].includes(sNow.action)) {
              exitPx = row.close;
              reason = `Đảo chiều (${sNow.action})`;
            }
          }
        }
      } else {
        const trail = roundTick(row.low + atr * 2, spec.tick_size);
        if (row.close < pos.entry_price - atr && trail < pos.stop_loss) pos.stop_loss = trail;
        if (row.high >= pos.stop_loss) {
          exitPx = row.open > pos.stop_loss ? row.open : pos.stop_loss;
          reason = "Cắt lỗ / Trailing Stop Short";
        } else if (row.low <= pos.take_profit_2) {
          exitPx = pos.take_profit_2;
          reason = "Đạt mục tiêu Chốt lời Short (TP2)";
        } else {
          const sNow = evaluateSignalJS(inst, ind, cash + pos.margin_used_vnd, i, 0.54, macroCtx);
          if (["BUY", "STRONG_BUY"].includes(sNow.action)) {
            exitPx = row.close;
            reason = `Đóng Short (${sNow.action})`;
          }
        }
      }

      if (exitPx !== null) {
        const [fEx, tEx] = calcFeesTaxJS(inst.asset_class, pos.qty, exitPx, true);
        const gross = calcPnlVndJS(inst.asset_class, pos.direction, pos.entry_price, exitPx, pos.qty);
        const net = gross - fEx - tEx - pos.entry_fee_vnd;
        cash += pos.margin_used_vnd + gross - fEx - tEx;
        if (net > 0) wins++; else losses++;
        trades.push({
          direction: pos.direction, entry_date: pos.entry_date, entry_price: pos.entry_price,
          exit_date: row.date, exit_price: roundTick(exitPx, spec.tick_size), qty: pos.qty,
          fees_tax_vnd: fEx + tEx + pos.entry_fee_vnd, net_pnl_vnd: Math.round(net), reason,
        });
        pos = null;
      }
    }

    if (!pos && i < ind.length - 1) {
      const wr = wins + losses >= 4 ? wins / (wins + losses) : 0.54;
      const sig = evaluateSignalJS(inst, ind, cash, i, wr, macroCtx);
      if (sig.consensus_status === "VERIFIED_ENTRY" && ["LONG", "SHORT"].includes(sig.direction) && sig.suggested_qty > 0 && sig.confidence >= 45) {
        const [fIn] = calcFeesTaxJS(inst.asset_class, sig.suggested_qty, sig.entry_price, false);
        if (sig.margin_required_vnd + fIn <= cash) {
          cash -= sig.margin_required_vnd + fIn;
          pos = {
            direction: sig.direction, entry_bar: i, entry_date: row.date, entry_price: sig.entry_price,
            qty: sig.suggested_qty, margin_used_vnd: sig.margin_required_vnd, entry_fee_vnd: fIn,
            stop_loss: sig.stop_loss, take_profit_1: sig.take_profit_1, take_profit_2: sig.take_profit_2, tp1_hit: false,
          };
        }
      }
    }

    const unrl = pos ? calcPnlVndJS(inst.asset_class, pos.direction, pos.entry_price, row.close, pos.qty) : 0;
    const lock = pos ? pos.margin_used_vnd : 0;
    equityCurve.push({ date: row.date, equity_vnd: Math.round(cash + lock + unrl) });
  }

  if (pos) {
    const last = ind[ind.length - 1];
    const [fEx, tEx] = calcFeesTaxJS(inst.asset_class, pos.qty, last.close, true);
    const gross = calcPnlVndJS(inst.asset_class, pos.direction, pos.entry_price, last.close, pos.qty);
    const net = gross - fEx - tEx - pos.entry_fee_vnd;
    cash += pos.margin_used_vnd + gross - fEx - tEx;
    trades.push({
      direction: pos.direction, entry_date: pos.entry_date, entry_price: pos.entry_price,
      exit_date: last.date, exit_price: last.close, qty: pos.qty,
      fees_tax_vnd: fEx + tEx + pos.entry_fee_vnd, net_pnl_vnd: Math.round(net),
      reason: "Tất toán mô phỏng cuối kỳ",
    });
    if (equityCurve.length) equityCurve[equityCurve.length - 1].equity_vnd = Math.round(cash);
  }

  const finalCap = Math.round(cash);
  const netProfit = finalCap - capitalVnd;
  const roi = Number(((netProfit / capitalVnd) * 100).toFixed(2));
  let peak = 0, maxDd = 0;
  for (const e of equityCurve) {
    if (e.equity_vnd > peak) peak = e.equity_vnd;
    if (peak > 0) maxDd = Math.max(maxDd, ((peak - e.equity_vnd) / peak) * 100);
  }
  const winCount = trades.filter((t) => t.net_pnl_vnd > 0).length;
  const winRate = trades.length ? Number(((winCount / trades.length) * 100).toFixed(1)) : 0;
  const gWin = trades.filter((t) => t.net_pnl_vnd > 0).reduce((a, b) => a + b.net_pnl_vnd, 0);
  const gLoss = Math.abs(trades.filter((t) => t.net_pnl_vnd < 0).reduce((a, b) => a + b.net_pnl_vnd, 0));
  const pf = gLoss > 0 ? Number((gWin / gLoss).toFixed(2)) : gWin > 0 ? 9.99 : 0;

  return {
    symbol: inst.symbol,
    name: inst.name,
    asset_class: inst.asset_class,
    initial_capital_vnd: capitalVnd,
    final_capital_vnd: finalCap,
    net_profit_vnd: netProfit,
    roi_pct: roi,
    total_trades: trades.length,
    win_rate_pct: winRate,
    profit_factor: pf,
    max_drawdown_pct: Number(maxDd.toFixed(2)),
    data_source: source,
    current_signal: evaluateSignalJS(inst, ind, capitalVnd, ind.length - 1, 0.54, macroCtx),
    equity_curve: equityCurve.slice(-100),
    trades,
  };
}

export async function runBrowserAutoScanJS(existingPositions = [], cloudCache = null, minConfidence = 55, nowDate = new Date()) {
  const universe = [...VN_SECTOR_WATCHLIST, ...GLOBAL_MULTI_ASSET_UNIVERSE];
  const macroCtx = cloudCache?.macro_intel || null;
  const openMap = new Map(existingPositions.filter((p) => p.status === "OPEN").map((p) => [p.symbol, { ...p }]));
  const marketStatuses = getAllMarketStatusesJS(nowDate);
  const scanResults = [];
  const newOrders = [];
  let blockedOutOfHours = 0;

  for (const inst of universe) {
    const { rows, source } = await fetchOhlcvWeb(inst.symbol, 200, cloudCache);
    const ind = computeIndicatorsJS(rows);
    const sig = evaluateSignalJS(inst, ind, DEFAULT_CAPITAL_VND, ind.length - 1, 0.54, macroCtx);
    const mStat = marketStatuses[inst.asset_class] || checkMarketOpenJS(inst.asset_class, nowDate);
    const isMarketOpen = Boolean(mStat.is_open);

    scanResults.push({
      symbol: inst.symbol,
      name: inst.name,
      asset_class: inst.asset_class,
      sector: inst.sector,
      category: inst.category,
      exchange: inst.exchange,
      price: sig.price,
      regime: sig.regime,
      action: sig.action,
      direction: sig.direction,
      confidence: sig.confidence,
      composite_score: sig.composite_score,
      entry_price: sig.entry_price,
      entry_zone_low: sig.entry_zone_low,
      entry_zone_high: sig.entry_zone_high,
      stop_loss: sig.stop_loss,
      take_profit_1: sig.take_profit_1,
      risk_reward: sig.risk_reward,
      agreement_count: sig.agreement_count,
      total_pillars: sig.total_pillars,
      consensus_status: sig.consensus_status,
      veto_flags: sig.veto_flags,
      sub_scores: sig.sub_scores,
      reasons: sig.reasons,
      data_source: source,
      market_open: isMarketOpen,
      market_session: mStat.session_name,
      next_open: mStat.next_open,
    });

    if (openMap.has(inst.symbol)) {
      const pos = openMap.get(inst.symbol);
      const unrl = calcPnlVndJS(inst.asset_class, pos.direction, pos.entry_price, sig.price, pos.qty);
      if (!isMarketOpen) {
        pos.current_price = sig.price;
        pos.unrealized_pnl_vnd = Math.round(unrl);
        openMap.set(inst.symbol, pos);
        blockedOutOfHours++;
        continue;
      }
      let closeReason = "";
      if (pos.direction === "LONG") {
        if (sig.price <= pos.stop_loss) closeReason = "Tự động cắt lỗ Stop Loss";
        else if (sig.price >= pos.take_profit_1) closeReason = "Tự động chốt lời TP1";
        else if (["SELL", "STRONG_SELL"].includes(sig.action)) closeReason = `Đảo chiều (${sig.action})`;
      } else {
        if (sig.price >= pos.stop_loss) closeReason = "Tự động cắt lỗ Short";
        else if (sig.price <= pos.take_profit_1) closeReason = "Tự động chốt lời Short";
        else if (["BUY", "STRONG_BUY"].includes(sig.action)) closeReason = `Đóng Short (${sig.action})`;
      }
      if (closeReason) {
        const [fEx, tEx] = calcFeesTaxJS(inst.asset_class, pos.qty, sig.price, true);
        const net = unrl - fEx - tEx;
        pos.status = "CLOSED";
        pos.current_price = sig.price;
        pos.unrealized_pnl_vnd = Math.round(net);
        pos.rationale = closeReason;
        newOrders.push({
          created_at: new Date().toISOString().replace("T", " ").slice(0, 19),
          symbol: inst.symbol, asset_class: inst.asset_class,
          side: pos.direction === "LONG" ? "SELL" : "COVER", order_type: "AUTO_EXIT",
          qty: pos.qty, price: sig.price, fee_vnd: fEx, tax_vnd: tEx,
          pnl_vnd: Math.round(net), data_source: source, rationale: closeReason,
        });
      } else {
        pos.current_price = sig.price;
        pos.unrealized_pnl_vnd = Math.round(unrl);
      }
      openMap.set(inst.symbol, pos);
    } else if (
      [...openMap.values()].filter((x) => x.status === "OPEN").length < 12 &&
      sig.consensus_status === "VERIFIED_ENTRY" &&
      ["LONG", "SHORT"].includes(sig.direction) &&
      sig.confidence >= minConfidence &&
      sig.risk_reward >= 1.8 &&
      sig.suggested_qty > 0
    ) {
      if (!isMarketOpen) {
        blockedOutOfHours++;
        continue;
      }
      const [fIn] = calcFeesTaxJS(inst.asset_class, sig.suggested_qty, sig.entry_price, false);
      const rationale = `[Đồng thuận ${sig.agreement_count}/${sig.total_pillars}] ` + sig.reasons.slice(0, 3).join(" | ");
      openMap.set(inst.symbol, {
        symbol: inst.symbol, asset_class: inst.asset_class, direction: sig.direction,
        entry_date: sig.date, entry_price: sig.entry_price, qty: sig.suggested_qty,
        stop_loss: sig.stop_loss, take_profit_1: sig.take_profit_1, current_price: sig.price,
        unrealized_pnl_vnd: -fIn, status: "OPEN", confidence: sig.confidence, rationale,
      });
      newOrders.push({
        created_at: new Date().toISOString().replace("T", " ").slice(0, 19),
        symbol: inst.symbol, asset_class: inst.asset_class,
        side: sig.direction === "LONG" ? "BUY" : "SHORT", order_type: "AUTO_ENTRY",
        qty: sig.suggested_qty, price: sig.entry_price, fee_vnd: fIn, tax_vnd: 0,
        pnl_vnd: -fIn, data_source: source, rationale,
      });
    }
  }

  pruneMemoryCache();
  return {
    scanned_at: new Date().toISOString().replace("T", " ").slice(0, 19),
    market_statuses: marketStatuses,
    blocked_out_of_hours_count: blockedOutOfHours,
    scan_results: scanResults.sort((a, b) => b.confidence - a.confidence),
    positions: [...openMap.values()],
    new_orders: newOrders,
  };
}
