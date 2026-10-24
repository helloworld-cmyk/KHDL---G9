# Hàm dùng chung

| File | Chức năng |
|---|---|
| `temporal_agg.py` | Kết tập giờ/ngày thành AADT, AAWT |
| `map_matching_OSM.py` | Ghép điểm hoặc tuyến với OSM |
| `validate_dataset.py` | Lọc chỉ tiêu chính và hình học |
| `reference_workflow.py` | Gọi matcher với snapshot cục bộ hoặc dùng lại cache |
| `source_time.py` | Kiểm tra ngày đủ giờ và nội suy khoảng thiếu ngắn |
| `source_schema.py` | Chuẩn hóa bảng năm, khóa và các trường nguồn |
| `osm_sources.py` | Đọc snapshot OSM, tag và kết quả ghép đã lưu |
| `dft.py`, `geography.py` | Đọc DfT và lọc vùng GHSL FUA |
| `common.py`, `data_utils.py`, `network.py` | Tìm file raw, đọc cột, tải file và kiểm tra checksum |
| `reporting.py`, `integrate.py` | Xuất báo cáo và ghép bảng năm |
| `prepare_handoff.py`, `notebook_loader.py` | Chạy lại đúng 18 thành phố bằng các cell định nghĩa; không tải raw hoặc chạy EDA |
| `handoff_registry.py`, `merge_handoff.py` | Registry riêng 35 thành phố và ghép GeoJSON có provenance/ngoại lệ |
| `package_handoff.py`, `unpack_handoff.py` | Đóng gói dữ liệu cho Git và khôi phục kiểm tra checksum, không cần raw |

Ba file đầu giữ nguyên nội dung của `10_processed_cities@9f6671a`.

## Cài thư viện

Môi trường hiện tại dùng Python 3.12. Khi cài mới:

```powershell
python -m pip install -r requirements.txt
python -m pip install --no-deps -r requirements-pytrack.txt
```

Cài PyTrack riêng vì các ràng buộc phụ thuộc cũ của gói này không khớp bộ GIS đang dùng.
