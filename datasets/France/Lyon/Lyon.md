# Dữ liệu giao thông Lyon

**Nguồn dữ liệu gốc:**

- [Data Grand Lyon — Comptage CRITER Métropole de Lyon](https://data.grandlyon.com/portail/fr/jeux-de-donnees/comptage-criter-metropole-lyon/info)

## 1. Trường đầu vào

- [metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json](raw/metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json)

| Trường | Ý nghĩa |
|---|---|
| `id`, `gid`, `identifiantptm`, `identifiantcontroleur` | Mã bản ghi, điểm đo và bộ điều khiển |
| `anneereference`, `nom` | Năm tham chiếu, tên điểm đo |
| `positionnement`, `distancelignearret` | Thông tin bố trí, khoảng cách đến vạch dừng |
| `typepostemesure`, `typecapteur`, `nbvoies` | Loại điểm đo, cảm biến, số làn |
| `moyennejoursouvrable` | Lưu lượng trung bình ngày làm việc |
| `debithorairemax`, `horairedebitmax`, `estvalide` | Lưu lượng giờ lớn nhất, giờ tương ứng, trạng thái xác nhận |
| `geometry` | Vị trí cảm biến (mỗi làn một điểm) |

## 2. Quy trình xử lý

Theo [lyon.ipynb](lyon.ipynb):

1. **Đọc dữ liệu.** Đọc GeoJSON CRITER; bỏ dòng thiếu `anneereference`.

2. **Chọn loại đếm.** Chỉ giữ `typepostemesure == 'Comptage tous véhicules'`, bỏ các điểm đếm xe đạp. Mọi cảm biến còn lại là vòng từ.

3. **Cộng các làn.** Nguồn đếm theo làn. Nhóm theo `identifiantptm`, `anneereference`: cộng `moyennejoursouvrable` thành `AAWT`, lấy `nom` → `raw_name` và `nbvoies` → `raw_lanes` từ dòng đầu nhóm, vị trí là trung bình tọa độ các làn. Đổi `anneereference` → `year`.

4. **Ghép OSM.** Gọi `points_matching` trên bảng đã nhóm: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Điểm không ghép được (xa đường, phố đi bộ) vẫn giữ.

5. **Kiểm tra.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ thiếu lưu lượng hoặc hình học, giữ `2 <= AAWT <= 200000`.

6. **Xuất.** Đổi `identifiantptm` → `station_id`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Lyon_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đo `identifiantptm` |
| `year` | Năm tham chiếu |
| `AAWT` | Lưu lượng trung bình ngày làm việc, cộng các làn, lượt xe/ngày làm việc |
| `raw_name` | Tên điểm đo từ nguồn |
| `raw_lanes` | Số làn `nbvoies` từ nguồn |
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
| `metric_type` | `AAWT` |
| `geometry` | Trung bình vị trí các làn, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Lyon.

## 4. Một bản ghi mẫu

[Lyon_AAWT_2024.geojson](treated/Lyon_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "222",
    "year": 2024,
    "AAWT": 7792.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "222_Berthet_Gare_Guerin",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": 1.0,
    "raw_techno": null,
    "osmid": "148203826",
    "osm_name": "Rue Sergent Michel Berthet",
    "osm_type": "secondary",
    "osm_lanes": 3.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 30.0,
    "osm_distance": 3.0411216602347517,
    "osm_nearest_distance": 3.0411216602347517,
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
    "source_url": "https://data.grandlyon.com/portail/fr/jeux-de-donnees/comptage-criter-metropole-lyon/info",
    "data_kind": "observed",
    "metric_type": "AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      4.80541273,
      45.766481
    ]
  }
}
```
