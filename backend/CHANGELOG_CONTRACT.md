# Changelog hợp đồng API Team 7

Mọi thay đổi trường, mã lỗi hay hành vi của API đều ghi ở đây kèm phiên bản. Không đổi response mà không ghi changelog. Phiên bản contract nằm ở `CONTRACT_VERSION` trong `backend/config.py` và ở `info.version` của `backend/openapi.json`.

## 1.8.0 (2026-12-05): lớp F1 vẽ được trên bản đồ

- **`/layers/network-aadt` đổi thứ tự:** cạnh có `predicted_aadt` cao trước (bằng nhau thì theo `edge_id`), cạnh ngoài phạm vi model (`predicted_aadt = null`) xếp cuối. Trước đây xếp theo `edge_id`, nên `limit` giữ lại một phần mạng gần như ngẫu nhiên; nay `limit` giữ các đường chính.
- **Trần `limit` riêng của `/layers/network-aadt` là 30.000** (`config.NETWORK_MAX_LIMIT`); một thành phố có từ khoảng 10 nghìn tới 400 nghìn cạnh. Mọi endpoint khác giữ trần 5.000. Vượt trần vẫn trả 413 `limit_too_large`, `details.max_limit` là trần của endpoint đó.
- **Hình học:** `assets.f1_network` nay ghi cột `geometry` (WKB, EPSG:4326) của cạnh N0, nên `geometry` của mỗi feature có giá trị thay cho `null`. Reader giải mã WKB theo cả mảng (London 384.551 cạnh: khoảng 3,5 giây thay cho 20 giây).
- **Trường mới `do_tin_cay_thap` (boolean)** trên mỗi cạnh của `/layers/network-aadt`: `true` khi cạnh trong phạm vi model và thuộc loại đường mà, ở thành phố đó, hơn 5% dự báo điểm nằm ngoài [q10, q90] trước khi bị ép vào khoảng (Sửa đổi 5/12 của `PREREG_F1.md`). File F1 cũ không có cột này: trả `false`. `predicted_aadt` nay luôn nằm trong [q10, q90].
- Phiên bản contract: 1.8.0.

## 1.7.0 (2026-11-30): tích hợp F8 M3 (`/bottleneck/nodes`)

Theo HG-4.1 (kế hoạch chi tiết, việc tới 1/12): `/bottleneck/nodes` phục vụ `outputs/bottleneck/nodes.parquet` của release tối 1/12 (bước `network_aadt` chạy `assets.f8_m3`, MI-5.3). Response không đổi trường.

- **`INTEGRATED_EXTENSIONS` thêm `bottleneck_nodes`.** Release thiếu `nodes.parquet` hoặc file lệch `data_version` thì capability `bottleneck_nodes` tắt, artifact có trong `missing_artifacts` của `/health` (`/health` thành `degraded`), endpoint trả 503 nêu tên artifact thay cho `not_integrated`.
- **Định dạng** đối chiếu với `assets/f8_m3.py` trên `master` (PR 39): đủ 12 cột của kế hoạch 7.3; các cột chi tiết thêm của Paris (`co_den`, `Y`, `qua_tai`, `ty_le_gio_tac`…) bị bỏ qua; `node_id` số nguyên trả dạng chữ; Paris có `nguon_luu_luong = do_that` và `y_critical_q10 = null`, 4 thành phố đợt 1 có `nguon_luu_luong = f1`.
- `placement`, `placement_candidates` vẫn trả 503 `not_integrated`.
- Phiên bản contract: 1.7.0.

## 1.6.0 (2026-11-28): tích hợp F5, F1, "Bối cảnh thành phố", F8

Theo kế hoạch chặng 3–4 cập nhật 28/11 (HG-3.1, HG-3.2, HG-3.3, HG-4.2): API của bốn chức năng phục vụ release do KH-3.9 tạo. Response cũ không đổi, chỉ thêm một trường.

- **`INTEGRATED_EXTENSIONS` = `quality`, `network_aadt`, `context`, `bottleneck`.** Artifact của bốn capability này được nạp lúc khởi động. Release thiếu artifact thì capability tắt, artifact có mặt trong `missing_artifacts` của `/health` (`not_found`, `data_version_mismatch`, `invalid_schema`) và endpoint trả 503 nêu tên artifact, như mọi artifact tùy chọn. `bottleneck_nodes`, `placement`, `placement_candidates` vẫn trả 503 `not_integrated`. Chức năng không qua G2 thì bỏ tên khỏi `INTEGRATED_EXTENSIONS`.
- **`/layers/network-aadt`:** mỗi cạnh thêm `khoang_kem_tin_cay` (boolean). `true` khi cạnh trong phạm vi model (`trong_pham_vi = true`) và `osm_type` là `service`, `trunk_link` hoặc `primary_link`: ba loại đường có độ phủ spatial của khoảng 80% dưới 75% (Sửa đổi 28/11 của `PREREG_F1.md`). Ngoài phạm vi luôn `false`. Danh sách nằm ở `config.NETWORK_AADT_WEAK_INTERVAL_OSM_TYPES`.
- **Đọc đúng file thật** (đối chiếu với code đang ở `master` ngày 28/11):
  - `outputs/network_aadt/`: chỉ đọc file `<city>.parquet` mang tên một thành phố của `traffic_clean`; file parquet khác bị bỏ qua (`assets.f1_cqr` ghi `cqr_fixed_test_predictions.parquet` vào cùng thư mục). Thư mục không có file nào mang tên thành phố: `not_found`.
  - `vc_stations.parquet`: không còn đòi khóa (`city`, `location_id`, `year`, `metric_type`, `direction`) là duy nhất. `assets.bottleneck` ghi một dòng cho mỗi dòng `traffic_clean`, mà lớp 2 giữ các dòng `duplicate_key` (3 266 dòng AADT, AAWT của Madrid trong dữ liệu đã chốt). Hai dòng như vậy được trả cả hai, như `/traffic`.
  - `cuts.parquet`: `node_id`, `edge_id` dạng số thực nguyên (pandas đổi `node_id` số nguyên lẫn `None` sang `float64`) được đọc như số nguyên: `1234567890123.0` trả `"1234567890123"`. Số có phần lẻ vẫn là `invalid_schema`.
- Phiên bản contract: 1.6.0.

