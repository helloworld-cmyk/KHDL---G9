# Kế hoạch v3.2 — Pipeline dữ liệu tự động (thư mục chạy `data/` + backend phục vụ từ MinIO)

**Nhóm 9 · 10 người · sửa đúng một mục so với v3.1: mục 3B.1 (thư mục chạy + nơi backend đọc dữ liệu); các mục khác chép nguyên văn v3.1**

**Mục đích của bản này:** chốt kiến trúc v3.2 thành văn bản nằm trong repo (không còn nằm trong `.agent/` bị `.gitignore`) trước khi ai đó sửa code đường dẫn. Sau khi chốt, mỗi người làm theo mục riêng của mình ở phần 5 và 6.

**Vị trí file:** `contracts/plan_v3.2.md`. Đề xuất ban đầu là `docs/plan_v3.2.md`, nhưng `docs/` đang bị `.gitignore` chặn (mục "local documents") nên file đặt ở đó sẽ không commit được. `contracts/` là thư mục hợp đồng đã định ở Q9 và không bị ignore.

**Thay đổi so với v3.1 — chỉ mục 3B.1:**

| v3.1 | v3.2 | Lý do |
|---|---|---|
| `runs/current/` — pipeline ghi thẳng vào thư mục backend đang đọc | `data/` gồm `raw/` bất biến, `workspace/<run_id>/`, `releases/<release_id>/` bất biến; publish nguyên tử | Một lần chạy lỗi không làm mất dữ liệu tốt đang phục vụ; backend không bao giờ đọc thư mục đang ghi; rollback = đổi con trỏ |
| Backend đọc **file trên đĩa** (`TEAM7_DATA_ROOT=/app/runs/current`) | Backend đọc **object từ bucket `serve` trên MinIO**, resolve release qua con trỏ `current.json` (object) | Dữ liệu phục vụ đi qua kho đối tượng; đĩa chỉ còn là nơi pipeline làm việc |
| `STAGE_DIR=/app/runs/current` | `DATA_DIR=/app/data` (chỉ pipeline dùng) | Đổi gốc dữ liệu làm việc |
| `TEAM7_DATA_ROOT` | (bỏ) — thay bằng `S3_*` + `S3_BUCKET_SERVE=serve` | Backend không đọc đĩa nữa |
| Volume `./runs` → `/app/runs` cho cả `backend`, `frontend`, `pipeline` | Volume `./data` → `/app/data` **chỉ cho `pipeline`** | backend/frontend không mount đĩa dữ liệu |
| `pipeline_run.json`, `pipeline_history.jsonl` nằm trong `<stage>` | Pipeline ghi ở gốc `data/` rồi đẩy lên gốc bucket `serve`; mỗi release kèm `manifest.json` + bản sao `pipeline_run.json` | Backend đọc được trạng thái kể cả khi lần chạy lỗi |
| MinIO tùy chọn (chỉ lớp thô) | MinIO **bắt buộc** cho việc phục vụ dữ liệu; push lớp thô vẫn tùy chọn | Backend lấy object qua MinIO |

**Trạng thái phê duyệt (16/11/2026):** chờ đồng thuận **Hùng** (backend đọc object từ MinIO thay cho file đĩa — thay đổi lớn nhất của bản này), **Lâm** (Docker/volume — chỉ `pipeline` mount `data/`, `minio` thành dịch vụ bắt buộc) và **Khanh** (publish/rollback giờ cần MinIO). Dòng thay đổi hợp đồng 3B.1 (kèm phần đọc của 3B.6/3B.7) sẽ được ghi vào `contracts/CHANGELOG.md` sau khi đồng ý. **Trước khi có đồng thuận: mọi việc vẫn làm theo v3.1 (`runs/current/`, backend đọc đĩa), không sửa đường dẫn nào.**

Nội dung dưới đây chép nguyên văn từ `.agent/temp/plan_fullpipeline.md` (v3.1, ngày 13/11/2026), trừ: khối tiêu đề này, mục 3B.1 (viết lại), các ghi chú đánh dấu "(v3.2" ở mục 3, 3B.3, 3B.6, 3B.7, hai dòng Q1/Q7 ở phần 8. Người soạn: Hà Đức Duy, 16/11/2026.

**Ba giai đoạn, làm lần lượt:**

| Giai đoạn | Việc | Kết thúc khi |
|---|---|---|
| 1. Việc cũ | Mỗi người hoàn tất phần đang dở, nối đủ các endpoint | Gắn tag `baseline-v2` |
| 2. Pipeline tự động | Cả nhóm chỉ làm pipeline | Gắn tag `pipeline-v1` |
| 3. Mở rộng | Các chức năng ở phần 7 | — |

Không ai làm giai đoạn sau khi giai đoạn trước chưa xong.

---

## 0. Kịch bản: dữ liệu "mới" là gì

**Dữ liệu là dữ liệu thật của nhóm, không sinh giả.** Thứ được mô phỏng chỉ có trang web nguồn và thời điểm công bố.

AADT là trung bình cả năm nên phải hết năm mới tính được. Số liệu năm 2025 vì vậy được các thành phố công bố trong năm 2026. Kịch bản của pipeline bám đúng điều này:

> Hệ thống đang có dữ liệu 2015–2024. Trong năm 2026, các thành phố lần lượt công bố số liệu 2025 lên cổng dữ liệu. Pipeline phát hiện file mới, tải về, kiểm tra, ghép vào kho, tính lại phân tích, train lại mô hình, dashboard cập nhật.

- 23/35 thành phố có số liệu 2025, tổng 19.910 dòng lớp 1 (theo `traffic_paper_v2_counts.csv`).
- Mock web ban đầu chỉ lộ file tới năm 2024. Mỗi **đợt công bố** lộ thêm file 2025 của một nhóm thành phố.
- **Không xóa dữ liệu nào.** Cả 35 thành phố có mặt trong kho ngay từ đầu với mọi năm tới 2024 và đều được dùng để train mô hình. 12 thành phố không có số liệu 2025 được coi là dữ liệu đã thu thập từ trước, giữ nguyên qua mọi đợt. Thứ duy nhất bị giấu lúc đầu là file năm 2025 của 23 thành phố kia.
- Ba đợt công bố:

  | Đợt | Thành phố công bố số liệu 2025 | Dòng lớp 1 | Mục đích |
  |---|---|---|---|
  | 1 | Vienna (70), Zurich (212), Hamburg (290), Oslo (509) | 1.081 | Chạy nhanh, thấy đủ luồng |
  | 2 | London (2.045), Madrid (5.055) | 7.100 | Lớp cụm và LISA 2025 của Team 5 xuất hiện |
  | 3 | 17 thành phố còn lại có 2025 | 11.729 | Kho trở về đúng bằng bộ dữ liệu đã chốt |

- Sau đợt 3, số dòng lớp 1 theo thành phố × năm phải khớp toàn bộ `traffic_paper_v2_counts.csv`. Đây là phép kiểm tra pipeline không làm mất hay thêm dòng. Thời gian crawl đợt 3 chưa đo (**cần chạy để kiểm tra**); nếu quá lâu thì đợt 3 chạy trước buổi demo, không chạy trực tiếp.

Sau mỗi đợt, những thứ thay đổi nhìn thấy được trên dashboard: thời điểm cập nhật, điểm đo năm 2025 trên bản đồ, chỉ số phục hồi so với 2019 kéo tới 2025 (Team 3), lớp cụm và LISA 2025 (Team 5), phiên bản mô hình (Team 6).

---

## 1. Khác gì so với v3.0

| v3.0 | v3.1 | Lý do |
|---|---|---|
| Cronjob sinh dữ liệu mới mỗi ngày, "thời gian thực", WebSocket | Mock web phục vụ **dữ liệu thật**, lộ dần số liệu năm 2025 theo từng đợt công bố (phần 0) | AADT là số theo năm. Dữ liệu sinh giả làm sai kết quả Team 3 và Team 6 |
| Airflow + dbt + Spark + TimescaleDB + Redis + Prometheus + Grafana + Great Expectations + DVC | MLflow + Docker Compose + GitHub Actions. Điều phối bằng một lệnh Python. MinIO cho lớp thô. PostGIS sang giai đoạn 3 | 344.193 dòng không cần Spark hay Timescale; thời gian ngắn |
| Team 7 viết lại sang ORM | Backend giữ nguyên, chỉ đổi thư mục dữ liệu nó đọc | Backend đã có `Settings(root=...)` và 126 test |
| Team 2–5 bỏ notebook | Rút phần tính toán ra module chạy bằng lệnh; notebook giữ để trình bày | Team 5 đã làm đúng kiểu này (`assets/spatial_analysis.py`) |
| Viết crawler mới bằng requests + BeautifulSoup | Dùng `fake_crawl/` Minh đã viết (server, crawler, retry, resume, test) | Đã có, chỉ cần bổ sung |
| Great Expectations | `assets/check_treated.py` làm cổng chất lượng | Đã có và đã đúng schema của nhóm |

Thêm sau góp ý của nhóm: **MinIO lưu lớp dữ liệu thô** và **trang giám sát pipeline** (phần 3, 6.2, 6.3, 6.9).

Để sang giai đoạn 3: PostGIS, Prefect/Airflow, Prometheus + Grafana, triển khai tự động (CD).

---

## 2. Tiến độ hiện tại (đọc từ GitHub ngày 13/11)

