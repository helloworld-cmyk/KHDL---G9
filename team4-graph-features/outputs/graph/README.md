# Đồ thị mạng đường và đặc trưng cấu trúc

File này ghi tham số, thời gian chạy và cách tái lập cho `team4-graph-features/outputs/graph/`. Nội dung được notebook `team4-graph-features/gd1.ipynb` cập nhật tự động.

<!-- GD1:START -->
## GĐ 1 — Khởi động trên Zurich

Cập nhật: 2026-11-05T08:21:15+00:00 (UTC)

### Vùng tải

| Thông số | Giá trị |
| :--- | :--- |
| Polygon | `assets/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0.gpkg`, dòng `eFUA_name == "Zurich"` (eFUA_ID 1479, CHE) |
| CRS gốc | ESRI:54009 |
| Buffer | 2,000 m, thực hiện trong EPSG:3035 rồi đổi về EPSG:4326 |
| Diện tích FUA | 2,589.4 km² |
| Diện tích FUA + buffer | 3,270.4 km² |
| Điểm đo | 221/221 vị trí nằm trong polygon |
| File polygon | `team4-graph-features/outputs/graph/shared/geo/fua_buffer_zurich.geojson` |

### Đồ thị

| Thông số | Giá trị |
| :--- | :--- |
| Ngày tải (UTC) | 2026-11-05 14:47:59 |
| Nguồn | Overpass API (tải mới) (`https://lz4.overpass-api.de/api`) |
| network_type | `drive` |
| simplify | `True` |
| Nút / cạnh (MultiDiGraph) | 58,083 / 137,358 |
| Thành phần liên thông yếu | 1 (lớn nhất 100.0% nút) |
| Thành phần liên thông mạnh | 154 (lớn nhất 99.7% nút) |
| File graphml (before) | `team4-graph-features/outputs/graph/cache/graph_before/road_graph_zurich.graphml` (84.7 MiB) |
| File graphml (after) | `team4-graph-features/outputs/graph/cache/graph_after/road_graph_zurich.graphml` (96.1 MiB; 100.8 MB thập phân) |
| Cache OSMnx | `team4-graph-features/outputs/graph/cache/` (không commit) |
| Thời gian tải | 6.9 phút |
| Tốc độ / thời gian | `ox.add_edge_speeds(fallback=50)` + `ox.add_edge_travel_times` |

### Betweenness ước lượng

| Thông số | Giá trị |
| :--- | :--- |
| Hàm | `nx.edge_betweenness_centrality`, `normalized=True` |
| k / seed / weight | 200 / 42 / `length` |
| Đồ thị dùng để chạy | `nx.DiGraph` (đơn, bỏ self-loop, giữ cạnh ngắn nhất khi song song) |
| Cạnh sau khi đơn giản hóa | 136,070 (gộp 1,054 cạnh song song, bỏ 234 self-loop) |
| Thời gian chạy k=200 | 77.4 giây |
| Ước lượng k=1.000 | 6.4 phút |
| Ước lượng Oslo | ~10.6 phút (thô theo tỷ lệ diện tích FUA 1.65×) |
| Ước lượng Hamburg | ~8.0 phút (thô theo tỷ lệ diện tích FUA 1.24×) |
| data_version | `79956ef691d2` |

### Cách chạy lại

1. Chạy notebook `team4-graph-features/gd1.ipynb` từ thư mục bất kỳ trong repo.
2. Nếu `team4-graph-features/outputs/graph/cache/graph_before/road_graph_zurich.graphml` đã có, bước 1.2 đọc lại graphml và không tải OSM.
3. Đặt `FORCE_DOWNLOAD = True` trong cell cấu hình để tải lại từ Overpass API.
4. Nếu Overpass trả 502/429: thử lại sau, thêm mirror vào `OVERPASS_URLS` (wiki OSM, trang *Overpass API*) và tăng `ox.settings.requests_timeout`.
<!-- GD1:END -->



<!-- GD2:START -->
## GĐ 2 — Đặc trưng đồ thị và nối cho 3 thành phố

Cập nhật: 2026-11-04T03:45:05+00:00 (UTC)

### Tham số và kết quả từng thành phố

| Thành phố | FUA (km²) | Nút / cạnh đơn | k | Betweenness length | Betweenness time | Local 2 km | Local 5 km | Closeness (mẫu) | Matched | Tỷ lệ | Ổn định ρ |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Zurich | 2,588 | 58,083 / 136,070 | 1,000 | 6.3 phút | 6.3 phút | 0.6 giây | 3.1 giây | 1.1 phút | 217/221 | 98.2% | 0.9612 |
| Oslo | 4,272 | 47,903 / 102,389 | 1,000 | 5.4 phút | 5.1 phút | 0.7 giây | 3.8 giây | 56.1 giây | 854/861 | 99.2% | — |
| Hamburg | 3,206 | 55,248 / 127,243 | 1,000 | 5.8 phút | 6.0 phút | 0.7 giây | 4.1 giây | 1.0 phút | 355/364 | 97.5% | — |