## 1.5.0 (2026-11-20): khuôn API cho các chức năng giai đoạn 3 (kế hoạch 7.9)

Thêm 9 endpoint và 7 capability cho F5, F1, "Bối cảnh thành phố", F8, F2. Mọi thay đổi đều là thêm, không đổi response cũ. Định dạng artifact lấy từ kế hoạch (7.1, 7.2, 7.3, 7.8, 3B.9) vì chưa có file thật: các endpoint ghi **PROVISIONAL** cho tới khi người làm chính giao file.

- **Chưa chức năng nào được tích hợp.** `config.INTEGRATED_EXTENSIONS` đang rỗng: artifact giai đoạn 3 không được nạp, không xuất hiện trong `missing_artifacts`, nên `/health` giữ `status: ok` như nghiệm thu `baseline-v2` đòi. Endpoint của chức năng chưa tích hợp trả **503 `artifact_unavailable`**, `details` = `{"capability", "reason": "not_integrated", "artifacts": []}`.
- **Tích hợp một chức năng** (kế hoạch 7.9, mỗi chức năng một PR, sau `pipeline-2b` và khi đã qua G2): thêm tên capability vào `INTEGRATED_EXTENSIONS`, ghi một mục changelog và một dòng vào `contracts/CHANGELOG.md`. Từ đó artifact được nạp lúc khởi động như mọi artifact tùy chọn: thiếu hoặc lệch thì capability tắt và có mặt trong `missing_artifacts`.
- **`/health`:** `capabilities` thêm `quality`, `network_aadt`, `context`, `bottleneck`, `bottleneck_nodes`, `placement`, `placement_candidates` (đều `false` khi chưa tích hợp).
- **Kiểm tra chung lúc khởi động** (`backend/extension_readers.py`, khuôn của HG-3.1): đủ cột, bảng có dòng, `data_version` là một giá trị và bằng `data_fingerprint` (lệch → `data_version_mismatch`), không trùng khóa, rồi kiểm từng cột (từ vựng, khoảng giá trị, kiểu). Sai → `invalid_schema` kèm số dòng đầu tiên bị sai. Ô trống luôn trả `null`, không bao giờ 0.

| Endpoint | Capability | Artifact | Ghi chú |
|---|---|---|---|
| `GET /quality/stations?city=&year=&muc_tin_cay=&can_kiem_tra=&limit=` | `quality` | `outputs/quality/station_review.parquet` | GeoJSON điểm, sắp theo `year`, `location_id`. `signals` nhận danh sách hoặc chuỗi phân tách `;` |
| `GET /quality/cities?year=` | `quality` | `outputs/quality/city_review.csv` | Kế hoạch chưa đặt tên cột: trả mọi cột trừ `data_version`, nguyên như file |
| `GET /layers/network-aadt?city=&bbox=&limit=` | `network_aadt` | `outputs/network_aadt/<city>.parquet` | Artifact dạng thư mục, tên file không phân biệt hoa thường. Cạnh `trong_pham_vi = false` vẫn trả, dự báo `null`. Kế hoạch không có cột hình học: nhận thêm cột `geometry` (WKB, EPSG:4326) nếu có, không có thì `geometry = null` |
| `GET /context/cities?city=` | `context` | `outputs/context/city_year_context.csv` | Cột theo 3B.9; cột dự phòng (D2, ngày lễ) có thể vắng. `traffic_index` lấy từ `temporal_summary.json` của cùng release, `null` khi capability `temporal` tắt. Bỏ `city` thì trả mọi thành phố |
| `GET /bottleneck/stations?city=&year=&k=&limit=` | `bottleneck` | `outputs/bottleneck/vc_stations.parquet` | Có `k` (0 < k ≤ 1): V/C và lưu lượng giờ cao điểm nhân `k / K của dòng`, xếp hạng lại theo năm; dòng không có K thì `null` |
| `GET /bottleneck/cuts?city=&bien_the=&limit=` | `bottleneck` | `outputs/bottleneck/cuts.parquet` | Có hình học WKB; `bridge`, `tunnel` nhận cả thẻ OSM dạng chữ (`viaduct` là cầu) |
| `GET /bottleneck/nodes?city=&limit=` | `bottleneck_nodes` | `outputs/bottleneck/nodes.parquet` | Sắp `y_critical` giảm dần |
| `GET /placement/allocation?city=&n=` | `placement` | `outputs/placement/allocation.csv` | Có `n` (0–1000): tính lại phân bổ Neyman tăng dần từ W_h, S_h, n_h; tầng dưới 2 máy được ưu tiên; tổng `n_nen_them` luôn bằng `n` |
| `GET /placement/candidates?city=&k=&w_dac_trung=&w_dia_ly=&w_bat_dinh=` | `placement_candidates` | `outputs/placement/candidates.parquet` | Điểm = trung bình có trọng số của các thành phần có số liệu; chọn tham lam, hai đoạn cách nhau ít nhất 2 km; `k` 1–500, mặc định 25 |

- **Lỗi:** tham số sai 400 `invalid_filter`; `limit` > 5000 là 413; thành phố không có trong dữ liệu Team 1 là 404 `city_not_found`; artifact không có thành phố đó là 404 `not_found` kèm `details.available`.
- **Đọc từ MinIO:** artifact dạng thư mục được tải từng file `*.parquet` ngay dưới tiền tố `releases/<release_id>/outputs/network_aadt/`; file khác trong thư mục (README, `danh_gia.csv`) không tải.
- Phiên bản contract: 1.5.0.

## 1.4.0 (2026-11-18): plan v3.2, trạng thái pipeline, tích hợp Team 3, 4, 6

Bản này gộp bốn phần: phần mới của plan v3.2 (ngay dưới đây) và ba phần trước đó ghi là "chưa phát hành" (Team 6, Team 3, Team 4).

### Plan v3.2: dữ liệu từ bucket `serve`, `/pipeline/runs`, các trường pipeline của `/health`, `/model/schema`

Team 7 đồng ý với mục 3B.1 của v3.2 ngày 2026-11-18. Dòng ghi nhận vào `contracts/CHANGELOG.md` do nhóm chốt plan thêm; theo plan, việc này còn chờ Lâm và Khanh đồng ý.

