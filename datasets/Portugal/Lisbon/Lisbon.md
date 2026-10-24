# Dữ liệu giao thông Lisbon

**Nguồn dữ liệu gốc:**

- [Lisbon](https://dados.cm-lisboa.pt/dataset/monitorizacao-de-parametros-ambientais-da-cidade-de-lisboa-historico-15-07-2021-a-15-01-2024)
- [Hàm dùng chung](https://github.com/helloworld-cmyk/KHDL---G9/tree/9f6671a/assets), commit `9f6671a`.
- [Mã tham khảo của paper](https://github.com/XavB64/traffic-volume-data-EU-cities/tree/4f0b5855d5cde0d25dae25084002e8ae7b93c511).

## 1. Trường đầu vào

| Trường | Ý nghĩa |
|---|---|
| `COD_SENSOR, COD_PARAMETRO, DTM_UTC, DTM_LOCAL, VTH, tọa độ` | Khóa, thời gian, chỉ tiêu và vị trí từ nguồn; ánh xạ chi tiết trong notebook |
| `raw/active_input.json` nếu có | Chọn bản nguồn cục bộ đang được sử dụng |
| `raw/osm/roads.json` và metadata | Snapshot OSM để tái lập lần ghép |

## 2. Quy trình xử lý

Theo [lisbon.ipynb](lisbon.ipynb):

1. **Đọc dữ liệu.** Đọc raw; bật `DOWNLOAD` khi cần tải lại.
2. **Xử lý chỉ tiêu.** Chỉ VTH, không cộng TMD. Định danh giờ bằng UTC; ngày địa phương Europe/Lisbon có 23/24/25 giờ vật lý. Giữ từng hướng; không suy xe tải từ các trường chưa xác minh.
3. **Chuẩn hóa bảng năm.** AADT/AAWT và thành phần ở cột riêng; giữ mã nguồn, năm và hướng.
4. **Ghép đường OSM.** Dùng `points_matching`/`lines_matching` của `10_processed_cities@9f6671a` cho lần khớp mới. Cách ghép được ghi trong `osm_matching_method`.
5. **Kiểm tra hợp lệ.** `validate_dataset` kiểm tra chỉ tiêu chính `AADT`, khoảng 2–200.000. Metadata và khóa được kiểm tra bổ sung riêng.
6. **Xuất kết quả.** `treated/Lisbon_AADT_YYYY.geojson` hoặc tên có AAWT tương ứng, WGS84, không ghi index. Giữ thêm `annual.csv` và báo cáo chất lượng.

### Lưu ý

Ngày địa phương có 23/24/25 giờ. Kiểm tra đủ giờ rồi gọi `daily_to_aadt`; dùng điểm đo từ nguồn để ghép OSM.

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
    "AADT": 17410.666666666668,
    "AAWT": 18737.666666666668,
    "raw_oneway": true,
    "raw_direction": "from_to",
    "osmid": 393016669,
    "osm_name": "Avenida da República"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -9.14566,
      38.735931
    ]
  }
}
```
