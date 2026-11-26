# Đồ thị mạng đường và đặc trưng cấu trúc

## File nộp

| File | Khóa | Ghi chú |
| :--- | :--- | :--- |
| `outputs/graph/graph_features.parquet` | `(city, location_id)` | Bảng đặc trưng cuối, đủ cột bắt buộc; `data_version` = 12 ký tự đầu SHA-256 của `traffic_clean.parquet`. |
| `outputs/graph/road_graph_<city>.graphml` | — | Bản after của đồ thị OSM, đã có `speed_kph`/`travel_time`; file lớn nên không commit (xem `.gitignore`). |
| `outputs/graph/README.md` | — | Tham số polygon/buffer, ngày tải, `network_type`, `simplify`, `k`, `seed`, thời gian tính. |
| `outputs/graph/figures/` | — | Bản đồ centrality và tương quan betweenness–AADT (kèm hình polygon GĐ 1). |

Mã nguồn notebook/script nằm trong `outputs/graph/notebooks/`. Cache trung gian nằm trong `outputs/graph/cache/` (không commit) để chạy lại mà không phải tải OSM hay tính lại betweenness.

File này ghi tham số, thời gian chạy và cách tái lập cho `outputs/graph/`. Nội dung được notebook `outputs/graph/notebooks/gd1.ipynb` cập nhật tự động.

## Bước pipeline `graph` — `assets/graph_features.py` (DU-2.2, 6.2 bước B)

Bước `graph` của `python -m pipeline run` **chỉ nối** đặc trưng cạnh đã tính
offline với `traffic_clean.parquet` mới rồi ghi lại `data_version`; không dựng đồ
thị, không tính betweenness (làm offline). Lệnh:

```bash
python -m assets.graph_features --input <traffic_clean.parquet> --output <W>/outputs/graph
```

Nguồn đặc trưng cạnh là bảng `edges_<slug>.parquet` (cột `u`, `v`, `key`,
`osmids`, `length`, `travel_time`, `geometry` + 7 cột đặc trưng), mặc định ở
`outputs/graph/cache/gd2/`, đổi bằng `--graph-source`. Thành phố chưa có đồ thị thì
không có dòng nào trong đầu ra và không làm pipeline dừng; nếu không thành phố nào
có đồ thị thì lệnh trả mã 10 kèm một dòng lý do.

**Vùng tải N0 khác Team 4.** Đồ thị N0 (`data/network/`, do Thái xuất) dùng vùng
GHSL FUA 2015 + 2 km giao bao lồi trạm AADT + 5 km (`assets/network_n0.py`), còn
các file ở đây (gd1/gd2) dùng FUA + buffer 2 km. Vùng khác nhau nên khi tính lại
đặc trưng trên N0, số nút/cạnh, betweenness, mật độ giao lộ và tỷ lệ khớp sẽ **khác
bản Team 4** đang có; ghi rõ số liệu mới vào README của thư mục đầu ra mỗi lần chạy.
Đồ thị N0 hiện chưa kèm `osmid` (mã way OSM) của từng cạnh nên chưa nối trực tiếp
theo `osmid` được; cần bổ sung cột này khi xuất N0 để sinh `edges_<slug>.parquet`
trên vùng N0.

<!-- GD1:START -->
## GĐ 1 — Khởi động trên Zurich, Oslo, Hamburg

Cập nhật: 2026-11-16T03:37:12+00:00 (UTC)

Cùng một bộ bước chạy cho cả 3 thành phố trong `outputs/graph/notebooks/gd1.ipynb`:
polygon FUA + buffer 2 km → tải đồ thị OSM `drive` (`simplify=True`) → thêm `speed_kph`/`travel_time`
→ đo thời gian `edge_betweenness_centrality` `k=200` và ước lượng `k=1.000`.

### Vùng tải

| Thành phố | FUA (km2) | FUA + buffer (km2) | Điểm đo trong polygon | File polygon |
| :--- | ---: | ---: | ---: | ---: |
| Zurich | 2,589.4 | 3,270.4 | 221/221 | `outputs/graph/shared/geo/fua_buffer_zurich.geojson` |
| Oslo | 4,286.3 | 5,023.8 | 861/861 | `outputs/graph/shared/geo/fua_buffer_oslo.geojson` |
| Hamburg | 3,212.3 | 3,763.7 | 364/364 | `outputs/graph/shared/geo/fua_buffer_hamburg.geojson` |

