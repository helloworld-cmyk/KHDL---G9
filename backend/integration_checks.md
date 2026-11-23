# Báo cáo kiểm tra tích hợp, backend Team 7

Mọi số liệu dưới đây là kết quả của các lệnh đã chạy thật. Bảng 1 và bảng 2 khớp lần chạy 2026-11-22; bảng 3 (hiệu năng) là lần đo ở Giai đoạn 5. Các mục "Lần chạy ..." trong phần lệnh tái lập ghi từng lần chạy, mới nhất là "Lần chạy 2026-11-22". Mục nào chưa chạy được vì thiếu output của team khác thì ghi rõ "chưa kiểm chứng" kèm tên artifact còn thiếu.

## Môi trường

| Mục | Giá trị |
|---|---|
| Nhánh / commit gốc | `team7-backend`, tách từ `master` tại `4f50819` (2026-11-05). Code backend đã được merge vào `master` ở commit `047ffe2`; lần chạy 2026-11-22 trên `253edfb` |
| Python | 3.11.9 (`.venv-311`), Windows 11 |
| Thư viện chính | fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, pydantic 2.14.3, pandas 2.3.3, pyarrow 23.0.1, geopandas 1.2.0, shapely 2.2.0 |
| Dữ liệu | `traffic_clean.parquet`: 344.193 dòng, 35 thành phố, `data_fingerprint` `6c4f0875dc6d` (khớp `SHA256SUMS`) |
| Contract | 1.5.0 (`backend/openapi.json`, `backend/CHANGELOG_CONTRACT.md`) |

## Lệnh tái lập

Chạy từ gốc repo:

```powershell
.\.venv-311\Scripts\python.exe -m pytest backend/tests                    # unit test và test trên dữ liệu thật
.\.venv-311\Scripts\python.exe -m backend.scripts.integration_check       # bảng 1 và bảng 2 dưới đây
.\.venv-311\Scripts\python.exe -m backend.scripts.benchmark --spawn       # bảng 3 (tự khởi động uvicorn ở cổng 8765)
```

Kết quả `pytest` lần chạy cuối (2026-11-18, contract 1.4.0, plan v3.2): **240 passed** (cảnh báo duy nhất là StarletteDeprecationWarning gợi ý dùng `httpx2`). Con số này gồm:
- test đối chiếu model thật của Team 6 với `test_predictions.csv` của chính Team 6;
- 20 test đọc bucket `serve` giả lập bằng `moto`.

`integration_check` cho 18/18 mục chạy được đều đạt (bảng 1).

**Plan v3.2, chạy thật ngày 2026-11-18** (ghi lại để tái lập: script tạm, không nằm trong repo):
- **Đẩy dữ liệu thật lên bucket.** 9 artifact thật của repo (28,8 MB) được đẩy lên bucket `serve` giả lập bằng `moto` thành một release, cùng `current.json`. App chạy ở chế độ S3 và nạp được đủ 344.193 dòng, `data_fingerprint` `6c4f0875dc6d`. Capability giống hệt khi đọc từ đĩa (traffic, eda, temporal, spatial, graph). Khởi động mất 4,9 s ở lần đầu (có tải file) và 6,8 s ở lần sau (dùng cache), dao động như khi đọc từ đĩa.
- **Bước 5 của mục 6.8 (dữ liệu chỉ tới 2024).** Dựng thư mục dữ liệu bằng chính `assets.build_dataset` trên `traffic_paper_v2` lọc `year <= 2024`, được 306.103 dòng, 35 thành phố. Backend khởi động bình thường. Các file của Team 2, 3, 4 lấy từ dữ liệu đầy đủ bị tắt đúng với `data_version_mismatch`. Riêng `spatial_layers.geojson` (Team 5) **vẫn được phục vụ**, vì file này không có `data_version` để so.

Các layer của Team 4 và Team 5 được kiểm thử trên cả fixture giả (`backend/tests/fixtures/`) và file thật hiện có trong repo (`outputs/graph/graph_features.parquet`, `outputs/2025/spatial_layers.geojson`).

**Lần chạy 2026-11-20** (contract 1.5.0, kế hoạch v4.0):
- `pytest backend/tests`: **301 passed, 2 skipped**. Hai test bỏ qua đọc `contracts/pipeline_run.json` và `contracts/pipeline_history.jsonl`, chưa có trên repo (việc KH-0.1).
- `pytest pipeline/tests`: **20 passed** (`pipeline/release.py` trên bucket `moto`). Một test cho backend đọc chính release mà `publish` vừa đẩy lên: `data_fingerprint` của `/health` khớp `current.json`.
- `integration_check` trên dữ liệu đã chốt: **27/27 mục ĐẠT**. Thêm 9 mục cho endpoint giai đoạn 3: cả 9 trả 503 `artifact_unavailable` với lý do `not_integrated`, vì chưa chức năng nào được tích hợp (`config.INTEGRATED_EXTENSIONS` rỗng). `/health` vẫn chỉ thiếu `model_pipeline`, `model_schema`.
- Khi đặt `S3_*`, script kiểm thêm `data_fingerprint` của `/health` khớp `data_version` của `current.json` (nghiệm thu 6.8). Mục này chưa chạy với MinIO thật.

