# Dữ liệu bàn giao 34 thành phố

`traffic_data_35_cities.geojson.gz` chứa đúng một GeoJSON **161.050 bản ghi / 34 thành phố** (tên file giữ `35_cities` để tương thích; Madrid đã bị gỡ ngày 24/10/2026), nén không mất dữ liệu. GeoJSON giải nén khoảng 565 MB nên không commit trực tiếp file lớn vào Git. Không dùng Git LFS; hai gói nén có dung lượng dưới giới hạn file Git thông thường.

Từ gốc repository, chỉ cần Python để giải nén và kiểm tra SHA-256:

```powershell
python -m assets.unpack_handoff
```

Kết quả: `harmonized_traffic_data/traffic_data_35_cities.geojson`.

`prepared_18_cities.tar.gz` chứa GeoJSON thành phố/năm, annual.csv và các báo cáo cần thiết của 17 thành phố phần Khánh (tên file giữ `18_cities` để tương thích). Có thể khôi phục thêm bằng:

```powershell
python -m assets.unpack_handoff --city-outputs
```

Lệnh từ chối ghi đè file local khác checksum. Không cần raw, cache hoặc chạy notebook thu thập. Đầu ra 17 thành phố phía bạn cùng nhóm vẫn ở các đường dẫn tracked sẵn trong `datasets/`.

Xem [notebook mẫu](../notebooks/02_doc_du_lieu_35_thanh_pho.ipynb).

File `traffic_data.csv` / `traffic_data.geojson` cũ nếu có trên máy được giữ an toàn, không được nối thêm vào bản bàn giao này.
