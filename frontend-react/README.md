# Frontend React – Dashboard Giao Thông AADT (Team 8)

Giao diện giám sát, phân tích lưu lượng giao thông Web GIS và dự báo AADT viết bằng **React (TypeScript) + Vite + Tailwind CSS + Recharts + Leaflet**, được viết lại hoàn chỉnh từ phiên bản Streamlit (`frontend/`).

---

## 🚀 Tính năng chính

1. **Tổng quan & Phân tích EDA**:
   - 8 thẻ chỉ số KPI chính (Số bản ghi đã tải, Số location, Median AADT, Mean AADT, Khoảng năm, Tỷ lệ OSM matched, ml_label_ok, Số trường missing lanes/maxspeed).
   - Biểu đồ Histogram phân phối AADT trên thang $\log_{10}$ có nhãn trục xe/ngày.
   - Phân bố AADT theo `osm_type`.
   - Cơ cấu theo `data_kind`, `flow_scope` và danh sách cờ cảnh báo `quality_flags`.
   - Bảng thống kê chi tiết EDA theo `osm_type` (Team 2).
   - Biểu đồ xu hướng đa năm và bảng dữ liệu chuỗi thời gian (Team 3).
   - Bảng dữ liệu thô tích hợp tìm kiếm, phân trang và **xuất file CSV**.
   - Bảng chẩn đoán dữ liệu (Data Diagnostics) kiểm tra kiểu dữ liệu, số lượng null và xem mẫu JSON thô.

2. **Bản đồ Web GIS tương tác**:
   - Tích hợp Leaflet với bản đồ nền CARTO Positron / OpenStreetMap.
   - Hiển thị các điểm đo giao thông với kích thước và màu sắc linh hoạt.
   - Các chế độ tô màu:
     - **Traffic (AADT)**: Dải màu thang $\log_{10}$ từ xanh (thấp) đến đỏ (cao).
     - **Cluster (Team 5)**: Bảng màu phân cụm không gian.
     - **LISA (Team 5)**: Phân loại không gian Moran địa phương (HH: đỏ, LL: xanh, HL: cam, LH: xanh nhạt, Not Significant: xám).
     - **Graph (Team 4)**: Dải màu theo chỉ số đồ thị mạng lưới (`betweenness`, `degree`, `closeness`, `density`).
   - Tooltip hover hiển thị nhanh `location_id` và giá trị AADT.
   - Click chọn điểm để mở Drawer chi tiết hiển thị đầy đủ 25 thuộc tính.
   - Nút "Reset view" tự động căn chỉnh lại góc nhìn về trung tâm thành phố.

3. **Dự báo AADT (Machine Learning)**:
   - Kiểm tra trạng thái sẵn sàng của mô hình (`model_loaded` và capability `predict`).
   - Tự động dựng form nhập liệu động dựa trên `model_schema.json` (hoặc schema tối thiểu theo hợp đồng API).
   - Kiểm tra hợp lệ dữ liệu phía client (phạm vi min/max, danh mục cho phép, trường bắt buộc).
   - Hiển thị kết quả dự báo `predicted_aadt`, khoảng tham chiếu `[min, max]`, phiên bản model và các cảnh báo tương ứng.

4. **Tình trạng Pipeline**:
   - Thông báo trực quan về lần chạy gần nhất (Thành công / Lỗi / Không có dữ liệu mới).
   - Bảng lịch sử các lần chạy pipeline kèm thời gian, đợt phát hành, trạng thái và thời lượng chạy.
   - Biểu đồ thanh ngang theo dõi thời gian thực thi từng bước trong số 11 bước của pipeline.
   - Thống kê cổng chất lượng (Quality Gate) với danh sách các file bị từ chối và lý do.
   - Biểu đồ xu hướng: Số dòng mới theo thành phố/năm, MAE qua các lần train (phân biệt model được thay thế vs giữ model cũ), và tổng số dòng `traffic_clean`.