**Lần chạy 2026-11-22** (sau khi gộp `master` tại `253edfb`, contract 1.5.0):
- `pytest backend/tests`: **302 passed, 1 skipped**. Hai test `contracts/` bị bỏ qua ở lần trước giờ đã chạy và đạt. Test bị bỏ qua là `test_real_team6_model_reproduces_its_own_test_predictions`, vì máy chạy chưa có `outputs/ml/model_pipeline.joblib` và `test_predictions.csv`.
- `integration_check`: **27/27 mục ĐẠT**. `/health` chỉ còn thiếu `model_pipeline:not_found`. `outputs/ml/model_schema.json` của Team 6 (commit `807695f`) đọc được và qua kiểm tra. `model_pipeline.joblib` không nằm trong git, vì `.gitignore` bỏ qua `outputs/**/*.joblib`.
- Thư mục cũ `outputs/model/` đã bị xóa khỏi repo ở commit `807695f`. Test model thật đọc các đường dẫn trong `config.py`, tức `outputs/ml/`.

**Kiểm `/predict` với model thật, 2026-11-22.** Chép `model_pipeline.joblib` (SHA-256 `4d9d6656a183`, `hgb-20261121T072608Z`, scikit-learn 1.7.0) và `test_predictions.csv` của Mai vào `outputs/ml/` (không commit). `model_schema.json` trên repo là của cùng lần train; nó chỉ khác file Mai gửi ở `year` min/max ghi số nguyên (commit `4792bc8`).
- `pytest backend/tests/test_predict.py`: **33 passed**; test 60 dòng chạy và đạt. `pytest backend/tests pipeline/tests`: **358 passed**, không bỏ qua test nào.
- Trên đủ 12.249 dòng test, backend cho đúng `predicted_aadt` của script train ở 12.249/12.249 dòng. `/health` không thiếu artifact nào; `GET /model/schema` trả 200.
- `direction = null` (Q39): `POST /predict` trả 200, kèm cảnh báo `missing: direction not given, sent to the model as 'Unknown'`. Ở cả 12.249 dòng, kết quả bằng đúng model gọi trực tiếp với `direction = "Unknown"`, tức cách script train điền ô trống. MAE là 5.875,87, so với 5.875,15 khi có `direction` thật (+0,01%). Lưu ý: lúc train không có giá trị `"Unknown"` (dữ liệu chỉ có `unknown` viết thường), nên `null` nghĩa là model bỏ qua thông tin hướng.

## 1. Integration checks (spec mục 8)