| Người | Phần | Trạng thái | Còn thiếu |
|---|---|---|---|
| Khanh | Team 1 dữ liệu | Xong, đã vào `master` | Nhánh `khanh` chậm `master` 31 commit |
| Minh | Mock web + crawler | Đang làm: `fake_crawl/` trên nhánh `vienna-milan_data` (commit 12/11) | Nhánh tách từ commit cũ, chậm `master` 50 commit, chưa có PR |
| Huy | Team 2 EDA | Gần xong: `outputs/eda/eda_summary.json`, backend đã đọc | Q2 chưa có code trên `master` (chuyển sang phần mở rộng) |
| Long | Team 3 thời gian | Gần xong: `temporal_panel.parquet`, Mann–Kendall, audit 35 thành phố | Thiếu `outputs/temporal/temporal_summary.json` |
| Duy | Team 4 đồ thị | Gần xong: Zurich, Oslo, Hamburg | File nằm ở `team4-graph-features/outputs/graph/shared/`, backend đọc `outputs/graph/` |
| Lâm | Team 5 không gian | Xong: `assets/spatial_analysis.py` + `outputs/2025/` (London, Madrid 2025) | Không |
| Mai | Team 6 mô hình | Chưa bàn giao: `assets/train_traffic_model.py` trên `team4-model` | Chưa merge; ghi `outputs/model/aadt_model.joblib`, backend chờ `outputs/ml/model_pipeline.joblib` + `outputs/ml/model_schema.json` |
| Thái | Team 6 / DB | **Chưa có commit nào trên repo** | Cần báo tình trạng khi chốt plan |
| Hùng | Team 7 backend | Xong phần đã có dữ liệu: contract 1.3.0, 126 test | Chưa có phần đọc cho Team 3, Team 4, Team 6 (`loaders.py` mới đăng ký `eda_summary` và `spatial_layers`); `services/prediction.py` còn `NotImplementedError` |
| Thi | Team 8 frontend | Xong: Streamlit 3 màn hình, có mock mode | Chờ các endpoint 503 mở |

Chưa có trong repo: Docker, CI, DB, lệnh chạy pipeline.

---

## 3. Luồng pipeline

```
 [1] Mock web (fake_crawl serve)            Khanh + Minh
      chỉ lộ file tới năm đã công bố của từng thành phố
        │  HTTP: HTML phân trang + trang chi tiết
        ▼
 [2] Crawler (fake_crawl crawl)             Khanh + Minh
      tải HTML, payload từng bản ghi, nhật ký request
        │
        ▼
 [2a] Lớp thô: đẩy nguyên trạng lên bucket MinIO     Khanh + Minh
      raw/<đợt>/<Country>/<City>/...
        │
        ▼
 [2b] Phân tích từ bucket → file treated            Minh
      → <stage>/datasets/<Country>/<City>/treated/*.geojson
        │
        ▼
 [3] Cổng chất lượng (check_treated)        Khanh
      lỗi → dừng, ghi lý do, các bước sau không chạy
        │
        ▼
 [4] merge_treated → build_dataset          Khanh
      → <stage>/harmonized_traffic_data/traffic_clean.parquet + quality_by_city.csv
        │
        ├──► [5] Nạp PostGIS (giai đoạn 3)
        │
        ├──► [6] Phân tích                  Huy · Long · Duy · Lâm
        │        eda · temporal · graph · spatial → <stage>/outputs/...
        │
        └──► [7] Train + MLflow + dự đoán   Mai + Thái
                 → <stage>/outputs/ml/...
        │
        ▼
 [8] Backend nạp lại, /health có last_updated     Hùng
        ▼
 [9] Dashboard hiện "Cập nhật lần cuối"           Thi
     + trang "Tình trạng pipeline" (giám sát)     Thi + Duy

 Điều phối các bước [2]→[8]: python -m pipeline run    Duy
 Mỗi lần chạy ghi một dòng vào lịch sử chạy              Duy
 Đóng gói: docker compose up + CI                      Lâm
```

**Thư mục `<stage>`** có cùng cấu trúc với gốc repo (`datasets/`, `harmonized_traffic_data/`, `assets/cities_metadata.csv`, `outputs/`), để `check_city(city, root)`, `merge(city_names, root)` và `Settings(root)` dùng được ngay mà không sửa logic. Pipeline **không ghi** vào `harmonized_traffic_data/` đã chốt của repo.

> **v3.2:** thư mục này là `data/workspace/<run_id>/` trong lúc các bước chạy, và trở thành `data/releases/<release_id>/` (bất biến) sau khi publish; pipeline đẩy release lên **bucket `serve` trên MinIO** và backend đọc **object** từ đó (resolve qua con trỏ `current.json`), không đọc file trên đĩa. Xem bảng quy tắc đọc lại ở 3B.1.

**Ba lớp dữ liệu:**

| Lớp | Nội dung | Nơi lưu |
|---|---|---|
| Thô | Những gì crawler tải về, giữ nguyên trạng: trang HTML, payload từng bản ghi, nhật ký request. Chia theo đợt công bố và thành phố | Bucket MinIO `raw/` |
| Đã chuẩn hóa | File `treated/*.geojson` phân tích ra từ lớp thô, đã qua cổng chất lượng | `<stage>/datasets/` |
| Dùng được | `traffic_clean.parquet`, kết quả phân tích, model | `<stage>/harmonized_traffic_data/`, `<stage>/outputs/` |

Lớp thô cho phép chạy lại bước phân tích mà không crawl lại, và tra được một con số đến từ lần crawl nào. "Thô" ở đây là đầu ra của crawler, **không phải** file raw gốc của 35 thành phố: bước raw gốc → treated (35 notebook, ghép đường OSM qua Overpass) không nằm trong pipeline tự động.

**Chạy tăng dần (incremental):** `<stage>` được khởi tạo bằng các file `treated/` có sẵn của mọi thành phố, **chỉ tới năm 2024**. Mỗi đợt công bố, crawler chỉ lấy các file 2025 vừa lộ ra. Lý do: crawler đọc từng trang chi tiết, crawl lại toàn bộ 158.278 dòng lớp 1 mỗi lần là quá lâu.

---

## 3A. Ba nhóm và hợp đồng giữa các nhóm

Pipeline chia thành ba khúc, mỗi khúc một nhóm. **Giữa các nhóm chỉ trao đổi qua file có cấu trúc đã chốt**; bên trong nhóm tự thống nhất cách làm.

| Nhóm | Người | Phụ trách | Mục |
|---|---|---|---|
| **Dữ liệu** | Khanh (lead), Minh, Duy, Long, Huy | Mock web, crawler, lớp thô MinIO, cổng chất lượng, ghép dữ liệu, các module phân tích, lệnh điều phối, lịch sử chạy | 6.1, 6.2, 6.3, 6.6, 6.7 |
| **AI** | Mai (lead), Thái | Train, MLflow, quy tắc thay model, dự đoán hàng loạt | 6.5 |
| **Ứng dụng** | Lâm (lead), Hùng, Thi | Backend, dashboard, trang giám sát, Docker, CI, máy chạy demo | 6.4, 6.8, 6.9 |

Trong nhóm Dữ liệu có hai cụm: thu thập (Khanh, Minh; Duy phần điều phối) và phân tích (Long, Huy, Duy phần đồ thị). Bước phân tích không gian vẫn do Lâm giữ, chạy trong luồng của nhóm Dữ liệu và theo quy ước phần 4.

**Hợp đồng giữa các nhóm:**

| Từ → tới | Giao gì | Đã có sẵn | Phải chốt mới |
|---|---|---|---|
| Dữ liệu → AI | `<stage>/harmonized_traffic_data/traffic_clean.parquet` | Cột và cờ theo `DATA_DICTIONARY.md` | Không |
| Dữ liệu → Ứng dụng | `traffic_clean.parquet`, `quality_by_city.csv`, `cities_metadata.csv`, các file `outputs/eda`, `outputs/temporal`, `outputs/graph`, `outputs/2025` | Bảng "Đường dẫn input" trong `backend/README.md`; quy tắc `data_version` | `pipeline_run.json`, `pipeline_history.jsonl` |
| AI → Ứng dụng | `outputs/ml/model_pipeline.joblib`, `model_schema.json`, `predictions.parquet` | Đường dẫn trong `backend/config.py` | Cấu trúc `model_schema.json` (Q4), cột của `predictions.parquet` |
| AI → Dữ liệu | Lệnh train gọi được từ `pipeline run`; kết quả train để ghi lịch sử chạy | Tham số `--data`, `--output-dir` | `train_summary.json`: MAE model mới, MAE model đang dùng, có thay model không |
| Ứng dụng → hai nhóm kia | Tên dịch vụ, cổng, biến môi trường trong Docker Compose | Không | `.env.example` |

**Cách chốt:** nội dung của từng file ở cột "Phải chốt mới" đã ghi sẵn ở phần 3B. Việc đầu tiên của giai đoạn 2 là lead của mỗi nhóm chép các mẫu đó vào `contracts/`. Nhóm khác viết code theo file mẫu, không chờ code thật.

**Đổi hợp đồng:** chỉ khi người phụ trách của hai nhóm liên quan đồng ý (ba lead: Khanh, Mai, Lâm), và ghi một dòng vào `contracts/CHANGELOG.md`. Thay đổi bên trong một nhóm không cần báo.

**Merge:** lead merge PR của nhóm mình vào `master`. PR của chính lead thì một thành viên trong nhóm duyệt trước khi merge. PR chạm vào file của nhóm khác thì cần người của nhóm đó duyệt.

---

## 3B. Hợp đồng đã chốt

Mọi thứ trong phần này là **cố định**: tên file, tên trường, kiểu, cổng, câu lệnh. Đổi phải theo quy tắc ở 3A. Tên hàm, cách chia file bên trong module, thư viện dùng thì nhóm tự quyết. Số trong các mẫu JSON là **giá trị minh họa**, trừ khi ghi khác.

### 3B.1 Thư mục `data/`, bucket MinIO, cổng, biến môi trường (v3.2 — mục duy nhất được sửa so với v3.1)

**Vì sao đổi so với v3.1:** hai lý do.

1. v3.1 để pipeline ghi trực tiếp vào `runs/current/` — đúng thư mục backend đang đọc. Một lần chạy lỗi (đặc biệt lỗi ở `graph`/`spatial`/`train`, xảy ra sau khi `build` đã ghi đè parquet) làm hỏng dữ liệu tốt đang phục vụ, không có bản nào để quay lại, và backend có thể đọc phải thư mục đang ghi dở.
2. Ở v3.1 backend đọc file trên đĩa nên kho đối tượng không tham gia việc phục vụ dữ liệu. v3.2 cho **backend lấy object qua MinIO**: pipeline publish release lên bucket `serve` rồi đổi con trỏ `current.json`; backend resolve release từ con trỏ này, không đọc file trên đĩa.

