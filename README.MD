# KHDL — Nhóm 9

Thu thập và tiền xử lý dữ liệu giao thông cho các thành phố châu Âu.
Mã dùng chung lấy từ nhánh `10_processed_cities`, commit `9f6671a`.

Dữ liệu gồm **35 thành phố**, năm 2015–2025. Mỗi thành phố có một notebook theo cùng khung (Libraries → Load data → Processing → Map matching with OSM → Validate → Final saving) và dùng chung các hàm trong `assets/`. Dữ liệu đã ghép nằm trong [harmonized_traffic_data](harmonized_traffic_data/README.md).

## Dùng dữ liệu

```python
import geopandas as gpd
clean = gpd.read_parquet("harmonized_traffic_data/traffic_clean.parquet")
```

Xem [notebook mẫu](notebooks/02_doc_du_lieu_35_thanh_pho.ipynb) và phần lưu ý trong [harmonized_traffic_data/README.md](harmonized_traffic_data/README.md).

## Chạy lại

Môi trường Python 3.11 dùng `uv` (Q40, LA-2.1). `pyproject.toml` ghi phiên bản cố định theo `requirements-lock.txt`, `uv.lock` khóa toàn bộ cây phụ thuộc; `default-groups` gồm `backend`, `pipeline`, `frontend`, `dev` nên một lệnh cài đủ:

```bash
uv sync
# pytrack-lib cài riêng, không kéo phụ thuộc; uv sync dọn gói ngoài lock nên cài lại sau mỗi lần sync
uv pip install --no-deps -r requirements-pytrack.txt
```

Các file `requirements*.txt` cũ vẫn giữ một tuần làm dự phòng (`requirements.txt`, `requirements-lock.txt`, `requirements-pytrack.txt`, `backend/requirements.txt`). Image pipeline dùng `docker/requirements/pipeline.txt` pin theo `uv.lock`.

Test của các phần liên quan:

```bash
uv run python -m pytest backend/tests
uv run python -m pytest pipeline/tests
uv run python -m unittest discover -s fake_crawl/tests -v
uv run python -m unittest discover -s traffic_crawl/tests -v
```

Từ thư mục dự án, mở notebook của thành phố trong `datasets/<country>/<city>/`, chọn môi trường `.venv` rồi Run All:

```bash
uv run python -m notebook
```

Phần tải raw trong notebook mặc định tắt. Raw lớn hơn 100 MB không có trên Git, xem `raw/LARGE_FILES.md` của từng thành phố. OSM được tải lại ở mỗi lần chạy qua Overpass; nếu máy chủ quá tải thì chạy lại sau.

Kiểm tra file `treated/`, ghép lớp 1 và dựng lớp 2:

```powershell
python -m assets.check_treated --all
python -m assets.merge_treated
python -m assets.build_dataset
```

### Phân tích không gian và phân cụm

Chạy phân tích không gian và phân cụm London/Madrid trên AADT năm 2025:

```bash
python -m assets.spatial_analysis \
  --input harmonized_traffic_data/traffic_clean.parquet \
  --output outputs/2025 \
  --cities London Madrid \
  --year 2025
```

Mở [review bundle](outputs/demo/2025/view/index.html) để xem bản đồ,
bảng kết quả và lớp nền OpenStreetMap trong bản đồ tương tác.

Chưa có AADT của năm được hỏi cho một trong các thành phố (`--cities`, `--year`) thì lệnh in một dòng lý do và trả mã thoát `10` (bỏ qua có lý do), không làm pipeline dừng; dữ liệu đủ thì mới ghi `spatial_layers.geojson` cùng các file phân tích. Trong pipeline, bước `spatial` chạy đúng lệnh này với `--input`/`--output` trỏ vào workspace của lần chạy.

## Chạy bằng Docker

Yêu cầu: Docker Engine và Docker Compose v2; không cần Python hay Node trên máy.

```bash
cp .env.example .env
# sửa S3_ACCESS_KEY và S3_SECRET_KEY trong .env
docker compose up --build -d
```

Lần đầu chạy lệnh trên, Docker build cả MinIO từ mã nguồn nên cần mạng tới
`github.com` và thêm vài phút. MinIO không còn phát hành image chính thức
(`minio/minio`, `minio/mc` trên Docker Hub đã bị gỡ từ 10/2025), nên
`docker/minio.Dockerfile` build từ đúng tag nguồn đã ghim, còn bucket
`serve`/`raw` do container `minio-init` tạo bằng `boto3` thay cho `mc`.

