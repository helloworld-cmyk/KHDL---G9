# User story — Giám sát sức khỏe trạm đo & gợi ý đặt cảm biến tiếp theo

Bản viết lại. Mọi field/số liệu đều lấy từ artifact và code hiện có:

- Dữ liệu: `harmonized_traffic_data/traffic_clean.parquet` (344.193 dòng × 38 cột, 35 TP, 2015–2025), `harmonized_traffic_data/quality_by_city.csv`, `outputs/graph/graph_features.parquet`, `outputs/2025/spatial_layers.geojson`.
- API: `backend/services/traffic.py:19`, `backend/services/layers.py:26`, `backend/services/statistics.py:131`, `backend/config.py:64`.
- Dashboard: `frontend/components/{sidebar,kpi,charts,map,tables,prediction}.py`, `frontend/config.py`.

> Nguyên tắc xuyên suốt: dashboard **không** kết luận ùn tắc. Cả 2 story chỉ dẫn tới hành động **kiểm tra / khảo sát / đặt – khôi phục đếm**, không phán xử "đường này tắc".

---

## 0. Chân dung người dùng

**Persona chính — "chuyên viên quản lý mạng trạm đo & quy hoạch GTVT"**

| Mục | Nội dung |
|---|---|
| Vai trò | Chuyên viên ở sở GTVT / đơn vị vận hành & tư vấn hạ tầng, phụ trách cả **bộ cảm biến** lẫn **hồ sơ khảo sát – đầu tư** |
| Việc được giao | (a) giữ cho mạng trạm đo "khỏe" (không trạm chết/lệch/trùng), (b) đề xuất chỗ cần đặt – khôi phục đếm tiếp theo |
| Câu hỏi mang đến dashboard | "Trạm nào đang cho số liệu đáng ngờ? Và vì vậy chỗ nào đang *thiếu* quan trắc thật để phải đặt đếm bổ sung?" |
| Công cụ quen dùng | Excel + bản đồ; **không** viết SQL, không đọc parquet, không tự chạy notebook |
| Nỗi sợ | (1) lấy số rác (trạm kẹt, trạm dời, giá trị lặp) đưa vào hồ sơ; (2) tưởng "vắng xe" trong khi thật ra là **thiếu trạm** |
| Được coi là xong việc khi | Trong ~30 phút có (a) danh sách "trạm cần xác minh" và (b) shortlist "đoạn nên đặt đếm bổ sung", mỗi dòng kèm bằng chứng + caveat, xuất được bảng đưa sếp |

**Persona phụ:** nhà nghiên cứu/giảng viên cần bộ 35 TP chuẩn hóa, tái lập được (`data_version`, `quality_flags`).

**Anti-persona:** kỹ sư dữ liệu/ML (đọc parquet trực tiếp) và lãnh đạo cần "một con số ùn tắc duy nhất" — dashboard cố tình không đưa ra.

---

## US-1 — Giám sát sức khỏe các trạm đo

> **Là** chuyên viên quản lý mạng trạm đo, **tôi muốn** nhìn ra ngay trạm/điểm đo nào đang cho **số liệu đáng ngờ hoặc không phải số đếm thực địa** (trạm kẹt giá trị, trạm bị dời, dữ liệu lặp, mất metadata, phần lớn là `modelled/proxy/provider_estimated`), **để** loại chúng khỏi shortlist và cử người xác minh — tránh kết luận sai vì dữ liệu rác.

### Nơi thao tác trên dashboard

Thanh bên chọn **City / Year / metric_type / flow_scope** (`sidebar.py:16-24`) → dải KPI (`kpi.py`) → cột **Quality flags** (`charts.py:48-51`) → click điểm để mở popup (`map.py:111-119`, `tables.py:13`).

### Bảng "dấu hiệu trạm hỏng" — field thật, chỗ thật