v3.2 tách ba vai trò: **workspace** (nơi các bước ghi trong lần chạy, trên đĩa), **release** (bản chốt bất biến — trên đĩa làm nguồn đẩy, trên bucket `serve` làm nơi phục vụ), **con trỏ** `current.json` (object trong bucket `serve`, chỉ release đang phục vụ). Các bước baseline vẫn là cổng phụ thuộc như v3.1.

Cây thư mục `data/` trên đĩa — **nơi làm việc của riêng pipeline** (toàn bộ `data/` nằm trong `.gitignore`, không commit; `backend`/`frontend` không mount thư mục này):

```
data/
├── raw/                                  BẤT BIẾN — bản thô crawler giữ nguyên trạng, chia theo lần chạy
│   └── <run_id>/                         trang HTML, payload từng bản ghi, requests.jsonl, state.sqlite…
├── workspace/                            nơi các bước pipeline ghi trong lần chạy; không ai khác đọc
│   └── <run_id>/                         cấu trúc bên trong giống `<stage>` của v3.1:
│       ├── datasets/<Country>/<City>/treated/
│       ├── harmonized_traffic_data/
│       │   ├── traffic_paper_v2.geojson.gz
│       │   ├── traffic_clean.parquet
│       │   └── quality_by_city.csv
│       ├── assets/cities_metadata.csv
│       ├── outputs/
│       │   ├── eda/eda_summary.json
│       │   ├── temporal/temporal_panel.parquet, temporal_summary.json
│       │   ├── graph/graph_features.parquet
│       │   ├── 2025/spatial_layers.geojson
│       │   └── ml/model_pipeline.joblib, model_schema.json, predictions.parquet,
│       │          train_summary.json, test_locations.csv
│       ├── quality_report.json
│       └── manifest.json                 sinh ở cuối lần chạy, trước khi publish (xem dưới)
├── releases/                             BẤT BIẾN — bản chốt đã qua validation, là nguồn đẩy lên bucket `serve`
│   └── <release_id>/                     cây giống workspace, thêm:
│       ├── manifest.json
│       └── pipeline_run.json             bản sao pipeline_run.json của lần chạy publish release này
├── pipeline_run.json                     lần chạy gần nhất (kể cả failed / no_new_data)
└── pipeline_history.jsonl                mọi lần chạy, mỗi dòng một lần, chỉ nối thêm
```

Bucket MinIO — **nơi backend đọc dữ liệu**:

```
bucket "serve"                           backend CHỈ đọc bucket này
├── current.json                          con trỏ: release đang phục vụ (object)
├── pipeline_run.json                     lần chạy gần nhất (object, đẩy lại sau mỗi lần chạy)
├── pipeline_history.jsonl                mọi lần chạy, chỉ nối thêm (đẩy lại cả object sau khi nối)
└── releases/<release_id>/                cây giống data/releases/<release_id>/ trên đĩa:
    ├── harmonized_traffic_data/traffic_clean.parquet, quality_by_city.csv, …
    ├── assets/cities_metadata.csv
    ├── outputs/{eda,temporal,graph,2025,ml}/…
    ├── manifest.json
    └── pipeline_run.json                 bản sao của lần chạy publish release này

bucket "raw"                             lớp thô — giữ nguyên 3B.7 (push tùy chọn)
└── <run_id>/…
```

**Định nghĩa và quy tắc:**

- `run_id` = thời điểm bắt đầu lần chạy theo UTC, dạng `YYYYMMDDTHHMMSSZ` (ví dụ `20261116T031500Z`). Mọi thời điểm ghi trong file là UTC, dạng ISO 8601 có `Z`.
- `release_id` = `run_id` của lần chạy publish ra release; nếu trùng thì thêm hậu tố `-2`, `-3`…
- Con trỏ `current.json` (object ở gốc bucket `serve`) gồm đúng năm trường: `release_id`, `release_path` (prefix object, ví dụ `releases/20261116T031500Z`), `run_id`, `data_version` (12 ký tự đầu SHA-256 của `traffic_clean.parquet`), `dataset_version` (SHA-256 đầy đủ). Put object thay thế là nguyên tử ở mức object.
- **Publish** chỉ diễn ra sau khi validation pass, theo thứ tự: kết tinh workspace thành `data/releases/<release_id>/` trên đĩa → đẩy toàn bộ cây release lên `serve/releases/<release_id>/…` (kèm `manifest.json` và bản sao `pipeline_run.json`, đối chiếu SHA-256 khi đẩy) → đẩy `pipeline_run.json`/`pipeline_history.jsonl` lên gốc bucket → cuối cùng put con trỏ `current.json`. Lỗi ở bước `graph`/`spatial`/`train` **không được** làm đổi release đang phục vụ.
- **Backend chỉ đọc bucket `serve`**: đọc object `current.json` để lấy release hiện hành, rồi đọc artifact dưới prefix `releases/<release_id>/…`, cùng `pipeline_run.json`/`pipeline_history.jsonl` ở gốc bucket. Không đọc đĩa, không đọc bucket `raw`, không biết workspace tồn tại.
- **Rollback** = kiểm tra `manifest.json` của release đích còn trên bucket và hợp lệ, rồi put lại `current.json` trỏ tới release đó; không sửa nội dung release.
- **Hệ quả bắt buộc:** MinIO không còn là dịch vụ tùy chọn cho việc phục vụ dữ liệu — backend chỉ có dữ liệu khi `minio` chạy; publish và rollback đều cần MinIO. Pipeline vẫn chạy được các bước phân tích khi không cấu hình MinIO (lớp thô bỏ qua push như 3B.7), nhưng bước publish thiếu MinIO thì dừng với lỗi rõ ràng; release vẫn nằm nguyên trên đĩa chờ đẩy lại bằng lệnh `pipeline release push <release_id>` (đề xuất, làm ở B.5).
- Backend nạp parquet/geojson qua S3 bằng `boto3` (`get_object` → BytesIO) hoặc `fsspec`/`s3fs` (`read_parquet("s3://…", storage_options=…)`) — Hùng tự chọn thư viện; nếu hiệu năng nạp là vấn đề thì cho phép cache cục bộ dữ liệu đã tải, quyết định ghi vào `contracts/CHANGELOG.md`.
- `data/raw/` và release (trên đĩa lẫn trên bucket) là bất biến: không sửa nội dung bên trong. Dọn dẹp: xóa workspace đã publish thành công, giữ workspace lần lỗi gần nhất để gỡ lỗi; **không xóa `data/raw/`**; release giữ lại = release đang phục vụ + release nền (khởi tạo tới 2024) + ít nhất một release thành công trước đó, phần cũ dọn trên cả đĩa và bucket theo cùng chính sách; ghi dung lượng đĩa và bucket vào log.
- **Tất định:** build 2 lần cùng input phải cho cùng `data_version`. Nếu một writer không tất định thì hash nội dung canonical (khóa sắp xếp + giá trị); quyết định ghi vào `contracts/CHANGELOG.md`.
- `manifest.json` (tóm tắt): `run_id`, commit code, SHA-256 đầy đủ của input và từng artifact, `dataset_version` (SHA-256 đầy đủ), `data_version` (12 ký tự), phiên bản dataset/schema, quality, trạng thái lần chạy, danh sách artifact bắt buộc.

Bảng dịch vụ và cổng **giữ nguyên như v3.1**, thêm một ghi chú:

| Dịch vụ (tên trong Docker Compose) | Cổng | Đưa ra ngoài máy |
|---|---|---|
| `mock-web` | 8765 | Không |
| `backend` | 8000 | Không |
| `frontend` | 8501 | Có, qua đường hầm lúc demo |
| `mlflow` | 5000 | Không |
| `minio` | 9000 (API), 9001 (trang quản trị) | Không — **v3.2: bắt buộc, backend phục vụ dữ liệu từ đây** |
| `pipeline` | không có cổng, chạy theo lệnh | — |

Thư mục `./data` của máy được gắn vào `/app/data` **của riêng `pipeline`** (v3.1 gắn `./runs` vào `/app/runs` cho cả ba dịch vụ). `backend` và `frontend` không mount thư mục dữ liệu: backend đọc MinIO, frontend lấy dữ liệu qua API backend.

| Biến môi trường | Ai đọc | Giá trị trong Docker Compose | Ghi chú |
|---|---|---|---|
| `DATA_DIR` | pipeline | `/app/data` | **Thay `STAGE_DIR` của v3.1**; gốc cây `data/` trên đĩa |
| `MOCK_WEB_URL` | pipeline | `http://mock-web:8765` | Giữ nguyên v3.1 |
| `RELEASE_FILE` | mock-web | `fake_crawl/releases/release_0.json` | Giữ nguyên v3.1; đổi file rồi khởi động lại `mock-web` để chuyển đợt |
| `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | pipeline **và backend** | `http://minio:9000`, … | **Bắt buộc cho backend** — backend đọc object qua MinIO |
| `S3_BUCKET` | pipeline (lớp thô) | `raw` | Giữ nguyên 3B.7; không đặt `S3_ENDPOINT` thì pipeline bỏ qua push lớp thô |
| `S3_BUCKET_SERVE` | backend | `serve` | Bucket chứa release + con trỏ `current.json` |
| `TEAM7_DATA_ROOT` | — | (bỏ) | Backend không đọc đĩa nữa |
| `TEAM7_API_URL` | frontend | `http://backend:8000/api/v1` | Giữ nguyên v3.1 |
| `MODEL_SCHEMA_PATH` | frontend | (bỏ) | frontend lấy schema qua `GET /api/v1/model/schema` (backend đọc object từ bucket `serve`) |
| `USE_MOCK` | frontend | `0` | Giữ nguyên v3.1 |
| `TEAM7_CORS_ORIGINS` | backend | theo `backend/README.md` | Giữ nguyên v3.1 |
| `MLFLOW_TRACKING_URI` | pipeline (bước train) | `http://mlflow:5000` | Giữ nguyên v3.1; không đặt thì bỏ qua MLflow |

**Quy tắc đọc lại các mục giữ nguyên của v3.1** (3B.2–3B.8 và các phần 0–2, 4–10 được chép nguyên văn; chỗ nào nhắc thư mục/biến của v3.1 thì đọc theo bảng này):

