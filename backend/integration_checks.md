# Báo cáo kiểm tra tích hợp, backend Team 7

Mọi số liệu dưới đây là kết quả của các lệnh đã chạy thật, ghi lại ngày 2026-11-08. Mục nào chưa chạy được vì thiếu output của team khác thì ghi rõ "chưa kiểm chứng" kèm tên artifact còn thiếu.

## Môi trường

| Mục | Giá trị |
|---|---|
| Nhánh / commit gốc | `team7-backend`, tách từ `master` tại `4f50819` (2026-11-05). Code backend chưa được commit |
| Python | 3.11.9 (`.venv-311`), Windows 11 |
| Thư viện chính | fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, pydantic 2.14.3, pandas 2.3.3, pyarrow 23.0.1, geopandas 1.2.0, shapely 2.2.0 |
| Dữ liệu | `traffic_clean.parquet`: 344.193 dòng, 35 thành phố, `data_fingerprint` `6c4f0875dc6d` (khớp `SHA256SUMS`) |
| Contract | 1.3.0 (`backend/openapi.json`, `backend/CHANGELOG_CONTRACT.md`) |

## Lệnh tái lập

Chạy từ gốc repo:

```powershell
.\.venv-311\Scripts\python.exe -m pytest backend/tests                    # unit test và test trên dữ liệu thật
.\.venv-311\Scripts\python.exe -m backend.scripts.integration_check       # bảng 1 và bảng 2 dưới đây
.\.venv-311\Scripts\python.exe -m backend.scripts.benchmark --spawn       # bảng 3 (tự khởi động uvicorn ở cổng 8765)
```

Kết quả `pytest` lần chạy cuối (Giai đoạn 5, sau khi tích hợp Team 2): **126 passed** (cảnh báo duy nhất là StarletteDeprecationWarning gợi ý dùng `httpx2`). `integration_check` cho 15/15 mục chạy được đều đạt (bảng 1).

Phần đọc layer Team 5 mới được kiểm thử trên **fixture giả** (`backend/tests/fixtures/FAKE_spatial_layers.geojson`, tạo bằng cùng lệnh ghi file của `assets/spatial_analysis.py`), qua `backend/tests/test_layers.py`. Chưa kiểm thử trên file thật vì Team 5 chưa bàn giao.

## 1. Integration checks (spec mục 8)

Script chạy app thật, gồm cả bước nạp và kiểm định dữ liệu lúc khởi động, trên dữ liệu thật qua lớp HTTP (TestClient).

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| GET /health -> 200 | ĐẠT | status=degraded, rows_loaded=344193, cities_loaded=35, model_loaded=False, capabilities.eda=true, missing=temporal_panel:not_found, temporal_summary:not_found, graph_features:not_found, spatial_layers:not_found, model_pipeline:not_found, model_schema:not_found |
| rows_loaded khớp parquet | ĐẠT | 344193 vs 344193 |
| GET /cities -> 200, 35 thành phố | ĐẠT | 35 thành phố, khớp tập `city` của parquet |
| GET /traffic?city=London&year=2025 -> 200 | ĐẠT | total=6135 (parquet 6135), returned=5000, truncated=True, unit=vehicles_per_day |
| GET /stats/eda?city=London -> 200, khớp `eda_summary.json` từng trường | ĐẠT | 21 dòng API = 21 dòng file; `data_version` file `6c4f0875dc6d` = parquet |
| GET /stats/eda lọc metric_type + flow_scope | ĐẠT | Madrid AAWT whole_road: 14 dòng API = 14 dòng file |
| GET /stats/eda?city=Amsterdam -> 404 not_found | ĐẠT | Team 2 không có thống kê cho Amsterdam; `details.available` = 30 thành phố |
| Toàn bộ 749 dòng EDA của 30 thành phố khớp file (pytest `test_every_eda_row_matches_the_team2_file`) | ĐẠT | 30/30 thành phố trả 200, danh sách dòng bằng đúng `by_city_road_type` |
| GET /stats/temporal -> 200 hoặc 503 có lý do | ĐẠT (503) | artifact_unavailable, temporal_panel:not_found, temporal_summary:not_found |
| GET /layers/clusters -> 200 | **Chưa kiểm chứng, thiếu `outputs/2025/spatial_layers.geojson` (Team 5)** | Hiện trả 503 artifact_unavailable, spatial_layers:not_found |
| GET /layers/lisa -> 200 | **Chưa kiểm chứng, thiếu `outputs/2025/spatial_layers.geojson` (Team 5)** | Hiện trả 503 artifact_unavailable, spatial_layers:not_found |
| GET /layers/graph | **Chưa kiểm chứng, thiếu `outputs/graph/graph_features.parquet` (Team 4, file mới có ở nhánh `feature/team4-graph-features`)** | Hiện trả 503 artifact_unavailable, graph_features:not_found |
| POST /predict -> 200 hoặc 503 | ĐẠT (503) | model_not_loaded, thiếu `outputs/ml/model_pipeline.joblib` và `model_schema.json` (Team 6) |
| Không trộn city/year/metric_type, unit luôn vehicles_per_day | ĐẠT | 6/6 truy vấn: London 2025 AADT, Madrid 2024 AAWT, Stockholm 2020 AAWT_as_AADT, Helsinki 2019 AADT_weekday_proxy, Amsterdam 2019 AADT_modelled, Vienna 2023 TR_AAWT |
| Khóa trùng chỉ có khi nguồn gắn `duplicate_key`; `ml_only` không có khóa trùng | ĐẠT | 5.234 dòng trùng khóa trong các trang trả về (Montpellier 2024, Madrid 2025, Toulouse 2022, Marseille 2020, mọi metric) đều có `duplicate_key`; `ml_only` Montpellier: 0 khóa trùng |
| Đối chiếu ≥ 5 bản ghi API với parquet | ĐẠT | 7 bản ghi (8 dòng), xem bảng 2 |
| Đối chiếu 1 điểm trên GeoJSON | **Chưa kiểm chứng, thiếu `outputs/2025/spatial_layers.geojson` (Team 5)** | |

