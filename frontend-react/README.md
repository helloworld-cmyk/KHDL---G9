# AADT Web GIS — React + TypeScript

Dashboard lưu lượng giao thông cho 35 thành phố châu Âu (2015–2025), chuyển từ Streamlit sang
**React 19 + TypeScript + Vite**. Giao diện dùng Tailwind CSS v4, Recharts và Leaflet; dữ liệu lấy
từ API nội bộ qua `/api/v1`.

## Chạy

Yêu cầu: Node ≥ 20 và backend đang chạy ở `127.0.0.1:8000`.

```bash
# từ thư mục gốc repository
.venv/bin/python -m uvicorn backend.main:app --port 8000

# terminal khác
cd frontend-react
npm install
npm run dev          # http://127.0.0.1:5173
```

Vite proxy `/api` sang `http://127.0.0.1:8000` (xem `vite.config.ts`), nên không cần cấu hình CORS
khi phát triển. Khi deploy tách domain, đặt `VITE_API_BASE` (ví dụ
`https://api.example.com/api/v1`) và thêm origin của frontend vào CORS của backend.

```bash
npm run build        # tsc -b + vite build
npm run preview      # chạy bản build, proxy /api vẫn hoạt động
npm test             # vitest cho các hàm thống kê
```

## Tính năng

| Tab | Nội dung |
|---|---|
| **Tổng quan** | KPI (mẫu, trung vị, trung bình, OSM, nhãn sạch), phân bố log10, dải P10–P90 theo loại đường, cơ cấu nguồn dữ liệu/phạm vi đo/cờ chất lượng, xu hướng theo năm, bảng EDA, bảng dữ liệu |
| **Bản đồ** | Leaflet + nền OpenStreetMap; điểm tô theo AADT (thang log); bật lớp **Phân cụm / LISA / Trung tâm mạng lưới** ngay trong tab; popup chi tiết |
| **So sánh** | Chọn 2 thành phố, năm và chỉ tiêu; bảng so sánh (n, trung vị, trung bình, P10/P90, OSM, thiếu số làn), biểu đồ phân bố và trung vị theo loại đường |
| **Sức khỏe trạm** | z-score của Δlog so với trung vị/MAD thành phố, ngưỡng chỉnh được, danh sách trạm cần kiểm tra, chọn dòng xem chi tiết, cờ chất lượng |

Bộ lọc ở sidebar: thành phố, năm, chỉ tiêu, phạm vi đo, nhãn sạch, số điểm tối đa. Tab **So sánh**
độc lập với bộ lọc này và tự tính các năm/chỉ tiêu chung của hai thành phố.

## Quy ước dữ liệu

- Mọi giá trị là **xe/ngày**; dữ liệu thiếu không bị thay bằng 0.
- AADT là lưu lượng trung bình ngày, **không phải mức ùn tắc**.
- "Chỉ dùng nhãn sạch" loại dữ liệu mô hình và ước tính của nhà cung cấp; số điểm còn lại được hiển thị để
  người xem thấy độ tin cậy.
- Cảnh báo nguồn dữ liệu (modelled / provider-estimated / proxy) và cờ chất lượng luôn hiển thị cạnh số liệu.
- Tab Sức khỏe trạm dùng `z = (Δlog − median) / max(0,6745 × MAD, 0,03)`; sàn 0,03 tránh z bùng nổ khi
  phần lớn Δlog = 0 do `carried_forward`. Đây là danh sách **cần kiểm tra**, không phải kết luận trạm sai.
- Bản đồ dùng nền `tile.openstreetmap.de` (OpenStreetMap); cần Internet để tải tile. Nền được lọc nhạt
  (grayscale/brightness) để giữ phong cách light của dashboard cũ.

## Cấu trúc

```text
src/
  App.tsx                 bố cục, bộ lọc, tải dữ liệu, tab
  components/
    Sidebar.tsx           bộ lọc và trạng thái nguồn dữ liệu
    Hero.tsx              tiêu đề và chip tổng quan
    Overview.tsx          KPI + biểu đồ tổng quan
    MapView.tsx           Leaflet, lớp phân tích, popup
    Compare.tsx           so sánh hai thành phố
    Health.tsx            sức khỏe trạm
    ui.tsx                KPI/card/section/notice dùng chung
  lib/
    api.ts                client API, chuẩn hoá response
    stats.ts              thống kê, histogram, z-score, so sánh
    labels.ts             nhãn tiếng Việt
    format.ts             định dạng số
    stats.test.ts         unit test
```

## Ghi chú chuyển đổi

- Dashboard Streamlit cũ đã được xoá; `frontend-react/` là giao diện duy nhất.
- Sau khi merge master, API có đủ 7 nhóm endpoint; model dự báo vẫn chưa có nên không có tab dự báo.
  Giao diện đọc capability để bật/tắt lớp thay vì hiện tab trống.
- Độ phủ artifact: EDA 25/25 thành phố có AADT; temporal 12/25 thành phố AADT (các thành phố còn lại trả 404
  và UI hiện ghi chú); clusters/LISA chỉ London–Madrid 2025; graph chỉ Hamburg–Oslo–Zurich.