| Trong văn bản giữ nguyên (v3.1) | Đọc thành dưới v3.2 |
|---|---|
| `<stage>`, `<S>`, `runs/current/` khi là **nơi các bước pipeline ghi** trong lần chạy | `data/workspace/<run_id>/` |
| `<stage>`, `<S>`, `runs/current/` khi là **nơi backend đọc** | release hiện hành trên bucket `serve`, resolve qua object `current.json` |
| `<S>/raw/<run_id>/`, `raw/<đợt>/` (bản thô trên đĩa) | `data/raw/<run_id>/` |
| `<S>/pipeline_run.json`, `<S>/pipeline_history.jsonl` | pipeline ghi ở gốc `data/` rồi đẩy lên gốc bucket `serve`; backend đọc object |
| `STAGE_DIR` | `DATA_DIR` |
| `TEAM7_DATA_ROOT=/app/runs/current` | (bỏ) — backend đọc bucket `serve` qua `S3_*`, resolve qua `current.json` |
| `python -m pipeline init --stage <S> --max-year 2024` | `python -m pipeline init --data-dir <D> --max-year 2024`; đích ghi là release nền `data/releases/<base_id>/` rồi publish lên bucket `serve` (tên tham số chốt lại với Khanh — chủ sở hữu vẫn là Khanh) |
| `python -m pipeline.lake push/pull --stage <S> --run-id <run_id>` | `--data-dir <D>`; push lấy `data/raw/<run_id>/`, pull trả bản thô về thư mục tạm/workspace để chạy lại nửa phân tích |
| `root = <stage>` (backend khởi động với stage) | backend khởi động với bucket `serve` + con trỏ `current.json` |
| "Không commit dữ liệu trong `<stage>`" | Không commit gì trong `data/` (raw, workspace, releases) |
| Volume `./runs` → `/app/runs` | Volume `./data` → `/app/data`, chỉ cho `pipeline` |

### 3B.2 File công bố của mock web (nhóm Dữ liệu)

Bốn file trong `fake_crawl/releases/`: `release_0.json` (ban đầu), `release_1.json`, `release_2.json`, `release_3.json`. Mỗi file ghi trạng thái **sau** đợt đó (cộng dồn):

```json
{
  "release": 1,
  "label": "Đợt 1",
  "default_max_year": 2024,
  "max_year": {"Vienna": 2025, "Zurich": 2025, "Hamburg": 2025, "Oslo": 2025}
}
```

Thành phố không có trong `max_year` dùng `default_max_year`. Mock web chỉ lộ file `treated` có năm ≤ giá trị này. `release_0.json` có `max_year` rỗng. Tên thành phố viết đúng như `city_name` trong `assets/cities_metadata.csv`.

### 3B.3 Câu lệnh của từng bước

`pipeline run` gọi đúng các lệnh sau, theo đúng thứ tự. `<S>` là `runs/current`, `<P>` là `<S>/harmonized_traffic_data/traffic_clean.parquet` **(v3.2: đọc `<S>` thành workspace `data/workspace/<run_id>/` của lần chạy, `<P>` là parquet trong workspace, `raw/<run_id>` ở bước 1 là `data/raw/<run_id>/` — xem bảng quy tắc đọc lại ở 3B.1)**.

| # | Tên bước | Lệnh | Người |
|---|---|---|---|
| 0 | (một lần) | `python -m pipeline init --stage <S> --max-year 2024` | Khanh |
| 1 | `fetch` | `python -m fake_crawl crawl --base-url $MOCK_WEB_URL --output <S>/raw/<run_id>` | Minh |
| 2 | `lake_push` | `python -m pipeline.lake push --stage <S> --run-id <run_id>` | Khanh |
| 3 | `parse` | `python -m fake_crawl parse --input <S>/raw/<run_id> --output <S>/datasets` | Minh |
| 4 | `quality_gate` | `python -m pipeline.quality_gate --stage <S> --run-id <run_id>` | Khanh |
| 5 | `build` | `python -m pipeline.build --stage <S>` | Khanh |
| 6 | `eda` | `python -m assets.eda --input <P> --output <S>/outputs/eda` | Huy |
| 7 | `temporal` | `python -m assets.temporal --input <P> --output <S>/outputs/temporal` | Long |
| 8 | `graph` | `python -m assets.graph_features --input <P> --output <S>/outputs/graph` | Duy |
| 9 | `spatial` | `python -m assets.spatial_analysis --input <P> --output <S>/outputs/2025 --cities London Madrid --year 2025` | Lâm |
| 10 | `train` | `python -m assets.train_traffic_model --data <P> --output-dir <S>/outputs/ml` | Mai, Thái |
| 11 | `reload` | khởi động lại dịch vụ `backend` | Duy |

Lệnh 1, 9, 10 dùng tham số đã có trong code hiện tại. Lệnh `fake_crawl parse` và `pipeline init` là lệnh mới. Team 2 và Team 3 nếu dùng phương án notebook thì `pipeline run` chạy notebook thay cho lệnh 6, 7, với `--input` và `--output` truyền qua biến môi trường `PIPELINE_INPUT`, `PIPELINE_OUTPUT`.

**Mã thoát** (mọi lệnh): `0` thành công · `10` bỏ qua có lý do (in một dòng lý do ra stdout; ví dụ chưa có dữ liệu năm 2025 cho bước `spatial`, chưa có đồ thị cho thành phố nào) · số khác là lỗi. `pipeline run` coi `10` là `skipped` và chạy tiếp; lỗi thì dừng.

**Không có gì mới:** bước `fetch` không tải được bản ghi mới nào thì `pipeline run` dừng với trạng thái `no_new_data`, các bước sau ghi `not_run`.

### 3B.4 `pipeline_run.json` và `pipeline_history.jsonl` (nhóm Dữ liệu → nhóm Ứng dụng)

```json
{
  "run_id": "20261116T031500Z",
  "started_at": "2026-11-16T03:15:00Z",
  "finished_at": "2026-11-16T03:21:42Z",
  "status": "success",
  "release": 1,
  "failed_step": null,
  "error": null,
  "steps": [
    {"name": "fetch", "status": "success", "seconds": 41.2, "message": null},
    {"name": "spatial", "status": "skipped", "seconds": 0.8, "message": "no 2025 data for London, Madrid"}
  ],
  "new_data": [
    {"city": "Vienna", "year": 2025, "layer1_rows": 70}
  ],
  "quality": {"files_checked": 4, "files_rejected": 0, "problems": []},
  "data": {"fingerprint": "0123456789ab", "rows_clean": 0, "cities": 35, "year_max": 2025},
  "model": {"trained": true, "promoted": true, "model_version": "hgb-20261116T031500Z",
            "mae_new": 0.0, "mae_current": null}
}
```

| Trường | Kiểu | Quy tắc |
|---|---|---|
| `status` | chuỗi | `success`, `failed`, `no_new_data` |
| `release` | số nguyên hoặc `null` | Lấy từ trang chủ mock web lúc tải |
| `failed_step`, `error` | chuỗi hoặc `null` | Chỉ có giá trị khi `status = failed` |
| `steps[].status` | chuỗi | `success`, `failed`, `skipped`, `not_run`. Luôn liệt kê đủ 11 bước theo thứ tự 3B.3 |
| `new_data` | danh sách | Mỗi cặp thành phố × năm vừa thêm; rỗng nếu không có |
| `quality.problems` | danh sách | Mỗi phần tử `{"file": "...", "problems": ["..."]}`, lấy từ `check_treated` |
| `data.fingerprint` | chuỗi 12 ký tự | 12 ký tự đầu SHA-256 của `traffic_clean.parquet`, cùng cách tính với backend |
| `data`, `model` | đối tượng hoặc `null` | `null` khi lần chạy không tới bước đó |
| `model.*` | | Chép từ `train_summary.json` (3B.5) |

`pipeline_history.jsonl`: mỗi dòng là đúng một đối tượng như trên, viết trên một dòng. Chỉ nối thêm.

`quality_report.json` = phần `quality` của lần chạy gần nhất, thêm `run_id`.

### 3B.5 File của nhóm AI

**`model_schema.json`** (AI → Ứng dụng). Khung giống `frontend/mock_data.py` để form của dashboard dùng được ngay:

```json
{
  "model_version": "hgb-20261116T031500Z",
  "target": "AADT",
  "target_unit": "vehicles_per_day",
  "data_version": "0123456789ab",
  "trained_at": "2026-11-16T03:20:10Z",
  "fields": {
    "city":               {"type": "str",   "required": true,  "allowed": ["..."]},
    "year":               {"type": "int",   "required": true,  "min": 2015, "max": 2025},
    "direction":          {"type": "str",   "required": false, "allowed": ["..."]},
    "flow_scope":         {"type": "str",   "required": true,  "allowed": ["whole_road", "one_direction", "both_on_oneway_way", "unknown"]},
    "osm_type":           {"type": "str",   "required": true,  "allowed": ["..."]},
    "osm_lanes":          {"type": "float", "required": false, "min": 0, "max": 0, "unit": "lanes"},
    "osm_maxspeed":       {"type": "float", "required": false, "min": 0, "max": 0, "unit": "km/h"},
    "osm_oneway_implied": {"type": "bool",  "required": false},
    "lon":                {"type": "float", "required": true,  "min": 0, "max": 0},
    "lat":                {"type": "float", "required": true,  "min": 0, "max": 0}
  }
}
```

- Mười trường trong `fields` là đúng mười đặc trưng của `assets/train_traffic_model.py` hiện tại. Thêm hay bớt đặc trưng là đổi hợp đồng.
- `allowed`, `min`, `max` do code train **sinh ra từ dữ liệu train**, không ghi tay. `min`/`max` là giá trị nhỏ nhất và lớn nhất trong tập train; backend dùng chúng để đặt `out_of_domain`.
- `model_version` = `hgb-<run_id>` của lần train tạo ra model đang dùng.
- Body tạm của `POST /predict` trong backend chưa có `year` và `direction`; Hùng bổ sung theo file này (backend đã ghi sẵn là bản cuối theo `model_schema.json`).

