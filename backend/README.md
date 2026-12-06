# Backend API Team 7

API FastAPI **chỉ đọc**, phục vụ dữ liệu giao thông đã hài hòa (Team 1) và output của Team 2–6 cho dashboard Team 8.

- Hợp đồng API: `openapi.json`, kèm lịch sử thay đổi trong `CHANGELOG_CONTRACT.md`.
- Response mẫu: `mock_samples/`.
- Kết quả kiểm tra và đo hiệu năng: `integration_checks.md`.

## Trạng thái hiện tại

Contract **1.7.0**, ngày 2026-11-30. Dữ liệu đọc từ bucket `serve` trên MinIO (kế hoạch 3B.1) khi đặt `S3_*`, hoặc từ thư mục trên đĩa (xem mục "Nguồn dữ liệu"). Release trên bucket do `python -m pipeline.release` xuất bản (`pipeline/release.py`).

| Endpoint | Trạng thái | Nguồn |
|---|---|---|
| `GET /api/v1/health` | Chạy | Trạng thái server, capability, artifact còn thiếu, và lần chạy pipeline gần nhất (`last_updated`, `pipeline_status`, `pipeline_run_id`, `new_data`) |
| `GET /api/v1/pipeline/runs` | Chạy; trả danh sách rỗng khi pipeline chưa chạy lần nào | Pipeline: `pipeline_history.jsonl` |
| `GET /api/v1/model/schema` | Chạy khi có model; 503 `model_not_loaded` khi chưa | Team 6: `outputs/ml/model_schema.json` |
| `GET /api/v1/cities` | Chạy, dữ liệu thật | Team 1: `quality_by_city.csv`, `cities_metadata.csv`, parquet |
| `GET /api/v1/traffic` | Chạy, dữ liệu thật; đã đối chiếu 7 bản ghi với parquet | Team 1: `traffic_clean.parquet` |
| `GET /api/v1/stats/eda` | Chạy, dữ liệu thật; 749/749 dòng khớp file | Team 2: `outputs/eda/eda_summary.json` |
| `GET /api/v1/stats/temporal` | Chạy, dữ liệu thật: chuỗi theo thành phố/năm từ `temporal_summary.json`, chuỗi theo trạm từ `temporal_panel.parquet`, xu hướng Theil-Sen/Mann-Kendall từ `station_mann_kendall_theil_sen.parquet` | Team 3: `outputs/temporal/*` |
| `GET /api/v1/layers/clusters`, `/layers/lisa` | Chạy, dữ liệu thật từ `spatial_layers.geojson` (các thành phố/năm có trong file) | Team 5: `outputs/2025/spatial_layers.geojson` |
| `GET /api/v1/layers/graph` | Chạy, dữ liệu thật từ `graph_features.parquet` (hiện có Hamburg, Oslo, Zurich); kiểm tra `data_version` khớp parquet | Team 4: `outputs/graph/graph_features.parquet` |
| `POST /api/v1/predict` | Phần đọc và service đã có, đã chạy thử với model thật của Team 6 (xem mục "Dự báo"). Trả 503 `model_not_loaded` cho tới khi có `outputs/ml/model_pipeline.joblib` (`model_schema.json` đã có trên repo; file model không nằm trong git, Team 6 gửi riêng) | Team 6: `outputs/ml/model_pipeline.joblib`, `model_schema.json` |

Khi một team bàn giao file vào đúng đường dẫn trên, chỉ cần khởi động lại server: endpoint tương ứng tự chuyển từ 503 sang 200 nếu file hợp lệ. Điều này giờ đúng cho cả Team 6.

**Endpoint giai đoạn 3** (kế hoạch 7.9). Đã tích hợp (`INTEGRATED_EXTENSIONS`): F5, F1, "Bối cảnh thành phố", F8 M1–M2b, F8 M3. Release thiếu artifact thì endpoint trả 503 nêu tên file và lý do. Các endpoint còn lại trả 503 `not_integrated`. Định dạng đã đối chiếu với code sinh file trên `master` ngày 28/11 (F5 chạy trên dữ liệu đã chốt; F8 M3 với `assets/f8_m3.py` ngày 30/11); chưa kiểm trên release thật.