- **Nguồn dữ liệu,** chọn bằng biến môi trường:
  - **Có `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`** (plan v3.2, cấu hình trong Docker):
    - backend đọc object `current.json` ở gốc bucket `S3_BUCKET_SERVE` (mặc định `serve`);
    - kiểm tra đủ năm trường của con trỏ: `release_id` phải là tên an toàn, `release_path` = `releases/<release_id>`, `data_version` gồm 12 ký tự hex, `dataset_version` là SHA-256 đầy đủ;
    - nạp release đó.
  - **Có `TEAM7_DATA_ROOT`:** đọc thư mục trên đĩa này, cấu trúc giống gốc repo. Dùng khi chạy local hoặc trỏ vào `data/releases/<id>/`.
  - **Không đặt biến nào:** gốc repo, như trước.
  - Đặt cả hai cách, hoặc chỉ đặt một phần `S3_*`: server từ chối khởi động.
- **Cache cục bộ** (mục 3B.1 cho phép):
  - Artifact của release được tải một lần vào `TEAM7_CACHE_DIR/<release_id>/` (mặc định `<thư mục tạm>/team7-serve-cache`), rồi đọc bằng đúng các bộ đọc như khi đọc từ đĩa.
  - Release là bất biến, nên file đã có trong cache thì không tải lại.
  - Mỗi file được ghi nguyên vẹn hoặc không ghi gì (ghi ra `.part` rồi mới đổi tên).
  - Backend không ghi gì lên bucket.
- **Kiểm tra lúc khởi động:**
  - SHA-256 của `traffic_clean.parquet` tải về phải bằng `dataset_version` của con trỏ.
  - Thiếu `current.json`, thiếu bucket, không kết nối được MinIO, con trỏ sai hoặc parquet lệch: server **không khởi động** (`RequiredDataError`, giống khi thiếu file Team 1) và log nêu rõ lý do.
  - Artifact tùy chọn không có trong release: `/health` báo `not_found` như khi đọc từ đĩa.
  - **Rollback** = đổi `current.json` sang release khác rồi khởi động lại backend. Backend không có endpoint nạp lại (Q3).
- **`GET /api/v1/pipeline/runs?limit=20`** (`limit` từ 1 tới 200, sai trả 400 `invalid_filter`):
  - `data` là các lần chạy trong `pipeline_history.jsonl`, mới nhất trước, kèm `total`, `returned`, `truncated`.
  - Chưa có file: `data: []`, `total: 0`.
  - File có nhưng không đọc được hoặc sai 3B.4: **503 `artifact_unavailable`**, `details` gồm `file`, `reason` (`unreadable`/`invalid_schema`) và `message` (có số dòng).
  - Các trường của 3B.4 được kiểm tra kiểu: `status` ∈ `success`/`failed`/`no_new_data`, `steps[].status` ∈ `success`/`failed`/`skipped`/`not_run`, thời điểm là ISO 8601. Trường ngoài 3B.4 (ví dụ `model.reason`) được giữ và trả nguyên.
  - **`release_id`** (chuỗi hoặc `null`, kế hoạch 3B.4) được khai trong `PipelineRun`: mã release mà lần chạy xuất bản, `null` khi lần chạy không xuất bản (`failed`, `no_new_data`). Khác với `release` (số đợt công bố của mock web). Trước đây trường này đi qua vì schema cho phép trường thêm, nhưng không có trong `openapi.json`.
  - `steps` được trả đúng như pipeline ghi, không kiểm tên bước: danh sách dài hơn (giai đoạn 3 thêm `station_review`, `placement`…) không cần sửa backend.
- **`/health` thêm bốn trường** (3B.6):
  - `last_updated` và `new_data`: `finished_at` và `new_data` của lần chạy `success` gần nhất trong `pipeline_history.jsonl`;
  - `pipeline_status` và `pipeline_run_id`: lấy từ `pipeline_run.json`;
  - cả bốn là `null` khi chưa có `pipeline_run.json`, và khi file trạng thái hỏng (lỗi được ghi log, còn `/pipeline/runs` báo chi tiết). `/health` không bao giờ trả 503 vì file pipeline.
  - Hai file trạng thái được đọc **khi có request**, cache 10 giây, chứ không đọc lúc khởi động. Lý do: lần chạy `failed`/`no_new_data` không khởi động lại backend mà vẫn phải hiện đúng trạng thái. Theo v3.2, hai file nằm ở gốc bucket; khi đọc từ đĩa, chúng nằm ở thư mục dữ liệu.
- **`GET /api/v1/model/schema`** (3B.6, thay biến `MODEL_SCHEMA_PATH` của dashboard):
  - Trả **nguyên văn** `model_schema.json` của model đang phục vụ, không bọc envelope.
  - Chưa có model hợp lệ: 503 `model_not_loaded`.
- `mock_samples/pipeline_runs.json`: mẫu minh họa của `/pipeline/runs`, có `_note`. Mỗi lần chạy liệt kê đủ 12 bước của 3B.3 theo đúng thứ tự, gồm `publish`; lần chạy `success` có `release_id`, lần `no_new_data` có `release_id = null`.

### Tích hợp Team 6 (`/predict`)

Đã có phần đọc `model_pipeline.joblib` và `model_schema.json`, cùng service của `/predict`. Phần này đã được kiểm thử theo ba cách:
- trên model giả train ngay lúc chạy test;
- trên model thật của Team 6, đối chiếu với `test_predictions.csv` của chính Team 6. Test đọc đúng các đường dẫn mà `config.py` khai báo (`outputs/ml/model_pipeline.joblib`, `outputs/ml/model_schema.json`, và `test_predictions.csv` nằm cạnh model), và tự bỏ qua khi thiếu một trong các file đó;
- chạy thử đầu-cuối với model thật, đặt trong một thư mục tạm.

Endpoint trả 503 cho tới khi có `outputs/ml/model_pipeline.joblib`. `model_schema.json` đã có trên repo; file model không được commit (`.gitignore` bỏ qua `outputs/**/*.joblib`), Team 6 gửi riêng.

- **Body `POST /predict` (thay đổi không tương thích ngược):**
  - Gồm đúng 10 đầu vào của model theo mục 3B.5 của plan v3.2, tức các `FEATURES` của `assets/train_traffic_model.py`.
  - **Thêm `year`** (bắt buộc, 2015–2025) và **`direction`** (tùy chọn). Body cũ không có `year` giờ nhận 422.
  - Ràng buộc mới, sai thì 422 `invalid_prediction_input`:
    - `lon` trong [-180, 180], `lat` trong [-90, 90];
    - `osm_lanes` và `osm_maxspeed` ≥ 0;
    - `city`, `osm_type`, `direction` không được là chuỗi rỗng.
  - `cluster_id` và `lisa_quadrant` vẫn bị từ chối.
