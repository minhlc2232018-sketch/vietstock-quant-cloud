/**
 * Multi-Asset Universe, Historical Crisis Knowledge Base,
 * and Browser-Native Market Data Provider (GitHub Cloud + Binance Live + Calibrated Fallback)
 */

export const USD_VND_RATE = 25450;
export const DEFAULT_CAPITAL_VND = 100_000_000;

export const MARKET_SPECS = {
  VN_STOCK: {
    asset_class: "VN_STOCK",
    display_name: "Chứng khoán cơ sở Việt Nam (HOSE/HNX)",
    quote_currency: "VND",
    lot_size: 100,
    tick_size: 50,
    contract_multiplier: 1,
    initial_margin_pct: 1.0,
    buy_fee_rate: 0.0015,
    sell_fee_rate: 0.0015,
    sell_tax_rate: 0.001,
    fixed_fee_per_unit_vnd: 0,
    settlement_days: 2.5,
    allow_short: false,
    daily_limit_pct: 0.07,
  },
  VN_DERIVATIVE: {
    asset_class: "VN_DERIVATIVE",
    display_name: "Chứng khoán phái sinh (VN30F)",
    quote_currency: "POINT",
    lot_size: 1,
    tick_size: 0.1,
    contract_multiplier: 100_000,
    initial_margin_pct: 0.185,
    buy_fee_rate: 0,
    sell_fee_rate: 0,
    sell_tax_rate: 0.001,
    fixed_fee_per_unit_vnd: 7250,
    settlement_days: 0,
    allow_short: true,
    daily_limit_pct: 0.07,
  },
  FOREX: {
    asset_class: "FOREX",
    display_name: "Ngoại hối (Forex)",
    quote_currency: "USD",
    lot_size: 0.01,
    tick_size: 0.0001,
    contract_multiplier: 100_000,
    initial_margin_pct: 0.05,
    buy_fee_rate: 0.00015,
    sell_fee_rate: 0.00015,
    sell_tax_rate: 0,
    fixed_fee_per_unit_vnd: 0,
    settlement_days: 0,
    allow_short: true,
    daily_limit_pct: 0,
  },
  CRYPTO: {
    asset_class: "CRYPTO",
    display_name: "Tiền điện tử (Crypto)",
    quote_currency: "USD",
    lot_size: 0.001,
    tick_size: 0.01,
    contract_multiplier: 1,
    initial_margin_pct: 0.5,
    buy_fee_rate: 0.001,
    sell_fee_rate: 0.001,
    sell_tax_rate: 0,
    fixed_fee_per_unit_vnd: 0,
    settlement_days: 0,
    allow_short: true,
    daily_limit_pct: 0,
  },
  COMMODITY: {
    asset_class: "COMMODITY",
    display_name: "Hàng hóa (Vàng, Dầu thô, Kim loại)",
    quote_currency: "USD",
    lot_size: 0.01,
    tick_size: 0.01,
    contract_multiplier: 100,
    initial_margin_pct: 0.1,
    buy_fee_rate: 0.0003,
    sell_fee_rate: 0.0003,
    sell_tax_rate: 0,
    fixed_fee_per_unit_vnd: 0,
    settlement_days: 0,
    allow_short: true,
    daily_limit_pct: 0,
  },
};

