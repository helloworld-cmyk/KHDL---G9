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
# mock-web phục vụ đợt 1 (ghi đè RELEASE_NAME trong .env), rồi chạy pipeline.
RELEASE_NAME=release_1.json docker compose up -d mock-web
docker compose --profile pipeline run --rm pipeline
```

Nấc của lần chạy lấy từ `PIPELINE_TIER` trong `.env` (mặc định `2b`, đủ bốn bước phân tích; đặt `2c` khi cần bước `lake_push`), có thể ghi đè ngay trong lệnh: `docker compose --profile pipeline run --rm -e PIPELINE_TIER=2c pipeline`.

`mock-web` nằm trong cùng stack: cổng 8765, `datasets/` mount read-only, đổi đợt bằng `RELEASE_NAME` (`release_0` … `release_3`). Pipeline chờ `mock-web` healthy và luôn crawl `http://mock-web:8765`; chỉ khi muốn crawl một `fake_crawl` chạy trực tiếp trên máy host thay cho service thì thêm `-e MOCK_WEB_URL=http://host.docker.internal:8765` vào lệnh `docker compose run` (đừng chạy đồng thời với `fake_crawl/compose.local.yaml` vì cùng cổng 8765). Sau khi pipeline publish, backend nạp release mới ở lần khởi động kế tiếp: `docker compose restart backend`.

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