Ghi chú: ở lần chạy đầu, mục đối chiếu báo "KHÔNG ĐẠT". Nguyên nhân là lỗi trong chính script kiểm tra: hàm so sánh coi `pd.NA` của parquet khác `null` của API. API trả `null` là đúng. Sau khi sửa hàm so sánh, mục này đạt; không có thay đổi nào ở code của API.

## 2. Đối chiếu bản ghi API với parquet

Parquet được đọc lại độc lập bằng `pyarrow`, không đi qua `backend.loaders`. Mỗi bản ghi được lấy qua `GET /traffic` với `city`, `year`, `metric_type`, `geometry_mode=full` và một `bbox` rất nhỏ bao quanh điểm đại diện. Phép so sánh gồm mọi trường của mode `point` và `full`: `value`, `data_kind`, `flow_scope`, `quality_flags`, `ml_label_ok`, các trường `osm_*`, `months_covered`, `coverage_known`, `lon`/`lat`, `s85`, `tr_pct` và các trường còn lại. Missing của parquet phải ra `null`, không được ra 0.

| Bản ghi | Khóa (city, location_id, year, direction, metric_type) | Dòng parquet | Dòng API | Trường lệch |
|---|---|---|---|---|
| Mẫu spec 5.3, provider_estimated, carried_forward | London, 18066, 2025, both, AADT | 1 | 1 | không |
| no_candidate, OSM null | London, 16012, 2025, both, AADT | 1 | 1 | không |
| Dòng "Totalt" (source_total_of_directions) | Stockholm, 01035051\|segment:18473846_0.0_0.8918862, 2024, both, AAWT_as_AADT | 1 | 1 | không |
| proxy | Helsinki, A01, 2024, both, AADT_weekday_proxy | 1 | 1 | không |
| modelled, `location_id` suy từ geometry | Marseille, 394094_226197\|both, 2020, both, AADT_modelled | 1 | 1 | không |
| Cặp trùng khóa (duplicate_key) | Madrid, 3407, 2025, unknown, AADT | 2 | 2 | không (đúng thứ tự nguồn) |
| partial_year_jan_nov, có months_covered | Milan, 57, 2024, unknown, AADT | 1 | 1 | không |

## 3. Hiệu năng sau warm-up

**Cách đo:**
- `python -m backend.scripts.benchmark --spawn` gọi uvicorn thật qua HTTP trên `127.0.0.1`.
- Mỗi truy vấn chạy 3 lần warm-up rồi đo 20 lần; mọi request đi trên một kết nối keep-alive.
- Thời gian tính từ lúc gửi request đến khi đọc xong body, tức là gồm cả thời gian truyền body.

**Ghi chú về kết nối mới:** nếu mỗi request mở kết nối mới từ Python trên Windows (`urllib` hoặc `http.client`), mỗi lần tốn thêm khoảng 15–16 ms ở phía client, kể cả với `/health`. Nguyên nhân là socket connect có timeout phải chờ một tick timer 15,6 ms của Windows; `urllib` còn đọc cấu hình proxy từ registry mỗi lần gọi. Đo bằng `curl` (kết nối mới) thì `/health` chỉ mất 2,7 ms, và London 2025 (5.000 record) mất 53,9 ms. Vì vậy 15–16 ms này là chi phí của client, không phải của server. Thư viện `requests` (client của Team 8) không gặp vấn đề này. Đo `/health` (median 30 lần):
- `requests.get`, kết nối mới mỗi lần: 2,4 ms;
- `requests.Session()`: 1,6 ms;
- `Session` với `trust_env=False`: 1,1 ms.