5. **Chế độ Mock Data độc lập**:
   - Tích hợp sẵn bộ sinh dữ liệu Mock theo đúng hợp đồng API Team 7, có thể bật/tắt bằng nút bấm trên thanh công cụ.
   - Giúp chạy demo hoặc phát triển giao diện ngay lập tức mà không phụ thuộc vào backend Python.

---

## 🛠️ Cài đặt & Khởi chạy

### Yêu cầu môi trường
- **Node.js**: $\ge 18$ (khuyến nghị Node 20 hoặc 22)
- **npm** / **yarn** / **pnpm**

### Cài đặt thư viện
```bash
cd frontend-react
npm install
```

### Khởi động môi trường phát triển (Dev server)
```bash
npm run dev
```
Ứng dụng sẽ chạy tại địa chỉ: `http://localhost:5173`

### Build cho môi trường Production
```bash
npm run build
npm run preview
```

---

## ⚙️ Cấu hình Backend

Theo mặc định, Vite proxy các request `/api/v1` về backend FastAPI chạy tại `http://127.0.0.1:8000/api/v1`.

Nếu backend chạy ở địa chỉ hoặc cổng khác, bạn có thể thiết lập biến môi trường trong file `.env`:

```env
VITE_TEAM7_API_URL=http://127.0.0.1:8000/api/v1
```

Nếu backend chưa khởi động, bạn chỉ cần bấm nút **"Backend Thật / Mock Data"** ở góc phải trên cùng để chuyển sang chế độ Mock Data và trải nghiệm đầy đủ các tính năng.

---

## 📁 Cấu trúc thư mục

```
frontend-react/
├── index.html              # Entry HTML & nạp Leaflet CSS/JS
├── package.json            # Cấu hình scripts & dependencies
├── vite.config.ts          # Cấu hình Vite & API Proxy
├── tailwind.config.js      # Cấu hình Tailwind CSS
├── tsconfig.json           # Cấu hình TypeScript
└── src/
    ├── types/              # Định nghĩa Typescript interfaces chuẩn hợp đồng API Team 7
    ├── config.ts           # Các hằng số, cảnh báo, mã lỗi
    ├── utils/
    │   ├── formatters.ts   # Hàm định dạng số, phần trăm, cờ null/missing
    │   └── timeutil.ts     # Xử lý múi giờ Việt Nam (UTC+7), thời lượng
    ├── services/
    │   ├── apiClient.ts    # Client gọi API Backend hoặc chuyển tiếp Mock
    │   └── mockData.ts     # Engine mô phỏng Mock Data (Geo, Layers, Stats, Pipeline)
    ├── components/
    │   ├── Header.tsx      # Thanh tiêu đề, thông báo trạng thái, nút chuyển đổi Mock
    │   ├── Sidebar.tsx     # Bộ lọc Thành phố, Năm, Metric, Layer bản đồ, Độ mới dữ liệu
    │   ├── OverviewTab/    # Các component cho Tab Tổng quan & EDA
    │   │   ├── KpiCards.tsx
    │   │   ├── ChartsSection.tsx
    │   │   ├── EdaStatsTable.tsx
    │   │   ├── TemporalTrends.tsx
    │   │   ├── RawDataTable.tsx
    │   │   └── DataDiagnostics.tsx
    │   ├── MapTab/         # Các component cho Tab Bản đồ Web GIS
    │   │   ├── MapView.tsx
    │   │   ├── MapLegend.tsx
    │   │   └── PointDetailModal.tsx
    │   ├── PredictionTab/  # Component Tab Dự báo AADT
    │   │   └── PredictionForm.tsx
    │   └── PipelineTab/    # Các component cho Tab Tình trạng Pipeline
    │       ├── PipelineStatus.tsx
    │       └── TrendCharts.tsx
    ├── App.tsx             # Root Component điều phối trạng thái & tab
    ├── main.tsx            # Entry React DOM mount
    └── index.css           # Tailwind directives & CSS toàn cục
```
