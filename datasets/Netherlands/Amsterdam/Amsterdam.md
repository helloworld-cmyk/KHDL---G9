# Dữ liệu giao thông Amsterdam

**Nguồn dữ liệu gốc:**

- [Amsterdam](https://maps.amsterdam.nl/open_geodata/?k=253)
- [Hàm dùng chung](https://github.com/helloworld-cmyk/KHDL---G9/tree/9f6671a/assets), commit `9f6671a`.
- [Mã tham khảo của paper](https://github.com/XavB64/traffic-volume-data-EU-cities/tree/4f0b5855d5cde0d25dae25084002e8ae7b93c511).

## 1. Trường đầu vào

| Trường | Ý nghĩa |
|---|---|
| `etmaal, năm mô hình, mã đoạn, geometry` | Khóa, thời gian, chỉ tiêu và vị trí từ nguồn; ánh xạ chi tiết trong notebook |
| `raw/active_input.json` nếu có | Chọn bản nguồn cục bộ đang được sử dụng |
| `raw/osm/roads.json` và metadata | Snapshot OSM để tái lập lần ghép |

## 2. Quy trình xử lý

Theo [amsterdam.ipynb](amsterdam.ipynb):

1. **Đọc dữ liệu.** Đọc raw; bật `DOWNLOAD` khi cần tải lại.
2. **Xử lý chỉ tiêu.** Đây là lưu lượng mô hình; các năm tương lai là kịch bản. Giữ etmaal, LineString và cờ model/scenario, không diễn giải thành số đo cảm biến.
3. **Chuẩn hóa bảng năm.** AADT/AAWT và thành phần ở cột riêng; giữ mã nguồn, năm và hướng.
4. **Ghép đường OSM.** Dùng `points_matching`/`lines_matching` của `10_processed_cities@9f6671a` cho lần khớp mới. Cách ghép được ghi trong `osm_matching_method`.
5. **Kiểm tra hợp lệ.** `validate_dataset` kiểm tra chỉ tiêu chính `AADT`, khoảng 2–200.000. Metadata và khóa được kiểm tra bổ sung riêng.
6. **Xuất kết quả.** `treated/Amsterdam_AADT_YYYY.geojson` hoặc tên có AAWT tương ứng, WGS84, không ghi index. Giữ thêm `annual.csv` và báo cáo chất lượng.

### Lưu ý

Cache hiện tại dùng sampled nearest-way. Khi chạy `REMATCH_OSM=True`, notebook gọi `lines_matching` (HMM); tên thuật toán được lưu theo lần ghép thực tế.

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
    "AADT": 9482.0,
    "osmid": 47454645.0,
    "osm_name": "Johan Huizingalaan"
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        4.827449,
        52.349973
      ],
      [
        4.827522,
        52.351451
      ]
    ]
  }
}
```