**`predictions.parquet`** (AI → Ứng dụng), một dòng cho mỗi dòng nhãn hợp lệ:

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `city`, `location_id`, `year`, `direction`, `metric_type` | như `traffic_clean` | Khóa |
| `flow_scope` | chuỗi | |
| `actual_aadt` | số thực | |
| `predicted_aadt` | số thực | Đã nhân hệ số hiệu chỉnh |
| `split` | chuỗi | `train` hoặc `test` |
| `model_version`, `data_version` | chuỗi | |

**`train_summary.json`** (AI → Dữ liệu), ghi sau mỗi lần train:

```json
{
  "run_at": "2026-11-16T03:20:10Z",
  "data_version": "0123456789ab",
  "n_rows": 0, "n_train_rows": 0, "n_test_rows": 0,
  "mae_new": 0.0, "rmse_new": 0.0, "r2_log10_new": 0.0, "baseline_mae": 0.0,
  "mae_current": null,
  "promoted": true,
  "reason": "first_model",
  "model_version": "hgb-20261116T031500Z",
  "mlflow_run_id": null
}
```

- `reason`: `first_model`, `better_mae`, `not_better`.
- `model_version` là phiên bản **đang dùng sau lần train này**.
- MAE tính trên thang xe/ngày.

**Quy tắc thay model:** thay khi chưa có model, hoặc khi `mae_new < mae_current`, cả hai đo trên cùng tập kiểm tra cố định.

**Tập kiểm tra cố định:** lần train đầu chia như code hiện tại (`GroupShuffleSplit` theo `city + location_id`, seed 42, 20% test) và lưu danh sách trạm test vào `outputs/ml/test_locations.csv` (cột `city`, `location_id`). Các lần sau đọc lại file này. Trạm chưa có trong lần chia đầu: vào test nếu SHA-256 của chuỗi `"<city>::<location_id>"`, đổi ra số nguyên, chia 5 dư 0; còn lại vào train. Mọi năm của một trạm ở cùng một phía.

### 3B.6 API của nhóm Ứng dụng

> **v3.2:** "chưa có `pipeline_run.json`" hiểu là "chưa có object `pipeline_run.json` ở gốc bucket `serve`". Backend đọc các file này dưới dạng **object từ MinIO**, không đọc đĩa. Thêm endpoint `GET /api/v1/model/schema` trả nội dung object `releases/<release_id>/outputs/ml/model_schema.json` của release hiện hành (thay cho biến `MODEL_SCHEMA_PATH` của frontend).

`GET /api/v1/health` thêm bốn trường, đều `null` khi chưa có `pipeline_run.json`:

| Trường | Lấy từ |
|---|---|
| `last_updated` | `finished_at` của lần chạy `success` gần nhất trong `pipeline_history.jsonl` |
| `pipeline_status` | `status` của `pipeline_run.json` |
| `pipeline_run_id` | `run_id` của `pipeline_run.json` |
| `new_data` | `new_data` của lần chạy `success` gần nhất |

`GET /api/v1/pipeline/runs?limit=20` (`limit` 1–200): trả khung chung của API với `data` là danh sách đối tượng ở 3B.4, mới nhất trước, kèm `total` và `returned`. Chưa có lần chạy nào thì `data = []`, `total = 0`.

Contract của backend lên **1.4.0**.

### 3B.7 Lớp thô trên MinIO (nội bộ nhóm Dữ liệu)

- Bucket: `raw`.
- Khóa đối tượng: `<run_id>/<đường dẫn tương đối trong thư mục raw/<run_id>/>`.
- File kê khai `<run_id>/_manifest.json`: `{"run_id": "...", "created_at": "...", "objects": [{"key": "...", "size": 0, "sha256": "..."}]}`.
- Lệnh: `python -m pipeline.lake push --stage <S> --run-id <run_id>` và `python -m pipeline.lake pull --stage <S> --run-id <run_id>`.

> **v3.2 bổ sung — bucket `serve`** (bên cạnh bucket `raw` giữ nguyên ở trên): sau khi validate pass, `pipeline/release.py` đẩy toàn bộ cây release lên `serve/releases/<release_id>/…` kèm `manifest.json` và bản sao `pipeline_run.json` (đối chiếu SHA-256 khi đẩy, như kê khai của `raw`), cập nhật `pipeline_run.json`/`pipeline_history.jsonl` ở gốc bucket sau **mỗi** lần chạy (kể cả `failed`/`no_new_data`), rồi put con trỏ `current.json`. Backend chỉ đọc bucket `serve`. Object đã đẩy không sửa nội dung; đẩy lại cùng release ghi đè cùng key với cùng nội dung.

### 3B.8 CI

Mỗi lần push và mỗi PR vào `master` chạy hai lệnh, cả hai phải qua:

```
python -m pytest backend/tests
python -m unittest discover -s fake_crawl/tests -v
```

---

## 4. Quy ước chung

1. **Một module = một lệnh.** `python -m assets.<tên> --input <traffic_clean.parquet> --output <thư mục>`. Mẫu: `assets/spatial_analysis.py`.
2. **Không ghi cứng đường dẫn** tới `harmonized_traffic_data/` trong code mới. Đường dẫn vào qua tham số.
3. **`data_version`.** Backend so `data_version` trong file của từng team với 12 ký tự đầu SHA-256 của `traffic_clean.parquet` đang nạp; lệch thì tắt capability với lý do `data_version_mismatch`. Pipeline tạo parquet mới nên **mọi module phải tự tính fingerprint của file `--input` và ghi vào đầu ra**, không ghi cứng `79956ef691d2`.
4. **Tên file và cột đầu ra giữ nguyên** như đang bàn giao cho backend (bảng "Đường dẫn input" trong `backend/README.md`).
5. **Mã thoát.** Thành công trả 0, lỗi trả khác 0 và in lý do. Lệnh điều phối dựa vào mã thoát để dừng.
6. **Seed 42** cho mọi bước có ngẫu nhiên.
7. **Git.** Mỗi người một nhánh từ `master` mới nhất, mở PR vào `master`. Lead của nhóm merge (phần 3A). Không push thẳng vào `master`.
8. **Không commit** dữ liệu trong `<stage>`, file model, GraphML.

---

## 5. Giai đoạn 1 — phần việc cũ

Làm theo ba lượt. Lượt sau cần file của lượt trước.

| Lượt | Người | Việc |
|---|---|---|
| 1 | Mai | PR `team4-model` → `master`; ghi `outputs/ml/model_pipeline.joblib` và `outputs/ml/model_schema.json` |
| 1 | Long | `outputs/temporal/temporal_summary.json` đúng mục 6 của `HUONG_DAN_TEAM3_THOI_GIAN.md` |
| 1 | Duy | `outputs/graph/graph_features.parquet` (đúng đường dẫn, có `data_version`) |
| 1 | Minh | Rebase `fake_crawl/` lên `master`, mở PR; `python -m unittest discover -s fake_crawl/tests` qua |
| 1 | Khanh | Rebase `khanh` lên `master`; cùng Minh thử `fake_crawl crawl --city Vienna` rồi chạy `check_treated` trên kết quả |
| 1 | Huy | Dọn nhánh `huy`; xác nhận `eda_summary.json` sinh lại được từ notebook trên máy sạch |
| 1 | Lâm | Không còn việc cũ. Viết trước khung `docker-compose.yml` |
| 2 | Hùng | Phần đọc + service cho `temporal_panel`, `temporal_summary`; ghép phần của Thái (model) và Duy (đồ thị) vào backend |
| 1 | Thái | Cùng Mai viết `model_schema.json` và kiểm tra model nạp lại được từ file |
| 2 | Thái | Cùng Hùng: phần đọc `model_pipeline`, `model_schema` và `/predict`, theo 4 bước "Tích hợp artifact mới" trong `backend/README.md` |
| 2 | Duy | Cùng Hùng: phần đọc `graph_features` và `/layers/graph` |
| 2 | Thi | Tắt mock (`USE_MOCK=0`), chạy dashboard với API thật, ghi lại lỗi hiển thị gửi Hùng |
| 3 | Khanh, Mai, Lâm | Merge PR của nhóm mình; Lâm gắn tag `baseline-v2` khi nghiệm thu dưới đây đạt |

**Nghiệm thu `baseline-v2`:**
- [ ] `GET /api/v1/health` trả `status: ok`, `missing_artifacts` rỗng.
- [ ] `/stats/temporal`, `/layers/graph`, `POST /predict` trả 200 với dữ liệu thật.
- [ ] `pytest backend/tests` qua toàn bộ.
- [ ] Dashboard chạy với `USE_MOCK=0`, không còn thông báo "chưa bàn giao".

**Riêng về `model_schema.json`:** cấu trúc do Team 6 quyết định. Đề xuất dùng đúng dạng mà frontend đang giả lập trong `frontend/mock_data.py` (`model_version`, `target_unit`, `fields` với `type`, `required`, `allowed`, `min`, `max`), để Thi không phải sửa form. Mai và Hùng chốt cấu trúc này trước khi Mai ghi file.

---

## 6. Giai đoạn 2 — hướng dẫn từng người

Các mục dưới đây xếp theo người; nhóm của từng người xem bảng ở phần 3A.

Bốn mốc theo thứ tự: **(0)** các file mẫu hợp đồng đã commit vào `contracts/` → **(a)** từng phần chạy riêng được và có PR → **(b)** chạy nối toàn bộ lần đầu, cả nhóm sửa lỗi nối → **(c)** nghiệm thu theo phần 9.

### 6.1 [Dữ liệu] Khanh + Minh — Mock web, crawler, cổng chất lượng, ghép dữ liệu

**Vai trò:** tạo nguồn dữ liệu "mới" có kiểm soát và đưa nó thành `traffic_clean.parquet` trong `<stage>`.

**Phạm vi:** bước [1]–[4]. Không sửa `datasets/`, không sửa logic của `merge_treated` và `build_dataset`. Phần đẩy lên MinIO do Khanh làm (6.3), sau khi bước C và D đã chạy; Minh tách crawler thành hai nửa như bước B dưới đây.

**Chia việc:** Minh lo `fake_crawl/` (bước A, B). Khanh lo bước C, D và ghép với Minh ở bước B.