| Endpoint | Chức năng | Artifact | Trạng thái |
|---|---|---|---|
| `GET /api/v1/quality/stations`, `/quality/cities` | F5 (Huy) | `outputs/quality/station_review.parquet`, `city_review.csv` | Đã tích hợp |
| `GET /api/v1/layers/network-aadt` | F1 (Mai) | `outputs/network_aadt/<city>.parquet` | Đã tích hợp |
| `GET /api/v1/context/cities` | Bối cảnh thành phố (Long, Khanh) | `outputs/context/city_year_context.csv` | Đã tích hợp |
| `GET /api/v1/bottleneck/stations`, `/bottleneck/cuts` | F8 (Duy) | `outputs/bottleneck/vc_stations.parquet`, `cuts.parquet` | Đã tích hợp |
| `GET /api/v1/bottleneck/nodes` | F8 M3 (Khanh, Thái) | `outputs/bottleneck/nodes.parquet` | Đã tích hợp |
| `GET /api/v1/placement/allocation` | F2 phần 1 (Thái) | `outputs/placement/allocation.csv` | `not_integrated` |
| `GET /api/v1/placement/candidates` | F2 phần 2 (Thái) | `outputs/placement/candidates.parquet` | `not_integrated` |

## Cài đặt

Dùng Python 3.11 và venv `.venv-311` ở gốc repo. Chạy mọi lệnh từ **gốc repo**:

```powershell
py -3.11 -m venv .venv-311
.\.venv-311\Scripts\python.exe -m pip install --upgrade pip
.\.venv-311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-311\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Phải nâng pip trước. Venv mới tạo từ Python 3.11.9 đi kèm pip 24.0. Trên Windows bảng mã cp1252, pip 24.0 đọc `backend/requirements.txt` theo bảng mã đó và dừng với `UnicodeDecodeError` ở chữ tiếng Việt trong phần ghi chú. Pip 26.3 đọc được file này (đã thử ngày 2026-11-21).

`backend/requirements.txt` chỉ chứa những thư viện mà `requirements.txt` ở gốc repo chưa có: fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, pydantic 2.14.3, pytest 9.2.0, httpx 0.28.1, boto3 1.44.5 (đọc MinIO) và moto 5.2.5 (chỉ dùng cho test). Các phiên bản này đã được kiểm tra cài được trên Python 3.11.9. Dự án ghim `pandas<3`, nên không dùng Python 3.14 hay pandas 3.

## Nguồn dữ liệu

Backend chọn nơi đọc dữ liệu theo biến môi trường:

| Biến | Nơi đọc | Dùng khi |
|---|---|---|
| `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` (và `S3_BUCKET_SERVE`, mặc định `serve`) | Release mà object `current.json` của bucket trỏ tới (plan v3.2, mục 3B.1) | Docker Compose, demo |
| `TEAM7_DATA_ROOT` | Thư mục trên đĩa có cấu trúc giống gốc repo, ví dụ `data/releases/<id>` | Chạy thử một release mà không cần MinIO |
| (không đặt biến nào) | Gốc repo | Phát triển, test |

**Khi đọc từ MinIO:**
1. Backend đọc `current.json` và kiểm tra năm trường của nó.
2. Tải các artifact của release vào `TEAM7_CACHE_DIR/<release_id>/` (mặc định `<thư mục tạm>/team7-serve-cache`). Release là bất biến, nên file đã có thì không tải lại.
3. Nạp các file đó bằng đúng các bộ đọc như khi đọc từ đĩa.
4. Kiểm tra SHA-256 của `traffic_clean.parquet` phải bằng `dataset_version` trong con trỏ.

Thiếu bucket hay `current.json`, không kết nối được MinIO, hoặc con trỏ sai: server không khởi động, và log nêu rõ lý do.

**Đổi release (publish mới hoặc rollback):** pipeline đổi `current.json`. Backend đọc lại `current.json` mỗi `TEAM7_RELEASE_POLL_SECONDS` giây (mặc định 30, `0` để tắt); khi `release_id` đổi, release mới được nạp ở luồng nền rồi thay release cũ, nạp lỗi thì giữ release cũ. Đọc từ đĩa thì vẫn phải khởi động lại backend.

**`pipeline_run.json` và `pipeline_history.jsonl`:** nằm ở gốc bucket (hoặc gốc thư mục dữ liệu khi đọc từ đĩa). Hai file này được đọc khi có request, cache 10 giây, nên `/health` và `/pipeline/runs` cập nhật được cả những lần chạy lỗi, vốn không khởi động lại backend.

Ví dụ chạy với MinIO ở máy local (PowerShell):

```powershell
$env:S3_ENDPOINT = "http://127.0.0.1:9000"; $env:S3_ACCESS_KEY = "<key>"; $env:S3_SECRET_KEY = "<secret>"
.\.venv-311\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Khi khởi động, log có thêm một dòng `release <release_id> (run ..., data ...) from <endpoint>: N file(s) downloaded ...`.