- **Response:** các trường giữ nguyên.
  - `predicted_aadt` (xe/ngày, ≥ 0).
  - `model_version` lấy từ `model_schema.json`.
  - `reference_interval` là `null`, vì model hiện tại không có khoảng tin cậy.
  - `out_of_domain` và `disclaimer`.
  - `warnings` là danh sách chuỗi, mỗi chuỗi mở đầu bằng `out_of_domain:`, `missing:` hoặc `data_version:`.
- **`model_schema.json` quyết định miền dữ liệu:**
  - trường được đánh dấu `required` mà bị bỏ trống → 422, `details.errors[].loc` chỉ đúng trường;
  - giá trị ngoài `allowed` hoặc ngoài [`min`, `max`] → vẫn dự báo, nhưng `out_of_domain: true` kèm cảnh báo;
  - trường tùy chọn bỏ trống → cảnh báo `missing:`.
- **Ánh xạ sang đầu vào model:** giống hệt cách `load_training_data` của Team 6 chuẩn bị dữ liệu train.
  - Trường chữ bỏ trống thành `"Unknown"`.
  - `osm_oneway_implied` thành `"yes"`/`"no"`/`"Unknown"`.
  - Trường số bỏ trống thành NaN, để pipeline điền median của tập train.
  - Kết quả = 10^(dự đoán log10) × `smearing_factor`.
- **Ngoại lệ có chủ đích về `data_version`:** nếu `data_version` của `model_schema.json` khác `data_fingerprint`, capability `predict` **vẫn bật**, và response có cảnh báo `data_version:`. Khác với Team 2–4, capability không bị tắt. Lý do: theo 3B.5, Team 6 giữ model cũ khi lần train mới không tốt hơn, nên lệch phiên bản là chuyện bình thường. Frontend cũng đã tự cảnh báo trường hợp này.
- **Kiểm tra lúc khởi động** (lỗi → `invalid_schema` kèm `message`):
  - `model_pipeline.joblib` phải là dict có `pipeline` (có `predict()`), `features` (đúng 10 trường), `target_transform` = `log10` và `smearing_factor` > 0;
  - file phải được lưu bằng cùng phiên bản scikit-learn với server;
  - `model_schema.json` có `target` = `AADT`, `target_unit` = `vehicles_per_day`, đủ 10 trường với đúng `type`, `required` là bool, `allowed` chỉ có ở trường chữ, `min`/`max` chỉ có ở trường số và `min` ≤ `max`;
  - hai file phải chạy được cùng nhau trên một dự đoán thử.
- **Bảo mật:** `joblib.load` là unpickle, tức là chạy code nằm trong file. Backend chỉ nạp đúng đường dẫn trong `config.py`.

### Tích hợp Team 3 (`/stats/temporal`)

Phần đọc và ánh xạ của `/stats/temporal` đã tích hợp trên ba artifact thật của Team 3: `temporal_panel.parquet`, `temporal_summary.json` và `station_mann_kendall_theil_sen.parquet`.

- **`/stats/temporal` trả 200** với hai chế độ:
  - **không có `location_id`:** chuỗi cấp thành phố từ `by_city_year` của `temporal_summary.json`, mỗi chuỗi là một cặp `(metric_type, dominant_flow_scope)`;
  - **có `location_id`:** chuỗi cấp trạm từ `temporal_panel.parquet`, mỗi chuỗi là một cặp `(metric_type, direction)`.
  Một chuỗi không trộn `metric_type` hay `direction`; điểm được sắp theo `year`.
- **`value` của chuỗi thành phố là `median`**, không phải `mean`: chỉ số gốc 2019 và các kiểm định Mann–Kendall/Theil–Sen trong file cũng dựa trên median. `base_year_index` lấy từ `base_2019_index_median` (2019 = 100); chuỗi trạm tự tính `value / value(2019) × 100`, null khi trạm không có năm 2019.
- **Xu hướng:** `trend` chỉ nhận `increasing` / `decreasing` / `stable` / null, suy ra từ kiểm định Team 3 (Holm ở cấp thành phố, Benjamini–Hochberg ở cấp trạm). `theil_sen_slope` là xe/ngày/năm; `mann_kendall_p_value` là p-value **đã hiệu chỉnh** (Holm ở thành phố, BH ở trạm). Trạm không có trong file kiểm định (chuỗi dưới 8 năm) trả cả ba trường `null`; chuỗi thành phố không có test cũng vậy. `dominant_flow_scope` của `by_city_year` và `flow_scope` của `tests` không luôn trùng nhau (London: `whole_road` vs `both_on_oneway_way`), nên khi lệch scope API dùng test duy nhất của cặp `(city, metric_type)`; nếu có nhiều hơn một test thì trả `null`.
- **`quality_flags` của chuỗi trạm** là hợp các cờ khác null trong panel, phân tách bằng `;`; chuỗi thành phố trả `null` vì file tổng hợp không có cờ.
- **Kiểm tra lúc khởi động:**
  - đủ cột và kiểu; `unit` phải là `vehicles/day` (đơn vị của Team 3, API vẫn trả `vehicles_per_day`);
  - `data_version` của panel và summary phải bằng `data_fingerprint` của `traffic_clean.parquet` (lệch → capability `temporal` tắt với `reason: data_version_mismatch`);
  - không trùng khóa panel `(city, year, location_id, direction, metric_type)`, không trùng `(city, metric_type, dominant_flow_scope, year)` ở summary;
  - `flow_scope`/`data_kind` đúng từ vựng của lớp 2; `year` trong 2015–2025; `value` không âm; `base_year` của summary hợp lệ;
  - station trend có đủ cột, không trùng `(city, location_id, metric_type, direction)`. File này không có cột `data_version` nên chỉ kiểm tra kiểu và khóa.
  - Ba file Team 3 đang có `data_version` `79956ef691d2` trong lịch sử; giá trị này lệch với parquet hiện tại `6c4f0875dc6d` dù nội dung panel khớp từng dòng. Nhãn `data_version` trong ba file đã được cập nhật lại thành `6c4f0875dc6d` để khớp nguồn; không có giá trị lưu lượng nào bị sửa.
