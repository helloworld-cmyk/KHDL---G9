# Dữ liệu giao thông Grenoble

**Nguồn dữ liệu gốc:**

- [Grenoble — Résultats de l'observatoire des comptages de mobilité](https://grenoble-backoffice.data4citizen.com/dataset/resultats_de_l_observatoire_des_comptages_de_mobilite)

## 1. Trường đầu vào

- [c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv](raw/c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv)

| Trường | Ý nghĩa |
|---|---|
| `_id`, `id`, `ogc_fid`, `uid_filaire`, `fid`, `boucle` | Các mã định danh và mã vòng đếm |
| `emplacement`, `orientation`, `type` | Tên vị trí, hướng, cấu hình làn/hướng |
| `fiabilite`, `orien_etiq`, `commentaire` | Độ tin cậy, nhãn hướng, ghi chú |
| `tmja_2022_mois1 … tmja_2022_mois12` | Các chỉ số lưu lượng tháng năm 2022 |
| `tmja_2022_moistmja_2022` | Lưu lượng trung bình ngày năm 2022 (TMJA) |
| `x`, `y`, `geo_point_2d` | Tọa độ nguồn; `geo_point_2d` có dạng vĩ độ, kinh độ |

## 2. Quy trình xử lý

Theo [grenoble.ipynb](grenoble.ipynb):

1. **Đọc bảng đếm.** Đọc CSV năm 2022; kiểm tra các cấu hình `type`, thông tin vòng đếm `boucle` và mức độ tin cậy `fiabilite`.

2. **Suy số làn được đo.** Ánh xạ `type` thành `raw_lanes`: các cấu hình đơn như `simple droit`, `tourne a droite`, `tourne a gauche` nhận 1; cấu hình `double` nhận 2; `triple droit` nhận 3. Đây là ánh xạ từ cấu hình nguồn, không phải số làn lấy từ OSM.

3. **Lọc độ tin cậy.** Loại đúng nhãn `Inutilisable pour les comptages`. Giữ cả nhãn độ tin cậy tốt và `Inconnue`.

4. **Chọn chỉ số năm và tạo vị trí.** Dùng trực tiếp `tmja_2022_moistmja_2022` làm `AADT`, không tính lại từ 12 cột tháng. Đổi `emplacement` → `raw_name`, `orientation` → `raw_direction`, `id` → `station_id`; tách chuỗi `geo_point_2d` theo thứ tự vĩ độ, kinh độ để tạo Point EPSG:4326.

5. **Bỏ bản ghi không dùng được.** Loại dòng thiếu `AADT` hoặc hình học, sau đó loại `AADT == 0`. Không nhóm nhiều vòng đếm hoặc cộng các làn thành một đoạn đường.

6. **Ghép OSM và hướng.** Gọi `points_matching` cho từng điểm: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Gán `raw_oneway=True` cho mọi dòng, giữ nguyên nhãn hướng từ nguồn.

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** Gán `year = 2022`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Grenoble_AADT_2022.geojson`. `check_city` kiểm tra lại file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã vòng đếm `id` |
| `year` | Năm (2022) |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `raw_name` | Tên vị trí từ nguồn |
| `raw_oneway` | `True`: vòng đếm đo một chiều |
| `raw_direction` | Hướng `orientation` từ nguồn, độ |
| `raw_lanes` | Số làn được đo, suy từ `type` |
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
| `geometry` | Điểm vòng đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Grenoble.

## 4. Một bản ghi mẫu

[Grenoble_AADT_2022.geojson](treated/Grenoble_AADT_2022.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "324",
    "year": 2022,
    "AADT": 8327.569772998804,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Rue du 19 mars 1962",
    "raw_oneway": true,
    "raw_direction": "276",
    "raw_lanes": 2.0,
    "raw_techno": null,
    "osmid": "1189121579",
    "osm_name": "Rue du 19 Mars 1962",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 0.3924940413817391,
    "osm_nearest_distance": 0.3924940413817391,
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
    "source_url": "https://grenoble-backoffice.data4citizen.com/dataset/resultats_de_l_observatoire_des_comptages_de_mobilite",
    "data_kind": "observed",
    "metric_type": "AADT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      5.74588856156927,
      45.188278591693
    ]
  }
}
```