| Dấu hiệu | Field / nơi thấy | Cách đọc |
|---|---|---|
| Cảm biến kẹt / giá trị lặp lại | `quality_flags` có `same_value_copies` (43.859 dòng toàn cục; riêng Montpellier 40.310) | Cùng một AADT lặp ở nhiều kỳ → nghi trạm không cập nhật |
| Bản ghi copy cấu trúc | `quality_flags` có `duplicate_key` (46.196 dòng; Montpellier 40.310, Madrid 3.266) | Khoá bị trùng → cẩn thận khi đếm/gộp |
| Trạm bị di chuyển | `quality_flags` có `station_moved` (8.481 dòng; London 3.597, Birmingham 945, Luxembourg 880) | Toạ độ đổi giữa các kỳ → so sánh theo thời gian mất ý nghĩa |
| Giá trị "mang sang" từ kỳ trước | `quality_flags` có `carried_forward` (59.556 dòng; London 43.287) | Số không được đo lại mà lấy lại kỳ cũ |
| Suy từ trạm lân cận | `quality_flags` có `derived_from_neighbour` (5.820; London 4.254) | Không phải đếm tại chỗ |
| ID không ổn định qua năm | `quality_flags` có `id_not_stable_across_years` (1.050; Geneva) | Nối chuỗi theo `location_id` sẽ sai |
| Đổi cấu hình mạng | `quality_flags` có `network_change` (632; Luxembourg) | Ngắt tính liên tục của trạm |
| Không phải quan trắc thật | `data_kind` ∈ {`modelled`, `proxy`, `provider_estimated`} | Amsterdam/Marseille **toàn bộ modelled**; Helsinki/Malmö `proxy`; London `provider_estimated` 67,1% (2025) |
| Mất metadata OSM | `osm_lanes` / `osm_maxspeed` = null (KPI "Missing lanes / maxspeed", `kpi.py:25-26`) | Chất lượng mô tả đoạn yếu |
| Mất nhãn ML | `ml_label_ok` = false (KPI `kpi.py:24`) | Dòng không dùng được làm nhãn huấn luyện |
| Không ghép được OSM | `osm_match_status` ∈ {`no_candidate`, `not_run`} (KPI "OSM matched" `kpi.py:21-23`) | Không có ngữ cảnh đường |
| Độ phủ ngày/tháng | `months_covered`, `n_valid_days`/`n_expected_days`, `coverage_known` (có trong `/traffic`, `traffic.py:22-26`) | **Chỉ 10/35 TP** có `coverage_known > 0` |

### Đã có sẵn nguồn tổng hợp — nhưng chưa dùng hết

`harmonized_traffic_data/quality_by_city.csv` (artifact bắt buộc, backend đã nạp) **đã có sẵn từng chỉ số sức khỏe theo thành phố**: `osm_matched`, `coverage_known`, `median_months_covered`, `ml_label_ok`, `duplicate_key_rows`, `same_value_copies_rows`, `station_moved_rows`, `data_kinds`.

Đối chiếu nhanh chất lượng (đọc trực tiếp file):

| Thành phố | ml_label_ok | data_kinds | same_value_copies_rows | station_moved_rows | coverage_known |
|---|---|---|---|---|---|
| Amsterdam | 0,00 | modelled | 0 | 0 | 0 |
| Marseille | 0,00 | modelled | 287 | 0 | 0 |
| Montpellier | 0,22 | observed | **40.310** | 0 | 0 |
| London | 0,34 | observed;provider_estimated | 0 | **3.597** | 0 |
| Edinburgh | 0,28 | observed;provider_estimated | 0 | 507 | 0 |
| Luxembourg | 1,00 | observed | 0 | 880 | **1 (12 tháng)** |
| Madrid | 0,96 | observed | 3.220 | 828 | 1 (12 tháng) |
| Zurich | 1,00 | observed | 0 | 66 | 1 (12 tháng) |

→ Amsterdam/Marseille (**toàn bộ modelled**) và Montpellier (**40.310 dòng trùng giá trị**) là 2 ca "trạm/mạng không khỏe" điển hình nhất, xếp hạng được **ngay từ artifact đang có**, không cần dữ liệu mới.

### Hành động sau khi phát hiện

1. Gắn cờ "cần xác minh" cho trạm/đoạn đó; tách riêng khỏi phần `observed` sạch.
2. Đối chiếu với đơn vị vận hành: ngày đo, vị trí, lịch hiệu chuẩn (`station_moved`, `carried_forward`).
3. Loại khỏi bảng xếp hạng/so sánh liên thành phố đến khi có `observed` sạch.
4. Ghi caveat vào hồ sơ; nếu trạm "thiếu trạm" thay vì "trạm hỏng" → chuyển sang **US-2**.

### Định nghĩa "xong việc"

Trong ~30 phút lọc được danh sách đoạn có ≥1 cờ nghi vấn **kèm lý do cụ thể từng trường**, xuất bảng "trạm cần xác minh" đưa sếp/đơn vị vận hành.

### Trung thực phạm vi

Dashboard **chưa có màn hình riêng** cho quản lý mạng trạm. Hiện mới: dải KPI (`kpi.py:24-26`), biểu đồ **Quality flags** (`charts.py:48-51`), và `quality_flags` trong popup (`tables.py:6`). Thêm nữa, `app.py:100-103` mới bật cảnh báo cho **đúng 2/13 cờ** (`same_value_copies`, `station_moved` — `config.py:22-25`), trong khi dữ liệu có 13 loại cờ. Muốn US-1 thành màn hình thực thụ (bảng lọc theo cờ, đếm theo TP/năm) thì cần: **backend expose thêm các cột của `quality_by_city.csv`** + **một view bảng** — không cần artifact mới. Đừng hứa trước trong demo.

