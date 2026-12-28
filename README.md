# Vietstock Quant Cloud — Hệ thống Tự động Giao dịch 100% Trên Web

Hệ thống chạy **hoàn toàn trên nền tảng Web (GitHub Pages + GitHub Actions Cloud)** mà **không cần bật máy tính cá nhân**:

1. **Giao diện Web thuần trình duyệt (`docs/`)**:
   - Chạy toàn bộ thuật toán 6 phương pháp định lượng quốc tế (Turtle/Donchian + EMA + ADX, Bollinger Z-Score + RSI + VWAP, MACD + OBV, Value/Quality, ATR/Kelly Sizing, Bộ lọc Khủng hoảng 1929–2022) trực tiếp bằng JavaScript trên trình duyệt (điện thoại, máy tính bảng, laptop).
   - Hỗ trợ **Mô phỏng Vốn 100 Triệu VNĐ** cho bất kỳ mã nào (Cổ phiếu VN, Phái sinh `VN30F1M`, Ngoại hối `EURUSD`, Crypto `BTCUSDT`, Vàng `XAUUSD`...).
   - Lưu trữ sổ lệnh, vị thế và kết quả trực tiếp trên trình duyệt (`localStorage`) + tải xuống CSV mọi lúc.
2. **Tự động chạy trên Cloud (`GitHub Actions Cron`)**:
   - Tự động thức dậy 3 lần/ngày (Thứ 2 – Thứ 6) trên máy chủ đám mây GitHub, tải dữ liệu mới từ Vietstock / Binance / Yahoo Finance, quét toàn bộ 42 tài sản, tự động khớp lệnh mô phỏng và cập nhật vào `docs/data/cloud_state.json`.

## Cách đưa lên GitHub để chạy hoàn toàn trên Web (3 bước)
```bash
cd trading_system
git init
git add .
git commit -m "Initial commit: Vietstock Quant Cloud"
git branch -M main
git remote add origin https://github.com/<TEN_TAI_KHOAN_CUA_BAN>/vietstock-quant-cloud.git
git push -u origin main
```
Sau khi push lên GitHub:
- Vào **Settings -> Pages -> Build and deployment -> Source**, chọn **GitHub Actions** (hoặc Deploy from branch `main` / `/docs`).
- Vào tab **Actions** để bấm **Run workflow** chạy `Cloud Auto-Trading Cron` bất cứ lúc nào.
- Mở link `https://<TEN_TAI_KHOAN_CUA_BAN>.github.io/vietstock-quant-cloud/` trên mọi thiết bị!
