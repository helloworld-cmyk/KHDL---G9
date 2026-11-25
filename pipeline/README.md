# Gói `pipeline` — điều phối 12 bước (Duy, 6.2)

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

`pipeline run` chạy đúng 12 bước ở 3B.3. Bước chưa có code hoặc ngoài nấc đang làm
thì ghi `skipped` và chạy tiếp; bước lỗi thì dừng, không có release mới. Cuối mỗi
lần chạy (kể cả lỗi) ghi `data/pipeline_run.json`, nối một dòng vào
`data/pipeline_history.jsonl`, rồi `push-status` lên bucket `serve`.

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

Bước `graph` chỉ nối đặc trưng cạnh đã tính offline với `traffic_clean.parquet` mới
(`assets/graph_features.py`), mặc định đọc `outputs/graph/cache/gd2/`. Đổi nguồn
bằng biến môi trường (ví dụ khi đã sinh đặc trưng trên vùng N0):

```bash
PIPELINE_GRAPH_SOURCE=data/network/features python -m pipeline run --data-dir data --tier 2b
```

Nguồn phải chứa `edges_<slug>.parquet` mỗi thành phố. Thành phố không có đồ thị thì
không có dòng trong `graph_features.parquet` và pipeline vẫn chạy tiếp.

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