- **404:** thành phố không có trong summary (không có chuỗi thành phố) trả `not_found` kèm `details.available`; `location_id` không có trong panel trả `location_not_found`. Thành phố không có trong dữ liệu Team 1 vẫn là `city_not_found`.
- **Lọc:** `metric_type` phải có trong dữ liệu Team 1 (400 nếu không); bộ lọc hợp lệ không khớp chuỗi nào trả 200 với `data: []`.
- **Dòng panel bị loại khỏi tập cân bằng vẫn được phục vụ:** API trả toàn bộ `temporal_panel.parquet`; các cột `selection_status`/`panel_tier`/`reason` không được phục vụ ở v1.

### Tích hợp Team 4 (`/layers/graph`)

Phần đọc và ánh xạ của `/layers/graph` đã tích hợp, kiểm thử trên fixture giả và trên artifact thật của nhánh `feature/team4-graph-features`.

- **`/layers/graph` trả 200** khi `outputs/graph/graph_features.parquet` có ở đúng đường dẫn và hợp lệ; trước đó trả 503 kèm lý do lấy từ `/health` (`not_found`, `invalid_schema`, `unreadable`, `data_version_mismatch`).
- **Nguồn:** một dòng mỗi `(city, location_id)`. Artifact **không có năm** — đặc trưng đồ thị mô tả đoạn đường quanh trạm, không đổi theo năm, nên cùng một feature được trả cho mọi `year` hợp lệ (2015–2025). Không có phép nối nên không nhân bản dòng.
- **Trường của feature** đúng như `GraphProperties` đã định nghĩa từ bản 1.0.0: `city`, `location_id`, `betweenness_length`, `betweenness_time`, `betweenness_local_2km`, `betweenness_local_5km`, `degree_avg`, `closeness_avg`, `intersection_density_300m`, `graph_match_status` (`matched`/`no_osmid`/`osmid_not_in_graph`), `direction_mode`, `lon`, `lat`. Các cột `osm_type`, `flow_scope`, `direction`, `n_edges_matched`, `matched_osmids` của artifact không được phục vụ ở v1.
- **Kiểm tra lúc khởi động:** đủ cột; `data_version` của file bằng `data_fingerprint` của `traffic_clean.parquet` (lệch → capability `graph` tắt với `reason: data_version_mismatch`); `graph_match_status` đúng từ vựng; `lon`/`lat` là số trong EPSG:4326; không trùng `(city, location_id)`; file không rỗng. Lỗi nào cũng ghi `reason` và `message` cụ thể vào `/health`.
- **Sắp xếp, giới hạn và missing:** feature sắp xếp theo `location_id`, có `total`/`returned`/`truncated` như `/traffic`; `bbox` so với tọa độ trạm; `geometry_mode=full` trả cùng Point. `NaN` trong artifact (trạm không nối được đồ thị) trả `null`, không bao giờ 0.
- **404 `not_found`** khi thành phố được hỏi không có dòng nào trong artifact, kèm `details.available` liệt kê các thành phố có dữ liệu đồ thị. `city` không có trong dữ liệu Team 1 vẫn trả `city_not_found`.
- **Cache:** dùng chung bộ cache với layer khác; khóa của graph bỏ `year` vì kết quả không phụ thuộc năm.

## 1.3.0 (2026-11-08): Giai đoạn 5, tích hợp Team 2 (`/stats/eda`)

- **`/stats/eda` trả 200** từ `outputs/eda/eda_summary.json` (Team 2, có trên master từ commit `4f50819`).
  - Mỗi phần tử của `data` là một dòng `by_city_road_type` của thành phố được hỏi, theo đúng thứ tự trong file (`metric_type`, `flow_scope`, `osm_type`, null đứng cuối).
  - Các trường và kiểu không đổi so với `EdaStat` của bản 1.0.0, vì model này đã được viết theo file thật.
- **Kiểm tra lúc khởi động:**
  - mỗi dòng phải đủ 14 trường và hợp lệ theo `EdaStat` (`flow_scope` hợp lệ, tỷ lệ thiếu nằm trong [0, 1]);
  - không trùng `(city, metric_type, flow_scope, osm_type)`;
  - `data_version` của file phải bằng `data_fingerprint` của `traffic_clean.parquet` (hiện cả hai là `6c4f0875dc6d`). Nếu khác, capability `eda` tắt với **`reason: data_version_mismatch`**, vì thống kê tính trên dữ liệu khác sẽ gây hiểu lầm.
- **404 `not_found`** khi Team 2 không có thống kê cho thành phố được hỏi, kèm `details.available` liệt kê 30 thành phố có thống kê. Team 2 không đưa Amsterdam, Marseille, Helsinki, Malmo, Stockholm vào, vì metric của các thành phố này không phải AADT/AAWT thật.
- **Lọc:**
  - `metric_type` phải có trong dữ liệu đã nạp (400 nếu không);
  - bộ lọc hợp lệ nhưng không khớp dòng nào thì trả 200 với `data: []`. Ví dụ London với `metric_type=AAWT`: London chỉ có AADT trong file của Team 2.
- **NaN/Inf** trong file (hiện không có) sẽ trả `null`, kể cả với các tỷ lệ có ràng buộc [0, 1]: NaN được đổi thành `null` trước khi kiểm tra ràng buộc.
- **Vẫn khác spec 5.4** (đã ghi ở 1.0.0): file không có `min`, không có phân tách theo `data_kind`, và tỷ lệ thiếu là của `osm_lanes`/`osm_maxspeed`. Khối `tests` (Kruskal–Wallis, Spearman) có trong file nhưng chưa được phục vụ ở v1.

## 1.2.0 (2026-11-08): Giai đoạn 4, khung cho phần phụ thuộc team khác