### Nguồn đồ thị

| Thành phố | Ngày tải (UTC) | Nguồn | network_type | simplify | GraphML |
| :--- | :--- | :--- | :--- | :--- | ---: |
| Zurich | 2026-11-03 16:08:43 | Overpass API (tải mới) (`https://overpass-api.de/api`) | drive | True | 96.1 MiB |
| Oslo | 2026-11-04 09:49:37 | Overpass API (tải mới) (`https://overpass-api.de/api`) | drive | True | 81.0 MiB |
| Hamburg | 2026-11-04 09:56:00 | Overpass API (tải mới) (`https://overpass-api.de/api`) | drive | True | 85.4 MiB |

* Polygon: `assets/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0/GHS_FUA_UCDB2015_GLOBE_R2019A_54009_1K_V1_0.gpkg`, lọc `eFUA_name`; buffer **2.000 m** trong EPSG:3035 rồi đổi về EPSG:4326.
* `k` = 1,000, `seed` = 42; betweenness toàn cục dùng `nx.edge_betweenness_centrality`, `normalized=True`.
* Betweenness cục bộ dùng 1,000 nút nguồn, Dijkstra `cutoff` 2.000 m / 5.000 m; giá trị đã chuẩn hóa theo hướng.
* Closeness là **xấp xỉ** bằng 500 đích lấy mẫu (Dijkstra trên đồ thị đảo), đơn vị 1/m.
* `intersection_density_300m`: số nút bậc vô hướng ≥ 3 trong bán kính 300 m quanh trung điểm cạnh, tính trong EPSG:3035.
* `degree_avg`: bậc vô hướng trung bình của hai đầu cạnh (số nhánh nối vào nút).
* Kiểm tra ổn định: 1000 vs 2000 trên Zurich, ρ = 0.9612146602143833 (yêu cầu > 0,95).
* `data_version` = `79956ef691d2`.

### Cách nối và xử lý hướng

* `osmid` của đồ thị được explode (một cạnh có thể gộp nhiều way), đổi sang chuỗi, rồi nối với `traffic_clean`.
* Một `location_id` có thể khớp nhiều cạnh; đặc trưng được gộp bằng trung bình có trọng số `length`.
* `graph_match_status`: `matched`, `no_osmid`, `osmid_not_in_graph`. Vị trí không nối được vẫn có một dòng, các cột đặc trưng để rỗng.
* Với `flow_scope = one_direction` và hướng `einwärts`/`auswärts`, chọn cạnh có vector `u→v` cùng chiều với vector tới/rời tâm các điểm đo (EPSG:3035). Hướng khác hoặc không xác định: lấy trung bình cả hai chiều và ghi `direction_mode = fallback_both`.
* Đồ thị đơn: giữ cạnh song song ngắn nhất theo `length`, bỏ self-loop.

### Tệp đầu ra

* `team4-graph-features/outputs/graph/shared/graph_features.parquet` — bảng đặc trưng cuối, mỗi `(city, location_id)` một dòng.
* `team4-graph-features/outputs/graph/cache/graphs/road_graph_<city>.graphml` — đồ thị đã tải (có `travel_time`).
* `team4-graph-features/outputs/graph/gd2/figures/gd2_*.png` — tỷ lệ khớp, phân bố đặc trưng, bản đồ centrality, kiểm tra ổn định.
* Cache trung gian: `team4-graph-features/outputs/graph/cache/gd2/` (không commit).

### Cách chạy lại

1. Chạy notebook `team4-graph-features/gd2.ipynb` từ thư mục bất kỳ trong repo.
2. Nếu đã có `road_graph_<city>.graphml`, notebook đọc lại và không gọi OSM.
3. Đặt `FORCE_DOWNLOAD = True` để tải lại đồ thị; `FORCE_FEATURES = True` để tính lại đặc trưng.
4. Overpass lỗi 502/429: notebook tự thử các mirror trong `OVERPASS_URLS`, mỗi mirror 2 lần.
<!-- GD2:END -->

<!-- GD3:START -->
## GĐ 3 — Q1: betweenness và lưu lượng

Cập nhật: 2026-11-04T04:46:19+00:00 (UTC)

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
| ALL (pooled) | motorway | 111 | 0.283 | 0.003 |
| ALL (pooled) | motorway_link | 39 | 0.513 | 0.001 |
| ALL (pooled) | primary | 374 | 0.380 | 0.000 |
| ALL (pooled) | residential | 20 | 0.488 | 0.029 |
| ALL (pooled) | secondary | 521 | 0.469 | 0.000 |
| ALL (pooled) | tertiary | 135 | 0.196 | 0.023 |
| ALL (pooled) | trunk | 166 | 0.278 | 0.000 |
| ALL (pooled) | trunk_link | 44 | 0.200 | 0.193 |
| Hamburg | motorway | 34 | 0.571 | 0.000 |
| Hamburg | primary | 102 | 0.182 | 0.067 |
| Hamburg | secondary | 152 | 0.151 | 0.063 |
| Hamburg | tertiary | 49 | 0.244 | 0.090 |
| Oslo | motorway | 75 | 0.619 | 0.000 |
| Oslo | motorway_link | 32 | 0.600 | 0.000 |
| Oslo | primary | 212 | 0.343 | 0.000 |
| Oslo | secondary | 314 | 0.506 | 0.000 |
| Oslo | trunk | 156 | 0.281 | 0.000 |
| Oslo | trunk_link | 44 | 0.200 | 0.193 |
| Zurich | primary | 60 | 0.091 | 0.488 |
| Zurich | secondary | 55 | 0.424 | 0.001 |
| Zurich | tertiary | 77 | 0.265 | 0.020 |

