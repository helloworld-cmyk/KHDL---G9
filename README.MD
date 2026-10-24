# KHDL — Nhóm 9

Thu thập và tiền xử lý dữ liệu giao thông cho các thành phố châu Âu.
Mã dùng chung lấy từ nhánh `10_processed_cities`, commit `9f6671a`.

Ngày 23/10/2026 đã cập nhật nhánh `khanh` từ `origin/vienna-milan_data`, commit `8b1820f` (thêm 6 commit).
Repo hiện có notebook và GeoJSON của **34 thành phố**: 17 thành phố từ phần bạn cùng nhóm và 17 thành phố ở phần Khánh. Ngày 24/10/2026 đã gỡ Madrid vì dữ liệu lấy từ kho nghiên cứu Mendeley (không phải nguồn chính phủ).
`assets/config.py` và notebook thu thập vẫn chỉ quản lý 17 thành phố phần Khánh. Bộ ghép riêng đã tạo **34 thành phố / 161.050 bản ghi**, kèm checksum, báo cáo chất lượng và ngoại lệ.

Phần Khánh gồm 17 thành phố. Hiện có GeoJSON của đủ 17 thành phố, tổng cộng **91.270 dòng**.
Barcelona và Valencia đã dùng nguồn chính phủ. Có 2.519 dòng đang chờ ghép OSM cho phạm vi mới; các thuộc tính OSM để trống và được đánh dấu.

## Chạy

Người nhận không cần raw: giải nén và kiểm tra checksum, rồi mở [notebook mẫu 34 thành phố](notebooks/02_doc_du_lieu_35_thanh_pho.ipynb):

```powershell
python -m assets.unpack_handoff
# Tùy chọn: khôi phục cả đầu ra 17 thành phố và báo cáo chi tiết
python -m assets.unpack_handoff --city-outputs
```

Tái chạy phần Khánh khi đã có raw/cache cục bộ, không chạy notebook phía bạn cùng nhóm:

```powershell
python -m assets.prepare_handoff --cities all
python -m assets.merge_handoff
python -m assets.package_handoff
```

Từ thư mục dự án:

```powershell
.\.venv-traffic\Scripts\python.exe -m notebook
```

Mở notebook thành phố hoặc [notebook tổng hợp](notebooks/01_thu_thap_va_tien_xu_ly.ipynb), chọn môi trường `.venv-traffic` rồi Run All.
Mặc định đọc raw và cache đang có. Đặt `DOWNLOAD=True` để tải lại nguồn; `OFFLINE_OSM=False` để tải snapshot mới, `REMATCH_OSM=True` để ghép lại.

## Cấu trúc

- `datasets/<country>/<city>/`: notebook, tài liệu thành phố, `source.txt`, `raw/`, `treated/`, `reports/`.
- `assets/`: hàm dùng chung và bộ đọc nguồn.
- `harmonized_traffic_data/`: CSV và GeoJSON đã ghép.

Raw và cache không thêm vào Git. Dữ liệu bàn giao đã được đóng gói trong [harmonized_traffic_data](harmonized_traffic_data/README.md): GeoJSON chung nén khoảng 29 MB và đầu ra 17 thành phố nén khoảng 36 MB. Các file giải nén lớn vẫn bị ignore.
Cách cài thư viện nằm trong [assets/README.md](assets/README.md).

Amsterdam dùng lưu lượng mô hình; Helsinki/Malmö dùng khảo sát ngày đại diện.
Các trường `quality_flags`, `data_kind`, `temporal_status` và `osm_matching_method` ghi chi tiết trong đầu ra.