## Chạy server

```powershell
.\.venv-311\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- **Tài liệu tương tác:** http://127.0.0.1:8000/docs. **Schema:** http://127.0.0.1:8000/openapi.json, cùng nội dung với `backend/openapi.json`.
- **Prefix API:** `/api/v1`.
- **Khởi động mất khoảng 2,5–3 giây,** vì server nạp và kiểm định toàn bộ dữ liệu một lần. Khi xong, log có dòng như sau:

  ```
  INFO:     backend: loaded 344193 rows, 35 cities (data 6c4f0875dc6d) in 2.46s; capabilities {...}; missing [...]
  INFO:     Application startup complete.
  ```

- **Dashboard Team 8:** đặt `TEAM7_API_URL=http://127.0.0.1:8000/api/v1`. Nếu chạy server ở cổng khác, sửa cả `--port` lẫn biến này.
- **CORS:** mặc định chỉ cho phép `http://localhost:8501` và `http://127.0.0.1:8501` (Streamlit). Để thêm origin, đặt biến môi trường `TEAM7_CORS_ORIGINS` là danh sách origin phân tách bằng dấu phẩy. Wildcard `*` bị từ chối.

## Endpoint và tham số

Chi tiết đầy đủ ở `/docs` và `openapi.json`.

| Endpoint | Tham số |
|---|---|
| `GET /health` | (không có) |
| `GET /cities` | (không có) |
| `GET /traffic` | `city` (bắt buộc), `year` (2015–2025), `metric_type`, `flow_scope` (`whole_road`, `one_direction`, `both_on_oneway_way`, `unknown`), `ml_only` (mặc định `false`), `coverage_ok` (mặc định `false`), `bbox` (`min_lon,min_lat,max_lon,max_lat`), `geometry_mode` (`point` mặc định, hoặc `full`), `limit` (1–5000, mặc định 5000) |
| `GET /stats/eda` | `city` (bắt buộc), `metric_type`, `flow_scope` |
| `GET /stats/temporal` | `city` (bắt buộc), `location_id`, `metric_type` |
| `GET /layers/{clusters,lisa,graph}` | `city`, `year` (bắt buộc), `bbox`, `limit`, `geometry_mode` |
| `POST /predict` | Body JSON gồm 10 đầu vào của model: `city`, `year` (2015–2025), `flow_scope`, `osm_type`, `lon`, `lat` (bắt buộc); `direction`, `osm_lanes`, `osm_maxspeed`, `osm_oneway_implied` (có thể bỏ trống). Xem mục "Dự báo" |
| `GET /model/schema` | (không có). Trả nguyên văn `model_schema.json`, không bọc envelope |
| `GET /pipeline/runs` | `limit` (1–200, mặc định 20). Kết quả sắp từ mới nhất tới cũ nhất |
| `GET /quality/stations` | `city` (bắt buộc), `year`, `muc_tin_cay` (`khong_nen_dung`, `dung_duoc_co_ghi_chu`, `tin_cay`, `chua_du_thong_tin`), `can_kiem_tra` (`true`/`false`), `limit` |
| `GET /quality/cities` | `year` |
| `GET /layers/network-aadt` | `city` (bắt buộc), `bbox`, `limit` |
| `GET /context/cities` | `city` (bỏ trống: mọi thành phố) |
| `GET /bottleneck/stations` | `city` (bắt buộc), `year`, `k` (0 < k ≤ 1: tính lại V/C với K này), `limit` |
| `GET /bottleneck/cuts` | `city` (bắt buộc), `bien_the` (`chi_doan`, `co_nut`), `limit` |
| `GET /bottleneck/nodes` | `city` (bắt buộc), `limit` |
| `GET /placement/allocation` | `city` (bắt buộc), `n` (0–1000: tính lại cho ngân sách n máy) |
| `GET /placement/candidates` | `city` (bắt buộc), `k` (1–500, mặc định 25), `w_dac_trung`, `w_dia_ly`, `w_bat_dinh` (≥ 0, mặc định 1, không được cùng bằng 0) |

Mọi response thành công (trừ `/health` và `/model/schema`) có `api_version`, `data_version`, `generated_at` (UTC), `unit` (`vehicles_per_day`) và `data`. `/traffic`, `/layers/*` và `/pipeline/runs` có thêm `total`, `returned`, `truncated`.

