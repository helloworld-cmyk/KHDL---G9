# Dữ liệu giao thông Geneva

**Nguồn dữ liệu gốc:**

- [SITG — OTC comptage trafic](https://sitg.ge.ch/donnees/otc-comptage-trafic)

## 1. Trường đầu vào

- [traffic_counts.geojson](raw/traffic_counts.geojson), được chọn qua [active_input.json](raw/active_input.json): một bản ghi cho mỗi điểm đo, với năm đếm gần nhất
- `raw/service_0.json`, `raw/ids_0.json`, `raw/api_pages/`: mô tả dịch vụ ArcGIS và các trang trả về, giữ để truy nguyên

| Trường | Ý nghĩa |
|---|---|
| `OBJECTID`, `NO_SIREDO`, `NO_POINT_MESURE`, `NOM_POINT_DE_MESURE` | Mã bản ghi, mã SIREDO, mã và tên điểm đo |
| `CODE_VOIE`, `NOM_VOIE`, `ID_GM_TRONCON` | Mã đường, tên đường, mã đoạn |
| `DIRECTION`, `ANGLE`, `PRESELECTION` | Hướng đo, góc, làn rẽ |
| `TJM`, `TJM_ANNEE` | Lưu lượng trung bình ngày mọi ngày và năm của nó |
| `TJOM`, `TJOM_ANNEE` | Lưu lượng trung bình ngày làm việc và năm của nó |
| `HPM`, `HPS` | Lưu lượng giờ cao điểm sáng, chiều |
| `DISPONIBILITE`, `CAPTEUR`, `DATEDT` | Độ sẵn có số liệu, loại cảm biến, ngày cập nhật |
| `geometry` | Điểm đo |

Điểm được đếm lại ở năm sau chỉ còn bản ghi của năm cuối cùng, nên mỗi năm chỉ có các điểm có lần đếm cuối vào năm đó.

## 2. Quy trình xử lý

Theo [geneva.ipynb](geneva.ipynb):

1. **Đọc dữ liệu.** Đọc file GeoJSON mà `raw/active_input.json` chỉ định và kiểm tra SHA-256 với `.metadata.json` đi kèm. Bật `DOWNLOAD` để lấy lại qua dịch vụ ArcGIS của SITG (kiểm tra dịch vụ có đủ `TJM`, `TJOM`, `TJM_ANNEE`, `TJOM_ANNEE`; lấy theo lô 500 mã).

2. **Làm sạch.** Bỏ điểm thiếu `TJM_ANNEE` hoặc có năm `0`; dừng nếu `TJM_ANNEE` khác `TJOM_ANNEE`.

3. **Chuẩn hóa cột.** Đổi `TJM` → `AADT`, `TJOM` → `AAWT`, `TJM_ANNEE` → `year`, `NOM_VOIE` → `raw_name`, `DIRECTION` → `raw_direction`; `station_id` là `NO_POINT_MESURE`; `raw_oneway=True` vì mỗi điểm đo một hướng. Đổi sang EPSG:4326 và giữ các năm 2015–2025.

4. **Ghép OSM.** Gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

5. **Kiểm tra.** `validate_dataset` kiểm tra `AAWT`: bỏ thiếu `AAWT` hoặc hình học, giữ `2 <= AAWT <= 200000`.

6. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Geneva_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đo `NO_POINT_MESURE` |
| `year` | Năm đếm gần nhất của điểm |
| `AADT` | TJM, lượt xe/ngày |
| `AAWT` | TJOM, lượt xe/ngày làm việc |
| `raw_name` | Tên đường `NOM_VOIE` |
| `raw_oneway` | `True`: điểm đo một hướng |
| `raw_direction` | Hướng `DIRECTION` từ nguồn |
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
| `metric_type` | `AADT;AAWT` |
| `quality_flags` | Cờ chất lượng: `id_not_stable_across_years` |
| `geometry` | Điểm đo, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` có trong schema chung nhưng luôn trống ở Geneva.

`id_not_stable_across_years`: nguồn chỉ giữ năm đếm cuối của mỗi điểm và không giữ mã điểm qua các năm, nên không nối được một điểm giữa các năm.

## 4. Một bản ghi mẫu

[Geneva_AADT_AAWT_2025.geojson](treated/Geneva_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "4586",
    "year": 2025,
    "AADT": 2903.0,
    "AAWT": 2911.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "CASAÏ",
    "raw_oneway": true,
    "raw_direction": "Entrée ville",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "1352423336",
    "osm_name": "Avenue Louis-Casaï",
    "osm_type": "primary",
    "osm_lanes": 4.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": 2.803785595934659,
    "osm_nearest_distance": 2.803785595934659,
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
    "source_url": "https://sitg.ge.ch/donnees/otc-comptage-trafic",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": "id_not_stable_across_years"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      6.11691659142554,
      46.217008753455
    ]
  }
}
```