- **`/layers/clusters` và `/layers/lisa` đọc được file Team 5.** Định dạng **suy ra từ mã nguồn** `assets/spatial_analysis.py`, chưa đối chiếu với file thật vì Team 5 chưa bàn giao. Khi có `outputs/2025/spatial_layers.geojson`:
  - file đúng định dạng: capability `spatial` tự bật, endpoint trả 200;
  - file khác định dạng: `/health` báo `spatial_layers` với `reason: invalid_schema` kèm thông báo cụ thể, và endpoint trả 503.

  Backend kiểm tra:
  - là FeatureCollection, CRS là EPSG:4326/CRS84;
  - mọi feature là Point có tọa độ hợp lệ;
  - đủ 15 property mà Team 5 ghi;
  - kiểu và giá trị của `year`, `cluster_id`, `lisa_quadrant`, `data_kind`, `flow_scope`, `lisa_significant`;
  - không trùng `(city, year, location_id)`.

  File được đọc bằng `json`, không dùng `gpd.read_file`, để giá trị bool và null giữ nguyên kiểu.
- **Tách cluster và LISA:** cả hai lấy từ cùng một file nhưng là hai layer riêng. Feature `clusters` chỉ có `cluster_id`, `cluster_method`, `imputed_any`; feature `lisa` chỉ có `lisa_quadrant`, `lisa_p_value`, `lisa_q_value`, `significance` (= `lisa_significant` của Team 5). Cả hai có chung `city`, `year`, `location_id`, `metric_type`, `value`, `data_kind`, `flow_scope`, `quality_flags`, `lon`, `lat`. Không trường nào trong số này xuất hiện trong `/traffic` hay được nhận ở `/predict`.
- **Mỗi `(city, year, location_id)` của nguồn là đúng một feature.** Không ghép với bảng khác nên số dòng không bị nhân lên. Feature sắp xếp theo `location_id`, có `total`/`returned`/`truncated` như `/traffic`.
- **`geometry_mode=full` trả cùng geometry Point với `point`,** vì layer Team 5 chỉ chứa điểm đại diện.
- **Mã `not_found` (404) có thêm một trường hợp:** layer không có dữ liệu cho cặp `city`/`year` được hỏi. Khi đó `details.available` liệt kê các cặp có dữ liệu. `city` không có trong dữ liệu Team 1 vẫn trả `city_not_found`.
- **Schema OpenAPI của `/layers/{layer_type}` tách theo loại:** `ClusterLayerResponse`, `LisaLayerResponse`, `GraphLayerResponse`, mỗi loại có `layer_type` cố định. Các schema cũ `LayerFeature`, `LayerFeatureCollection` được thay bằng `ClusterFeature`/`LisaFeature`/`GraphFeature` và `...FeatureCollection` tương ứng.
- **Cache:** kết quả layer được lưu trong bộ nhớ theo `(layer_type, city, year, bbox, limit)`, tối đa 256 mục. `generated_at` vẫn tính lại cho mỗi request.
- **`/layers/graph`, `/stats/eda`, `/stats/temporal` và `/predict` không đổi:** vẫn trả 503 kèm lý do lấy từ `/health`, cho tới khi phần đọc của Team 4, 2, 3 và 6 được tích hợp.

## 1.1.1 (2026-11-08): Giai đoạn 3, tài liệu OpenAPI của /traffic

- **Không đổi JSON của response.** Trong OpenAPI, schema `TrafficResponse` (một danh sách chứa lẫn hai loại record) được tách thành hai schema có tên riêng:
  - `TrafficPointResponse` cho `geometry_mode=point`;
  - `TrafficFullResponse` cho `geometry_mode=full`.

  Response 200 của `/traffic` là một trong hai schema này, tùy theo `geometry_mode`. Các trường và kiểu giữ nguyên.

## 1.1.0 (2026-11-08): Giai đoạn 2, nạp và kiểm định dữ liệu

- **Bổ sung giá trị `not_integrated`** cho `missing_artifacts[].reason` của `/health`: file đã có nhưng phần đọc của backend chưa được tích hợp. Hiện `outputs/eda/eda_summary.json` (Team 2) ở trạng thái này. Đây là thay đổi bổ sung, các giá trị cũ giữ nguyên.
- **Cấu trúc `details` của lỗi 503** (`artifact_unavailable`, `model_not_loaded`) giờ là `{"capability", "artifacts": [{"name", "team", "path", "reason", "message"}]}`. Lý do của từng artifact lấy từ cùng nguồn với `missing_artifacts` của `/health`, nên hai nơi luôn khớp nhau. Bản 1.0.0 có thêm trường `reason` ở cấp `details`; trường này đã bỏ vì mỗi artifact giờ có lý do riêng.
- **Khởi động:** server chỉ chạy khi cả ba file Team 1 tồn tại và vượt qua mọi phép kiểm tra sau. Nếu có lỗi, server không khởi động và in danh sách lỗi.
  - Có đủ 37 cột của lớp 2, CRS là EPSG:4326, kiểu dữ liệu đúng.
  - Các cột khóa không có giá trị null.
  - Năm nằm trong 2015–2025.
  - `data_kind`, `flow_scope`, `osm_match_status`, `location_id_kind` chỉ nhận giá trị hợp lệ.
  - Không có `value` âm.
  - Geometry hợp lệ, chỉ gồm Point, LineString hoặc MultiLineString.
  - Các dòng trùng khóa logic khớp đúng với cờ `duplicate_key`, và không có dòng `ml_label_ok` nào trùng khóa.
  - `coverage_known` khớp với việc `months_covered` có giá trị.
  - `quality_by_city.csv` khớp parquet về thành phố, năm, số `location_id`, `metric_types`, `data_kinds` và tỷ lệ `ml_label_ok` (sai số 5e-5 do làm tròn).
  - `cities_metadata.csv` có đủ các thành phố, quốc gia khớp, và tọa độ nằm trong miền hợp lệ.
- **Artifact tùy chọn:** nếu thiếu, không đọc được hoặc sai schema, capability tương ứng chuyển thành `false` và `/health` báo `degraded`. Server vẫn chạy.

## 1.0.0 (2026-11-08): bản đầu tiên gửi Team 8

### Quy ước chung