- Dashboard: <http://localhost:5173> (nginx phục vụ bundle đã build bằng Node).
- Dịch vụ dài hạn: `minio` (9000 API, 9001 trang quản trị), `mlflow` (5000), `mock-web` (8765), `backend` (8000), `frontend` (5173); `pipeline` chạy theo lệnh.
- Mọi cổng publish đều bind `127.0.0.1`. Chỉ dashboard (cổng 5173) mở ra ngoài, bằng đường hầm chạy trên máy host lúc demo; MinIO, MLflow, mock web và API chỉ nghe trong máy.
- Frontend chuyển `/api/` nguyên đường dẫn sang `http://backend:8000`, nên trình duyệt gọi API cùng origin và không cần CORS.
- Backend đọc release mà `serve/current.json` trỏ tới trên MinIO. Khi bucket chưa có release, container backend dừng ở bước nạp dữ liệu và tự khởi động lại cho tới khi pipeline publish xong.
- `./data` là cây làm việc của riêng pipeline, mount vào `/app/data` và chỉ gắn vào dịch vụ `pipeline` (`DATA_DIR=/app/data`); backend và frontend không thấy thư mục này. Lần đầu dùng Compose nên tạo thư mục trước bằng `mkdir -p data` để nó thuộc user trên máy thay vì Docker tạo với quyền root.
- `mlflow` lưu bằng SQLite trên volume riêng `mlflow_data` (`--backend-store-uri sqlite:////mlflow/mlflow.db`, artifact trong `/mlflow/artifacts`), không dùng kho dạng thư mục `./mlruns`. Giao diện: <http://127.0.0.1:5000>. Bước `train` đọc `MLFLOW_TRACKING_URI=http://mlflow:5000`; kiểm bằng một lần train: `outputs/ml/train_summary.json` phải có `mlflow_run_id` khác `null`.

Chạy pipeline một lần (dịch vụ không thường trực, nằm sau profile `pipeline`):

```bash
# Đổi đợt bằng cách sửa RELEASE_NAME trong .env (release_0 … release_3), KHÔNG đặt
# RELEASE_NAME=... trước docker compose: PowerShell/Windows không truyền biến đó vào Compose.
#   RELEASE_NAME=release_1.json
docker compose up -d --wait --force-recreate mock-web
docker compose --profile pipeline run --rm pipeline
```

Trên Windows, sửa `.env` bằng Notepad/VS Code rồi lưu, sau đó chạy hai lệnh trên trong PowerShell. Cú pháp bash `RELEASE_NAME=release_1.json docker compose up` không chạy trong PowerShell (và dễ quên khi mở phiên mới); sửa `.env` là cách chắc chắn. Kiểm nhãn đợt trên <http://127.0.0.1:8765> sau khi tạo lại `mock-web`.

Nấc của lần chạy lấy từ `PIPELINE_TIER` trong `.env` (mặc định `2b`, đủ bốn bước phân tích; đặt `2c` khi cần bước `lake_push`), có thể ghi đè ngay trong lệnh: `docker compose --profile pipeline run --rm -e PIPELINE_TIER=2c pipeline`.

`mock-web` nằm trong cùng stack: cổng 8765, `datasets/` mount read-only, đổi đợt bằng `RELEASE_NAME` (`release_0` … `release_3`). Pipeline chờ `mock-web` healthy và luôn crawl `http://mock-web:8765`; chỉ khi muốn crawl một `fake_crawl` chạy trực tiếp trên máy host thay cho service thì thêm `-e MOCK_WEB_URL=http://host.docker.internal:8765` vào lệnh `docker compose run` (đừng chạy đồng thời với `fake_crawl/compose.local.yaml` vì cùng cổng 8765).

**Sau mỗi lần xuất bản hay `rollback`, backend tự nạp release mới.** Backend đọc `current.json` mỗi `TEAM7_RELEASE_POLL_SECONDS` giây (mặc định 30; `0` để tắt). Khi `release_id` đổi, backend nạp release mới trong lúc vẫn phục vụ release cũ, rồi mới chuyển sang. Nạp lỗi thì giữ release cũ. Bước `reload` trong container vẫn ghi `skipped` vì không có Docker; không cần `docker compose restart backend`.

Image `pipeline` nằm trong profile `pipeline`, nên `docker compose up -d --build` không build lại nó. Sau khi kéo code mới:

```bash
docker compose --profile pipeline build pipeline
```

### Windows: chạy `pipeline init` trên máy

