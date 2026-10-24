# Dữ liệu giao thông Glasgow

**Nguồn dữ liệu gốc:**

- [Glasgow](https://roadtraffic.dft.gov.uk/downloads)
- [Hàm dùng chung](https://github.com/helloworld-cmyk/KHDL---G9/tree/9f6671a/assets), commit `9f6671a`.
- [Mã tham khảo của paper](https://github.com/XavB64/traffic-volume-data-EU-cities/tree/4f0b5855d5cde0d25dae25084002e8ae7b93c511).

## 1. Trường đầu vào

| Trường | Ý nghĩa |
|---|---|
| `count_point_id, year, all_motor_vehicles, all_HGVs, two_wheeled_motor_vehicles, tọa độ` | Khóa, thời gian, chỉ tiêu và vị trí từ nguồn; ánh xạ chi tiết trong notebook |
| `raw/active_input.json` nếu có | Chọn bản nguồn cục bộ đang được sử dụng |
| `raw/osm/roads.json` và metadata | Snapshot OSM để tái lập lần ghép |

## 2. Quy trình xử lý

Theo [glasgow.ipynb](glasgow.ipynb):

1. **Đọc dữ liệu.** Đọc raw; bật `DOWNLOAD` khi cần tải lại.
2. **Xử lý chỉ tiêu.** DfT AADF đã là chỉ tiêu năm, tổng hai chiều. Chọn đúng local authority; London dùng region 6. all_motor_vehicles → AADT, all_HGVs → TR_AADT, two_wheeled_motor_vehicles → 2W_AADT.
3. **Chuẩn hóa bảng năm.** AADT/AAWT và thành phần ở cột riêng; giữ mã nguồn, năm và hướng.
4. **Ghép đường OSM.** Dùng `points_matching`/`lines_matching` của `10_processed_cities@9f6671a` cho lần khớp mới. Cách ghép được ghi trong `osm_matching_method`.
5. **Kiểm tra hợp lệ.** `validate_dataset` kiểm tra chỉ tiêu chính `AADT`, khoảng 2–200.000. Metadata và khóa được kiểm tra bổ sung riêng.
6. **Xuất kết quả.** `treated/Glasgow_AADT_YYYY.geojson` hoặc tên có AAWT tương ứng, WGS84, không ghi index. Giữ thêm `annual.csv` và báo cáo chất lượng.

### Lưu ý

AADF đã là chỉ tiêu năm tổng hai chiều, không cần kết tập lại. Đầu ra dùng `raw_oneway=false` và `raw_direction=null`; mô tả hai nút được giữ ở `source_section_description`, không coi là hướng đo. `reference_raw_oneway=true` lưu nhãn cũ của mã tham khảo để truy nguyên. Các hiệu chỉnh tọa độ theo mã tham khảo được ghi trong notebook.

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
    "AADT": 88858.0,
    "TR_AADT": 5850.0,
    "raw_oneway": false,
    "raw_direction": null,
    "osmid": 152135170.0,
    "source_section_description": "11-->10",
    "reference_raw_oneway": true
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -4.139820149,
      55.8695219
    ]
  }
}
```
