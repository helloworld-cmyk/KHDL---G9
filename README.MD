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

Tạo môi trường Python 3.11 và cài thư viện theo [assets/README.md](assets/README.md). Từ thư mục dự án, mở notebook của thành phố trong `datasets/<country>/<city>/`, chọn môi trường `.venv-311` rồi Run All:

```powershell
py -3.11 -m venv .venv-311
.\.venv-311\Scripts\python.exe -m notebook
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

## Cấu trúc

- `datasets/<country>/<city>/`: notebook, tài liệu thành phố `{City}.md`, `raw/`, `treated/`.
- `assets/`: hàm dùng chung, metadata thành phố và cách cài thư viện ([assets/README.md](assets/README.md)).
- `harmonized_traffic_data/`: dữ liệu ghép (lớp 1, lớp 2, chất lượng từng thành phố) và [từ điển dữ liệu](harmonized_traffic_data/DATA_DICTIONARY.md).
- `frontend-react/`: dashboard React + TypeScript (Vite, Tailwind) gọi API `/api/v1`.
- `frontend/`: dashboard Streamlit cũ, giữ để tham chiếu trong thời gian chuyển đổi.

Amsterdam và Marseille là lưu lượng mô hình; Helsinki và Malmö là đếm ngày đại diện; Stockholm là AAWT dùng làm AADT. Cột `metric_type`, `data_kind` và `quality_flags` ghi rõ cho từng dòng.