---

## US-2 — Gợi ý vị trí đặt cảm biến/đếm xe tiếp theo

> **Là** chuyên viên quy hoạch/đầu tư, **tôi muốn** thấy những đoạn **quan trọng trong mạng và/hoặc có lưu lượng cấu trúc lớn nhưng đang thiếu quan trắc thật** (không có `observed`, AADT bất thường thấp, mất metadata), **để** đề xuất danh sách ưu tiên **đặt – khôi phục đếm bổ sung**, thay vì suy luận "vắng xe" từ dữ liệu thiếu.

### Nơi thao tác trên dashboard

Tab **Bản đồ** → bật **Graph centrality (Team 4)** (`sidebar.py:33`) → chọn **tô màu theo Graph** (`map.py:64-76`) → click xem popup (`map.py:111-119`) → đối chiếu **boxplot AADT theo `osm_type`** (`charts.py:41`) và **bảng EDA theo cấp đường** (`charts.py:53-60`).

### Tiêu chí "ứng viên đặt đếm" (ghép được từ field thật)

1. `betweenness_length` **thuộc nhóm cao** so với toàn mạng cùng thành phố (vai trò huyết mạch) — field của lớp graph (`layers.py:26-28`).
2. **Nhưng** AADT **dưới trung vị cùng `osm_type`**, **hoặc** không có `observed` (`data_kind` toàn `modelled/proxy/provider_estimated` — xem US-1), **hoặc** thiếu `osm_lanes`/`osm_maxspeed`.
3. `intersection_density_300m` **cao** (nút giao dày → nhiều luồng, ít trạm phủ).
4. **Không** mang `station_moved`/`same_value_copies` (thiếu trạm thật, không phải trạm hỏng — nếu hỏng thì về US-1).
5. Ưu tiên thêm nếu điểm nằm trong **LISA HH** (Team 5) — vùng lưu lượng cao tập trung, chỉ có ở London/Madrid 2025.

### Ví dụ chạy được ngay (đã đối chiếu số thật)

| Điểm đo | Tên | `osm_type` | làn | `osm_maxspeed` | `betweenness_length` | percentile | AADT 2025 |
|---|---|---|---|---|---|---|---|
| **0403920** | Veddeler Straße | secondary | 2 | 50 | 0,0567 | ~top 0,3% | 15.100 / 16.700 (theo chiều) |
| **0309920** | Wilhelmsburger Brücke | tertiary | 2 | **null** | 0,0549 | ~top 0,9% | 6.400 / 6.900 (theo chiều) |

Đối chiếu: **median AADT Hamburg 2025 = 17.750** (290 bản ghi AADT, `flow_scope` mọi loại; nếu lọc riêng `whole_road` thì 150 bản ghi, median 13.050). Cả 2 điểm đều **centrality cao nhưng AADT dưới trung vị**; đoạn sau còn **thiếu `osm_maxspeed`** → đúng dạng "nghi thiếu trạm chứ không phải vắng xe".

### Hành động

1. Xuất shortlist 5–10 đoạn kèm **centrality percentile + AADT + cờ thiếu dữ liệu**.
2. Với đoạn chưa có `observed`, có thể dùng **tab Dự báo AADT** (`prediction.py`) để ước lượng **kèm cảnh báo ngoài miền** — *chỉ khi* model bàn giao.
3. Ghi rõ **AADT ≠ congestion**, không kết luận ùn tắc.
4. Chuyển danh sách cho đơn vị vận hành/khảo sát.

### Định nghĩa "xong việc"

Trong ~30 phút có bảng 5–10 đoạn **"centrality cao – quan trắc mỏng"** kèm bằng chứng từng trường và caveat, sẵn sàng vào hồ sơ đề xuất đặt đếm.

### Giới hạn thật — phải nói đúng khi demo (rất dễ bị hỏi khó)