| Truy vấn | Record | Kích thước | Median (ms) | p95 (ms) | Max (ms) | Đạt < 100 ms (median) |
|---|---|---|---|---|---|---|
| `/health` | | 1,2 KB | 0,8 | 1,6 | 1,6 | đạt |
| `/cities` | 35 | 11 KB | 1,0 | 1,8 | 2,0 | đạt |
| `/traffic?city=Vienna&year=2024` | 280 | 129 KB | 5,7 | 7,7 | 8,7 | đạt |
| `/traffic?city=London&year=2025&metric_type=AADT` | 2.045 | 972 KB | 25,0 | 28,0 | 38,2 | đạt |
| `... &bbox=-0.2,51.45,0.0,51.55` | 645 | 307 KB | 13,7 | 16,2 | 29,9 | đạt |
| `/traffic?city=London&year=2025` | 5.000 (cắt từ 6.135) | 2,4 MB | 55,1 | 82,7 | 98,9 | đạt |
| `/traffic?city=Madrid&year=2025&metric_type=AADT` | 5.000 (cắt từ 5.055) | 2,4 MB | 54,7 | 76,3 | 96,9 | đạt |
| `... Madrid ... &geometry_mode=full` | 5.000 LineString | 4,3 MB | 159,3 | 186,9 | 190,9 | **không đạt** |
| `/traffic?city=Marseille&year=2020&metric_type=AADT_modelled&geometry_mode=full` | 5.000 LineString | 4,6 MB | 197,9 | 220,4 | 220,6 | **không đạt** |
| `/traffic?city=London&ml_only=true&coverage_ok=true&limit=100` | 100 | 46 KB | 12,0 | 13,4 | 13,6 | đạt |
| `/traffic?city=Atlantis` (404) | | 0,1 KB | 1,2 | 2,1 | 2,7 | đạt |
| `/stats/eda?city=London` | 21 | 6 KB | 1,1 | 2,2 | 2,6 | đạt |
| `/stats/eda?city=Montpellier` | 72 | 20 KB | 1,2 | 2,3 | 2,4 | đạt |

**Kết luận:**
- Mọi truy vấn ở mode `point` (mặc định), kể cả khi trả đủ 5.000 record, có median dưới 100 ms.
- Mode `full` với 5.000 đường (4,3–4,6 MB) mất 160–200 ms, **chưa đạt** mục tiêu. Theo quyết định (a), giữ nguyên và khuyến nghị chỉ dùng `full` với bộ lọc hẹp (README).
- `/stats/eda` mất khoảng 1 ms.
- Bảng trên là lần đo ở Giai đoạn 5, sau khi tích hợp Team 2. Code `/traffic` không đổi kể từ Giai đoạn 3, và số đo traffic lệch so với lần đo đó dưới 10%.

**Thời gian xử lý trước tối ưu,** đo trong tiến trình cho 5.000 record:
- `frame_to_records` (Arrow `to_pylist`): 75,8 ms; Pydantic validate với kiểu union: 55,6 ms; FastAPI validate và serialize thêm một lần nữa.
- Kết quả HTTP lúc đó: 150 ms (point) và 307–337 ms (full).

**Đã tối ưu:**
1. Map record theo từng cột: 7,5 ms, cho kết quả giống hệt (đã so bằng `==`).
2. Geometry dùng `shapely.to_geojson`, cho kết quả giống hệt `mapping`.
3. Mỗi mode dùng một model response riêng, không dùng kiểu union.
4. Router trả bytes đã được Pydantic serialize, FastAPI không validate lần hai.

Pydantic vẫn là lớp kiểm tra contract duy nhất của mọi response.

**Timeout:**
- Giới hạn response: tối đa 5.000 record (413 nếu `limit` > 5000).
- Không thêm middleware timeout. Lý do: các handler là hàm đồng bộ chạy trong threadpool, mà anyio không dừng được thread đang chạy, nên timeout chỉ có thể trả lỗi *sau khi* công việc đã xong.
- Thời gian xử lý bị chặn bởi thiết kế (lọc trong bộ nhớ, tối đa 5.000 record); trường hợp xấu nhất đo được là 218,6 ms.
- Client Team 8 đặt timeout 15 giây (`API_TIMEOUT`).

## 4. Đối chiếu contract

- `backend/openapi.json` được sinh từ chính app. Test `test_openapi_file_is_current` báo lỗi nếu file lệch với code.
- `mock_samples/cities.json`, `traffic.json` (Team 1) và `stats_eda.json` (Team 2) được sinh từ dữ liệu thật qua cùng bước nạp và service với API. Các test `test_mock_samples_match_the_api` và `test_eda_mock_sample_matches_the_api` gọi API thật và so với file mẫu (bỏ qua `generated_at`).
- `mock_samples/layers_clusters.geojson` và `mock_samples/prediction.json` là **mẫu minh họa, chưa từ output thật**.

## 5. Chưa kiểm chứng

| Mục | Đang chờ |
|---|---|
| `/stats/temporal` trả 200 | `outputs/temporal/temporal_panel.parquet`, `temporal_summary.json` (Team 3) |
| `/layers/clusters`, `/layers/lisa` trả 200, 1 điểm GeoJSON khớp | `outputs/2025/spatial_layers.geojson` (Team 5) |
| `/layers/graph` trả 200 | `outputs/graph/graph_features.parquet` (Team 4, chưa vào master) |
| `/predict` trả 200, sample chuẩn | `outputs/ml/model_pipeline.joblib`, `model_schema.json` (Team 6) |
| Frontend Team 8 gọi API thật | Team 8 chạy dashboard với `TEAM7_API_URL` trỏ tới server này |
