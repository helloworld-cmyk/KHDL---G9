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
   - **Lớp AADT toàn mạng (F1)**: dự báo AADT cho mọi cạnh của mạng `drive` kèm khoảng 80% (CQR); chú giải ghi độ phủ thực 78,5% (spatial CV, ngưỡng G2 75–85%); cạnh ngoài phạm vi model tô xám, ghi rõ "ngoài phạm vi model"; loại đường có độ phủ spatial dưới 75% (`service`, `trunk_link`, `primary_link`) có viền tím đứt nét và nhãn "khoảng kém tin cậy".
   - Tooltip hover hiển thị nhanh `location_id` và giá trị AADT.
   - Click chọn điểm/cạnh để mở chi tiết; cạnh F1 hiện thêm q10–q90 và độ rộng khoảng.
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

5. **Màn hình quy hoạch (giai đoạn 3)**:
   - **Rà soát chất lượng trạm (F5)**: khung chung cho màn hình F5, giữ nguyên phần so sánh hai năm.
   - **Bối cảnh thành phố**: route và khung chung; các khối chỉ số lưu lượng, giá nhiên liệu, số xe/1000 dân, dân số, GDP, NO2 chờ nối API.
   - **Điểm nghẽn tiềm năng (F8)**: bản đồ trạm tô theo V/C, cạnh/nút của lát cắt nhỏ nhất tô đậm, nút cổ chai ẩn (M3) đánh dấu tím khi release có `/bottleneck/nodes`, thanh trượt K và g, bảng 20 điểm nghẽn đầu kèm lý do.
   - **Phân bổ máy đếm (F2)**: bảng số máy hiện có và số máy đề xuất thêm theo sáu tầng đường cho Vienna, Zurich, Hamburg và Oslo. Bảng dùng bản chốt AADT 2025 với ngân sách 25 máy mỗi thành phố, theo phạm vi MI-4.1. Màn hình ghi lý do giới hạn từ phép thử cùng số máy.
   - Khi cập nhật bộ kết quả F2 đã chốt, sao chép nguyên tệp `../outputs/placement/allocation.csv` vào `src/components/PlacementTab/allocation.csv`. Test dashboard đối chiếu hai bản.
   - Điều hướng bằng hash (`#/quality`, `#/context`, `#/bottleneck`, `#/placement`) để link chia sẻ được và nút Back hoạt động.

6. **Chế độ Mock Data độc lập**:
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
    │   ├── timeutil.ts     # Xử lý múi giờ Việt Nam (UTC+7), thời lượng
    │   ├── routing.ts      # Bảng route hash + parse route
    │   ├── useHashRoute.ts # Hook route/điều hướng
    │   ├── geo.ts          # GeoJSON → Leaflet, thang màu F1
    │   └── bottleneck.ts   # V/C, xếp hạng, lý do điểm nghẽn F8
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
    │   ├── MapTab/         # Các component cho Tab Bản đồ Web GIS (dùng lại cho F8)
    │   │   ├── MapView.tsx     # điểm trạm, lớp F1, lớp phủ cạnh/điểm
    │   │   ├── MapLegend.tsx   # chú giải AADT, F1 và V/C
    │   │   └── PointDetailModal.tsx
    │   ├── Screen/         # Khung chung ScreenFrame + trạng thái capability (LA-3.1)
    │   ├── HealthTab/      # Trang "Sức khỏe trạm" + khung F5
    │   ├── BottleneckTab/  # Màn hình F8 (V/C, lát cắt, thanh trượt K/g)
    │   ├── PredictionTab/  # Component Tab Dự báo AADT
    │   │   └── PredictionForm.tsx
    │   └── PipelineTab/    # Các component cho Tab Tình trạng Pipeline
    │       ├── PipelineStatus.tsx
    │       └── TrendCharts.tsx
    ├── App.tsx             # Root Component điều phối trạng thái & tab
    ├── main.tsx            # Entry React DOM mount
    └── index.css           # Tailwind directives & CSS toàn cục
```