**Các trường pipeline của `/health`** (mục 3B.6 của plan). Cả bốn trường là `null` khi pipeline chưa chạy lần nào:
- `pipeline_status`, `pipeline_run_id`: lấy từ `pipeline_run.json`, tức lần chạy gần nhất, kể cả khi lần đó lỗi;
- `last_updated`, `new_data`: `finished_at` và `new_data` của lần chạy thành công gần nhất trong `pipeline_history.jsonl`. Nếu lần gần nhất lỗi, hai trường này vẫn là của lần thành công trước đó.

## Đường dẫn input

Mọi đường dẫn **chỉ được khai báo trong `backend/config.py`** và tương đối với gốc repo. Nếu một team đổi chỗ lưu file (ví dụ Team 5 chuyển sang `outputs/spatial/`), chỉ cần sửa file này.

| Team | File | Bắt buộc | Có trong repo (2026-11-17) |
|---|---|---|---|
| 1 | `harmonized_traffic_data/traffic_clean.parquet` | Có | Có |
| 1 | `harmonized_traffic_data/quality_by_city.csv` | Có | Có |
| 1 | `assets/cities_metadata.csv` | Có | Có |
| 2 | `outputs/eda/eda_summary.json` | Không | Có |
| 3 | `outputs/temporal/temporal_panel.parquet`, `temporal_summary.json`, `station_mann_kendall_theil_sen.parquet` | Không | Có |
| 4 | `outputs/graph/graph_features.parquet` | Không | Có |
| 5 | `outputs/2025/spatial_layers.geojson` | Không | Có |
| 6 | `outputs/ml/model_pipeline.joblib`, `outputs/ml/model_schema.json` | Không | Không |
| Giai đoạn 3 | 9 artifact ở bảng "Endpoint giai đoạn 3" | Không; chỉ nạp khi chức năng đã tích hợp (hiện 6 artifact của F5, F1, bối cảnh, F8 M1–M2b) | Không |

Backend không ghi vào `harmonized_traffic_data/`, `assets/` hay `outputs/`, và không ghi gì lên bucket. Thứ duy nhất nó ghi là cache release vào `TEAM7_CACHE_DIR` khi đọc từ MinIO. Test ghi file giả vào thư mục tạm của pytest. Bytecode cache và cache của pytest đã được tắt.

## Phiên bản dữ liệu và contract

- **`data_version`: `v2`**, là phiên bản của các lớp dữ liệu hài hòa (`traffic_paper_v2`, `traffic_clean`).
- **`data_fingerprint`** (trong `/health`) là 12 ký tự đầu SHA-256 của `traffic_clean.parquet`, hiện là **`6c4f0875dc6d`** (khớp `harmonized_traffic_data/SHA256SUMS`).
- **Team 2 và Team 4 ghi giá trị này vào file của mình** dưới tên `data_version`. Backend so sánh hai giá trị: nếu output của một team được tính từ parquet cũ, capability đó tắt với `reason: data_version_mismatch`. Đã kiểm tra với cả Team 2 (`/stats/eda`) và Team 4 (`/layers/graph`).
- **Contract** có phiên bản riêng (`info.version` trong OpenAPI, hiện là 1.4.0). Mọi thay đổi trường hay hành vi đều ghi trong `CHANGELOG_CONTRACT.md`.

## Cách xử lý missing

- **Giá trị thiếu luôn là `null`, không bao giờ là 0.** NaN, `pd.NA` và ±Inf đều được trả thành `null`, ở cả `/traffic`, `/stats/eda` lẫn các layer.
- **Số 0 thật vẫn là 0.** Có 6.344 dòng `TR_*`/`2W_*` có giá trị 0 trong parquet.
- **`months_covered = null` không có nghĩa là thiếu độ phủ:** nhà cung cấp tự công bố số liệu cả năm, nên không có thông tin số tháng. Khi đó `coverage_known = false`.
  - Tham số `coverage_ok=true` chỉ giữ dòng có `months_covered` null hoặc ≥ 9 (công thức trong `harmonized_traffic_data/README.md`).
  - Mặc định không lọc theo độ phủ.
- **Thuộc tính OSM thiếu** (không ghép được đường) vẫn trả record, với `osm_*` là `null` và `osm_match_status` là `no_candidate` hoặc `not_run`.
- **Artifact của team khác thiếu, hỏng hoặc chưa tích hợp:**
  - endpoint liên quan trả **503**, nêu tên file và lý do (`not_found`, `not_integrated`, `unreadable`, `invalid_schema`, `data_version_mismatch`);
  - `/health` trả `status: degraded` và liệt kê các artifact đó trong `missing_artifacts`;
  - không endpoint nào trả danh sách rỗng thay cho dữ liệu thiếu.
