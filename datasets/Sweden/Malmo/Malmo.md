# Dữ liệu giao thông Malmö

**Nguồn dữ liệu gốc:**

- [Malmö stad — Trafikmätning för biltrafik](https://opendata.malmo.se/@malmo/trafikmatning-for-biltrafik)

## 1. Trường đầu vào

- [traffic_measurements_latest.csv](raw/traffic_measurements_latest.csv), được chọn qua [active_input.json](raw/active_input.json)
- [traffic_measurements.geojson](raw/traffic_measurements.geojson) và `raw/api_pages/`: cùng dữ liệu lấy qua WFS, giữ để đối chiếu

| Trường | Ý nghĩa |
|---|---|
| `pg_id`, `pg_nummer` | Mã điểm đo và mã vị trí |
| `gatunamn`, `delsträcka` | Tên đường, đoạn đo |
| `rikt_1`, `rikt_2` | Hai hướng giao thông nằm trong phép đo |
| `year` | Năm đo |
| `mvd` | Lưu lượng ngày thường (vardagsmedeldygn): trung bình thứ Ba–Năm không phải ngày lễ, tất cả xe cơ giới, hai chiều |
| `max_fm`, `max_em` | Xe/giờ trong giờ cao điểm sáng và chiều |
| `andel_tung` | Tỷ lệ xe trên 3,5 tấn, %, hai chiều |
| `medelhast` | Vận tốc trung bình, km/h, hai chiều |
| `punkt_uppdaterat`, `stats_uppdaterat`, `timestamp` | Ngày cập nhật vị trí, số liệu và bản ghi |
| `geom_wkt` | Mặt cắt đo dạng WKT (MultiLineString vuông góc với đường) |

## 2. Quy trình xử lý

Theo [malmo.ipynb](malmo.ipynb):

1. **Đọc dữ liệu.** Đọc file CSV mà `raw/active_input.json` chỉ định và kiểm tra SHA-256 với file `.metadata.json` đi kèm; dựng hình học từ `geom_wkt` (EPSG:4326). Bật `DOWNLOAD` để tải lại CSV, hoặc lấy qua WFS với `method='api'`.

2. **Chuẩn hóa cột.** Đặt tên tiếng Anh cho các cột, `station_id` là `pg_id`. Mọi phép đo đều có cả `rikt_1` và `rikt_2`, tức là tổng hai chiều.

3. **Ghép OSM.** Giữ các năm 2015–2025, lấy một dòng cho mỗi `pg_id`. Mặt cắt đo vuông góc với đường nên không ghép dạng đường được; dùng tâm của mặt cắt và gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

4. **Nối về các năm.** Thay hình học của mọi năm bằng tâm mặt cắt và nối các cột OSM theo `pg_id` (`inner`). Đổi `gatunamn` → `raw_name`, `mvd` → `AADT`, `andel_tung` → `TR_pct_AADT`, `medelhast` → `savg`; `raw_oneway=False`.

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Malmo_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đo `pg_id` |
| `year` | Năm đo |
| `AADT` | Lưu lượng ngày thường `mvd`, hai chiều, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe trên 3,5 tấn, % |
| `savg` | Vận tốc trung bình, km/h |
| `raw_name` | Tên đường `gatunamn` |
| `raw_oneway` | `False`: tổng hai chiều |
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
| `derivation_class` | `representative_day` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `proxy` |
| `metric_type` | `AADT_weekday_proxy` |
| `geometry` | Tâm mặt cắt đo, nằm ngoài properties |

`AADT_aashto`, `s85`, `raw_direction`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Malmö.

`AADT` ở Malmö là trung bình các ngày thứ Ba–Năm thường (`metric_type = AADT_weekday_proxy`, `data_kind = proxy`), không phải trung bình mọi ngày trong năm.

## 4. Một bản ghi mẫu

[Malmo_AADT_2025.geojson](treated/Malmo_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "100",
    "year": 2025,
    "AADT": 4500.0,
    "TR_pct_AADT": 20.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": 24.0,
    "raw_name": "MÄLARBRON",
    "raw_oneway": false,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "28290415",
    "osm_name": "Skeppsbron",
    "osm_type": "tertiary",
    "osm_lanes": 4.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 40.0,
    "osm_distance": 0.15559434659175056,
    "osm_nearest_distance": 0.15559434659175056,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "representative_day",
    "network_scope": "unverified",
    "source_url": "https://opendata.malmo.se/@malmo/trafikmatning-for-biltrafik",
    "data_kind": "proxy",
    "metric_type": "AADT_weekday_proxy",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      12.99936029597988,
      55.6080820434316
    ]
  }
}
```
