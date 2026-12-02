# Gói `pipeline` — điều phối các bước (6.2)

`python -m pipeline` nối các bước của pipeline thành một lệnh, ghi lịch sử chạy và
xuất bản release. Hợp đồng chi tiết ở `docs/KE_HOACH_V4_0.md` phần 3B.3–3B.4.

## Chạy

```bash
# Một lần, khởi tạo data/ khi mock web đang ở đợt nền (release_0):
python -m pipeline init --data-dir data --max-year 2024

# Chạy một lần pipeline (nấc lấy từ PIPELINE_TIER, mặc định 2a):
python -m pipeline run --data-dir data

# Chọn nấc ngay trên lệnh (2a: đường tối thiểu; 2b: thêm 4 bước phân tích; 2c: thêm lake_push):
python -m pipeline run --data-dir data --tier 2b
```

`pipeline run` chạy theo thứ tự ở 3B.3. Từ nấc 2A, sau `build` sẽ chạy
`city_context` rồi `station_review`. Bảng bối cảnh nằm ở
`<W>/outputs/context/city_year_context.csv`, còn bảng F5 ở `<W>/outputs/quality/`.
Bước chưa có code hoặc ngoài nấc đang làm thì ghi `skipped` và chạy tiếp.
Bước lỗi thì dừng, không có release
mới. Cuối mỗi lần chạy (kể cả lỗi) ghi `data/pipeline_run.json`, nối một dòng vào
`data/pipeline_history.jsonl`, rồi `push-status` lên bucket `serve`.

`city_context` đọc snapshot có sẵn trong `<D>/external/`. Tải nguồn bằng
`context_crawl fetch` trước lần chạy, hoặc dùng bộ snapshot do nhóm bàn giao.
Khi chưa có snapshot bối cảnh, bước ghi `skipped` kèm lý do.

Sau `train`, bước `bottleneck` ghi `vc_stations.parquet`, `cuts.parquet` và
`k_factor.csv` vào `<W>/outputs/bottleneck/`. Bước đọc N0 từ `<D>/network/`
và dùng dữ liệu theo giờ Oslo, Zurich trong `<W>/datasets/`. Khi workspace
chưa có bản theo giờ, pipeline chép các file nguồn có sẵn vào workspace.
Compose gắn các file nguồn, bảng dung lượng và bản chụp sông ở chế độ chỉ đọc.
Nếu thiếu N0 đợt 1 hoặc nguồn cần thiết, bước ghi `skipped` kèm file còn thiếu.

`network_aadt` chạy `assets.f1_cqr` rồi `assets.f1_network` sau `bottleneck`.
CQR dùng model, schema, báo cáo train và danh sách trạm test của workspace,
ghi bundle vào `<W>/outputs/ml/network_aadt/`. Dự báo theo cạnh cho Vienna,
Zurich, Hamburg, Oslo, Paris, Madrid, Rennes và London nằm ở
`<W>/outputs/network_aadt/<city>.parquet`.
Nếu thiếu N0 hoặc file model cần thiết, bước ghi `skipped` kèm lý do. Nếu
`train` giữ model có `data_version` cũ, bước cũng được bỏ qua vì CQR yêu cầu
model và bảng sạch có cùng phiên bản dữ liệu.

Sau khi `f1_network` thành công, bước chạy `assets.f8_m3` để ghi
`nodes.parquet` và `danh_gia_m3.csv` vào `<W>/outputs/bottleneck/`. M3 dùng
bảng F1 vừa tạo cho Vienna, Zurich, Hamburg, Oslo, Madrid, London và Rennes,
cùng `k_factor.csv` và N0. M3 dùng số đo của Paris tại
`<D>/bottleneck/paris_node_flows.parquet` nếu có. Khi M3 trả mã 10, lý do
được ghi trong thông điệp của `network_aadt` và bước vẫn là `success`.

## Chạy từ một bước bất kỳ để gỡ lỗi (6.2 bước A)

`--from-step` chạy từ bước đó trở đi, các bước trước ghi `not_run`; `--to-step`
dừng sau bước đó. Dùng để thử lại một bước mà không chạy lại cả pipeline:

```bash
python -m pipeline run --data-dir data --tier 2b --from-step graph
python -m pipeline run --data-dir data --tier 2b --to-step temporal
```

Khi có `--from-step`, workspace được chép thêm `harmonized_traffic_data/` của release
mới nhất đã xuất bản (không chỉ `datasets/`, `outputs/ml/`), để các bước phân tích
(`eda`, `temporal`, `graph`, `spatial`) có sẵn `traffic_clean.parquet` mà chạy — vì
`build` đã bị bỏ qua. Nếu chưa có release nào thì bước phân tích sẽ lỗi thiếu
`traffic_clean.parquet`.