- **Prefix:** `/api/v1`. Tài liệu tương tác ở `/docs`, schema ở `/openapi.json`.
- **Envelope:** mọi response thành công (trừ `/health`) có `api_version` (`v1`), `data_version` (`v2`), `generated_at` (UTC, ISO 8601, hậu tố `Z`), `unit` (`vehicles_per_day`) và `data`.
- **Đơn vị:** mọi giá trị lưu lượng (`value`, kể cả các chỉ tiêu `TR_*`, `2W_*`) là xe/ngày. Riêng các trường tốc độ (`s85`, `savg`, `tr_savg`, `tr_s85`, `osm_maxspeed`) là km/h, còn `tr_pct` là phần trăm. Mỗi trường có ghi chú đơn vị trong OpenAPI.
- **Missing:** NaN, NA và ±Inf luôn được trả là `null`, không bao giờ đổi thành 0. Số 0 thật của dữ liệu vẫn giữ là 0: có 6.344 dòng `TR_*`/`2W_*` bằng 0 trong `traffic_clean.parquet`.
- **`metric_type`:** trả nguyên chuỗi của dữ liệu, gồm 12 giá trị: `AADT`, `AAWT`, `TR_AADT`, `2W_AADT`, `TR_AAWT`, `AADT_modelled`, `TR_AADT_modelled`, `2W_AADT_modelled`, `AAWT_as_AADT`, `TR_AAWT_as_AADT`, `AADT_weekday_proxy`, `TR_AADT_weekday_proxy`. Backend không gộp các giá trị này với nhau. Các giá trị `*_modelled`, `*AAWT_as_AADT` và `*_weekday_proxy` không phải AADT thật.
- **`data_kind`:** một trong `observed`, `provider_estimated`, `modelled`, `proxy`, có mặt trong từng record.
- **`quality_flags`:** chuỗi gốc, các cờ **phân tách bằng `;`**, `null` khi không có cờ. Giữ nguyên `duplicate_key`, `same_value_copies`, `station_moved`, `multi_geometry_id` và các cờ khác.
- **Geometry:** luôn ở EPSG:4326 (lon, lat), không bao giờ ở EPSG:3035.
- **Chuỗi:** UTF-8. Ví dụ `direction` có thể chứa giá trị như `einwärts` hay `Sens Entrant`.
- **Mã lỗi:** mọi lỗi có dạng `{"error": {"code", "message", "details"}}`. `details` không bao giờ chứa giá trị input mà client đã gửi.

| HTTP | `code` | Trường hợp |
|---|---|---|
| 400 | `invalid_filter` | Query sai định dạng hoặc ngoài miền: thiếu `city`, `year` ngoài 2015–2025, `bbox` sai, `metric_type`/`flow_scope`/`geometry_mode` không hợp lệ, `limit` < 1 |
| 404 | `city_not_found` | `city` không có trong dữ liệu |
| 404 | `location_not_found` | `location_id` không có (dùng cho `/stats/temporal`) |
| 404 | `not_found` | Route không tồn tại, hoặc `layer_type` khác `clusters`/`lisa`/`graph` |
| 405 | `method_not_allowed` | Sai phương thức HTTP |
| 413 | `limit_too_large` | `limit` > 5000 |
| 422 | `invalid_prediction_input` | Body `/predict` sai schema. **Chỉ dùng cho `/predict`.** Lỗi query của các endpoint GET là 400, không phải 422 |
| 503 | `artifact_unavailable` | Thiếu hoặc chưa tích hợp output của team khác. `details` có `capability`, `reason` và danh sách `artifacts` (tên, team, đường dẫn tương đối) |
| 503 | `model_not_loaded` | Chưa có model Team 6 |
| 500 | `internal_error` | Lỗi ngoài dự kiến. Server chỉ ghi log phương thức và đường dẫn, không ghi query hay body |

### Mở rộng so với spec

Các mục dưới đây là phần **thêm vào**, không đổi hay bỏ trường nào spec đã nêu.

1. **`total`, `returned`, `truncated`** nằm ở cấp envelope của `/traffic` và `/layers/*`, không đặt trong từng record. `total` là số record khớp bộ lọc trước khi cắt theo `limit`. Bản này **không có `offset`**. Khi `truncated = true`, client cần thu hẹp bộ lọc (`year`, `metric_type`, `flow_scope`, `bbox`). Ví dụ thật: London 2025 có 6.135 record, Madrid 2025 AADT có 5.055, Marseille 2020 có 10.393 cho mỗi metric.
2. **Thứ tự cố định:** kết quả `/traffic` sắp xếp theo khóa logic `(city, location_id, year, direction, metric_type)`. Các dòng trùng khóa giữ thứ tự như trong file nguồn, nên việc cắt theo `limit` luôn ra cùng một tập record. Chuỗi so sánh theo code point, nên `location_id` `"16012"` đứng trước `"6000"`.
3. **Trần 5.000 áp cho cả hai mode** `point` và `full`. Đây là cách diễn giải của Team 7, vì spec chỉ nêu trần cứng cho `full`.
4. **Tham số `coverage_ok`** (mặc định `false`): chỉ giữ dòng có `months_covered` là null hoặc ≥ 9, đúng công thức trong `harmonized_traffic_data/README.md`. Mặc định không lọc gì.
5. **Trường thêm trong record `/traffic`** (mode `point`): `osm_oneway_implied`, `osm_match_status` (`matched`/`no_candidate`/`not_run`), `osm_download_date`, `months_covered`, `coverage_known`.
   - `months_covered` là `null` khi nhà cung cấp tự công bố số liệu cả năm. Đây **không** phải trường hợp thiếu độ phủ.
   - `coverage_known` giữ đúng tên trong DATA_DICTIONARY: `false` nghĩa là số liệu cả năm do nhà cung cấp công bố. Đã kiểm chứng `coverage_known == months_covered.notna()` trên cả 344.193 dòng.
   - Thuộc tính OSM phản ánh ngày `osm_download_date`, không phải năm của số liệu.
6. **`geometry_mode=full`** trả thêm `geometry` (GeoJSON) và các cột còn lại: `country`, `location_id_kind`, `flow_scope_source`, `osmid`, `osm_name`, `osm_oneway`, `n_valid_days`, `n_expected_days`, `s85`, `savg`, `tr_pct`, `tr_savg`, `tr_s85`.
7. **`/cities` thêm trường `years`**: danh sách năm có thật trong parquet. Một số thành phố có năm bị khuyết, ví dụ Amsterdam chỉ có 2019 và 2025, Geneva có 8/11 năm.
8. **`/health` thêm** `api_version`, `data_fingerprint` (12 ký tự đầu SHA-256 của `traffic_clean.parquet`, cùng giá trị `data_version` mà Team 2 và Team 4 ghi: `6c4f0875dc6d`) và `generated_at`. `missing_artifacts` luôn có mặt (rỗng khi `status = ok`); mỗi phần tử gồm `name`, `team`, `path`, `capability`, `reason`, `message`.
9. **Mã lỗi thêm** `not_found` và `method_not_allowed`, xem bảng ở trên. `not_found` khớp với mock của Team 8.
10. **CORS:** chỉ cho phép `http://localhost:8501` và `http://127.0.0.1:8501`. Có thể đổi bằng biến môi trường `TEAM7_CORS_ORIGINS`; wildcard `*` bị từ chối.

