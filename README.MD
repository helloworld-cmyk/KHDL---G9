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

## Chạy bằng Docker

Yêu cầu: Docker Engine và Docker Compose v2; không cần Python hay Node trên máy.

```bash
cp .env.example .env
# sửa S3_ACCESS_KEY và S3_SECRET_KEY trong .env
docker compose up --build -d
```

- Dashboard: <http://localhost:5173> (nginx phục vụ bundle đã build bằng Node).
- Các cổng publish đều bind `127.0.0.1`; đường hầm (Cloudflare/ngrok) chạy trên máy host trỏ tới cổng 5173, còn API, MinIO và mock web không lộ ra ngoài.
- Frontend chuyển `/api/` nguyên đường dẫn sang `http://backend:8000`, nên trình duyệt gọi API cùng origin và không cần CORS.
- Backend đọc release mà `serve/current.json` trỏ tới trên MinIO. Khi bucket chưa có release, container backend dừng ở bước nạp dữ liệu và tự khởi động lại cho tới khi pipeline publish xong.
- `<stage>` dùng chung là `./stage` (`STAGE_DIR` trong `.env`), mount vào `/data` của pipeline.

Chạy pipeline một lần (dịch vụ không thường trực, nằm sau profile `pipeline`):

```bash
# mock-web phục vụ đợt 1 (ghi đè RELEASE_NAME trong .env), rồi chạy pipeline.
RELEASE_NAME=release_1.json docker compose up -d mock-web
docker compose --profile pipeline run --rm pipeline
```

`mock-web` nằm trong cùng stack: cổng 8765, `datasets/` mount read-only, đổi đợt bằng `RELEASE_NAME` (`release_0` … `release_3`). Pipeline chờ `mock-web` healthy và `MOCK_WEB_URL` mặc định là `http://mock-web:8765`; chỉ đặt `MOCK_WEB_URL=http://host.docker.internal:8765` khi muốn crawl một `fake_crawl` chạy trực tiếp trên máy host thay cho service (đừng chạy đồng thời với `fake_crawl/compose.local.yaml` vì cùng cổng 8765). Sau khi pipeline publish, backend nạp release mới ở lần khởi động kế tiếp.

Dockerfile và requirements theo dịch vụ:

- `backend/Dockerfile` + `requirements.txt` + `backend/requirements.txt` (Python 3.11, `pandas<3`, `scikit-learn==1.7.0`);
- `fake_crawl/Dockerfile` (mock web 8765, `datasets/` read-only);
- `docker/frontend.Dockerfile` + `docker/frontend.nginx.conf` (Node build, nginx cổng 5173, proxy `/api/` sang `backend:8000`);
- `docker/pipeline.Dockerfile` + `docker/requirements/pipeline.txt` (Python 3.11, `pandas<3`, `scikit-learn==1.7.0`).

CI ở `.github/workflows/ci.yml` chạy `pytest backend/tests` và `python -m unittest discover -s fake_crawl/tests` trên Python 3.11; test đọc dữ liệu thật tự bỏ qua khi thiếu parquet.

## Cấu trúc

- `datasets/<country>/<city>/`: notebook, tài liệu thành phố `{City}.md`, `raw/`, `treated/`.
- `assets/`: hàm dùng chung, metadata thành phố và cách cài thư viện ([assets/README.md](assets/README.md)).
- `harmonized_traffic_data/`: dữ liệu ghép (lớp 1, lớp 2, chất lượng từng thành phố) và [từ điển dữ liệu](harmonized_traffic_data/DATA_DICTIONARY.md).
- `frontend-react/`: dashboard React + TypeScript (Vite, Tailwind, Recharts, Leaflet) gọi API `/api/v1` — giao diện duy nhất.

Amsterdam và Marseille là lưu lượng mô hình; Helsinki và Malmö là đếm ngày đại diện; Stockholm là AAWT dùng làm AADT. Cột `metric_type`, `data_kind` và `quality_flags` ghi rõ cho từng dòng.