Script chạy app thật, gồm cả bước nạp và kiểm định dữ liệu lúc khởi động, trên dữ liệu thật qua lớp HTTP (TestClient).

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| GET /health -> 200 | ĐẠT | status=degraded, rows_loaded=344193, cities_loaded=35, model_loaded=False, capabilities.eda/temporal/spatial/graph=true, missing=model_pipeline:not_found |
| rows_loaded khớp parquet | ĐẠT | 344193 vs 344193 |
| GET /health có 4 trường pipeline (plan 3B.6) | ĐẠT | cả bốn là `null`: gốc repo chưa có `pipeline_run.json` |
| GET /pipeline/runs -> 200 (rỗng khi chưa chạy) hoặc 503 có lý do | ĐẠT | HTTP 200, total=0, returned=0 |
| GET /model/schema -> 200 khi có model, 503 model_not_loaded khi chưa | ĐẠT | HTTP 503: đã có `outputs/ml/model_schema.json` nhưng chưa có `model_pipeline.joblib` |
| GET /cities -> 200, 35 thành phố | ĐẠT | 35 thành phố, khớp tập `city` của parquet |
| GET /traffic?city=London&year=2025 -> 200 | ĐẠT | total=6135 (parquet 6135), returned=5000, truncated=True, unit=vehicles_per_day |
| GET /stats/eda?city=London -> 200, khớp `eda_summary.json` từng trường | ĐẠT | 21 dòng API = 21 dòng file; `data_version` file `6c4f0875dc6d` = parquet |
| GET /stats/eda lọc metric_type + flow_scope | ĐẠT | Madrid AAWT whole_road: 14 dòng API = 14 dòng file |
| GET /stats/eda?city=Amsterdam -> 404 not_found | ĐẠT | Team 2 không có thống kê cho Amsterdam; `details.available` = 30 thành phố |
| Toàn bộ 749 dòng EDA của 30 thành phố khớp file (pytest `test_every_eda_row_matches_the_team2_file`) | ĐẠT | 30/30 thành phố trả 200, danh sách dòng bằng đúng `by_city_road_type` |
| GET /stats/temporal -> 200 hoặc 503 có lý do | ĐẠT (200) | London: 1 chuỗi AADT cấp thành phố; trạm có đủ điểm panel và Theil–Sen/Mann–Kendall từ file Team 3 |
| GET /layers/clusters -> 200 | ĐẠT | 2 feature cho London 2025 từ `outputs/2025/spatial_layers.geojson` |
| GET /layers/lisa -> 200 | ĐẠT | 2 feature cho London 2025 từ `outputs/2025/spatial_layers.geojson` |
| GET /layers/graph | ĐẠT | 2 feature cho Zurich 2025 từ `outputs/graph/graph_features.parquet` |
| POST /predict -> 200 hoặc 503 | ĐẠT (503) | model_not_loaded, `model_pipeline:not_found`. Phần đọc đã có; `outputs/ml/model_schema.json` đã có trên repo, còn `model_pipeline.joblib` không nằm trong git (`.gitignore` bỏ qua `outputs/**/*.joblib`) nên Team 6 gửi riêng |
| Không trộn city/year/metric_type, unit luôn vehicles_per_day | ĐẠT | 6/6 truy vấn: London 2025 AADT, Madrid 2024 AAWT, Stockholm 2020 AAWT_as_AADT, Helsinki 2019 AADT_weekday_proxy, Amsterdam 2019 AADT_modelled, Vienna 2023 TR_AAWT |
| Khóa trùng chỉ có khi nguồn gắn `duplicate_key`; `ml_only` không có khóa trùng | ĐẠT | 5.234 dòng trùng khóa trong các trang trả về (Montpellier 2024, Madrid 2025, Toulouse 2022, Marseille 2020, mọi metric) đều có `duplicate_key`; `ml_only` Montpellier: 0 khóa trùng |
| Đối chiếu ≥ 5 bản ghi API với parquet | ĐẠT | 7 bản ghi (8 dòng), xem bảng 2 |
| Đối chiếu 1 điểm trên GeoJSON | ĐẠT | feature London 2025 khớp properties/geometry của `spatial_layers.geojson` (pytest `test_layers.py`) |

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
- `mock_samples/cities.json`, `traffic.json` (Team 1), `stats_eda.json` (Team 2) và `stats_temporal.json` (Team 3) được sinh từ dữ liệu thật qua cùng bước nạp và service với API. Các test tương ứng gọi API thật và so với file mẫu (bỏ qua `generated_at`).
- `mock_samples/layers_clusters.geojson` và `mock_samples/prediction.json` là **mẫu minh họa, chưa từ output thật**.

## 5. Chưa kiểm chứng

| Mục | Đang chờ |
|---|---|
| `/predict` trả 200 trên release, sample chuẩn | Model đi theo release trên bucket `serve` (bước `train`, `publish` của pipeline). Trên máy đã kiểm với file Mai gửi (mục "Kiểm `/predict` với model thật, 2026-11-22"); `model_pipeline.joblib` không nằm trong git. `mock_samples/prediction.json` vẫn là mẫu minh họa |
| Frontend Team 8 gọi API thật | Team 8 chạy dashboard với `TEAM7_API_URL` trỏ tới server này. Màn "Tình trạng pipeline" giờ đã có `/pipeline/runs` và các trường `/health` để gọi |
| Đọc từ MinIO thật | Docker Compose có dịch vụ `minio` (Lâm) và bước publish của pipeline (nhóm Dữ liệu). Phần đọc mới chỉ được kiểm tra trên `moto`; riêng endpoint và kiểu địa chỉ path-style của client đã được test |
| `/pipeline/runs` trên lịch sử chạy thật | `pipeline_history.jsonl` do lệnh `pipeline run` ghi. Hiện mới test trên các lần chạy giả theo mục 3B.4, gồm ba lần chạy mẫu thành công, không có gì mới, lỗi ở cổng chất lượng |
| `pipeline.release` với MinIO thật và `traffic_crawl ack` thật | Dịch vụ `minio` trong Compose (Lâm), lệnh `traffic_crawl ack` (Khanh, KH-0.2), `pipeline run` (Duy). Hiện test trên `moto`; lệnh `ack` được kiểm đúng câu lệnh của 3B.3 |
| Thời gian backend nạp release từ MinIO | MinIO thật (kế hoạch 6.8, phần 10) |
| Endpoint giai đoạn 3 trên artifact thật | Từng chức năng qua G2 và giao file (F5 Huy, F1 Mai, bối cảnh Long/Khanh, F8 Duy, F2 Thái). Hiện test trên dữ liệu giả theo cột của kế hoạch 7.1, 7.2, 7.3, 7.8, 3B.9 |