- **`metric_type` và `data_kind` giữ nguyên như nguồn.** Các giá trị `AAWT_as_AADT` (Stockholm), `*_weekday_proxy` (Helsinki, Malmo) và `*_modelled` (Amsterdam, Marseille) không phải AADT thật. `/cities` có trường `warning` ghi rõ điều này cho từng thành phố.

## Giới hạn API

- **`limit` tối đa 5.000** cho cả `point` lẫn `full`; vượt quá trả **413 `limit_too_large`**.
- **Khi có nhiều record hơn `limit`,** response có `truncated: true` và `total`. Bản này không có `offset`, nên cần thu hẹp bộ lọc (`year`, `metric_type`, `flow_scope`, `bbox`). Ví dụ: London 2025 có 6.135 record, Marseille 2020 có 10.393 record cho mỗi metric.
- **Thứ tự kết quả cố định** theo `(city, location_id, year, direction, metric_type)`, nên cùng một truy vấn luôn trả cùng các record. Chuỗi so sánh theo code point, nên `"16012"` đứng trước `"6000"`.
- **Tốc độ:**
  - `geometry_mode=point` (mặc định) dưới 100 ms kể cả khi trả 5.000 record (median khoảng 55 ms);
  - `geometry_mode=full` với 5.000 đường mất khoảng 160–200 ms. **Chỉ nên dùng `full` với bộ lọc hẹp:** `year` cùng `metric_type`, hoặc `bbox` của vùng đang xem.
- **`bbox`** được so với điểm đại diện (`lon`, `lat`, là trung điểm nếu là đường), theo EPSG:4326.
- **`metric_type`** phải là một trong 12 giá trị có trong dữ liệu (400 nếu không).
- **Dòng trùng khóa logic** được trả đủ, kèm cờ `duplicate_key`, đúng như dữ liệu nguồn. Với `ml_only=true` thì không còn dòng trùng.
- **Timeout:** server không có timeout xử lý riêng. Thời gian xử lý bị chặn bởi trần 5.000 record và việc lọc trong bộ nhớ; trường hợp xấu nhất đo được khoảng 220 ms. Client nên đặt timeout riêng (Team 8 đặt 15 giây).

## Mã lỗi

Mọi lỗi có dạng `{"error": {"code", "message", "details"}}`. Bảng đầy đủ ở `CHANGELOG_CONTRACT.md`.

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `invalid_filter` | Tham số query sai hoặc thiếu. Lưu ý: lỗi query của GET là 400, không phải 422 |
| 404 | `city_not_found` | `city` không có trong dữ liệu |
| 404 | `not_found` | Route hoặc `layer_type` không tồn tại; layer hay EDA không có dữ liệu cho city/year được hỏi (`details.available` liệt kê những gì có) |
| 413 | `limit_too_large` | `limit` > 5000 |
| 422 | `invalid_prediction_input` | Body `/predict` sai schema |
| 503 | `artifact_unavailable` | Thiếu hoặc hỏng output của team khác (`details.artifacts[].reason`); hoặc `/pipeline/runs` không đọc được `pipeline_history.jsonl`, hay file đó sai mục 3B.4 (`details.file`, `reason`, `message`) |
| 503 | `model_not_loaded` | Chưa có model Team 6 |
| 500 | `internal_error` | Lỗi ngoài dự kiến; server ghi log phương thức và đường dẫn |

## Lỗi thường gặp

**1. Server không khởi động, log có `RequiredDataError`.** Một trong ba file Team 1 bị thiếu hoặc không hợp lệ. Server cố ý dừng (exit code 3) chứ không chạy với dữ liệu thiếu. Ví dụ output thật khi chạy với thư mục không có dữ liệu:

```
backend.loaders.RequiredDataError: required Team 1 data is missing or invalid:
- traffic_clean: file not found (harmonized_traffic_data/traffic_clean.parquet)
- quality_by_city: file not found (harmonized_traffic_data/quality_by_city.csv)
- cities_metadata: file not found (assets/cities_metadata.csv)
ERROR:    Application startup failed. Exiting.
```