Trên Windows, `pipeline init` chạy trong Docker rất chậm vì `./datasets` và `./data` là thư mục gắn từ máy (bind mount); bước `fetch` của `init` có thể quá 3.600 giây và bị timeout. Chạy `init` một lần trên máy host (đo được khoảng 27 phút), sau đó mới dùng Compose cho các đợt sau.

Điều kiện: đã cài Docker Desktop, Python 3.11 và [`uv`](https://docs.astral.sh/uv/). MinIO và `mock-web` phải đang chạy ở đợt nền `release_0`:

```powershell
# 1) Trong .env: đặt RELEASE_NAME=release_0.json, giữ S3_ACCESS_KEY/S3_SECRET_KEY của bạn.
# 2) Dựng MinIO + bucket + mock web đợt nền (chưa cần backend/frontend).
docker compose up -d --wait minio
docker compose up minio-init          # chạy một lần tạo bucket rồi thoát
docker compose up -d --wait mock-web

# 3) Cài môi trường Python trên máy.
uv sync
uv pip install --no-deps -r requirements-pytrack.txt
```

Nạp `.env` vào phiên PowerShell hiện tại (Compose tự đọc `.env`, còn lệnh Python trên máy thì không):

```powershell
Get-Content .env | Where-Object { $_ -match '^\s*[^#][^=]*=' } | ForEach-Object {
  $key, $value = $_ -split '=', 2
  Set-Item "Env:$($key.Trim())" ($value.Trim().Trim('"'))
}
```

Chạy `init` trên máy, rồi bật backend/dashboard:

```powershell
uv run python -m pipeline init --data-dir data --max-year 2024

# Release nền đã publish lên MinIO; bật backend + dashboard (hoặc restart backend nếu đang chạy).
docker compose up -d backend frontend
docker compose restart backend
```

`init` tạo `data/`, kiểm `mock-web` đang ở `release_0`, rồi gọi pipeline lần đầu; đây là release nền có dữ liệu tới 2024 của cả 35 thành phố. Sau `init`, các đợt 1–3 chạy bằng Compose như mục trên; **không** chạy lại `init` trong container.

### Cài lỗi (fault injection) trên Windows

Cài lỗi cần một file override để truyền `--fault` vào lệnh `serve` của `mock-web`. Lưu file `tmp/mi21-fault.compose.yaml`:

```yaml
services:
  mock-web:
    command: ["python", "-m", "fake_crawl", "serve", "--host", "0.0.0.0", "--datasets", "/datasets", "--fault", "${MI21_FAULT:?choose a fault}"]
```

Phải truyền **cả hai** file Compose cho **cả** lệnh `up` và lệnh `run`. Nếu chỉ truyền cho `up`, `docker compose run` sẽ dựng lại `mock-web` theo `docker-compose.yml` gốc và mất `--fault`:

```powershell
$env:MI21_FAULT = 'negative-aadt'
docker compose -f docker-compose.yml -f tmp/mi21-fault.compose.yaml up -d --wait --force-recreate mock-web
docker compose -f docker-compose.yml -f tmp/mi21-fault.compose.yaml --profile pipeline run --rm pipeline
```

Lặp lại với `$env:MI21_FAULT = 'missing-column'`. Mỗi ca lỗi phải trả mã khác 0, `failed_step` là `quality_gate`, `publish` là `not_run` và `current.json` vẫn trỏ tới release cũ. Sau khi thử, tạo lại `mock-web` chỉ với `docker-compose.yml` để trở về phục vụ bình thường:

```powershell
docker compose up -d --wait --force-recreate mock-web
```


Mở dashboard ra ngoài lúc demo — chỉ cổng 5173, không mở cổng trên router. Dashboard không có đăng nhập nên chỉ bật đường hầm trong buổi demo rồi tắt:

```bash
cloudflared tunnel --url http://127.0.0.1:5173
# hoặc: ngrok http 5173
```

Khởi động lại toàn bộ khi máy tắt (máy demo phải bật và cắm nguồn suốt buổi demo):

```bash
# 1) dựng lại các dịch vụ dài hạn; dữ liệu MinIO và MLflow nằm trên volume riêng nên còn nguyên
docker compose up -d
# 2) kiểm nhanh backend và dashboard
curl -s http://127.0.0.1:8000/api/v1/health
curl -sI http://127.0.0.1:5173 | head -1
# 3) mở đường hầm dashboard (lệnh ở trên) rồi mở link công khai trên máy ngoài mạng
```

**Kết quả thử đường hầm (2C, nghiệm thu mục 14 phần 9 — 2/12/2026, 08:52–09:00):**

- Máy chạy: macOS + Docker Compose; frontend dựng lại từ `master`; release đang phục vụ `20261126T143023Z` (`data_version` `4f99225bd72e`, 344.193 dòng, 35 thành phố).
- Công cụ: `cloudflared` 2026.11.2, quick tunnel không cần tài khoản Cloudflare; lệnh như trên, log có dòng `Your quick Tunnel has been created`.
- Link công khai lúc thử: <https://aggregate-collaboration-oriented-thehun.trycloudflare.com> — chỉ sống trong lúc tunnel chạy, đã tắt sau khi kiểm tra.
- Từ ngoài mạng: `GET /` trả `HTTP/2 200`; ảnh chụp qua dịch vụ ngoài (Microlink, máy chủ `iad.microlink.io`) thấy dashboard render, KPI Madrid 2025 và 5.000 bản ghi; `/api/v1/health`, `/api/v1/cities`, `/api/v1/traffic?city=Marseille&year=2020&limit=1`, `/api/v1/model/schema` gọi qua cùng link đều trả JSON 200 (kiểm bằng Jina Reader). API đi qua proxy `/api` của nginx nên chỉ cần mở cổng 5173.
- Cổng khác: `docker compose ps` chỉ publish `127.0.0.1` cho 5173/8000/9000/9001/5000/8765. Gọi từ IP LAN của máy (ngoài loopback) tới `:8000`, `:9000`, `:9001`, `:8765`, `:5173` đều bị từ chối; riêng `:5000` trên macOS do AirPlay Receiver trả 403 (`Server: AirTunes`), không phải MLflow — MLflow vẫn chỉ nghe `127.0.0.1:5000`. Vì các cổng chỉ bind loopback, máy ngoài mạng không vào được cổng nào của stack ngoài link tunnel tới 5173.
- Lưu ý: release trên thiếu `graph_features` và artifact của F5/F8/Bối cảnh/F2 nên header báo `API: degraded`; đây là thiếu artifact trong release, không phải lỗi đường hầm. Sau khi publish release chiều 2/12, chạy `docker compose up -d --build` rồi thử lại.

Dockerfile và requirements theo dịch vụ:

- `docker/minio.Dockerfile` (MinIO build từ tag nguồn ghim `RELEASE.2025-10-15T17-29-55Z`, AGPL-3.0; `docker/minio-init.Dockerfile` + `docker/minio_init.py` tạo hai bucket bằng `boto3==1.44.5`);
- `backend/Dockerfile` + `requirements.txt` + `backend/requirements.txt` (Python 3.11, `pandas<3`, `scikit-learn==1.7.0`);
- `fake_crawl/Dockerfile` (mock web 8765, `datasets/` read-only);
- `docker/frontend.Dockerfile` + `docker/frontend.nginx.conf` (Node build, nginx cổng 5173, proxy `/api/` sang `backend:8000`);
- `docker/pipeline.Dockerfile` + `docker/requirements/pipeline.txt` (Python 3.11, `pandas<3`, `scikit-learn==1.7.0`; phiên bản pin theo `uv.lock`, kèm `mlflow-skinny` cho bước `train`).

CI ở `.github/workflows/ci.yml` cài môi trường bằng `uv sync --frozen` rồi chạy ba lệnh của 3B.8 trên Python 3.11 và Node 22: `python -m pytest backend/tests`, `python -m unittest discover -s fake_crawl/tests -v`, `cd frontend-react && npm ci && npm test`; test đọc dữ liệu thật tự bỏ qua khi thiếu parquet.

## Cấu trúc

- `datasets/<country>/<city>/`: notebook, tài liệu thành phố `{City}.md`, `raw/`, `treated/`.
- `assets/`: hàm dùng chung, metadata thành phố và cách cài thư viện ([assets/README.md](assets/README.md)).
- `harmonized_traffic_data/`: dữ liệu ghép (lớp 1, lớp 2, chất lượng từng thành phố) và [từ điển dữ liệu](harmonized_traffic_data/DATA_DICTIONARY.md).
- `frontend-react/`: dashboard React + TypeScript (Vite, Tailwind, Recharts, Leaflet) gọi API `/api/v1` — giao diện duy nhất.

Amsterdam và Marseille là lưu lượng mô hình; Helsinki và Malmö là đếm ngày đại diện; Stockholm là AAWT dùng làm AADT. Cột `metric_type`, `data_kind` và `quality_flags` ghi rõ cho từng dòng.