export const VN_SECTOR_WATCHLIST = [
  // 1. Ngân hàng
  { symbol: "MBB", name: "Ngân hàng TMCP Quân Đội", asset_class: "VN_STOCK", sector: "Ngân hàng", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 25800, daily_vol: 0.017, pe_ratio: 6.8, pb_ratio: 1.22, roe_pct: 22.4, dividend_yield_pct: 2.0, rationale: "P/E ~6.8x và P/B ~1.2x rất rẻ so với ROE >22% và CASA top đầu." },
  { symbol: "STB", name: "Ngân hàng TMCP Sài Gòn Thương Tín", asset_class: "VN_STOCK", sector: "Ngân hàng", category: "Lướt sóng", exchange: "HOSE", base_price: 36400, daily_vol: 0.024, pe_ratio: 8.4, pb_ratio: 1.35, roe_pct: 18.2, dividend_yield_pct: 0.0, rationale: "Beta cao (1.35), thanh khoản lớn, sóng kỹ thuật mạnh." },
  { symbol: "VCB", name: "Ngân hàng TMCP Ngoại thương Việt Nam", asset_class: "VN_STOCK", sector: "Ngân hàng", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 93500, daily_vol: 0.013, pe_ratio: 14.8, pb_ratio: 2.65, roe_pct: 20.8, dividend_yield_pct: 1.1, rationale: "Quán quân lợi nhuận tuyệt đối & chất lượng tài sản số 1 ngành." },
  // 2. Chứng khoán
  { symbol: "SSI", name: "CTCP Chứng khoán SSI", asset_class: "VN_STOCK", sector: "Chứng khoán", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 27200, daily_vol: 0.023, pe_ratio: 16.5, pb_ratio: 1.95, roe_pct: 13.5, dividend_yield_pct: 3.5, rationale: "Đầu ngành vốn hóa & thị phần, hưởng lợi nâng hạng & KRX." },
  { symbol: "VIX", name: "CTCP Chứng khoán VIX", asset_class: "VN_STOCK", sector: "Chứng khoán", category: "Lướt sóng", exchange: "HOSE", base_price: 12800, daily_vol: 0.032, pe_ratio: 14.2, pb_ratio: 1.32, roe_pct: 11.8, dividend_yield_pct: 0.0, rationale: "Độ nhạy cực cao với thanh khoản thị trường, tối ưu Momentum." },
  { symbol: "VCI", name: "CTCP Chứng khoán Vietcap", asset_class: "VN_STOCK", sector: "Chứng khoán", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 38500, daily_vol: 0.025, pe_ratio: 19.2, pb_ratio: 2.35, roe_pct: 15.6, dividend_yield_pct: 2.2, rationale: "ROE và biên lợi nhuận IB/tự doanh dẫn đầu nhóm CTCK lớn." },
  // 3. Bất động sản
  { symbol: "NLG", name: "CTCP Đầu tư Nam Long", asset_class: "VN_STOCK", sector: "Bất động sản", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 41200, daily_vol: 0.022, pe_ratio: 13.5, pb_ratio: 1.48, roe_pct: 12.4, dividend_yield_pct: 2.4, rationale: "Nợ vay an toàn, quỹ đất sạch nhà ở vừa túi tiền." },
  { symbol: "DIG", name: "Tổng CTCP Đầu tư Phát triển Xây dựng", asset_class: "VN_STOCK", sector: "Bất động sản", category: "Lướt sóng", exchange: "HOSE", base_price: 21400, daily_vol: 0.031, pe_ratio: 28.0, pb_ratio: 1.65, roe_pct: 6.5, dividend_yield_pct: 0.0, rationale: "Tính đầu cơ & biên dao động lớn theo sóng tín dụng." },
  { symbol: "VHM", name: "CTCP Vinhomes", asset_class: "VN_STOCK", sector: "Bất động sản", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 44800, daily_vol: 0.020, pe_ratio: 7.2, pb_ratio: 1.08, roe_pct: 22.5, dividend_yield_pct: 0.0, rationale: "Lợi nhuận ròng & ROE vượt trội toàn ngành BĐS." },
  // 4. Thép & VLXD
  { symbol: "HSG", name: "CTCP Tập đoàn Hoa Sen", asset_class: "VN_STOCK", sector: "Thép & VLXD", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 20500, daily_vol: 0.026, pe_ratio: 11.4, pb_ratio: 1.12, roe_pct: 10.5, dividend_yield_pct: 2.5, rationale: "P/B quanh 1.1x, nợ ròng thấp, đòn bẩy chu kỳ tôn mạ." },
  { symbol: "NKG", name: "CTCP Thép Nam Kim", asset_class: "VN_STOCK", sector: "Thép & VLXD", category: "Lướt sóng", exchange: "HOSE", base_price: 19800, daily_vol: 0.029, pe_ratio: 12.8, pb_ratio: 1.18, roe_pct: 9.8, dividend_yield_pct: 0.0, rationale: "Nhạy giá HRC thế giới và đơn hàng xuất khẩu." },
  { symbol: "HPG", name: "CTCP Tập đoàn Hòa Phát", asset_class: "VN_STOCK", sector: "Thép & VLXD", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 27900, daily_vol: 0.019, pe_ratio: 13.6, pb_ratio: 1.62, roe_pct: 13.8, dividend_yield_pct: 1.8, rationale: "Vua ngành thép về quy mô lợi nhuận và Dung Quất 2." },
  // 5. Bán lẻ
  { symbol: "MWG", name: "CTCP Đầu tư Thế Giới Di Động", asset_class: "VN_STOCK", sector: "Bán lẻ", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 63500, daily_vol: 0.021, pe_ratio: 18.5, pb_ratio: 3.15, roe_pct: 16.2, dividend_yield_pct: 1.5, rationale: "Tái cấu trúc thành công, Bách Hóa Xanh mở rộng quy mô." },
  { symbol: "FRT", name: "CTCP Bán lẻ Kỹ thuật số FPT", asset_class: "VN_STOCK", sector: "Bán lẻ", category: "Lướt sóng", exchange: "HOSE", base_price: 178000, daily_vol: 0.025, pe_ratio: 42.0, pb_ratio: 10.5, roe_pct: 21.0, dividend_yield_pct: 0.5, rationale: "Long Châu dẫn sóng tăng trưởng momentum nhóm bán lẻ." },
  { symbol: "PNJ", name: "CTCP Vàng bạc Đá quý Phú Nhuận", asset_class: "VN_STOCK", sector: "Bán lẻ", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 97500, daily_vol: 0.017, pe_ratio: 15.2, pb_ratio: 2.95, roe_pct: 21.4, dividend_yield_pct: 2.1, rationale: "Biên lợi nhuận gộp trang sức cao, ROE >20% bền vững." },
  // 6. Công nghệ
  { symbol: "ELC", name: "CTCP Công nghệ - Viễn thông ELCOM", asset_class: "VN_STOCK", sector: "Công nghệ", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 25200, daily_vol: 0.024, pe_ratio: 14.6, pb_ratio: 1.75, roe_pct: 12.8, dividend_yield_pct: 2.8, rationale: "P/E mềm nhất nhóm công nghệ, hưởng lợi giao thông thông minh." },
  { symbol: "CMG", name: "CTCP Tập đoàn Công nghệ CMC", asset_class: "VN_STOCK", sector: "Công nghệ", category: "Lướt sóng", exchange: "HOSE", base_price: 52400, daily_vol: 0.027, pe_ratio: 24.5, pb_ratio: 3.20, roe_pct: 14.1, dividend_yield_pct: 1.4, rationale: "Sóng hạ tầng Data Center, Cloud, biên lướt sóng hấp dẫn." },
  { symbol: "FPT", name: "CTCP Tập đoàn FPT", asset_class: "VN_STOCK", sector: "Công nghệ", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 144000, daily_vol: 0.016, pe_ratio: 23.8, pb_ratio: 6.40, roe_pct: 28.5, dividend_yield_pct: 1.5, rationale: "Tăng trưởng lợi nhuận kép ~20%/năm, ROE ~28.5%." },
  // 7. Dầu khí
  { symbol: "BSR", name: "CTCP Lọc hóa dầu Bình Sơn", asset_class: "VN_STOCK", sector: "Dầu khí", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 22100, daily_vol: 0.022, pe_ratio: 10.2, pb_ratio: 1.18, roe_pct: 12.6, dividend_yield_pct: 3.2, rationale: "Tiền mặt ròng khổng lồ, P/B ~1.1x." },
  { symbol: "PVD", name: "Tổng CTCP Khoan & DV Khoan Dầu khí", asset_class: "VN_STOCK", sector: "Dầu khí", category: "Lướt sóng", exchange: "HOSE", base_price: 26400, daily_vol: 0.026, pe_ratio: 17.5, pb_ratio: 0.98, roe_pct: 6.8, dividend_yield_pct: 0.0, rationale: "Nhạy giá dầu Brent & giá thuê giàn khoan tự nâng." },
  { symbol: "GAS", name: "Tổng Công ty Khí Việt Nam", asset_class: "VN_STOCK", sector: "Dầu khí", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 71500, daily_vol: 0.014, pe_ratio: 14.4, pb_ratio: 2.45, roe_pct: 18.2, dividend_yield_pct: 4.8, rationale: "Độc quyền hạ nguồn khí khô, lợi nhuận & cổ tức đầu ngành." },
  // 8. Hóa chất & Phân bón
  { symbol: "DPM", name: "Tổng CTCP Phân bón và Hóa chất Dầu khí", asset_class: "VN_STOCK", sector: "Hóa chất & Phân bón", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 35600, daily_vol: 0.021, pe_ratio: 13.2, pb_ratio: 1.24, roe_pct: 9.8, dividend_yield_pct: 5.5, rationale: "Không nợ ròng, tiền mặt dồi dào, cổ tức tiền mặt cao." },
  { symbol: "DCM", name: "CTCP Phân bón Dầu khí Cà Mau", asset_class: "VN_STOCK", sector: "Hóa chất & Phân bón", category: "Lướt sóng", exchange: "HOSE", base_price: 37800, daily_vol: 0.023, pe_ratio: 11.8, pb_ratio: 1.82, roe_pct: 16.5, dividend_yield_pct: 5.0, rationale: "Hết khấu hao nhà máy, biên lợi nhuận bật mạnh theo giá Ure." },
  { symbol: "DGC", name: "CTCP Tập đoàn Hóa chất Đức Giang", asset_class: "VN_STOCK", sector: "Hóa chất & Phân bón", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 114500, daily_vol: 0.020, pe_ratio: 13.5, pb_ratio: 3.10, roe_pct: 25.8, dividend_yield_pct: 3.5, rationale: "Xuất khẩu Phốt pho vàng bán dẫn, ROE >25%." },
  // 9. Cảng biển & Vận tải
  { symbol: "PVT", name: "Tổng CTCP Vận tải Dầu khí", asset_class: "VN_STOCK", sector: "Cảng biển & Vận tải", category: "Đầu tư giá trị", exchange: "HOSE", base_price: 28400, daily_vol: 0.020, pe_ratio: 8.9, pb_ratio: 1.28, roe_pct: 15.4, dividend_yield_pct: 3.5, rationale: "P/E dưới 9x, đội tàu trẻ hóa & hợp đồng định hạn ổn định." },
  { symbol: "HAH", name: "CTCP Vận tải và Xếp dỡ Hải An", asset_class: "VN_STOCK", sector: "Cảng biển & Vận tải", category: "Lướt sóng", exchange: "HOSE", base_price: 48600, daily_vol: 0.027, pe_ratio: 10.5, pb_ratio: 1.95, roe_pct: 19.2, dividend_yield_pct: 2.1, rationale: "Nhạy chỉ số giá cước container thế giới (WCI)." },
  { symbol: "GMD", name: "CTCP Gemadept", asset_class: "VN_STOCK", sector: "Cảng biển & Vận tải", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 67200, daily_vol: 0.018, pe_ratio: 14.8, pb_ratio: 2.35, roe_pct: 18.5, dividend_yield_pct: 2.8, rationale: "Cụm cảng nước sâu Gemalink, biên lợi nhuận lõi dẫn đầu." },
  // 10. Thực phẩm & Đồ uống
  { symbol: "QNS", name: "CTCP Đường Quảng Ngãi", asset_class: "VN_STOCK", sector: "Thực phẩm & Đồ uống", category: "Đầu tư giá trị", exchange: "UPCOM", base_price: 49800, daily_vol: 0.016, pe_ratio: 7.8, pb_ratio: 1.75, roe_pct: 24.2, dividend_yield_pct: 7.5, rationale: "P/E < 8x, cổ tức ~7.5%/năm, dẫn đầu Vinasoy." },
  { symbol: "DBC", name: "CTCP Tập đoàn Dabaco Việt Nam", asset_class: "VN_STOCK", sector: "Thực phẩm & Đồ uống", category: "Lướt sóng", exchange: "HOSE", base_price: 28900, daily_vol: 0.028, pe_ratio: 12.4, pb_ratio: 1.62, roe_pct: 13.5, dividend_yield_pct: 1.2, rationale: "Sóng giá thịt heo hơi và vắc-xin, thanh khoản trading cao." },
  { symbol: "VNM", name: "CTCP Sữa Việt Nam (Vinamilk)", asset_class: "VN_STOCK", sector: "Thực phẩm & Đồ uống", category: "Dẫn đầu lợi nhuận", exchange: "HOSE", base_price: 67800, daily_vol: 0.012, pe_ratio: 15.6, pb_ratio: 4.15, roe_pct: 27.6, dividend_yield_pct: 5.6, rationale: "Dòng tiền tự do khổng lồ, ROE ~27.6%, phòng thủ xuất sắc." },
];

