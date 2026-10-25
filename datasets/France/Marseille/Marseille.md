# Dữ liệu giao thông Marseille

**Nguồn dữ liệu gốc:**

- [Aix-Marseille-Provence Métropole — Comptage routier, base routière métropole 2020](https://data.ampmetropole.fr/explore/dataset/comptage-routier-base-routiere-metropole-2020/information/)

## 1. Trường đầu vào

- [comptage-routier-base-routiere-metropole-2020.geojson](raw/comptage-routier-base-routiere-metropole-2020.geojson), không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md)
- [marseille_samples.geojson](raw/marseille_samples.geojson), phần Marseille do notebook tách ra

| Trường | Ý nghĩa |
|---|---|
| `axe`, `tmja_tv`, `tmja_vl`, `tmja_pl`, `tmja_2r` | Trục đường; lưu lượng trung bình ngày năm của tất cả xe, xe nhẹ, xe hạng nặng, xe hai bánh |
| `vitesse`, `nb_voies`, `sens`, `largeur` | Giá trị tốc độ nguồn, số làn, chiều đường, chiều rộng |
| `nomcomm`, `codeinsee` | Tên địa phương và mã INSEE; dùng lọc Marseille |
| `datemaj`, `source`, `source_int`, `specificites`, `type_rout` | Ngày cập nhật, nguồn số liệu và mô tả đường |
| `shape_length`, `geo_point_2d`, `geometry` | Chiều dài nguồn, tọa độ phụ trợ và hình học đoạn đường |

Đây là một nền đường mô hình: các đoạn không có số đếm nhận TMJA từ mô hình. Cột `source` cho biết số liệu đến từ mô hình ATMOSUD, từ đơn vị quản lý đường (`GESTIONNAIRE`) hay là giá trị khoán (`FORFAITAIRE`).

## 2. Quy trình xử lý

Theo [marseille.ipynb](marseille.ipynb):

1. **Lọc Marseille.** Đọc toàn bộ GeoJSON của vùng đô thị, giữ nguyên các đoạn có `codeinsee` là 13055 hoặc 13201–13216; nếu thiếu mã thì xét `nomcomm` bắt đầu bằng `Marseille`. Không cắt hình học. Ghi phần đã lọc ra `raw/marseille_samples.geojson` rồi đọc lại.

2. **Chuẩn hóa chỉ số.** Đổi `tmja_tv` → `AADT`, `tmja_pl` → `TR_AADT`, `tmja_2r` → `2W_AADT`, `vitesse` → `savg`. Không dùng `tmja_vl`.

3. **Bỏ giá trị mặc định.** Loại các đoạn có `AADT == 800`, giá trị gán sẵn lặp lại rất nhiều lần.

4. **Định hướng hình học.** Với `sens == 'Sens inverse'`, đảo thứ tự tọa độ để hình học đi theo chiều xe chạy.

5. **Ghép OSM.** Bỏ các đoạn không phải `LineString`, rồi gọi `lines_matching`: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường.

6. **Hướng và số làn.** Đổi `nb_voies` → `raw_lanes`; `raw_oneway=False` với `Double sens`, `True` với các giá trị khác của `sens`.

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** Gán `year = 2020`; nguồn không có mã trạm nên `station_id` để trống. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Marseille_AADT_2020.geojson`. `check_city` kiểm tra lại file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `year` | Năm của nền đường (2020) |
| `AADT` | Lưu lượng trung bình ngày năm (TMJA) của tất cả xe, lượt xe/ngày |
| `TR_AADT` | TMJA xe hạng nặng, lượt xe/ngày |
| `2W_AADT` | TMJA xe hai bánh, lượt xe/ngày |
| `savg` | Tốc độ `vitesse` từ nguồn, km/h |
| `raw_oneway` | `False` với đường hai chiều, `True` với đường một chiều |
| `raw_lanes` | Số làn `nb_voies` từ nguồn |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osm_download_date` | Ngày tải OSM |
| `coverage_known` | `False`: nguồn không cho biết số ngày đo |
| `derivation_class` | `provider_model` |
| `network_scope` | `model_network` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `modelled` |
| `metric_type` | `AADT_modelled` |
| `geometry` | Đoạn đường của nguồn theo chiều xe chạy, nằm ngoài properties |

`station_id`, `AADT_aashto`, `s85`, `raw_name`, `raw_direction`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Marseille.

`AADT` ở Marseille là giá trị của nền đường mô hình (`metric_type = AADT_modelled`, `data_kind = modelled`), không phải số đếm tại trạm.

## 4. Một bản ghi mẫu

[Marseille_AADT_2020.geojson](treated/Marseille_AADT_2020.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": null,
    "year": 2020,
    "AADT": 31800.0,
    "TR_AADT": 389.0,
    "2W_AADT": 1431.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": 50.0,
    "raw_name": null,
    "raw_oneway": true,
    "raw_direction": null,
    "raw_lanes": 0.0,
    "raw_techno": null,
    "osmid": "23411141",
    "osm_name": "Boulevard Baille",
    "osm_type": "secondary",
    "osm_lanes": 4.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_model",
    "network_scope": "model_network",
    "source_url": "https://data.ampmetropole.fr/explore/dataset/comptage-routier-base-routiere-metropole-2020/information/",
    "data_kind": "modelled",
    "metric_type": "AADT_modelled",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        5.39818200025223,
        43.289775999637
      ],
      [
        5.398807999682609,
        43.28994499974927
      ]
    ]
  }
}
```
