# Dữ liệu giao thông Oslo

**Nguồn dữ liệu gốc:**

- [Statens vegvesen — Trafikkdata](https://trafikkdata.atlas.vegvesen.no/), qua GraphQL API `trafikkdata-api.atlas.vegvesen.no`

## 1. Trường đầu vào

- [annual_traffic_latest.csv](raw/annual_traffic_latest.csv), được chọn qua [active_input.json](raw/active_input.json): lưu lượng trung bình ngày năm theo điểm đo
- [registration_points_latest.geojson](raw/registration_points_latest.geojson): vị trí điểm đo
- [point_types_latest.json](raw/point_types_latest.json): loại của mọi điểm đo
- [fua_boundary.geojson](raw/fua_boundary.geojson): ranh giới vùng đô thị chức năng (FUA, GHSL)
- `raw/api_pages/`: các trang trả về của API, giữ để truy nguyên
- [hourly_sample.csv](raw/hourly_sample.csv): lưu lượng theo giờ của một mẫu điểm đo, chỉ dùng tính hệ số giờ cao điểm K (`assets/bottleneck.py`), không đi vào `treated`. File khoảng 20 MB, lớn hơn mức 10 MB của nhóm nhưng dưới 100 MiB nên vẫn giữ trong git để chạy lại K không cần tải lại từ API

| Trường | Ý nghĩa |
|---|---|
| `station_id` | Mã điểm đo (`trafficRegistrationPoint.id`) |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày của năm do API tính (`volume.average.daily.byYear.total`) |
| `annual_coverage_percentage` | Độ phủ năm của nguồn; giữ trong raw, không dùng |
| `road_name`, `longitude`, `latitude` | Tên và tọa độ điểm đo |
| `trafficRegistrationType` | Loại điểm đo trong `point_types_latest.json`: `VEHICLE` hoặc `BICYCLE` |
| `eFUA_name`, `geometry` | Tên và ranh giới FUA |

## 2. Quy trình xử lý

Theo [oslo.ipynb](oslo.ipynb):

1. **Đọc dữ liệu.** Đọc file CSV mà `raw/active_input.json` chỉ định và kiểm tra SHA-256 với file `.metadata.json` đi kèm. Bật `DOWNLOAD` để gọi lại API: lấy mọi điểm đo, giữ điểm `VEHICLE` nằm trong FUA Oslo và truy vấn lưu lượng năm theo lô 15 điểm.

2. **Chọn điểm đo.** Chỉ giữ điểm có `trafficRegistrationType == 'VEHICLE'` (bỏ điểm đếm xe đạp), cắt theo đa giác FUA có `eFUA_name == 'Oslo'`. `road_name` → `raw_name`.

3. **Ghép OSM.** Gọi `points_matching` trên bảng điểm đo: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

4. **Nối với lưu lượng năm.** Nối `year`, `AADT` của CSV với vị trí và các cột OSM theo `station_id` (`inner`), giữ các năm 2015–2025.

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Oslo_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đo |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày năm của API, lượt xe/ngày |
| `raw_name` | Tên điểm đo `road_name` |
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
| `coverage_known` | `False`: nguồn không cho biết số ngày đo |
| `derivation_class` | `provider_annual` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT` |
| `geometry` | Điểm đo, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Oslo.

## 4. Một bản ghi mẫu

[Oslo_AADT_2025.geojson](treated/Oslo_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "76407V1773686",
    "year": 2025,
    "AADT": 14314.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Bjørnegårdtunellen nord",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "325812073",
    "osm_name": "Bjørnegårdtunnelen",
    "osm_type": "motorway",
    "osm_lanes": 2.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 80.0,
    "osm_distance": 0.15158191763090434,
    "osm_nearest_distance": 0.15158191763090434,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://trafikkdata.atlas.vegvesen.no/",
    "data_kind": "observed",
    "metric_type": "AADT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      10.51,
      59.890388
    ]
  }
}
```