- **Mới có 3/35 thành phố.** `outputs/graph/graph_features.parquet` chỉ phủ **Zurich, Oslo, Hamburg** (1.446 dòng). Ngoài 3 TP này, bật lớp Graph sẽ báo không khả dụng — US-2 chỉ chạy đúng ở đây cho tới khi Team 4 mở rộng.
- **Chưa có lớp "đoạn đường KHÔNG có trạm".** Cả `/traffic`, lớp graph (Team 4) lẫn lớp spatial (Team 5) đều khoá theo `location_id` — tức **chỉ mô tả trạm đã tồn tại**. Vì vậy hệ thống hiện **chỉ xếp hạng được chỗ đã có trạm nhưng dữ liệu mỏng**, **chưa** đề xuất được vị trí "mặt đường trắng" (greenfield). Muốn trả lời đúng nghĩa "đặt cảm biến ở đoạn mới" thì **phải bổ sung một artifact đoạn-đường-không-trạm** (ví dụ cạnh đồ thị OSM chưa gắn `location_id`). Đây là **khoảng trống dữ liệu**, không phải lỗi hiển thị.
- **Đồ thị chỉ có 2 cấp "đậm/nhạt" đúng nghĩa.** `betweenness_local_2km/5km` nhiều giá trị 0 và `closeness_avg` là xấp xỉ (`mock-slide.md`); nên lấy `betweenness_length`/`betweenness_time` làm chỉ số chính.

---

## Phụ lục A — Số liệu đã kiểm chứng (đối chiếu artifact)

| Số liệu | Giá trị | Nguồn |
|---|---|---|
| `traffic_clean.parquet` | 344.193 dòng × 38 cột, 35 TP, 2015–2025 | file |
| KPI Hamburg 2025, AADT (mọi `flow_scope`) | 290 bản ghi, median **17.750** | `traffic_clean` |
| KPI Hamburg 2025, AADT `whole_road` | 150 bản ghi, median 13.050 | `traffic_clean` |
| Hamburg 2025: `ml_label_ok` / OSM matched / thiếu lanes / thiếu maxspeed | 100% / 99,0% / 10 / 18 | `traffic_clean` |
| London 2025 | 6.135 bản ghi, `observed` **32,9%**, `ml_label_ok` 32,9% | `traffic_clean` |
| Madrid 2025 | 10.110 bản ghi, `observed` 100%, `ml_label_ok` 94,4% | `traffic_clean` |
| Tổng cờ: `carried_forward` / `duplicate_key` / `same_value_copies` / `station_moved` | 59.556 / 46.196 / 43.859 / 8.481 | `traffic_clean` |
| TP chỉ có `coverage_known > 0` | **10/35** | `quality_by_city.csv` |
| `graph_features.parquet` | 1.446 dòng, 3 TP (Zurich/Oslo/Hamburg) | file |
| `spatial_layers.geojson` (Team 5) | **chỉ** London 2025 (1.939 điểm) + Madrid 2025 (4.402 điểm) | file |
| `outputs/ml/` | **không tồn tại** → `/predict` trả 503 `model_not_loaded` | `backend/config.py:72`, `prediction.py:37` |

## Phụ lục B — Lỗi & ràng buộc phải sửa/nói rõ khi demo

1. **Lớp Graph đang tô màu sai thầm lặng (chặn US-2).** `map.py:16` khai báo `GRAPH_COLS = ["betweenness","degree","closeness","density"]`, nhưng API trả `betweenness_length`, `degree_avg`, `closeness_avg`, `intersection_density_300m` (`backend/services/layers.py:26-28`). Không cột nào khớp → `graph_col = None` (`map.py:73-76`) → `_color` rơi xuống nhánh AADT **không cảnh báo**; popup 4 trường centrality luôn "Chưa rõ" (`tables.py:5-8`). Người xem tưởng đang xem centrality trong khi thực ra là AADT. **Phải sửa trước khi demo US-2** — đây là điều kiện tiên quyết.
2. **`limit` 5.000 cắt dữ liệu.** London 2025 có 6.135 bản ghi, Madrid 2025 có 10.110 > 5.000 → mọi kết luận "trạm hỏng"/"thiếu trạm" chỉ đúng trên phần đã tải. Dashboard đã có cảnh báo (`kpi.py:10-12`) và trường `truncated` từ API — phải nói rõ khi demo.
3. **Phủ lớp phân tích chưa đủ 35 TP:** graph 3 TP, spatial 2 TP, predict chưa có model. Các nút bật/tắt lớp đã tự khoá theo capability (`sidebar.py:28-34`) nhưng nên chủ động nêu.
4. **Cảnh báo cờ chất lượng chưa đủ.** UI mới warn 2/13 cờ (`config.py:22-25`) dù dữ liệu có 13 loại và `quality_by_city.csv` đã tổng hợp sẵn — nêu như "việc còn lại", không hứa trước.
5. Luôn tách **`observed`** khỏi `modelled/proxy/provider_estimated` trong mọi bảng shortlist — ranh giới giữa "phát hiện thật" và "phát hiện trên dữ liệu suy diễn".