**Bước A — Lịch công bố (Minh).**
1. Thêm cho `fake_crawl serve` một tham số đọc **file công bố**: với mỗi thành phố, năm lớn nhất đã công bố (mặc định 2024). `Catalog` bỏ qua file `treated` có năm lớn hơn. Năm của file đã được `Catalog.source_manifest` tách sẵn từ tên file.
2. Chuẩn bị sẵn bốn file công bố `release_0.json` … `release_3.json` theo đúng định dạng và danh sách thành phố ở 3B.2 và phần 0.
3. Chuyển đợt bằng cách khởi động lại server với file công bố khác. `Catalog` vốn chụp danh mục lúc khởi động nên không cần viết cơ chế nạp nóng, không cần lệnh `tick`.
4. Trang chủ mock web ghi rõ đang ở đợt nào và thành phố nào vừa có số liệu 2025.

**Bước B — Crawler ghi vào `<stage>` (Minh + Khanh).**
1. Crawler hiện ghi `output/normalized/<Country>/<City>/treated/*.geojson`. Thêm tham số để ghi thẳng vào `<stage>/datasets/<Country>/<City>/treated/`.
2. File crawl về phải **qua được `check_treated`** như file gốc. Chỗ dễ lệch: cột bool có ô rỗng, cột số nguyên, `osmid` phải là chuỗi chữ số, tên file theo mẫu `{City}_{AADT|AAWT|AADT_AAWT}_{year}.geojson`. Đối chiếu bằng cách crawl Vienna rồi so từng file với bản gốc (số dòng, kiểu cột, giá trị).
3. Khi nguồn không đổi, chạy lại không tải lại (tính năng resume đã có, giữ nguyên).
4. Tách được hai nửa gọi riêng: **tải về** (HTML, payload, `requests.jsonl`, `state.sqlite` vào một thư mục thô) và **phân tích** (đọc thư mục thô, ghi file `treated`). Nửa phân tích không gọi HTTP, để chạy lại được từ bản thô lấy về từ bucket. `fake_crawl` vẫn chỉ dùng thư viện chuẩn; không thêm thư viện MinIO vào đây.

**Bước C — Cổng chất lượng (Khanh).**
1. Viết hàm bọc gọi `check_city(city, root=<stage>)` cho các thành phố vừa crawl; có lỗi thì trả mã thoát khác 0 và ghi danh sách lỗi ra `<stage>/quality_report.json`.
2. Kiểm tra `check_treated` hiện có bắt được AADT âm và thiếu cột hay chưa (**cần chạy để kiểm tra**). Nếu chưa, thêm luật vào hàm bọc, không sửa `check_treated`.

**Bước D — Ghép và dựng lớp 2 (Khanh).**
1. Gọi `merge(root=<stage>)`, `build()`, ghi `traffic_clean.parquet` và `quality_by_city.csv` vào `<stage>/harmonized_traffic_data/`. Hai file phải sinh cùng lúc: backend từ chối khởi động nếu chúng lệch nhau.
2. Chép `assets/cities_metadata.csv` vào `<stage>/assets/`.
3. Viết lệnh khởi tạo `<stage>`: chép các file `treated/` có năm ≤ 2024 của mọi thành phố, rồi chạy bước C và D một lần để có `traffic_clean.parquet` ban đầu.
4. Kiểm tra `build()` và `quality()` chạy đúng khi thiếu năm 2025 (ví dụ Paris chỉ có 2023, Madrid còn 2022–2024) (**cần chạy để kiểm tra**).

**Bước E — Chế độ cài lỗi (Minh, làm sau cùng).**
1. `fake_crawl serve` thêm tùy chọn làm hỏng dữ liệu phục vụ: AADT âm, bỏ một cột bắt buộc. Mặc định tắt, khi bật phải in rõ ra log và trang chủ.
2. Dùng để chứng minh cổng chất lượng chặn được.

**File nộp:** `fake_crawl/` (cập nhật), `pipeline/ingest.py`, `pipeline/quality_gate.py`, `pipeline/build.py`.

**Nghiệm thu:**
- [ ] `<stage>` ban đầu không có dòng nào năm 2025.
- [ ] Sau đợt 1: file 2025 của các thành phố trong đợt có trong `<stage>/datasets/.../treated/`, qua cổng chất lượng, và số dòng 2025 của từng thành phố trong lớp 1 mới khớp `traffic_paper_v2_counts.csv`.
- [ ] Chạy lại lần hai không tải lại bản ghi nào.
- [ ] Bật cài lỗi → cổng chất lượng trả mã khác 0, `traffic_clean.parquet` không đổi.
- [ ] Backend khởi động được với `root = <stage>`.

### 6.2 [Dữ liệu] Duy — Lệnh điều phối + module đồ thị

**Vai trò:** nối các bước thành một lệnh; đưa đặc trưng đồ thị vào pipeline. Thứ tự làm: lệnh điều phối trước, rồi module đồ thị.

**Bước A — `python -m pipeline run`.**
1. Chạy tuần tự: tải về → đẩy lớp thô lên MinIO → phân tích ra file `treated` → cổng chất lượng → build → eda, temporal, graph, spatial → train → ghi lịch sử chạy → báo backend nạp lại.
2. Một bước lỗi thì dừng, các bước sau không chạy, đầu ra của lần chạy trước giữ nguyên.
3. Ghi `<stage>/pipeline_run.json`: thời điểm bắt đầu, kết thúc (UTC), trạng thái từng bước, thời gian từng bước, fingerprint của `traffic_clean.parquet`, thành phố/năm vừa thêm.
4. Có tùy chọn chạy từ một bước bất kỳ để gỡ lỗi.
5. Không có file mới thì kết thúc sớm với trạng thái "không có gì mới", không train lại.
6. Hỗ trợ hai kiểu bước: gọi lệnh `python -m ...`, hoặc chạy một notebook bằng `nbclient` (đã có trong `requirements.txt`) với đường dẫn vào/ra truyền qua biến môi trường. Kiểu thứ hai là phương án dự phòng cho Team 2 và Team 3.
7. Bước đẩy lớp thô lên MinIO là tùy chọn theo cấu hình: không khai báo MinIO thì bước phân tích đọc thẳng thư mục thô trên đĩa, không tính là lỗi.
8. **Lịch sử chạy:** sau mỗi lần chạy (kể cả lỗi và "không có gì mới"), nối một dòng vào `<stage>/pipeline_history.jsonl` với cùng nội dung của `pipeline_run.json`, thêm: số dòng lớp 1 mới theo thành phố và năm, số file bị cổng chất lượng chặn kèm lý do, tổng số dòng `traffic_clean`, MAE của model mới và model đang dùng, model có được thay hay không. File này chỉ nối thêm, không ghi đè.

**Bước B — `assets/graph_features.py`.**
1. Rút phần nối đặc trưng trong `gd2.ipynb` thành lệnh theo quy ước phần 4.
2. Dựng đồ thị và tính betweenness vẫn làm **offline** (GraphML 80–96 MiB, Overpass chậm). Lệnh trong pipeline chỉ nối đặc trưng đã tính với `traffic_clean.parquet` mới và ghi lại `data_version`.
3. Thành phố chưa có đồ thị thì không có dòng trong đầu ra; không được làm pipeline dừng.

**File nộp:** `pipeline/__main__.py`, `pipeline/flow.py`, `assets/graph_features.py`.

**Nghiệm thu:**
- [ ] Một lệnh chạy hết các bước cho đợt 1.
- [ ] Chạy lại ngay sau đó: báo "không có gì mới".
- [ ] Cố ý làm hỏng một bước → các bước sau không chạy, `pipeline_run.json` ghi đúng bước lỗi.
- [ ] Sau ba lần chạy (thành công, không có gì mới, lỗi), `pipeline_history.jsonl` có đúng ba dòng.
- [ ] `graph_features.parquet` sinh lại có `data_version` khớp parquet mới.

### 6.3 [Dữ liệu] Khanh — Lớp dữ liệu thô trên MinIO

**Vai trò:** mọi thứ crawler tải về được giữ nguyên trạng trong kho đối tượng, để chạy lại và truy vết được.

**Phạm vi:** bước [2a] và việc lấy bản thô về cho bước [2b]. Không sửa `fake_crawl`. PostGIS chuyển sang giai đoạn 3 (phần 7).

**Việc làm trước:** cổng chất lượng và bước ghép (6.1 bước C, D) xong, `pipeline run` của Duy chạy hết với thư mục thô trên đĩa (6.2). Khi đường chính đã chạy thì thêm MinIO vào. Khanh báo Duy tên hai lệnh đẩy và lấy để Duy gọi trong `pipeline run`.

**Bước:**
1. Một bucket `raw`. Khóa đối tượng: `raw/<mã đợt chạy>/<Country>/<City>/...`, giữ nguyên cây thư mục crawler ghi ra (trang danh sách, trang chi tiết, `requests.jsonl`, `sources.json`, `state.sqlite`). Mã đợt chạy lấy từ thời điểm bắt đầu trong `pipeline_run.json`.
2. `pipeline/lake.py` có hai lệnh: **đẩy** thư mục thô của lần crawl lên bucket, và **lấy** một đợt chạy từ bucket về thư mục tạm cho nửa phân tích của crawler (6.1 bước B.4).
3. Đẩy kèm một file kê khai của đợt: danh sách đối tượng, kích thước, SHA-256. Lúc lấy về phải đối chiếu lại SHA-256.
4. Đối tượng đã đẩy thì **không sửa, không xóa**. Chạy lại cùng đợt không tạo bản trùng.
5. Địa chỉ, khóa truy cập lấy từ biến môi trường (`.env`, không commit). Không khai báo thì pipeline bỏ qua MinIO và đọc thẳng thư mục thô trên đĩa.
6. Dùng thư viện `minio` hoặc `boto3`; chỉ thêm vào requirements của dịch vụ pipeline.

**File nộp:** `pipeline/lake.py`, mục MinIO trong `pipeline/README.md`.

**Nghiệm thu:**
- [ ] Sau một đợt chạy, bucket có đủ đối tượng của các thành phố trong đợt; số đối tượng và SHA-256 khớp file kê khai.
- [ ] Xóa thư mục thô trên đĩa, lấy lại từ bucket, chạy nửa phân tích: file `treated` sinh ra giống hệt lần đầu.
- [ ] Chạy lại cùng đợt không sinh đối tượng trùng.
- [ ] Tắt MinIO: pipeline vẫn chạy hết bằng thư mục trên đĩa.