Lưu ý: bỏ qua bước `fetch` (dùng `--from-step` sau nó) thì không phát hiện được
`no_new_data`; lần chạy đó luôn đi tiếp các bước trong khoảng đã chọn.

Tên bước không có trong bảng bước thì lệnh báo lỗi và trả mã 2.

## Bước chạy bằng notebook (6.2 bước A.6)

Bước `eda`/`temporal` có thể chạy notebook thay cho module (phương án dự phòng cho
Team 2 và Team 3). Đặt biến môi trường trỏ tới notebook; notebook đọc đường dẫn
vào/ra từ `PIPELINE_INPUT` / `PIPELINE_OUTPUT` (không ghi cứng đường dẫn):

```bash
PIPELINE_NOTEBOOK_EDA=outputs/eda/eda.ipynb python -m pipeline run --data-dir data --tier 2b
```

Notebook chạy bằng `nbclient`. Notebook lỗi thì bước ghi `failed` và dừng các bước
sau; thiếu file notebook thì bước ghi `skipped`.

## Bước `graph` và nguồn đặc trưng offline

Bước `graph` ghép đặc trưng cạnh GD2 của Team 4 với `traffic_clean.parquet` trong
workspace qua `assets.graph_features`. Đặt `edges_hamburg.parquet`,
`edges_oslo.parquet` và `edges_zurich.parquet` vào `<D>/network/graph/`, với `<D>`
là thư mục `--data-dir`. Pipeline truyền `--graph-source <D>/network/graph`.
[Tải bộ GD2 trên Drive](https://drive.google.com/drive/folders/1lBji8SDbq2TpX7qsglH2ee8rTdi47pYW)

Khi cần trỏ tới bộ GD2 ở thư mục khác, đặt `PIPELINE_GRAPH_SOURCE`. Pipeline
xuất `outputs/graph/graph_features.parquet` trong workspace cho các thành phố có
bảng cạnh. Khi thiếu nguồn cho tất cả thành phố, bước trả mã 10 kèm lý do và
pipeline chạy tiếp.

## Bước `reload`

- Nấc 2A: in ra lệnh khởi động lại backend và trả mã 10 (`skipped`).
- Từ nấc 2B: gọi thẳng `docker compose restart backend`.

## Quay về release trước

`publish` đổi con trỏ `current.json` trên bucket `serve`; lần chạy lỗi không đổi
release đang phục vụ. Quay về một release cũ rồi khởi động lại backend:

```bash
python -m pipeline.release rollback --release-id <release_id>   # trỏ current.json về release cũ
docker compose restart backend                                   # backend nạp lại release đó
```

`release_id` là tên thư mục trong `data/releases/` và `releases/<release_id>/` trên
bucket. Sau `rollback`, lần `pipeline run` kế tiếp vẫn chép `datasets/` và
`outputs/ml/` từ release mới nhất đã xuất bản, không mất dòng.

## Lớp thô

Từ nấc 2C, bước `lake_push` đẩy bản thô của lần chạy (`data/raw/<run_id>/`, do
`traffic_crawl` ghi) lên bucket `raw` (biến `S3_BUCKET`, mặc định `raw` trong Compose).
Không đặt `S3_BUCKET` hoặc thiếu thông tin MinIO thì bước ghi `skipped`, pipeline vẫn
chạy tiếp vì bản thô đã nằm trên đĩa.

```bash
python -m pipeline.lake push --data-dir data --run-id <run_id>
python -m pipeline.lake pull --data-dir data --run-id <run_id> [--output <thư mục rỗng>]
```

- Khóa đối tượng: `<run_id>/<đường dẫn tương đối trong data/raw/<run_id>/>`.
- `<run_id>/_manifest.json` ghi `run_id`, `created_at` và `objects` (`key`, `size`,
  `sha256`), đẩy sau cùng. Chạy lại `push` cho cùng lần chạy không tạo bản trùng; đối
  tượng đã đẩy không bị sửa hay xóa, file thô khác nội dung thì lệnh báo lỗi.
- `pull` tải lần chạy về một thư mục tạm (hoặc `--output`), đối chiếu kích thước và
  SHA-256 với `_manifest.json`, rồi in đường dẫn thư mục ở dòng cuối.

Lấy lại một lần chạy từ bucket rồi phân tích lại:

```bash
python -m pipeline.lake pull --data-dir data --run-id <run_id> --output tmp/raw_<run_id>
python -m traffic_crawl parse --input tmp/raw_<run_id> --output tmp/treated_<run_id> --no-ack
```
