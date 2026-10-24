# Dữ liệu giao thông Luxembourg

**Nguồn dữ liệu gốc:**

- [Luxembourg](https://data.public.lu/fr/datasets/pch-comptage-trafic/)
- [Hàm dùng chung](https://github.com/helloworld-cmyk/KHDL---G9/tree/9f6671a/assets), commit `9f6671a`.
- [Mã tham khảo của paper](https://github.com/XavB64/traffic-volume-data-EU-cities/tree/4f0b5855d5cde0d25dae25084002e8ae7b93c511).

## 1. Trường đầu vào

| Trường | Ý nghĩa |
|---|---|
| `DIRECTION, VEHICULE, ngày đo, mã điểm, tọa độ` | Khóa, thời gian, chỉ tiêu và vị trí từ nguồn; ánh xạ chi tiết trong notebook |
| `raw/active_input.json` nếu có | Chọn bản nguồn cục bộ đang được sử dụng |
| `raw/osm/roads.json` và metadata | Snapshot OSM để tái lập lần ghép |

## 2. Quy trình xử lý

Theo [luxembourg.ipynb](luxembourg.ipynb):

1. **Đọc dữ liệu.** Đọc raw; bật `DOWNLOAD` khi cần tải lại.
2. **Xử lý chỉ tiêu.** Chỉ DIRECTION=3 và nhóm phương tiện tổng U/C phù hợp; không cộng lại hướng 1+2+3 hoặc tổng cùng thành phần. Dùng ranh giới GHSL FUA chính thức.
3. **Chuẩn hóa bảng năm.** AADT/AAWT và thành phần ở cột riêng; giữ mã nguồn, năm và hướng.
4. **Ghép đường OSM.** Dùng `points_matching`/`lines_matching` của `10_processed_cities@9f6671a` cho lần khớp mới. Cách ghép được ghi trong `osm_matching_method`.
5. **Kiểm tra hợp lệ.** `validate_dataset` kiểm tra chỉ tiêu chính `AADT`, khoảng 2–200.000. Metadata và khóa được kiểm tra bổ sung riêng.
6. **Xuất kết quả.** `treated/Luxembourg_AADT_YYYY.geojson` hoặc tên có AAWT tương ứng, WGS84, không ghi index. Giữ thêm `annual.csv` và báo cáo chất lượng.

### Lưu ý

Nguồn đã tổng hợp ngày nên không dùng `hourly_to_aadt`. Chọn tổng hai chiều và lọc FUA. Bản phát hành 2025 thiếu nhóm PC.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT`, `AAWT` | Lưu lượng theo định nghĩa nguồn; xem Notes về proxy, mô hình hoặc thiếu năm |
| `TR_*`, `2W_*`, `savg`, `s85` nếu có | Thành phần / tốc độ do nguồn cung cấp |
| `raw_name`, `raw_direction`, `raw_oneway` | Mô tả và hướng đo từ nguồn |
| `osm_name`, `osm_type`, `osm_lanes`, `osm_oneway`, `osm_maxspeed`, `osmid` | Thuộc tính đường OSM |
| `station_id`, `year`, `direction` | Khóa nguồn phục vụ đối chiếu và bàn giao |
| `geometry` | Hình học đo gốc trong WGS84; không thay bằng đường OSM |
| `quality_flags`, `osm_matching_method` | Cờ chất lượng và cách ghép OSM |

## 4. Một bản ghi mẫu

Trích từ GeoJSON:

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 10100.50688705234,
    "AAWT": 10964.5444015444,
    "TR_AADT": 406.1349862258953,
    "raw_oneway": false,
    "osmid": 1107668391.0,
    "osm_name": "Route de Remich"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      6.286149,
      49.509426
    ]
  }
}
```