### 6.4 [Ứng dụng] Lâm — Docker, CI, máy chạy demo, bước không gian

**Vai trò:** cả nhóm chạy được hệ thống bằng một lệnh; mỗi lần push có kiểm tra tự động.

**Bước:**
1. `docker-compose.yml` với các dịch vụ: `minio`, `mlflow`, `mock-web`, `backend`, `frontend`, và `pipeline` (chạy theo lệnh, không chạy thường trực). Thư mục `<stage>` là volume dùng chung.
2. Dockerfile cho backend, frontend, pipeline. Tách file requirements theo dịch vụ từ `requirements.txt` hiện tại; giữ Python 3.11 và `pandas<3`.
3. `.github/workflows/ci.yml`: chạy `pytest backend/tests` và `python -m unittest discover -s fake_crawl/tests`. Test đọc dữ liệu thật tự bỏ qua khi không có parquet (đã có sẵn trong `test_real_data.py`).
4. Kiểm tra `assets/spatial_analysis.py` chạy được với `--input` và `--output` trỏ vào `<stage>`. Lệnh đang mặc định London, Madrid năm 2025: khi `<stage>` chưa có 2025 thì bước này phải kết thúc êm với thông báo "chưa có dữ liệu năm 2025", không làm pipeline dừng. Sau đợt 2 thì sinh `spatial_layers.geojson`.
5. `.env.example` liệt kê biến môi trường; `.env` thật nằm trong `.gitignore`. Đây là file hợp đồng của nhóm Ứng dụng (phần 3A).
6. **Máy chạy demo.** Một máy trong nhóm chạy `docker compose up` và mở ra ngoài bằng đường hầm (Cloudflare Tunnel hoặc ngrok), không mở cổng trên router.
   - Chỉ đưa ra ngoài dashboard (cổng 8501). MinIO, MLflow, mock web và API chỉ nghe trong máy. Mock web không có xác thực nên không bao giờ đưa ra ngoài.
   - Dashboard không có đăng nhập: ai có link đều xem được. Chỉ bật đường hầm trong lúc demo.
   - Đổi tài khoản mặc định của MinIO, đặt trong `.env`.
   - Máy phải bật và cắm nguồn suốt buổi demo; ghi lại lệnh khởi động lại toàn bộ khi máy tắt.

**File nộp:** `docker-compose.yml`, `docker/`, `.github/workflows/ci.yml`, `.env.example`, mục "Chạy bằng Docker" trong `README.MD`.

**Nghiệm thu:**
- [ ] Máy chưa cài gì ngoài Docker: `docker compose up` dựng đủ dịch vụ, mở được dashboard.
- [ ] CI xanh trên `master`.
- [ ] Mở được dashboard từ một máy ngoài mạng qua link đường hầm; các cổng khác không truy cập được từ ngoài.

### 6.5 [AI] Mai + Thái — Train tự động + MLflow

**Vai trò:** mỗi lần có dữ liệu mới, mô hình được train lại, ghi nhận và chỉ thay khi tốt hơn.

**Chia việc:** Mai lo bước 1, 3 và phần lưu ý về tập kiểm tra (logic train, vốn là code của Mai). Thái lo bước 2, 4, 5, 6 (MLflow, dự đoán hàng loạt, `model_schema.json`, file tóm tắt). Mai là lead: chốt hợp đồng của nhóm AI với hai nhóm kia và merge PR của nhóm; PR của Mai do Thái duyệt.

**Bước:**
1. `assets/train_traffic_model.py` nhận `--data` và `--output-dir` trỏ vào `<stage>` (đã có sẵn hai tham số này).
2. Ghi tham số, metric (MAE, RMSE, R² hai thang, baseline median) và file model vào MLflow.
3. Quy tắc thay model: so MAE của model mới với model đang dùng **trên cùng một tập kiểm tra cố định**; tốt hơn mới ghi đè `model_pipeline.joblib` và `model_schema.json`. Không tốt hơn thì giữ model cũ và ghi lý do vào `pipeline_run.json`.
4. Dự đoán hàng loạt cho các dòng nhãn hợp lệ, ghi `<stage>/outputs/ml/predictions.parquet` (khóa `city, location_id, year, direction, metric_type`, cột `predicted_aadt`, `model_version`).
5. `model_version` trong `model_schema.json` đổi theo mỗi lần thay model.
6. Mỗi lần train ghi `<stage>/outputs/ml/train_summary.json`: MAE model mới, MAE model đang dùng, có thay model không, `model_version`, `data_version`. Lệnh điều phối đọc file này để ghi lịch sử chạy. Đây là file hợp đồng AI → Dữ liệu (phần 3A).

**Lưu ý:** tập kiểm tra cố định chia theo `city + location_id` như hiện tại. Số liệu 2025 của một trạm đi theo trạm đó: trạm đã ở test thì dòng 2025 vào test, trạm ở train thì vào train. Trạm lần đầu xuất hiện năm 2025 được chia theo cùng quy tắc với seed 42 (xem quyết định Q5).

**File nộp:** `assets/train_traffic_model.py` (cập nhật), `outputs/ml/README.md`, file mẫu `contracts/model_schema.json`, `contracts/train_summary.json`.

**Nghiệm thu:**
- [ ] Chạy hai lần trên cùng dữ liệu cho cùng metric (seed 42).
- [ ] MLflow có run với đủ metric và file model.
- [ ] Model kém hơn không thay được model đang dùng.

### 6.6 [Dữ liệu] Huy — Module EDA

**Vai trò:** `eda_summary.json` tự sinh lại khi dữ liệu đổi.

**Bước:**
1. Rút phần tính toán của hai notebook trong `outputs/eda/notebooks/` thành `assets/eda.py` theo quy ước phần 4. Notebook giữ lại để trình bày hình và kiểm định.
2. Đầu ra giữ nguyên cấu trúc `eda_summary.json` mà backend đang đọc (backend đã đối chiếu 749/749 dòng với file hiện tại).
3. Ghi `data_version` là fingerprint của file `--input`.
4. Chạy trên dữ liệu đã chốt phải cho ra đúng file đang có trong repo.

**Phương án dự phòng:** nếu chưa rút kịp thành module, sửa notebook để đọc đường dẫn vào/ra từ biến môi trường (mặc định là đường dẫn hiện tại), pipeline chạy notebook bằng `nbclient`. Yêu cầu 2–4 giữ nguyên.

**File nộp:** `assets/eda.py` (hoặc notebook đã tham số hóa).

**Nghiệm thu:**
- [ ] Chạy trên `harmonized_traffic_data/traffic_clean.parquet` cho kết quả trùng `outputs/eda/eda_summary.json` hiện có.
- [ ] Chạy trên parquet của `<stage>` không lỗi, `/stats/eda` trả 200.

### 6.7 [Dữ liệu] Long — Module thời gian

**Vai trò:** panel và tóm tắt xu hướng tự sinh lại khi có năm mới.

**Bước:**
1. Rút phần tính toán của notebook 03–06 thành `assets/temporal.py` theo quy ước phần 4.
2. Đầu ra: `temporal_panel.parquet`, `temporal_summary.json`, giữ nguyên cột đã bàn giao ở giai đoạn 1.
3. Giữ nguyên các luật loại trừ đã dùng (`not_for_trend`, `id_not_stable_across_years`, số mô hình, bậc trong `city_temporal_audit_35_cities.csv`).
4. Thành phố mới chưa đủ chuỗi năm thì bị loại kèm lý do, không làm lệnh lỗi.
5. Ghi `data_version`.
6. Khi `<stage>` mới có tới 2024, chỉ số năm cuối dừng ở 2024; sau đợt công bố, các thành phố có 2025 kéo tới 2025. Không được giả định năm cuối là 2025.

**Phương án dự phòng:** như Team 2, chạy notebook đã tham số hóa bằng `nbclient`.

**File nộp:** `assets/temporal.py` (hoặc notebook đã tham số hóa).

**Nghiệm thu:**
- [ ] Chạy trên dữ liệu đã chốt cho kết quả trùng file bàn giao ở giai đoạn 1.
- [ ] Chạy trên parquet của `<stage>` không lỗi, `/stats/temporal` trả 200.

### 6.8 [Ứng dụng] Hùng — Backend đọc `<stage>` và báo độ mới dữ liệu

**Vai trò:** API luôn phục vụ kết quả của lần chạy pipeline gần nhất.

**Bước:**
1. Thư mục dữ liệu lấy từ biến môi trường, truyền vào `Settings(root=...)`. Không đặt biến thì giữ hành vi hiện tại (gốc repo).
2. `/health` thêm `last_updated`, `pipeline_status` và thành phố/năm vừa thêm, đọc từ `<stage>/pipeline_run.json`. Không có file thì trả `null`.
   - Thêm `GET /pipeline/runs` (chỉ đọc): trả các lần chạy trong `<stage>/pipeline_history.jsonl`, mới nhất trước, có `limit`. Không có file thì trả danh sách rỗng kèm `total = 0` (đây là "chưa chạy lần nào", không phải thiếu artifact của team khác nên không trả 503).
3. Nạp lại dữ liệu sau khi pipeline chạy xong (xem quyết định Q3).
4. Cập nhật `CHANGELOG_CONTRACT.md`, `openapi.json`, mock sample; contract lên 1.4.0.
5. Backend đang giới hạn năm 2015–2025 theo `assets/config.py`; `<stage>` ban đầu chỉ tới 2024 vẫn phải khởi động được (**cần chạy để kiểm tra**).

**File nộp:** `backend/config.py`, `loaders.py`, `routers/health.py`, `routers/pipeline.py`, `schemas.py`, test tương ứng.

**Nghiệm thu:**
- [ ] `pytest backend/tests` qua toàn bộ, kể cả test mới cho `last_updated`.
- [ ] Sau một lần chạy pipeline, `/health` đổi `data_fingerprint` và `last_updated`; `/cities` cho thấy `year_max` của các thành phố trong đợt lên 2025.

### 6.9 [Ứng dụng] Thi — Dashboard

