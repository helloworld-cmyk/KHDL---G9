# Dữ liệu giao thông Valencia

**Nguồn dữ liệu gốc:**

- [Ajuntament de València — Datos IMD mobilitat, enero 2016–diciembre 2022](https://valencia.opendatasoft.com/explore/dataset/qlik_datos_imd_mobilitat_enero_2016-diciembre-2022_coord/)

## 1. Trường đầu vào

- [qlik_datos_imd_mobilitat_enero_2016-diciembre-2022_coord.geojson](raw/qlik_datos_imd_mobilitat_enero_2016-diciembre-2022_coord.geojson): IMD tháng của các điểm đếm cố định, 2016–2022
- `raw/official_mobility/`: file IMD tháng (`imd_motor_vehicles_YYYY.ods`) và bản đồ của thành phố, dùng để đối chiếu định nghĩa; không đưa vào đầu ra

| Trường | Ý nghĩa |
|---|---|
| `id`, `numero` | Mã điểm đếm |
| `punto_muestreo` | Tên điểm đếm |
| `tipo_dato` | Nhóm điểm (`Entrada/Salida`, `Anillo 0/1/2`, `Ronda Nord/Sud`, `Avda. Oeste`) |
| `ao`, `mes` | Năm, tên tháng |
| `imd` | Lưu lượng trung bình ngày (IMD) của tháng, dạng chuỗi có dấu cách ngăn nghìn |
| `latitud`, `longitud`, `geo_point_2d`, `geometry` | Tọa độ điểm đếm |
| `fecha_creacion`, `fecha_baja` | Ngày tạo và ngày ngừng điểm đếm |

Trong các file ODS của thành phố, IMD này được gọi là "IMD Lab. (no festivo)": trung bình ngày làm việc, không tính ngày lễ. Cổng valencia.opendatasoft.com không còn hoạt động; bật `DOWNLOAD` để tải bản sao của file GeoJSON trên GitHub.

## 2. Quy trình xử lý

Theo [valencia.ipynb](valencia.ipynb):

1. **Đọc dữ liệu.** Đọc file GeoJSON và kiểm tra SHA-256 với `.metadata.json` đi kèm.

2. **Làm sạch.** Bỏ dấu cách trong `imd` rồi chuyển sang số; bỏ dòng thiếu `ao`, `imd` hoặc hình học.

3. **Tổng hợp tháng thành năm.** Nhóm theo `ao`, `numero`: `AAWT` là trung bình cộng IMD các tháng, không cân theo số ngày; hình học và `punto_muestreo` → `raw_name` lấy từ dòng đầu; `months_covered` là số tháng có số liệu. `station_id` là `numero`, `coverage_known=True`.

4. **Ghép OSM.** Lấy một dòng cho mỗi `numero`, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo `numero` (`left`), giữ các năm 2015–2025.

5. **Kiểm tra.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ thiếu lưu lượng hoặc hình học, giữ `2 <= AAWT <= 200000`.

6. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Valencia_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đếm `numero` |
| `year` | Năm |
| `AAWT` | Trung bình IMD ngày làm việc (không tính ngày lễ) của các tháng, lượt xe/ngày làm việc |
| `raw_name` | Tên điểm đếm `punto_muestreo` |
| `months_covered` | Số tháng có số liệu |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osm_distance` | Khoảng cách đến đường được chọn, m |
| `osm_nearest_distance` | Khoảng cách đến đường gần nhất trong bán kính tìm, m |
| `osm_n_candidates` | Số đường trong bán kính tìm |
| `importance_override` | `True` nếu đường được chọn theo hạng đường không phải đường gần nhất |
| `osm_download_date` | Ngày tải OSM |
| `coverage_known` | `True`: biết số ngày đo |
| `derivation_class` | `computed_from_monthly` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AAWT` |
| `geometry` | Điểm đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Valencia.

## 4. Một bản ghi mẫu

[Valencia_AAWT_2022.geojson](treated/Valencia_AAWT_2022.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "2",
    "year": 2022,
    "AAWT": 20296.833333333332,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Avda. Constitucion-Tavernes Blanques",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "144021439",
    "osm_name": "Avinguda de la Constitució",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": 3.8237794135233085,
    "osm_nearest_distance": 3.8237794135233085,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": 12,
    "dow_month_cells": null,
    "coverage_known": true,
    "derivation_class": "computed_from_monthly",
    "network_scope": "unverified",
    "source_url": "https://valencia.opendatasoft.com/explore/dataset/qlik_datos_imd_mobilitat_enero_2016-diciembre-2022_coord/",
    "data_kind": "observed",
    "metric_type": "AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -0.370231131,
      39.49909
    ]
  }
}
```