### Cách Team 7 diễn giải spec

- **`geometry_mode=full`:** spec chỉ cho phép khi đã lọc theo `year`, `bbox` hoặc `city`. Vì `city` luôn bắt buộc nên điều kiện này luôn thỏa; backend không thêm ràng buộc nào khác ngoài trần 5.000.
- **`center`:** lấy `[lon, lat]` từ `assets/cities_metadata.csv`, không tự suy từ geometry, và là `null` nếu metadata không có. Ví dụ trong spec (`[-0.1276, 51.5072]`) khác giá trị trong metadata của London (`[-0.0989, 51.4931]`); backend dùng giá trị trong metadata.
- **`year_min`, `year_max`, `n_locations`, `metric_types`, `data_kinds`, `ml_label_ok_rate`:** lấy từ `quality_by_city.csv`. Cột `years` của `cities_metadata.csv` đã cũ ở 30/35 thành phố nên không dùng.
- **`warning` của `/cities`:** không có nguồn nào cung cấp sẵn, nên được suy ra theo quy tắc cố định. Mỗi điều kiện dưới đây thêm một câu, các câu nối với nhau; nếu không điều kiện nào đúng thì `null`.
  - `modelled` có trong `data_kinds`: "Số liệu mô hình (modelled), không phải số đếm thực địa."
  - `proxy` có trong `data_kinds`: "Chỉ tiêu proxy (AADT_weekday_proxy, đếm ngày đại diện), không phải AADT đo trực tiếp."
  - `provider_estimated` có trong `data_kinds`: "Một phần dữ liệu là provider_estimated (ước tính của nhà cung cấp)." (dùng "Toàn bộ" nếu đó là `data_kind` duy nhất)
  - Có metric `*AAWT_as_AADT`: "AAWT dùng làm AADT (AAWT_as_AADT), không phải AADT thật."
- **Bản ghi mẫu ở spec 5.3** (London 2025, `location_id` 18066): khớp parquet ở mọi trường, trừ `flow_scope`. Spec ghi `whole_road`, dữ liệu thật là `both_on_oneway_way`. API trả theo dữ liệu thật.
- **Khóa trùng:** trả đủ các dòng trùng khóa kèm cờ `duplicate_key`, đúng như dữ liệu nguồn (toàn bảng có 10.351 khóa trùng, gồm 46.196 dòng). Với `ml_only=true`, kết quả không còn khóa trùng nào, vì không có dòng `ml_label_ok` nào trùng khóa.
- **Thiếu một trong ba file bắt buộc:** server không khởi động. Đã làm ở bản 1.1.0.

### Theo output thật của team khác

- **`/stats/eda`:** các trường theo đúng `outputs/eda/eda_summary.json` (khối `by_city_road_type`) mà Team 2 đã bàn giao: `city`, `metric_type`, `flow_scope`, `osm_type`, `year_window`, `n_locations`, `n_observations`, `mean`, `median`, `iqr`, `p10`, `p90`, `missing_lanes_rate`, `missing_maxspeed_rate`.
  - **Sai lệch so với spec 5.4:** file của Team 2 không có `min`, không có phân tách theo `data_kind`, và tỷ lệ thiếu là của `osm_lanes`/`osm_maxspeed`, không phải của giá trị lưu lượng. Team 7 không tự tính bù các trường này; đang chờ Team 2 xác nhận.
  - Ở bản 1.0.0, endpoint trả 503 với `reason: not_integrated`, vì phần đọc file được tích hợp ở giai đoạn sau.

### Dự kiến theo spec, chờ định dạng thật (PROVISIONAL)

- **`/stats/temporal` (Team 3):** chưa có file. Model `TemporalSeries` gồm `points` (`year`, `value`, `base_year_index`, `n_locations`), `trend`, `theil_sen_slope`, `mann_kendall_p_value`, `quality_flags`. Một chuỗi không trộn `metric_type` hay `direction`.
- **`/layers/clusters`, `/layers/lisa` (Team 5):** chưa có file. Các trường lấy theo mã nguồn `assets/spatial_analysis.py`, chưa đối chiếu với file thật.
  - Trường `lisa_significant` của Team 5 được trả dưới tên `significance` (theo spec).
  - Trong file của Team 5, cluster và LISA nằm chung một feature; API tách thành hai layer.
- **`/layers/graph` (Team 4):** file mới có ở nhánh `feature/team4-graph-features`, chưa vào master.
  - Đặc trưng đồ thị không phụ thuộc năm (mỗi `(city, location_id)` có một dòng), trong khi spec bắt buộc tham số `year`. Cách xử lý sẽ chốt khi tích hợp.
- **`/predict` (Team 6):** chưa có model. Body hiện lấy theo ví dụ ở spec 5.7; bản cuối sẽ theo `model_schema.json`.
  - Response dùng tên trường `model_version`, `warnings` (danh sách), `reference_interval` (khớp mock của Team 8; spec viết "warning"), `out_of_domain` và `disclaimer`.
  - Body không bao giờ nhận `cluster_id` hay `lisa_quadrant`.

### Lưu ý cho Team 8

- Tách `quality_flags` bằng `;`, không phải dấu phẩy. Ví dụ: `single_day_count_expanded;station_moved`.
- Tên thành phố trong dữ liệu là `Malmo` (không dấu), không phải `Malmö`.
- `osm_match_status` chỉ có `matched`, `no_candidate`, `not_run`; không có `unmatched`.
- Lỗi query của các endpoint GET là **400** `invalid_filter`, không phải 422.
- `/stats/eda` không có `min`, `missing_rate`, `data_kind_breakdown` (xem mục Team 2 ở trên).
- Trong `/layers/*`, `data` là một GeoJSON `FeatureCollection`.
