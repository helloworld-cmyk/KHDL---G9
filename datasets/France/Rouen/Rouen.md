# Dữ liệu giao thông Rouen

**Nguồn dữ liệu gốc:**

- [Métropole Rouen Normandie — Comptages et enquêtes sur le réseau routier](https://data.metropole-rouen-normandie.fr/explore/dataset/comptages-et-enquetes-sur-le-reseau-routier/information/)

## 1. Trường đầu vào

- [comptages-et-enquetes-sur-le-reseau-routier.geojson](raw/comptages-et-enquetes-sur-le-reseau-routier.geojson)

| Trường | Ý nghĩa |
|---|---|
| `id_sig`, `annee` | Mã bản ghi, năm đo |
| `type`, `type_details`, `gestionnaire` | Loại đợt đếm, mô tả chi tiết, đơn vị quản lý |
| `commune_insee`, `commune`, `voie_rue` | Mã hành chính, tên địa phương, tên đường |
| `nb_sens`, `orientation` | Số chiều được đo, hướng đo |
| `tv_tmja`, `tv_tmjo` | Lưu lượng trung bình ngày năm, trung bình ngày làm việc của tất cả xe |
| `pl_pct_tmja`, `pl_pct_tmjo` | Tỷ lệ xe hạng nặng trong hai chỉ số trên, % |
| `tv_tmja_pct_evo`, `tv_tmjo_pct_evo` | Phần trăm biến động lưu lượng |
| `tv_hpm`, `tv_hpm_h`, `tv_hps`, `tv_hps_h` | Lưu lượng và khung giờ cao điểm sáng/chiều |
| `uvp_tmja`, `uvp_tmjo`, `uvp_hpm`, `uvp_hpm_h`, `uvp_hps`, `uvp_hps_h` | Chỉ số quy đổi về đơn vị xe con và khung giờ đi kèm |
| `x_84`, `y_84`, `geometry` | Tọa độ và hình học điểm đo |

## 2. Quy trình xử lý

Theo [rouen.ipynb](rouen.ipynb):

1. **Đọc và bỏ cột không dùng.** Đọc GeoJSON; bỏ các cột biến động, giờ cao điểm, UVP và `x_84`, `y_84`.

2. **Chọn loại đếm.** Chỉ giữ `Comptage ponctuel en section` và `Comptage ponctuel directionnel sur carrefour`. Bỏ các loại không phải xe cơ giới và cả `Comptage permanent en section`, vì đếm cố định đôi khi chỉ đo một số làn mà không có khóa chung để cộng thành cả mặt cắt.

3. **Chuẩn hóa cột.** Đổi `tv_tmja` → `AADT`, `tv_tmjo` → `AAWT`, `pl_pct_tmja` → `TR_pct_AADT`, `pl_pct_tmjo` → `TR_pct_AAWT`, `voie_rue` → `raw_name`, `orientation` → `raw_direction`. Bỏ dòng thiếu `AADT` hoặc `AAWT`. `raw_oneway=False` khi `nb_sens` là `2 sens`, ngược lại `True`.

4. **Ghép OSM.** Gọi `points_matching` trên toàn bộ bảng (không có mã chung giữa các năm để gom vị trí): tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** `station_id` lấy từ `id_sig`, `annee` → `year`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Rouen_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã bản ghi `id_sig` |
| `year` | Năm đo |
| `AADT` | Lưu lượng trung bình ngày năm (TMJA), lượt xe/ngày |
| `AAWT` | Lưu lượng trung bình ngày làm việc (TMJO), lượt xe/ngày làm việc |
| `TR_pct_AADT` | Tỷ lệ xe hạng nặng trong TMJA, % |
| `TR_pct_AAWT` | Tỷ lệ xe hạng nặng trong TMJO, % |
| `raw_name` | Tên đường từ nguồn |
| `raw_oneway` | `False` khi đo hai chiều, `True` khi đo một chiều |
| `raw_direction` | Hướng `orientation` từ nguồn; nguồn ghi `x` khi đo hai chiều |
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
| `geometry` | Điểm đo, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Rouen.

## 4. Một bản ghi mẫu

[Rouen_AADT_AAWT_2025.geojson](treated/Rouen_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "CA_000002111_2",
    "year": 2025,
    "AADT": 383.0,
    "AAWT": 483.0,
    "TR_pct_AADT": 2.0,
    "TR_pct_AAWT": 2.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Rue du Docteur Cornet",
    "raw_oneway": true,
    "raw_direction": "Est-Ouest",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "32049892",
    "osm_name": "Rue du Docteur Cornet",
    "osm_type": "residential",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
    "osm_distance": 0.6833021728501862,
    "osm_nearest_distance": 0.6833021728501862,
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
    "source_url": "https://data.metropole-rouen-normandie.fr/explore/dataset/comptages-et-enquetes-sur-le-reseau-routier/information/",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      1.07594,
      49.4134
    ]
  }
}
```