### Đồ thị

| Thành phố | Ngày tải (UTC) | Nguồn | Nút / cạnh (MultiDiGraph) | Liên thông yếu (lớn nhất) | Liên thông mạnh (lớn nhất) | GraphML before (MiB) | GraphML after (MiB) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Zurich | 2026-11-05 14:47:59 | Overpass API (tải mới) (`https://lz4.overpass-api.de/api`) | 58,083 / 137,358 | 1 (lớn nhất 100.0%) | 154 (lớn nhất 99.7%) | 84.7 | 96.1 |
| Oslo | 2026-11-04 09:49:37 | Overpass API (tải mới) (`https://overpass-api.de/api`) | 47,903 / 104,409 | 1 (lớn nhất 100.0%) | 62 (lớn nhất 99.8%) | 72.1 | 81.0 |
| Hamburg | 2026-11-04 09:56:00 | Overpass API (tải mới) (`https://overpass-api.de/api`) | 55,248 / 131,292 | 1 (lớn nhất 100.0%) | 157 (lớn nhất 99.7%) | 74.8 | 85.4 |

### Trọng số và betweenness

| Thành phố | Cạnh dùng fallback 50 km/h | Cạnh đơn (DiGraph) | Thời gian k=200 | Ước lượng k=1.000 |
| :--- | ---: | ---: | ---: | ---: |
| Zurich | 17/137,358 (0.01%) | 136,070 (gộp 1,054, bỏ 234) | 81.2 giây | 6.8 phút |
| Oslo | 9/104,409 (0.01%) | 102,389 (gộp 1,508, bỏ 512) | 59.2 giây | 4.9 phút |
| Hamburg | 9/131,292 (0.01%) | 127,243 (gộp 2,733, bỏ 1,316) | 75.0 giây | 6.2 phút |

### Tham số chung

* Polygon: `assets/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0.gpkg`, lọc `eFUA_name`; buffer **2.000 m** trong EPSG:3035 rồi đổi về EPSG:4326.
* network_type `drive`, simplify `True`; cache OSMnx `outputs/graph/cache/osmnx/` (không commit).
* Tốc độ / thời gian: `ox.add_edge_speeds(fallback=50)` + `ox.add_edge_travel_times`; chỉ cấp đường không có maxspeed hợp lệ nào mới dùng fallback.
* Betweenness: `nx.edge_betweenness_centrality`, `normalized=True`, weight `length`, seed 42, trên đồ thị đơn (giữ cạnh song song ngắn nhất, bỏ self-loop).
* Ước lượng k=1.000: ngoại suy tuyến tính theo k từ thời gian đo k=200 của chính thành phố đó.
* data_version `6c4f0875dc6d`.

### Cách chạy lại

1. Chạy notebook `outputs/graph/notebooks/gd1.ipynb` từ thư mục bất kỳ trong repo.
2. Nếu `cache/graph_before/road_graph_<city>.graphml` đã có, bước 1.2 đọc lại graphml và không tải OSM.
3. `FORCE_DOWNLOAD = True` để tải lại từ Overpass API; `FORCE_BETWEENNESS = True` để đo lại thời gian betweenness.
4. Nếu Overpass trả 502/429: thử lại sau, thêm mirror vào `OVERPASS_URLS` (wiki OSM, trang *Overpass API*) và tăng `ox.settings.requests_timeout`.
<!-- GD1:END -->















<!-- GD2:START -->
## GĐ 2 — Đặc trưng đồ thị và nối cho 3 thành phố

Cập nhật: 2026-11-16T03:48:26+00:00 (UTC)

GĐ 2 đọc lại artifact đồ thị của GĐ 1 (`cache/graph_after/road_graph_<city>.graphml`), **không tải OSM**.

### Tham số và kết quả từng thành phố