- `file not found`: kiểm tra đã clone đủ repo chưa.
- `traffic_clean: unreadable (...)`: file parquet hỏng hoặc chưa được tải đầy đủ.
- `quality_by_city: <City> does not match traffic_clean (...)`: thường gặp sau khi build lại parquet mà quên chạy lại `python -m assets.build_dataset`, lệnh sinh cả `traffic_clean.parquet` lẫn `quality_by_city.csv`.

**2. `ModuleNotFoundError: No module named 'backend'`.** Lệnh uvicorn hoặc pytest đang chạy từ trong thư mục `backend/`. Hãy chạy từ **gốc repo**.

**3. `/health` trả `status: degraded`.** Đây là trạng thái bình thường khi một số team chưa bàn giao. Xem `missing_artifacts[].reason`:

| `reason` | Ý nghĩa | Việc cần làm |
|---|---|---|
| `not_found` | Chưa có file ở đường dẫn trong `config.py` | Chờ team bàn giao, hoặc kiểm tra đường dẫn |
| `not_integrated` | File đã có nhưng backend chưa có phần đọc | Team 7 viết phần đọc |
| `invalid_schema` | File không đúng định dạng đã thống nhất; `message` nêu chỗ sai | Đối chiếu với team bàn giao |
| `unreadable` | Không đọc được file (lỗi I/O) | Kiểm tra file |
| `data_version_mismatch` | File được tính từ một bản `traffic_clean.parquet` khác | Team đó chạy lại trên bản dữ liệu hiện tại |

**4. Response có `truncated: true`.** Kết quả bị cắt ở `limit`. Hãy thêm `year`, `metric_type` hoặc `bbox`.

**5. Lỗi 400 khi gọi `/traffic` với `metric_type` hay `flow_scope`.** Giá trị phải đúng chính tả và có trong dữ liệu. Các giá trị hợp lệ nằm trong:
- `details.allowed`, với `metric_type`;
- `details.errors[].msg`, với các tham số có tập giá trị cố định như `flow_scope` và `geometry_mode`. Ví dụ: `"Input should be 'whole_road', 'one_direction', 'both_on_oneway_way' or 'unknown'"`.

**6. Không tìm thấy thành phố `Malmö`.** Tên trong dữ liệu là `Malmo` (không dấu). Danh sách đúng có ở `/cities`.

**7. `quality_flags` bị tách sai.** Các cờ phân tách bằng `;`, không phải dấu phẩy. Ví dụ: `single_day_count_expanded;station_moved`.

**8. `/layers/clusters` trả 404 `not_found` dù file Team 5 đã có.** Team 5 chỉ tính cho một số thành phố và năm (mặc định London và Madrid 2025). `details.available` liệt kê các cặp có dữ liệu.

**9. Trình duyệt báo lỗi CORS.** Origin của trang web chưa nằm trong danh sách cho phép; thêm qua `TEAM7_CORS_ORIGINS`. Dashboard Streamlit gọi API từ phía Python nên không gặp lỗi này.

**10. Mỗi request chậm thêm khoảng 15 ms khi đo bằng `urllib.request` hoặc `http.client` trên Windows.** Đây là chi phí mở kết nối mới phía client (socket có timeout phải chờ một tick timer 15,6 ms), không phải thời gian của server. `requests`, thư viện Team 8 dùng, không gặp vấn đề này. Đo với `/health`:
- `requests.get`, kết nối mới mỗi lần: 2,4 ms;
- `requests.Session()`: 1,6 ms.

**11. `/predict` trả 503 `model_not_loaded`.** Thiếu hoặc hỏng một trong hai file của Team 6; `details.artifacts[].reason` và `message` nêu file nào và vì sao. Hai lý do hay gặp:
- `model_pipeline: not_found`: chưa có `outputs/ml/model_pipeline.joblib`. `model_schema.json` đã có trên repo, nhưng file model thì không, vì `.gitignore` bỏ qua `outputs/**/*.joblib`. Mỗi máy phải tự đặt file này vào `outputs/ml/`, nhận từ Team 6 qua kênh chia sẻ đã thống nhất (xem `outputs/ml/README.md`).
- `model_pipeline: invalid_schema` với message `saved with another scikit-learn version`: model được lưu bằng phiên bản scikit-learn khác với `.venv-311`. Cần train lại, hoặc cài đúng phiên bản đã dùng để lưu.

**12. `/predict` trả 200 nhưng `out_of_domain: true`.** Đầu vào nằm ngoài miền dữ liệu train mà `model_schema.json` khai báo. Ví dụ: thành phố không có trong tập train (Amsterdam), hoặc tọa độ nằm ngoài khoảng min–max. Kết quả vẫn được trả nhưng kém tin cậy; `warnings` nêu từng trường.

