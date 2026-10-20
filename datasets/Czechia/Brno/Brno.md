# Dữ liệu giao thông Brno

**Nguồn dữ liệu gốc:**

- [Brno Datahub — Vehicle traffic intensity](https://datahub.brno.cz/datasets/612362a83ce446ae8d1223959c2e865c_0/)

## 1. Trường đầu vào

- [intenzita_dopravy_pentlogramy_-4058102402693470083.geojson](raw/intenzita_dopravy_pentlogramy_-4058102402693470083.geojson)

| Trường | Ý nghĩa |
|---|---|
| `id`, `ObjectId`, `GlobalID` | Các mã định danh đoạn đường/bản ghi |
| `car_YYYY` | Lưu lượng xe cơ giới năm 2010–2023, nghìn lượt xe/24 giờ |
| `truc_YYYY` | Tỷ lệ xe tải và xe buýt của năm tương ứng, % |
| `datum_exportu` | Ngày xuất dữ liệu |
| `geometry` | Hình học đoạn đường LineString |

## 2. Quy trình xử lý

Theo [brno.ipynb](brno.ipynb):

1. **Đọc dữ liệu đoạn đường.** Đọc GeoJSON chứa hình học `LineString`, các cột `car_YYYY` và `truc_YYYY`. Mỗi đoạn đã có sẵn chỉ số lưu lượng của nhiều năm trong một dòng.

2. **Chọn khoảng năm.** Bỏ các cặp cột `car_YYYY`, `truc_YYYY` cho 2010–2015; phần xuất chỉ xử lý 2016–2023.

3. **Chuyển đơn vị.** Nhân các cột có tên chứa `car` với 1.000, đổi nghìn lượt xe/24 giờ thành lượt xe/24 giờ. Giữ nguyên `truc_YYYY` vì đây là tỷ lệ xe tải và xe buýt, đơn vị %.

4. **Ghép đường OSM.** Gọi `lines_matching` một lần trên toàn bộ bảng trước khi chia năm. Hàm tìm đường OSM phù hợp với đoạn nguồn, bổ sung tên, loại đường, số làn, một chiều, giới hạn tốc độ và mã OSM; giữ hình học nguồn.

5. **Tạo bảng riêng từng năm.** Với mỗi năm 2016–2023, chọn `car_YYYY`, `truc_YYYY`, hình học và các cột OSM. Đổi tên hai chỉ số thành `AADT`, `TR_pct_AADT`; không tính lại trung bình năm từ số đếm ngày.

6. **Kiểm tra hợp lệ.** Gọi `validate_dataset` riêng cho từng bảng năm: bỏ dòng thiếu `AADT` hoặc hình học; loại `AADT < 2` và `AADT > 200000`. Không yêu cầu ghép được OSM và không kiểm tra ngưỡng riêng cho tỷ lệ xe tải/xe buýt.

7. **Xuất kết quả.** Ghi `treated/Brno_AADT_YYYY.geojson`. Không chọn các mã nguồn và ngày xuất vào thuộc tính cuối; năm thể hiện trong tên file. Các năm dùng chung kết quả OSM của lần ghép.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe tải và xe buýt, % |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Không xuất các mã nguồn hoặc ngày xuất; năm nằm trong tên file.

## 4. Một bản ghi mẫu

[Brno_AADT_2023.geojson](treated/Brno_AADT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 11000.0,
    "TR_pct_AADT": 23,
    "osm_name": null,
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": null,
    "osm_maxspeed": null,
    "osmid": 37920198.0
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        16.6028655,
        49.1224961
      ],
      [
        16.60064,
        49.1216202
      ]
    ]
  }
}
```