| Thành phố | FUA (km2) | Nút / cạnh đơn | k | Betweenness length | Betweenness time | Local 2 km | Local 5 km | Closeness (mẫu) | Matched | Tỷ lệ | Ổn định ρ |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Zurich | 2,589 | 58,083 / 136,070 | 1,000 | 5.2 phút | 4.7 phút | 0.5 giây | 2.0 giây | 47.6 giây | 217/221 | 98.2% | 0.9614 |
| Oslo | 4,286 | 47,903 / 102,389 | 1,000 | 3.5 phút | 3.6 phút | 0.4 giây | 2.0 giây | 35.4 giây | 854/861 | 99.2% | — |
| Hamburg | 3,212 | 55,248 / 127,243 | 1,000 | 4.1 phút | 5.0 phút | 0.5 giây | 2.6 giây | 43.1 giây | 355/364 | 97.5% | — |

### Nguồn đồ thị (lấy từ GĐ 1)

| Thành phố | Ngày tải (UTC) | Nguồn | network_type | simplify | GraphML |
| :--- | :--- | :--- | :--- | :--- | ---: |
| Zurich | 2026-11-05 14:47:59 | Overpass API (tải mới) (`https://lz4.overpass-api.de/api`) | drive | True | 96.1 MiB |
| Oslo | 2026-11-04 09:49:37 | Overpass API (tải mới) (`https://overpass-api.de/api`) | drive | True | 81.0 MiB |
| Hamburg | 2026-11-04 09:56:00 | Overpass API (tải mới) (`https://overpass-api.de/api`) | drive | True | 85.4 MiB |

* Polygon: `outputs/graph/shared/geo/fua_buffer_<city>.geojson` do GĐ 1 tạo; buffer **2.000 m** trong EPSG:3035 rồi đổi về EPSG:4326.
* `k` = 1,000, `seed` = 42; betweenness toàn cục dùng `nx.edge_betweenness_centrality`, `normalized=True`.
* Betweenness cục bộ dùng 1,000 nút nguồn, Dijkstra `cutoff` 2.000 m / 5.000 m; giá trị đã chuẩn hóa theo hướng.
* Closeness là **xấp xỉ** bằng 500 đích lấy mẫu (Dijkstra trên đồ thị đảo), đơn vị 1/m.
* `intersection_density_300m`: số nút bậc vô hướng ≥ 3 trong bán kính 300 m quanh trung điểm cạnh, tính trong EPSG:3035.
* `degree_avg`: bậc vô hướng trung bình của hai đầu cạnh (số nhánh nối vào nút).
* Kiểm tra ổn định: 1000 vs 2000 trên Zurich, ρ = 0.9614079194858473 (yêu cầu > 0,95).
* `data_version` = `6c4f0875dc6d`.

### Cách nối và xử lý hướng

* `osmid` của đồ thị được explode (một cạnh có thể gộp nhiều way), đổi sang chuỗi, rồi nối với `traffic_clean`.
* Một `location_id` có thể khớp nhiều cạnh; đặc trưng được gộp bằng trung bình có trọng số `length`.
* `graph_match_status`: `matched`, `no_osmid`, `osmid_not_in_graph`. Vị trí không nối được vẫn có một dòng, các cột đặc trưng để rỗng.
* Với `flow_scope = one_direction` và hướng `einwärts`/`auswärts`, chọn cạnh có vector `u→v` cùng chiều với vector tới/rời tâm các điểm đo (EPSG:3035). Hướng khác hoặc không xác định: lấy trung bình cả hai chiều và ghi `direction_mode = fallback_both`.
* Đồ thị đơn: giữ cạnh song song ngắn nhất theo `length`, bỏ self-loop.

### Tệp đầu ra

* `outputs/graph/graph_features.parquet` (hợp đồng backend) và `outputs/graph/shared/graph_features.parquet` (bản sao trong shared/) — bảng đặc trưng cuối, mỗi `(city, location_id)` một dòng, hai bản giống hệt nhau.
* `outputs/graph/cache/graph_after/road_graph_<city>.graphml` — đồ thị GĐ 1 (có `speed_kph`, `travel_time`), GĐ 2 chỉ đọc.
* `outputs/graph/road_graph_<city>.graphml` — bản nộp của cùng đồ thị (copy từ `cache/graph_after/`).
* `outputs/graph/gd2/figures/gd2_*.png` — tỷ lệ khớp, phân bố đặc trưng, bản đồ centrality, kiểm tra ổn định; đồng thời copy sang `outputs/graph/figures/`.
* Cache trung gian: `outputs/graph/cache/gd2/` (không commit).