**13. Server không khởi động khi đọc từ MinIO.** Log có `RequiredDataError` kèm một trong các lý do sau:
- `current.json not found`: pipeline chưa publish release nào. Chạy `pipeline init` rồi publish.
- `cannot read bucket 'serve'`: MinIO chưa chạy, sai `S3_ENDPOINT` hoặc sai khóa truy cập, hoặc chưa tạo bucket.
- `release_path ...` hoặc `data_version ...`: `current.json` sai khung mục 3B.1. Báo lại người viết bước publish.
- `... is not the file current.json names`: file `traffic_clean.parquet` trong cache hoặc trên bucket không khớp con trỏ. Xóa thư mục cache mà log nêu tên để backend tải lại; nếu vẫn lỗi thì release trên bucket bị hỏng.

**14. `/pipeline/runs` trả 503 `artifact_unavailable`.** `pipeline_history.jsonl` có một dòng sai mục 3B.4 (`details.message` ghi số dòng), hoặc không đọc được file. Trong lúc đó `/health` vẫn trả 200, với bốn trường pipeline là `null`.

## Kiểm thử và kiểm tra tích hợp

```powershell
.\.venv-311\Scripts\python.exe -m pytest backend/tests                    # unit test + test trên dữ liệu thật
.\.venv-311\Scripts\python.exe -m backend.scripts.integration_check       # kiểm tra tích hợp trên dữ liệu thật (bảng Markdown)
.\.venv-311\Scripts\python.exe -m backend.scripts.benchmark --spawn       # đo hiệu năng qua HTTP thật (tự khởi động uvicorn ở cổng 8765)
```

- Unit test dùng **dữ liệu giả**: `backend/tests/fake_data.py` và `backend/tests/fixtures/FAKE_*`, với thành phố `FakeCityA`/`FakeCityB`. Model giả của `/predict` (`backend/tests/fake_model.py`) được train ngay lúc chạy test, không commit file pickle. Các lần chạy pipeline giả nằm trong `backend/tests/fake_pipeline.py`. Phần đọc MinIO được test trên bucket giả lập của `moto` (`backend/tests/test_storage.py`), không cần MinIO thật. Dữ liệu giả không bao giờ được dùng khi chạy server thật hay khi sinh mock sample.
- `backend/tests/test_real_data.py` đọc dữ liệu thật (chỉ đọc) và tự bỏ qua nếu không có parquet.
- Một số test bảo đảm `openapi.json` và các mock sample khớp với code. Nếu báo lệch, hãy sinh lại theo mục dưới.

## Sinh lại contract, response mẫu và fixture

```powershell
.\.venv-311\Scripts\python.exe -m backend.scripts.export_openapi            # backend/openapi.json
.\.venv-311\Scripts\python.exe -m backend.scripts.build_mock_samples        # backend/mock_samples/ (dữ liệu thật + mẫu minh họa có đánh dấu)
.\.venv-311\Scripts\python.exe -m backend.tests.fixtures.build_fake_fixtures # backend/tests/fixtures/FAKE_*
```

## Dự báo (`POST /predict`)

**Team 6 bàn giao hai file:**
- `outputs/ml/model_pipeline.joblib`: dict mà `assets/train_traffic_model.py` ghi ra, gồm `pipeline`, `features`, `target_transform` (`log10`) và `smearing_factor`. File được nạp bằng `joblib`, tức là unpickle, và việc này chạy code nằm trong file. Vì vậy backend chỉ nạp đúng đường dẫn khai báo trong `config.py`.
- `outputs/ml/model_schema.json`: theo mục 3B.5 của `contracts/plan_v3.2.md`, gồm `model_version`, `target` (`AADT`), `target_unit` (`vehicles_per_day`), `data_version`, `trained_at` và `fields`. `fields` phải có đúng 10 trường, mỗi trường có `type` và `required`, có thể thêm `allowed`, `min`, `max`.

**Kiểm tra lúc khởi động.** Capability `predict` chỉ bật khi:
- cả hai file hợp lệ;
- file model được lưu bằng cùng phiên bản scikit-learn với server;
- model chạy được một dự đoán thử trên đầu vào dựng từ `model_schema.json`.

Nếu một điều kiện không đạt, `/health` ghi `invalid_schema` kèm lý do.