#### `betweenness_time`

| Thành phố | osm_type | n | ρ | p |
| --- | --- | --- | --- | --- |
| ALL (pooled) | motorway | 111 | 0.451 | 0.000 |
| ALL (pooled) | motorway_link | 39 | 0.634 | 0.000 |
| ALL (pooled) | primary | 374 | 0.498 | 0.000 |
| ALL (pooled) | residential | 20 | 0.390 | 0.089 |
| ALL (pooled) | secondary | 521 | 0.614 | 0.000 |
| ALL (pooled) | tertiary | 135 | 0.350 | 0.000 |
| ALL (pooled) | trunk | 166 | 0.374 | 0.000 |
| ALL (pooled) | trunk_link | 44 | 0.735 | 0.000 |
| Hamburg | motorway | 34 | 0.837 | 0.000 |
| Hamburg | primary | 102 | 0.570 | 0.000 |
| Hamburg | secondary | 152 | 0.383 | 0.000 |
| Hamburg | tertiary | 49 | 0.121 | 0.408 |
| Oslo | motorway | 75 | 0.525 | 0.000 |
| Oslo | motorway_link | 32 | 0.574 | 0.001 |
| Oslo | primary | 212 | 0.470 | 0.000 |
| Oslo | secondary | 314 | 0.583 | 0.000 |
| Oslo | trunk | 156 | 0.406 | 0.000 |
| Oslo | trunk_link | 44 | 0.735 | 0.000 |
| Zurich | primary | 60 | 0.523 | 0.000 |
| Zurich | secondary | 55 | 0.462 | 0.000 |
| Zurich | tertiary | 77 | 0.563 | 0.000 |

Diễn giải nhanh:

* **Hamburg** — `betweenness_length`: motorway ρ=0.571 (n=34), primary ρ=0.182 (n=102), secondary ρ=0.151 (n=152), tertiary ρ=0.244 (n=49).
* **Oslo** — `betweenness_length`: motorway ρ=0.619 (n=75), primary ρ=0.343 (n=212), secondary ρ=0.506 (n=314), trunk ρ=0.281 (n=156).
* **Zurich** — `betweenness_length`: primary ρ=0.091 (n=60), secondary ρ=0.424 (n=55), tertiary ρ=0.265 (n=77).
* **Hamburg** — `betweenness_time`: motorway ρ=0.837 (n=34), primary ρ=0.570 (n=102), secondary ρ=0.383 (n=152), tertiary ρ=0.121 (n=49).
* **Oslo** — `betweenness_time`: motorway ρ=0.525 (n=75), primary ρ=0.470 (n=212), secondary ρ=0.583 (n=314), trunk ρ=0.406 (n=156).
* **Zurich** — `betweenness_time`: primary ρ=0.523 (n=60), secondary ρ=0.462 (n=55), tertiary ρ=0.563 (n=77).

* ρ dương trong **từng cấp đường** cho thấy betweenness mang thông tin ngoài cấp đường.
* So sánh `flow_scope = "all"` với từng `flow_scope` để kiểm tra kết quả có bị trộn loại đo hay không.

### Hình

* `team4-graph-features/outputs/graph/gd3/figures/gd3_scatter_hamburg.png`
* `team4-graph-features/outputs/graph/gd3/figures/gd3_scatter_oslo.png`
* `team4-graph-features/outputs/graph/gd3/figures/gd3_scatter_zurich.png`
* `team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_hamburg.png`
* `team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_oslo.png`
* `team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_zurich.png`

### Bàn giao cho Team 6 và Team 8

* `team4-graph-features/outputs/graph/shared/graph_features.parquet` — mỗi `(city, location_id)` một dòng, đủ cột theo mục 6 kế hoạch.
* `team4-graph-features/outputs/graph/README.md` — tham số, nguồn, thời gian, Q1.
* `team4-graph-features/outputs/graph/gd3/tables/gd3_q1_spearman.csv` — bảng Q1 đầy đủ.
* Lưu ý khi dùng: betweenness là **xấp xỉ bằng mẫu k**; closeness là xấp xỉ bằng mẫu đích; đặc trưng cục bộ dùng cutoff 2 km / 5 km.
<!-- GD3:END -->