### Cách chạy lại

1. Chạy `outputs/graph/notebooks/gd1.ipynb` (tạo `cache/graph_after/` + `gd1/meta/`), rồi chạy notebook `outputs/graph/notebooks/gd2.ipynb` từ thư mục bất kỳ trong repo.
2. Nếu cache GĐ 2 còn khớp `graph_after` (mtime + kích thước + `data_version`), notebook đọc lại và không tính lại.
3. Đặt `FORCE_FEATURES = True` để tính lại đặc trưng dù cache còn.
4. GĐ 2 không gọi Overpass; nếu thiếu `graph_after`, chạy lại `gd1.ipynb` trước.
<!-- GD2:END -->

<!-- GD3:START -->
## GĐ 3 — Q1: betweenness và lưu lượng

Cập nhật: 2026-11-16T03:50:30+00:00 (UTC)

### Tập nhãn AADT

* Giữ `ml_label_ok == True`, `metric_type == "AADT"`.
* `months_covered` rỗng hoặc ≥ 9.
* Mỗi `(city, location_id)` lấy **median** các năm; chỉ dùng vị trí nối được đồ thị.

| Thành phố | Nhãn AADT | Nối được | Tỷ lệ |
| --- | --- | --- | --- |
| Zurich | 214 | 210 | 0.981 |
| Oslo | 861 | 854 | 0.992 |
| Hamburg | 364 | 355 | 0.975 |

### Q1 — Spearman ρ theo cấp đường

Bảng dưới dùng `flow_scope = "all"`; chỉ nhóm **n ≥ 20**. Bảng đầy đủ (4 cột betweenness × từng `osm_type` × từng `flow_scope`, kể cả pooled) ở `gd3/tables/gd3_q1_spearman.csv`.

#### `betweenness_length`

| Thành phố | osm_type | n | ρ | p |
| --- | --- | --- | --- | --- |
| ALL (pooled) | motorway | 111 | 0.280 | 0.003 |
| ALL (pooled) | motorway_link | 39 | 0.508 | 0.001 |
| ALL (pooled) | primary | 374 | 0.379 | 0.000 |
| ALL (pooled) | residential | 20 | 0.488 | 0.029 |
| ALL (pooled) | secondary | 521 | 0.465 | 0.000 |
| ALL (pooled) | tertiary | 135 | 0.198 | 0.021 |
| ALL (pooled) | trunk | 166 | 0.288 | 0.000 |
| ALL (pooled) | trunk_link | 44 | 0.171 | 0.268 |
| Hamburg | motorway | 34 | 0.571 | 0.000 |
| Hamburg | primary | 102 | 0.182 | 0.067 |
| Hamburg | secondary | 152 | 0.151 | 0.063 |
| Hamburg | tertiary | 49 | 0.244 | 0.090 |
| Oslo | motorway | 75 | 0.611 | 0.000 |
| Oslo | motorway_link | 32 | 0.594 | 0.000 |
| Oslo | primary | 212 | 0.340 | 0.000 |
| Oslo | secondary | 314 | 0.500 | 0.000 |
| Oslo | trunk | 156 | 0.291 | 0.000 |
| Oslo | trunk_link | 44 | 0.171 | 0.268 |
| Zurich | primary | 60 | 0.091 | 0.487 |
| Zurich | secondary | 55 | 0.426 | 0.001 |
| Zurich | tertiary | 77 | 0.267 | 0.019 |

#### `betweenness_time`