**Vai trò:** người dùng thấy dữ liệu vừa được cập nhật lúc nào và gồm những gì.

**Bước:**
1. Thanh bên hiện "Cập nhật lần cuối" (đổi sang giờ Việt Nam), trạng thái lần chạy pipeline, thành phố/năm vừa thêm, lấy từ `/health`.
2. Nút "Làm mới dữ liệu" xóa cache `st.cache_data`. Cache metadata đang đặt 600 giây, dữ liệu 300 giây; giảm xuống hoặc gắn khóa cache với `data_fingerprint` để tự làm mới khi dữ liệu đổi.
3. Pipeline lỗi thì hiện cảnh báo, dashboard vẫn chạy với dữ liệu lần trước.
4. **Trang "Tình trạng pipeline"** (màn hình thứ tư), lấy từ `GET /pipeline/runs`:
   - lần chạy gần nhất: thành công, lỗi (ở bước nào, lý do) hay "không có gì mới";
   - bảng các lần chạy: thời điểm, trạng thái, tổng thời gian;
   - thời gian từng bước của lần chạy được chọn;
   - số dòng mới theo thành phố và năm qua các lần chạy;
   - số file bị cổng chất lượng chặn và lý do;
   - MAE của model qua các lần train, đánh dấu lần nào model được thay;
   - tổng số dòng `traffic_clean` qua các lần chạy.
   Chưa có lần chạy nào thì ghi rõ "chưa có lần chạy", không vẽ biểu đồ rỗng.
5. Viết `frontend/demo_scenario.md`: các bước trình bày ở phần 9.

**File nộp:** `frontend/app.py`, `components/sidebar.py`, `api_client.py`, `demo_scenario.md`.

**Nghiệm thu:**
- [ ] Chạy pipeline xong, bấm làm mới: bộ lọc năm có 2025 cho các thành phố trong đợt, bản đồ hiện điểm đo 2025.
- [ ] Thời điểm cập nhật trên dashboard khớp `pipeline_run.json`.
- [ ] Trang "Tình trạng pipeline" hiện đúng ba lần chạy mẫu (thành công, không có gì mới, lỗi ở cổng chất lượng) với số liệu khớp `pipeline_history.jsonl`.

---

## 7. Giai đoạn 3 — phần mở rộng

| Chức năng | Người | Dựa trên |
|---|---|---|
| F4 Xu hướng và phục hồi sau COVID trên bản đồ | Long, Thi | Team 3 (gần xong) |
| F7 Form dự báo | Hùng, Thi | `/predict` |
| F1 Bản đồ AADT toàn mạng + khoảng tin cậy | Mai, Duy | Model + đồ thị; so MAE có/không đặc trưng đồ thị |
| F3 Áp dụng cho thành phố mới (leave-one-city-out) | Mai, Thái | Đánh giá offline; có thể thêm một đợt công bố "thành phố mới" vào mock web |
| F5 Giám sát sức khỏe trạm đo | Khanh, Huy | Cổng chất lượng, `quality_flags` |
| F6 So sánh liên thành phố | Huy, Lâm | Q2 Team 2; spatial cho thêm thành phố/năm |
| F2 Gợi ý vị trí đặt cảm biến | Lâm, Duy | Sau khi F1 có độ bất định |
| Hạ tầng bổ sung | Minh, Duy | PostGIS và backend đọc PostGIS, Prefect |
| Giám sát hệ thống | Lâm, Hùng | Prometheus + Grafana, backend xuất `/metrics`; triển khai tự động bằng self-hosted runner |

---

## 8. Quyết định đã chốt

| # | Câu hỏi | Đã chốt |
|---|---|---|
| Q1 | Thư mục chạy | **v3.2:** pipeline làm việc trên cây `data/` ở gốc repo (`raw/`, `workspace/<run_id>/`, `releases/<release_id>/`, trong `.gitignore`); backend phục vụ từ **bucket `serve` trên MinIO** qua con trỏ `current.json` (3B.1). Trước khi đồng thuận: vẫn v3.1 (`runs/current/`, backend đọc đĩa) |
| Q2 | Đợt công bố | Ba đợt như bảng ở phần 0. 35 thành phố luôn có mặt, không xóa dữ liệu nào |
| Q3 | Backend nạp lại | `pipeline run` khởi động lại dịch vụ `backend` (bước `reload`). Không viết endpoint nạp lại |
| Q4 | `model_schema.json` | Theo 3B.5 |
| Q5 | Dòng 2025 vào train hay test | Theo trạm, dùng `test_locations.csv` và quy tắc ở 3B.5 |
| Q6 | Chế độ cài lỗi của mock web | Mặc định tắt; chỉ bật trong demo; không dùng với dữ liệu đưa vào báo cáo |
| Q7 | Số liệu trong báo cáo lấy từ đâu | Từ dữ liệu đã chốt (`harmonized_traffic_data/`), không lấy từ `data/` sinh ra khi demo (v3.2; v3.1 ghi `runs/current/`). *Cập nhật 16/11: fingerprint hiện hành là `6c4f0875dc6d` (xem `harmonized_traffic_data/SHA256SUMS`), không còn `79956ef691d2`* |
| Q8 | Người điều phối `pipeline run` | Duy (cùng module đồ thị). Lớp thô MinIO do Khanh làm |
| Q9 | File mẫu hợp đồng | `contracts/` ở gốc repo, có `CHANGELOG.md`; nội dung lấy từ 3B |
| Q10 | Lịch sử chạy | `pipeline_history.jsonl`, backend phục vụ qua `GET /pipeline/runs` (3B.4, 3B.6) |
| Q11 | Cổng và biến môi trường | Theo 3B.1 |
| Q12 | Câu lệnh và mã thoát của từng bước | Theo 3B.3 |

**Còn phải chạy mới biết** (không chốt trên giấy được), kèm người chạy:

| Việc | Người |
|---|---|
| File crawl về có qua `check_treated` không | Khanh, Minh |
| `build` chạy đúng khi dữ liệu mới tới 2024 | Khanh |
| Backend khởi động được với dữ liệu tới 2024 | Hùng |
| Module thời gian và không gian không giả định có 2025 | Long, Lâm |
| Thời gian crawl từng đợt, thời gian `merge` + `build` | Khanh, Minh |
| `check_treated` có bắt AADT âm và thiếu cột không | Khanh |

---

## 9. Nghiệm thu `pipeline-v1`

Kịch bản chạy trước cả nhóm:

- [ ] 1. `docker compose up` trên máy sạch, mở dashboard: dữ liệu tới năm 2024, chưa có 2025.
- [ ] 2. Chuyển mock web sang đợt 1 → trang chủ mock web báo các thành phố vừa công bố số liệu 2025.
- [ ] 3. `python -m pipeline run` chạy hết, `pipeline_run.json` ghi mọi bước thành công.
- [ ] 4. Dashboard: thời điểm cập nhật đổi, điểm đo 2025 của các thành phố đợt 1 xuất hiện, chỉ số xu hướng kéo tới 2025.
- [ ] 5. MLflow có run mới; `/predict` trả kết quả với `model_version` hiện hành.
- [ ] 6. Chạy lại `pipeline run`: báo "không có gì mới".
- [ ] 7. Chuyển sang đợt 2, chạy pipeline: lớp cụm và LISA 2025 của London, Madrid xuất hiện.
- [ ] 8. Bật cài lỗi, chạy pipeline: dừng ở cổng chất lượng, dashboard báo lỗi và vẫn hiện dữ liệu lần trước.
- [ ] 9. CI xanh trên `master`.
- [ ] 10. Bucket MinIO có bản thô của các đợt đã chạy; lấy lại đợt 1 từ bucket và phân tích ra đúng file `treated` đã có.
- [ ] 11. Trang "Tình trạng pipeline" hiện đủ các lần chạy ở bước 3, 6, 7, 8.
- [ ] 12. Sau đợt 3: cả 35 thành phố có mặt, số dòng lớp 1 theo thành phố × năm khớp toàn bộ `traffic_paper_v2_counts.csv`.

---

## 10. Rủi ro

- **Đường găng giai đoạn 1:** Mai, Long, Duy giao file trễ thì Hùng không viết được phần đọc, `baseline-v2` trượt và ăn vào thời gian pipeline.
- **File crawl về có qua `check_treated` không** chưa được kiểm chứng. Thử ngay trong giai đoạn 1 trên Vienna.
- **Thời gian chạy** `merge` + `build` trên toàn bộ thành phố và thời gian crawl một đợt chưa đo (**cần chạy để kiểm tra**). Nếu quá lâu cho demo, giảm số thành phố trong mỗi đợt.
- **Dữ liệu chỉ tới 2024** là trạng thái chưa ai chạy thử: `build`, backend, module thời gian và module không gian đều có thể ngầm giả định có 2025.
- **Khanh vừa lead nhóm Dữ liệu vừa làm cổng chất lượng, bước ghép và MinIO.** MinIO là bước tùy chọn và xếp cuối: nếu Khanh không kịp, pipeline vẫn hoàn thành bằng thư mục thô trên đĩa, chỉ thiếu mục 10 của phần 9.
- **Nhóm AI chỉ có hai người.** Việc đã chia rõ theo bước ở 6.5. Bước 1 và 3 (train, quy tắc thay model) là phần phải giữ; MLflow và dự đoán hàng loạt cắt sau nếu thiếu người.
- **Hợp đồng chốt muộn** thì ba nhóm không làm song song được. File mẫu trong `contracts/` phải có trước khi viết code.
- **Crawler phải tách được nửa tải và nửa phân tích** thì lớp thô mới có ý nghĩa. Nếu Minh không tách kịp, MinIO chỉ còn là bản sao lưu, bước phân tích vẫn đọc đĩa.
- **Thứ tự cắt nếu trễ:** MinIO (6.3) → chế độ cài lỗi (6.1 bước E) → đợt công bố 2 → các biểu đồ phụ của trang giám sát → Docker cho mock web. Không cắt: cổng chất lượng, `last_updated`, lịch sử chạy, train tự động, CI.
- Các số 126 test, R² 0,68, 749 dòng lấy từ file và README của các team, người soạn chưa chạy lại.
