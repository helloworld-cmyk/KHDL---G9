# Hàm dùng chung

| File | Chức năng |
|---|---|
| `temporal_agg.py` | Kết tập giờ/ngày thành AADT, AAWT |
| `map_matching_OSM.py` | Ghép điểm hoặc tuyến với OSM |
| `validate_dataset.py` | Lọc chỉ tiêu chính và hình học |
| `schema.py` | Schema chung của lớp 1, metadata thành phố, `finalize_treated`, `read_treated` |
| `check_treated.py` | Kiểm tra file `treated/` và file ghép (`python -m assets.check_treated --all`) |
| `coverage.py` | Cột độ phủ và `AADT_aashto` |
| `merge_treated.py` | Ghép lớp 1 thành `harmonized_traffic_data/traffic_paper_v2.geojson.gz` |
| `build_dataset.py` | Dựng lớp 2 `traffic_clean.parquet` và `quality_by_city.csv` |
| `cities_metadata.csv`, `derivation_map.csv` | Metadata 35 thành phố; ánh xạ cách tạo số liệu của DfT sang `data_kind` và cờ |
| `geography.py` | Lọc vùng GHSL FUA |
| `common.py`, `network.py`, `config.py` | Tìm file raw, tải file, kiểm tra checksum; năm 2015–2025 và cấu hình phần thu thập |
| `spatial_analysis.py` |Phân tích không gian và phân cụm: spatial weights, Moran/LISA, K-Means, validation và review bundle |

Ba file đầu lấy từ `10_processed_cities@9f6671a`, có sửa một số chỗ: số làn, tốc độ, oneway, khoảng cách tính bằng mét, kiểm tra giờ trùng, thử lại khi tải OSM, không cache OSM.

## Cài thư viện

Dự án dùng Python 3.11. Khi cài mới:

```powershell
python -m pip install -r requirements.txt
python -m pip install --no-deps -r requirements-pytrack.txt
```

Cài PyTrack riêng vì các ràng buộc phụ thuộc cũ của gói này không khớp bộ GIS đang dùng. `requirements-lock.txt` ghi đúng phiên bản đã dùng để dựng `harmonized_traffic_data`; dùng file này thay cho `requirements.txt` khi cần môi trường giống hệt.
