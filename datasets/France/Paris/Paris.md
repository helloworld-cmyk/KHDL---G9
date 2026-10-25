# Dữ liệu giao thông Paris

**Nguồn dữ liệu gốc:**

- [Paris Data — Comptages routiers permanents, historique](https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents-historique/)

## 1. Trường đầu vào

- [opendata_txt_2023](raw/opendata_txt_2023): 68 file đếm theo tuần của 2023, phần lớn không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md)
- [referentiel-comptages-routiers.geojson](raw/referentiel-comptages-routiers.geojson)

| Trường | Ý nghĩa |
|---|---|
| `iu_ac`, `t_1h`, `q` | Mã đoạn đo, thời điểm theo giờ, số xe trong giờ; ba trường được đọc từ file đếm |
| `k`, `etat_trafic`, `etat_barre` | Các trường khác của file giờ; không đọc |
| `iu_ac`, `libelle`, `date_debut`, `date_fin` | Mã đoạn, tên đoạn, thời gian hiệu lực trong bảng tham chiếu |
| `iu_nd_amont`, `libelle_nd_amont`, `iu_nd_aval`, `libelle_nd_aval` | Mã và tên nút đầu/cuối đoạn |
| `geo_point_2d`, `geometry` | Tọa độ phụ trợ và hình học đoạn đo |

## 2. Quy trình xử lý

Theo [paris.ipynb](paris.ipynb):

1. **Đọc số đếm giờ.** Đọc từng file trong `raw/opendata_txt_2023/` (dấu `;`, chỉ ba cột `iu_ac`, `t_1h`, `q`), bỏ dòng thiếu `q` rồi nối lại. Đổi `t_1h` → `time`, chỉ giữ các giờ của năm 2023 (file tuần có thể vượt qua đầu/cuối năm), bỏ dòng trùng hoàn toàn.

2. **Đọc bảng tham chiếu.** Đọc `referentiel-comptages-routiers.geojson`; `raw_direction` = `libelle_nd_amont` + ` --> ` + `libelle_nd_aval`, `raw_oneway=True` cho mọi đoạn vì mỗi đoạn đo một chiều.

3. **Tính AADT, AAWT từ số liệu giờ.** `hourly_to_aadt` trên `q`: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

4. **Ghép OSM.** Chỉ giữ các đoạn tham chiếu có số đo, đổi sang EPSG:4326 và gọi `lines_matching`: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Đoạn xuất hiện nhiều lần chỉ giữ dòng đầu.

5. **Nối số liệu với đoạn.** Nối `inner` theo `iu_ac`, lấy `libelle` → `raw_name`, hướng, hình học và các cột OSM.

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** Đổi `iu_ac` → `station_id`, gán `year = 2023`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Paris_AADT_AAWT_2023.geojson`. `check_city` kiểm tra lại file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã đoạn đo `iu_ac` |
| `year` | Năm (2023) |
| `AADT` | Trung bình lưu lượng ngày trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Trung bình lưu lượng ngày trên các ngày thứ Hai–Sáu hợp lệ, lượt xe/ngày |
| `raw_name` | Tên đoạn `libelle` |
| `raw_oneway` | `True`: đoạn đo một chiều |
| `raw_direction` | Nút đầu --> nút cuối của đoạn |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osm_download_date` | Ngày tải OSM |
| `AADT_aashto` | AADT theo AASHTO: trung bình từng ô tháng × thứ, rồi 7 thứ, rồi 12 tháng; thiếu nếu không đủ 84 ô, lượt xe/ngày |
| `n_valid_days` | Số ngày hợp lệ dùng để tính |
| `n_expected_days` | Số ngày của năm |
| `months_covered` | Số tháng có ít nhất một ngày hợp lệ |
| `dow_month_cells` | Số ô tháng × thứ trong tuần có ngày hợp lệ, tối đa 84 |
| `coverage_known` | `True`: biết số ngày đo |
| `derivation_class` | `computed_from_hourly` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `geometry` | Đoạn đo của bảng tham chiếu, nằm ngoài properties |

`s85`, `savg`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `quality_flags` có trong schema chung nhưng luôn trống ở Paris.

## 4. Một bản ghi mẫu

[Paris_AADT_AAWT_2023.geojson](treated/Paris_AADT_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "742",
    "year": 2023,
    "AADT": 4505.141551246537,
    "AAWT": 4710.032945736434,
    "AADT_aashto": 4512.248313492063,
    "s85": null,
    "savg": null,
    "raw_name": "Bd_Brune",
    "raw_oneway": true,
    "raw_direction": "Pl_Pte_Chatillon --> Bd_Brune-Plantes",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "668249962",
    "osm_name": "Boulevard Brune",
    "osm_type": "primary",
    "osm_lanes": 2.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 361,
    "n_expected_days": 365,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents-historique/",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        2.319429967091,
        48.82470172917188
      ],
      [
        2.31843872244091,
        48.824919651671
      ]
    ]
  }
}
```