**Đầu vào được đưa vào model y như lúc Team 6 train** (`load_training_data`):
- Trường chữ: giữ nguyên giá trị; trường bỏ trống thành `"Unknown"`.
- `osm_oneway_implied`: thành `"yes"`, `"no"` hoặc `"Unknown"`.
- Trường số: bỏ trống thì model tự điền median của tập train.

Kết quả = 10^(dự đoán log10) × `smearing_factor`. Test `test_real_team6_model_reproduces_its_own_test_predictions` kiểm tra lại điều này: dùng đúng `outputs/ml/model_pipeline.joblib` và `model_schema.json` thật, lấy đầu vào của 60 dòng từ `traffic_clean.parquet`, backend cho ra đúng các giá trị trong `outputs/ml/test_predictions.csv` (file script train ghi cùng lần chạy; chỉ đọc khóa và `predicted_aadt`, nên CSV có thêm cột đặc trưng hay không đều được). Thiếu một trong các file đó thì test được bỏ qua.

**Miền dữ liệu và cảnh báo:**
- Trường mà `model_schema.json` đánh dấu `required` nhưng bị bỏ trống: trả **422 `invalid_prediction_input`**.
- Giá trị nằm ngoài `allowed` hoặc ngoài [`min`, `max`]: vẫn dự báo, nhưng `out_of_domain: true` và `warnings` có dòng `out_of_domain: ...`.
- Trường tùy chọn bị bỏ trống: `warnings` có dòng `missing: ...`.
- `data_version` của model khác `data_fingerprint` đang phục vụ: vẫn dự báo, `warnings` có dòng `data_version: ...`. Đây là ngoại lệ có chủ đích so với các team khác (xem `CHANGELOG_CONTRACT.md`).
- `reference_interval` luôn là `null`, vì model hiện tại không có khoảng tin cậy.

## Tích hợp artifact mới

Dành cho Team 7. Mỗi lần chỉ tích hợp một artifact:

1. **Đọc schema thật** của file được bàn giao (cột, kiểu, null, khóa, `data_version`).
2. **Viết phần đọc** `read_<artifact>(path, context)` và đăng ký: artifact giai đoạn 1–2 trong `backend/loaders.py` (`OPTIONAL_READERS`), artifact giai đoạn 3 trong `backend/extension_readers.py` (`EXTENSION_READERS`). Phần đọc giai đoạn 3 dùng khuôn chung `read_table()`: đủ cột, có dòng, một `data_version` bằng `data_fingerprint`, không trùng khóa; rồi kiểm từng cột bằng `text`, `number`, `integer`, `flag`, `choice`, `codes`, `lon_lat`, `wkb_geometry`. Phần đọc trả dữ liệu đã kiểm tra, hoặc ném `ValueError` (sai định dạng) hay `DataVersionMismatch`. Artifact là thư mục mỗi thành phố một file (`outputs/network_aadt/`) khai `per_city=True` trong `config.py`.
3. **Map dữ liệu sang response** trong `backend/services/` (router không chứa logic đọc).
4. **Viết test** trên fixture giả `FAKE_*` (giai đoạn 3: `backend/tests/fake_extensions.py`) và test đối chiếu với file thật. Cập nhật `CHANGELOG_CONTRACT.md`, `openapi.json`, `integration_checks.md`.
5. **Giai đoạn 3: bật chức năng** khi đã qua G2 và có `pipeline-2b` (kế hoạch 7.9): thêm tên capability vào `INTEGRATED_EXTENSIONS` trong `backend/config.py`, ghi một dòng vào `contracts/CHANGELOG.md`. Mỗi chức năng một PR. Trước bước này, endpoint trả 503 `not_integrated` và artifact không làm `/health` thành `degraded`.

## Cấu trúc thư mục

```
backend/
├── main.py, config.py, schemas.py, errors.py, loaders.py, filters.py
├── extension_readers.py  # phần đọc artifact giai đoạn 3 (F5, F1, bối cảnh, F8, F2)
├── storage.py      # nguồn dữ liệu: thư mục trên đĩa hoặc bucket serve (plan v3.2)
├── routers/        # chỉ khai báo tham số và gọi service
├── services/       # map dữ liệu sang response
├── scripts/        # export_openapi, build_mock_samples, integration_check, benchmark
├── tests/          # pytest; fixtures/ chứa dữ liệu giả FAKE_*
├── mock_samples/   # response mẫu cho Team 8 (xem mock_samples/README.md)
├── openapi.json, CHANGELOG_CONTRACT.md, integration_checks.md
└── requirements.txt
```
