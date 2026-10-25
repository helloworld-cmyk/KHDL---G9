# Dữ liệu giao thông Toulouse

**Nguồn dữ liệu gốc:**

- [Toulouse Métropole — Comptages en section tous véhicules](https://data.toulouse-metropole.fr/explore/dataset/comptages-en-section-tous-vehicules/information/)

## 1. Trường đầu vào

- [comptages-en-section-tous-vehicules.geojson](raw/comptages-en-section-tous-vehicules.geojson)

| Trường | Ý nghĩa |
|---|---|
| `street`, `motdir`, `section` | Tên đường, nhãn đường theo nguồn, mô tả đoạn đo |
| `id_seg_ges`, `codsti` | Các mã định danh đường/đoạn theo nguồn |
| `commune`, `code_insee`, `pole` | Tên địa phương, mã INSEE, khu vực quản lý |
| `date`, `an`, `date_maj_tab` | Ngày đo, năm dữ liệu, ngày cập nhật bảng |
| `sens_comptage`, `voie_en_sensunique` | Hướng đếm, thông tin đường một chiều của nguồn |
| `type` | Loại đếm: `TV` cho tất cả phương tiện, `VELO` cho xe đạp |
| `tmjo_tv` | Lưu lượng tất cả xe trung bình ngày làm việc |
| `nb_veh_jour_charge`, `jour_plus_charge` | Số xe và ngày có lưu lượng lớn nhất trong đợt đo |
| `hpm`, `h_matin`, `hps`, `h_soir` | Lưu lượng và giờ cao điểm sáng/chiều |
| `comptage_pl`, `tmjo_pl` | Thông tin có đếm xe hạng nặng và lưu lượng trung bình ngày làm việc tương ứng |
| `nb_pl_jour_charge`, `jour_plus_charge_pl` | Số xe hạng nặng và ngày có lưu lượng xe hạng nặng lớn nhất |
| `limitation_vitesse`, `v85` | Giới hạn tốc độ nguồn và vận tốc phân vị 85, km/h |
| `observations` | Ghi chú về phép đếm; dùng làm điều kiện lọc |
| `geo_point_2d`, `geometry` | Tọa độ phụ trợ và hình học đoạn đường LineString |

## 2. Quy trình xử lý

Theo [toulouse.ipynb](toulouse.ipynb):

1. **Đọc và chọn loại đếm.** Đọc GeoJSON; chỉ giữ `type == 'TV'`, bỏ đếm xe đạp.

2. **Bỏ phép đếm bị nhiễu.** Loại mọi dòng có ghi chú `observations` (công trường, sự cố…), chỉ giữ dòng không có ghi chú.

3. **Chuẩn hóa cột.** Đổi `tmjo_tv` → `AAWT`, `tmjo_pl` → `TR_AAWT`, `v85` → `s85`, `street` → `raw_name`, `sens_comptage` → `raw_direction`. `raw_oneway=True` cho mọi dòng, trừ `LES DEUX SENS` nhận `False` và `raw_direction` để thiếu.

4. **Ghép OSM.** Gọi `lines_matching` trên toàn bộ bảng: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường.

5. **Kiểm tra.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ thiếu lưu lượng hoặc hình học, giữ `2 <= AAWT <= 200000`.

6. **Xuất.** `station_id` lấy từ `id_seg_ges`; bỏ dòng thiếu `an`, đổi `an` → `year`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Toulouse_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã đoạn `id_seg_ges` |
| `year` | Năm dữ liệu |
| `AAWT` | Lưu lượng trung bình ngày làm việc (TMJO), lượt xe/ngày làm việc |
| `TR_AAWT` | TMJO xe hạng nặng, lượt xe/ngày làm việc |
| `s85` | V85, km/h |
| `raw_name` | Tên đường từ nguồn |
| `raw_oneway` | `True` khi đếm một chiều, `False` với `LES DEUX SENS` |
| `raw_direction` | Hướng đếm `sens_comptage`; thiếu khi đếm hai chiều |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osm_download_date` | Ngày tải OSM |
| `coverage_known` | `False`: nguồn không cho biết số ngày đo |
| `derivation_class` | `provider_annual` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AAWT` |
| `geometry` | Đoạn đo của nguồn, nằm ngoài properties |

`AADT_aashto`, `savg`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Toulouse.

Vị trí đếm đổi giữa các năm, nên một `station_id` thường không có số liệu liên tục.

## 4. Một bản ghi mẫu

[Toulouse_AAWT_2023.geojson](treated/Toulouse_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "26919",
    "year": 2023,
    "AAWT": 5700.0,
    "TR_AAWT": 175.0,
    "AADT_aashto": null,
    "s85": 56.0,
    "savg": null,
    "raw_name": "AV JEAN JAURES",
    "raw_oneway": true,
    "raw_direction": "VERS CHE DU TOUCH",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "1232837306",
    "osm_name": "Avenue Jean Jaurès",
    "osm_type": "primary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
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
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://data.toulouse-metropole.fr/explore/dataset/comptages-en-section-tous-vehicules/information/",
    "data_kind": "observed",
    "metric_type": "AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        1.3637821046259,
        43.5894741844691
      ],
      [
        1.366374877788969,
        43.589976675467966
      ]
    ]
  }
}
```