export const GLOBAL_MULTI_ASSET_UNIVERSE = [
  { symbol: "VN30F1M", name: "Hợp đồng tương lai VN30 tháng hiện tại", asset_class: "VN_DERIVATIVE", sector: "Phái sinh VN30", category: "Long/Short T+0", exchange: "HNX-DERIV", base_price: 1345.0, daily_vol: 0.014, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Giao dịch 2 chiều Long/Short T+0, ký quỹ ~18.5%, 100kđ/điểm." },
  { symbol: "VN30F2M", name: "Hợp đồng tương lai VN30 tháng kế tiếp", asset_class: "VN_DERIVATIVE", sector: "Phái sinh VN30", category: "Long/Short T+0", exchange: "HNX-DERIV", base_price: 1348.5, daily_vol: 0.014, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Phục vụ phòng hộ trung hạn & Calendar Spread." },
  { symbol: "EURUSD", name: "Euro / US Dollar", asset_class: "FOREX", sector: "Ngoại hối Chính", category: "Forex Major", exchange: "FX-INTERBANK", base_price: 1.0840, daily_vol: 0.0055, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Thanh khoản số 1 toàn cầu, phù hợp Mean Reversion & Breakout." },
  { symbol: "USDJPY", name: "US Dollar / Japanese Yen", asset_class: "FOREX", sector: "Ngoại hối Chính", category: "Forex Major", exchange: "FX-INTERBANK", base_price: 153.20, daily_vol: 0.0075, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Nhạy chênh lệch lợi suất Mỹ-Nhật & Risk-On/Risk-Off." },
  { symbol: "GBPUSD", name: "British Pound / US Dollar", asset_class: "FOREX", sector: "Ngoại hối Chính", category: "Forex Major", exchange: "FX-INTERBANK", base_price: 1.2680, daily_vol: 0.0065, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Biên độ tốt phiên London cho chiến lược Donchian." },
  { symbol: "AUDUSD", name: "Australian Dollar / US Dollar", asset_class: "FOREX", sector: "Ngoại hối Hàng hóa", category: "Commodity FX", exchange: "FX-INTERBANK", base_price: 0.6540, daily_vol: 0.0070, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Đại diện chu kỳ hàng hóa Châu Á - TBD." },
  { symbol: "BTCUSDT", name: "Bitcoin / Tether", asset_class: "CRYPTO", sector: "Tiền điện tử L1", category: "Crypto Benchmark", exchange: "BINANCE-SPOT", base_price: 94500.0, daily_vol: 0.032, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Tài sản số dẫn dắt thanh khoản toàn cầu 24/7 (Fetch trực tiếp Binance)." },
  { symbol: "ETHUSDT", name: "Ethereum / Tether", asset_class: "CRYPTO", sector: "Tiền điện tử L1", category: "Crypto Smart Contract", exchange: "BINANCE-SPOT", base_price: 3350.0, daily_vol: 0.038, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Hợp đồng thông minh lớn nhất, Momentum & Mean Reversion." },
  { symbol: "SOLUSDT", name: "Solana / Tether", asset_class: "CRYPTO", sector: "Tiền điện tử L1", category: "High-Beta Crypto", exchange: "BINANCE-SPOT", base_price: 192.0, daily_vol: 0.052, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "High-beta crypto, áp dụng ATR Stop chặt & Fractional Kelly." },
  { symbol: "XAUUSD", name: "Vàng giao ngay (Gold Spot)", asset_class: "COMMODITY", sector: "Kim loại quý", category: "Safe Haven / Trú ẩn", exchange: "COMEX/LBMA", base_price: 2645.0, daily_vol: 0.011, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Tài sản trú ẩn tối thượng trong khủng hoảng & lạm phát." },
  { symbol: "WTI", name: "Dầu thô WTI (Crude Oil)", asset_class: "COMMODITY", sector: "Năng lượng", category: "Energy Commodity", exchange: "NYMEX", base_price: 71.50, daily_vol: 0.022, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Chỉ báo dẫn dắt lạm phát & chu kỳ công nghiệp." },
  { symbol: "XAGUSD", name: "Bạc giao ngay (Silver Spot)", asset_class: "COMMODITY", sector: "Kim loại quý & CN", category: "Precious/Industrial", exchange: "COMEX", base_price: 30.80, daily_vol: 0.019, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Kết hợp trú ẩn & nhu cầu năng lượng sạch." },
];

export const ALL_INSTRUMENTS = Object.fromEntries(
  [...VN_SECTOR_WATCHLIST, ...GLOBAL_MULTI_ASSET_UNIVERSE].map((x) => [x.symbol, x])
);

export const HISTORICAL_CRISES = [
  { year: "1929-1932", name: "Đại Khủng Hoảng (Wall Street Crash)", peak_to_trough: "DJIA -89%", root_cause: "Đòn bẩy margin quá mức (10:1), tín dụng thắt chặt đột ngột và giảm phát kéo dài.", system_defense_rule: "Cấm mua đuổi khi giá thủng EMA200 và kích hoạt trần Margin tối đa 1:1 cho cổ phiếu cơ sở." },
  { year: "1987", name: "Thứ Hai Đen Tối (Black Monday)", peak_to_trough: "S&P 500 -22.6% trong 1 phiên", root_cause: "Lãi suất tăng, định giá căng và cơ chế Portfolio Insurance bán tháo đồng loạt.", system_defense_rule: "Cắt lỗ tự động theo ATR(14) cứng và tạm dừng mở vị thế Long mới khi biến động vượt ngưỡng 3-sigma." },
  { year: "1997-1998", name: "Khủng hoảng Tài chính Châu Á", peak_to_trough: "SET/JCI -50% đến -80%, tỷ giá sụp đổ", root_cause: "Vay nợ ngoại tệ ngắn hạn mất cân đối kỳ hạn, neo tỷ giá cứng và vỡ nợ dây chuyền.", system_defense_rule: "Giảm tỷ trọng cổ phiếu nội địa, xoay vòng vốn sang USD/Forex và Vàng (XAUUSD)." },
  { year: "2008-2009", name: "Khủng hoảng Tài chính Toàn cầu (Subprime GFC)", peak_to_trough: "S&P 500 -56.8%, VN-Index -69%", root_cause: "Bong bóng tín dụng dưới chuẩn MBS/CDO và sụp đổ thanh khoản liên ngân hàng.", system_defense_rule: "Chuyển trạng thái CRISIS_SHOCK: giữ tiền mặt >= 60%, chỉ mở Short VN30F1M và Long Vàng." },
  { year: "2020", name: "Cú sốc Đại dịch COVID-19", peak_to_trough: "S&P 500 -34% / VN-Index -33% trong 5 tuần", root_cause: "Đứt gãy chuỗi cung ứng và phong tỏa kinh tế đột ngột, sau đó là bơm tiền QE kỷ lục.", system_defense_rule: "Thoát nhanh khi gãy hỗ trợ tuần, giải ngân Mean Reversion + Momentum khi RSI < 28 đảo chiều." },
  { year: "2022", name: "Chu kỳ Thắt chặt FED & Khủng hoảng Trái phiếu/Margin VN", peak_to_trough: "VN-Index -35%, BTC -75%", root_cause: "FED tăng lãi suất nhanh nhất 40 năm + siết trái phiếu doanh nghiệp & giải chấp chéo tại VN.", system_defense_rule: "Giới hạn rủi ro tối đa 1.5% vốn/lệnh, không bắt đáy khi chưa có phân kỳ dương RSI/MACD." },
];

export const GLOBAL_QUANT_METHODS = [
  { id: "value_quality", name: "1. Đầu tư Giá trị & Chất lượng (Graham-Dodd & Magic Formula)", usage: "Chấm điểm biên an toàn định giá (P/E, P/B) kết hợp chất lượng sinh lời (ROE)." },
  { id: "trend_turtle", name: "2. Theo xu hướng Thể chế (Turtle Trading / Donchian & EMA 20/50/200 + ADX)", usage: "Bắt các con sóng trung-dài hạn trên VN30, Vàng, Dầu, Crypto khi ADX > 22." },
  { id: "mean_reversion", name: "3. Hồi quy về Trung bình (Bollinger Z-Score + Wilder RSI + VWAP)", usage: "Mua vùng quá bán / bán vùng quá mua thống kê trong thị trường đi ngang." },
  { id: "momentum_flow", name: "4. Xung lực & Dòng tiền Thông minh (MACD 12/26/9 + OBV + Volume Surge)", usage: "Xác nhận dòng tiền tổ chức bùng nổ thanh khoản, loại bỏ bẫy bull-trap." },
  { id: "volatility_kelly", name: "5. Quản trị Vốn & Rủi ro Động (ATR Stop/Trail + Fractional Kelly)", usage: "Chuẩn hóa khối lượng vị thế để mỗi lệnh rủi ro tối đa 1.5% vốn (1.5tr trên 100tr)." },
  { id: "crisis_regime", name: "6. Bộ lọc Chế độ Vĩ mô & Khủng hoảng (Regime Switching 1929–2022)", usage: "Nhận diện Bull, Sideways, High-Vol, Crisis Shock để phòng vệ danh mục." },
];

export function inferInstrument(symbol) {
  const clean = String(symbol || "").trim().toUpperCase();
  if (ALL_INSTRUMENTS[clean]) return ALL_INSTRUMENTS[clean];

  if (clean.startsWith("VN30F")) {
    return { symbol: clean, name: `Hợp đồng tương lai ${clean}`, asset_class: "VN_DERIVATIVE", sector: "Phái sinh VN30", category: "Long/Short T+0", exchange: "HNX-DERIV", base_price: 1345, daily_vol: 0.014, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Phái sinh VN30 T+0." };
  }
  if (clean.endsWith("USDT") || ["BTC", "ETH", "SOL", "BNB", "XRP"].includes(clean)) {
    const sym = clean.endsWith("USDT") ? clean : `${clean}USDT`;
    return { symbol: sym, name: `Crypto ${sym}`, asset_class: "CRYPTO", sector: "Tiền điện tử", category: "Crypto Spot", exchange: "BINANCE-SPOT", base_price: 100, daily_vol: 0.038, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Tiền điện tử 24/7." };
  }
  if (["XAUUSD", "XAGUSD", "WTI", "BRENT", "GOLD", "OIL"].includes(clean)) {
    return { symbol: clean, name: `Hàng hóa ${clean}`, asset_class: "COMMODITY", sector: "Hàng hóa", category: "Commodity", exchange: "GLOBAL", base_price: clean.includes("XAU") || clean.includes("GOLD") ? 2640 : 72, daily_vol: 0.015, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Hàng hóa toàn cầu." };
  }
  if (clean.length === 6 && ["USD", "EUR", "JPY", "GBP", "AUD", "CHF", "CAD"].some((c) => clean.includes(c))) {
    return { symbol: clean, name: `Ngoại hối ${clean.slice(0, 3)}/${clean.slice(3)}`, asset_class: "FOREX", sector: "Ngoại hối", category: "Forex", exchange: "FX", base_price: clean.includes("JPY") ? 150 : 1.1, daily_vol: 0.006, pe_ratio: 0, pb_ratio: 0, roe_pct: 0, dividend_yield_pct: 0, rationale: "Cặp tiền ngoại hối." };
  }
  return { symbol: clean, name: `Cổ phiếu ${clean}`, asset_class: "VN_STOCK", sector: "Thị trường Việt Nam", category: "Cổ phiếu tùy chọn", exchange: "HOSE", base_price: 25000, daily_vol: 0.022, pe_ratio: 14, pb_ratio: 1.6, roe_pct: 14, dividend_yield_pct: 2, rationale: "Mã cổ phiếu Việt Nam tùy chọn." };
}

function hashSeed(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function normalRand(rng) {
  const u = Math.max(1e-9, rng());
  const v = Math.max(1e-9, rng());
  return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
}

export function generateCalibratedOhlcv(inst, bars = 240) {
  const seed = hashSeed(inst.symbol);
  const rng = mulberry32(seed);
  const spec = MARKET_SPECS[inst.asset_class];
  const dailyVol = inst.daily_vol || 0.02;
  const basePrice = inst.base_price || 25000;
  const phase = ((seed % 360) * Math.PI) / 180;
  const drift = ["Dẫn đầu lợi nhuận", "Safe Haven / Trú ẩn", "Crypto Benchmark"].includes(inst.category) ? 0.00045 : 0.00025;

  const returns = new Array(bars).fill(0);
  for (let i = 0; i < bars; i++) {
    const macro = 0.0008 * Math.sin((2 * Math.PI * i) / 75 + phase);
    const swing = 0.0012 * Math.sin((2 * Math.PI * i) / 28 + phase * 1.7);
    let r = drift + macro + swing + normalRand(rng) * dailyVol;
    if (i >= 30 && i % 45 < 4) r += normalRand(rng) * dailyVol * 0.85;
    if (spec.daily_limit_pct > 0) {
      r = Math.max(-spec.daily_limit_pct * 0.95, Math.min(spec.daily_limit_pct * 0.95, r));
    }
    returns[i] = r;
  }

  const closes = new Array(bars);
  closes[0] = basePrice * 0.88;
  for (let i = 1; i < bars; i++) {
    closes[i] = Math.max(closes[i - 1] * (1 + returns[i]), spec.tick_size);
  }

  const tailSlice = closes.slice(-40).slice().sort((a, b) => a - b);
  const med = tailSlice[Math.floor(tailSlice.length / 2)] || basePrice;
  const scale = basePrice / med;
  for (let i = 0; i < bars; i++) closes[i] *= scale;

  const tick = spec.tick_size;
  const dec = tick < 0.01 ? 4 : tick < 1 ? 2 : 0;
  const rTick = (v) => Number((Math.round(v / tick) * tick).toFixed(dec));

  const baseVol = inst.asset_class === "VN_STOCK" ? 2_500_000 : inst.asset_class === "VN_DERIVATIVE" ? 180_000 : 45_000;
  const rows = [];
  const today = new Date();

  for (let i = 0; i < bars; i++) {
    const dt = new Date(today.getTime() - (bars - 1 - i) * 86400_000);
    const dateStr = dt.toISOString().slice(0, 10);
    const c = rTick(closes[i]);
    const prevC = i === 0 ? c * (1 - returns[0] * 0.5) : closes[i - 1];
    const o = rTick(prevC * (1 + normalRand(rng) * dailyVol * 0.18));
    const sp = Math.abs(normalRand(rng) * dailyVol * 0.28 + dailyVol * 0.65);
    const h = rTick(Math.max(o, c) * (1 + sp));
    const l = rTick(Math.min(o, c) * (1 - sp * 0.95));
    const v = Math.round(baseVol * (1 + 18 * Math.abs(returns[i]) + Math.abs(normalRand(rng) * 0.35)));
    rows.push({ date: dateStr, open: o, high: Math.max(h, o, c), low: Math.min(l, o, c), close: c, volume: v });
  }
  return rows;
}

// Bounded in-memory LRU cache to keep phone & PC RAM ultra-light
const _MEM_CACHE = new Map();
const MAX_MEM_CACHE = 16;
const CACHE_TTL_MS = 3 * 60 * 1000;

export function pruneMemoryCache() {
  const now = Date.now();
  let removed = 0;
  for (const [k, v] of _MEM_CACHE.entries()) {
    if (now - v.ts > CACHE_TTL_MS) {
      _MEM_CACHE.delete(k);
      removed++;
    }
  }
  while (_MEM_CACHE.size > MAX_MEM_CACHE) {
    const oldestKey = _MEM_CACHE.keys().next().value;
    _MEM_CACHE.delete(oldestKey);
    removed++;
  }
  return removed;
}

export function clearMemoryCache() {
  const count = _MEM_CACHE.size;
  _MEM_CACHE.clear();
  return count;
}

export const INVESTING_URLS = {
  EURUSD: "https://www.investing.com/currencies/eur-usd",
  USDJPY: "https://www.investing.com/currencies/usd-jpy",
  GBPUSD: "https://www.investing.com/currencies/gbp-usd",
  AUDUSD: "https://www.investing.com/currencies/aud-usd",
  BTCUSDT: "https://www.investing.com/crypto/bitcoin",
  ETHUSDT: "https://www.investing.com/crypto/ethereum",
  SOLUSDT: "https://www.investing.com/crypto/solana",
  XAUUSD: "https://www.investing.com/commodities/gold",
  WTI: "https://www.investing.com/commodities/crude-oil",
  XAGUSD: "https://www.investing.com/commodities/silver",
};

const COINBASE_PRODUCTS = {
  BTCUSDT: "BTC-USD",
  ETHUSDT: "ETH-USD",
  SOLUSDT: "SOL-USD",
};

async function fetchBinanceKlinesHost(hostUrl, symbol, bars) {
  try {
    const url = `${hostUrl}?symbol=${encodeURIComponent(symbol)}&interval=1d&limit=${Math.min(bars, 360)}`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3500);
    const resp = await fetch(url, { signal: ctrl.signal });
    clearTimeout(timer);
    if (!resp.ok) return null;
    const raw = await resp.json();
    if (!Array.isArray(raw) || raw.length < 60) return null;
    return raw.map((r) => ({
      date: new Date(r[0]).toISOString().slice(0, 10),
      open: Number(r[1]),
      high: Number(r[2]),
      low: Number(r[3]),
      close: Number(r[4]),
      volume: Number(r[5]),
    })).slice(-bars);
  } catch (_) {
    return null;
  }
}

async function fetchCoinbaseCandles(productId, bars) {
  try {
    const url = `https://api.exchange.coinbase.com/products/${productId}/candles?granularity=86400`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3500);
    const resp = await fetch(url, { signal: ctrl.signal });
    clearTimeout(timer);
    if (!resp.ok) return null;
    const raw = await resp.json();
    if (!Array.isArray(raw) || raw.length < 60) return null;
    return raw
      .sort((a, b) => a[0] - b[0])
      .map((r) => ({
        date: new Date(r[0] * 1000).toISOString().slice(0, 10),
        open: Number(r[3]),
        high: Number(r[2]),
        low: Number(r[1]),
        close: Number(r[4]),
        volume: Number(r[5]),
      }))
      .slice(-bars);
  } catch (_) {
    return null;
  }
}

export async function fetchOhlcvWeb(symbol, bars = 240, cloudDataCache = null) {
  pruneMemoryCache();
  const inst = inferInstrument(symbol);
  const cacheKey = `${inst.symbol}_${bars}`;
  const cached = _MEM_CACHE.get(cacheKey);
  if (cached && Date.now() - cached.ts < CACHE_TTL_MS) {
    return { rows: cached.rows, source: cached.source };
  }

  // 1. Multi-source live CORS fetch for Crypto (Binance Vision -> Binance -> Coinbase)
  if (inst.asset_class === "CRYPTO") {
    const bvRows = await fetchBinanceKlinesHost("https://data-api.binance.vision/api/v3/klines", inst.symbol, bars);
    if (bvRows) {
      const out = { rows: bvRows, source: "binance_vision_live" };
      _MEM_CACHE.set(cacheKey, { ...out, ts: Date.now() });
      pruneMemoryCache();
      return out;
    }
    const bRows = await fetchBinanceKlinesHost("https://api.binance.com/api/v3/klines", inst.symbol, bars);
    if (bRows) {
      const out = { rows: bRows, source: "binance_live_browser" };
      _MEM_CACHE.set(cacheKey, { ...out, ts: Date.now() });
      pruneMemoryCache();
      return out;
    }
    const cbProd = COINBASE_PRODUCTS[inst.symbol];
    if (cbProd) {
      const cbRows = await fetchCoinbaseCandles(cbProd, bars);
      if (cbRows) {
        const out = { rows: cbRows, source: "coinbase_live_browser" };
        _MEM_CACHE.set(cacheKey, { ...out, ts: Date.now() });
        pruneMemoryCache();
        return out;
      }
    }
  }

  // 2. Cloud-synced OHLCV from GitHub Actions (`vietstock_live`, `yahoo_live`, `stooq_live`, `binance_vision_live`, `coinbase_live`, `kraken_live`)
  if (cloudDataCache?.ohlcv_cache?.[inst.symbol]?.length >= 60) {
    const out = {
      rows: cloudDataCache.ohlcv_cache[inst.symbol].slice(-bars),
      source: cloudDataCache.sources?.[inst.symbol] || "github_cloud_sync",
    };
    _MEM_CACHE.set(cacheKey, { ...out, ts: Date.now() });
    pruneMemoryCache();
    return out;
  }

  // 3. Calibrated simulation fallback (works 100% offline/CORS-free)
  const out = { rows: generateCalibratedOhlcv(inst, bars), source: "browser_calibrated_sim" };
  _MEM_CACHE.set(cacheKey, { ...out, ts: Date.now() });
  pruneMemoryCache();
  return out;
}