| Thành phố | osm_type | n | ρ | p |
| --- | --- | --- | --- | --- |
| ALL (pooled) | motorway | 111 | 0.450 | 0.000 |
| ALL (pooled) | motorway_link | 39 | 0.630 | 0.000 |
| ALL (pooled) | primary | 374 | 0.497 | 0.000 |
| ALL (pooled) | residential | 20 | 0.402 | 0.079 |
| ALL (pooled) | secondary | 521 | 0.605 | 0.000 |
| ALL (pooled) | tertiary | 135 | 0.368 | 0.000 |
| ALL (pooled) | trunk | 166 | 0.375 | 0.000 |
| ALL (pooled) | trunk_link | 44 | 0.691 | 0.000 |
| Hamburg | motorway | 34 | 0.837 | 0.000 |
| Hamburg | primary | 102 | 0.570 | 0.000 |
| Hamburg | secondary | 152 | 0.383 | 0.000 |
| Hamburg | tertiary | 49 | 0.121 | 0.408 |
| Oslo | motorway | 75 | 0.522 | 0.000 |
| Oslo | motorway_link | 32 | 0.567 | 0.001 |
| Oslo | primary | 212 | 0.460 | 0.000 |
| Oslo | secondary | 314 | 0.567 | 0.000 |
| Oslo | trunk | 156 | 0.408 | 0.000 |
| Oslo | trunk_link | 44 | 0.691 | 0.000 |
| Zurich | primary | 60 | 0.516 | 0.000 |
| Zurich | secondary | 55 | 0.451 | 0.001 |
| Zurich | tertiary | 77 | 0.588 | 0.000 |

Diễn giải nhanh:

* **Hamburg** — `betweenness_length`: motorway ρ=0.571 (n=34), primary ρ=0.182 (n=102), secondary ρ=0.151 (n=152), tertiary ρ=0.244 (n=49).
* **Oslo** — `betweenness_length`: motorway ρ=0.611 (n=75), primary ρ=0.340 (n=212), secondary ρ=0.500 (n=314), trunk ρ=0.291 (n=156).
* **Zurich** — `betweenness_length`: primary ρ=0.091 (n=60), secondary ρ=0.426 (n=55), tertiary ρ=0.267 (n=77).
* **Hamburg** — `betweenness_time`: motorway ρ=0.837 (n=34), primary ρ=0.570 (n=102), secondary ρ=0.383 (n=152), tertiary ρ=0.121 (n=49).
* **Oslo** — `betweenness_time`: motorway ρ=0.522 (n=75), primary ρ=0.460 (n=212), secondary ρ=0.567 (n=314), trunk ρ=0.408 (n=156).
* **Zurich** — `betweenness_time`: primary ρ=0.516 (n=60), secondary ρ=0.451 (n=55), tertiary ρ=0.588 (n=77).

* ρ dương trong **từng cấp đường** cho thấy betweenness mang thông tin ngoài cấp đường.
* So sánh `flow_scope = "all"` với từng `flow_scope` để kiểm tra kết quả có bị trộn loại đo hay không.

### Hình (bản sao ở `outputs/graph/gd3/figures/`)

* `outputs/graph/figures/gd3_scatter_hamburg.png`
* `outputs/graph/figures/gd3_scatter_oslo.png`
* `outputs/graph/figures/gd3_scatter_zurich.png`
* `outputs/graph/figures/gd3_centrality_hamburg.png`
* `outputs/graph/figures/gd3_centrality_oslo.png`
* `outputs/graph/figures/gd3_centrality_zurich.png`

### Bàn giao cho Team 6 và Team 8

* `outputs/graph/graph_features.parquet` (hợp đồng backend) và `outputs/graph/shared/graph_features.parquet` (bản sao trong shared/) — mỗi `(city, location_id)` một dòng, đủ cột theo mục 6 kế hoạch, hai bản giống hệt nhau.
* `outputs/graph/README.md` — tham số, nguồn, thời gian, Q1.
* `outputs/graph/gd3/tables/gd3_q1_spearman.csv` — bảng Q1 đầy đủ; hình trong `outputs/graph/figures/` và `outputs/graph/gd3/figures/`.
* Lưu ý khi dùng: betweenness là **xấp xỉ bằng mẫu k**; closeness là xấp xỉ bằng mẫu đích; đặc trưng cục bộ dùng cutoff 2 km / 5 km.
<!-- GD3:END -->