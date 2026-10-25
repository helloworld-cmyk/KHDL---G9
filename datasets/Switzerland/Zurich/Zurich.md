# Dữ liệu giao thông Zurich

**Nguồn dữ liệu gốc:**

- [Stadt Zürich — Verkehrszählung motorisierter Individualverkehr, Stundenwerte](https://data.stadt-zuerich.ch/dataset/sid_dav_verkehrszaehlung_miv_od2031)

## 1. Trường đầu vào

- [traffic_all_years.parquet](raw/traffic_all_years.parquet), được chọn qua [active_input.json](raw/active_input.json): số xe theo giờ của mọi năm
- `raw/traffic_hourly_2024.csv`: bản CSV riêng năm 2024, cùng trường; không dùng, không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md)

| Trường | Ý nghĩa |
|---|---|
| `MSID`, `MSName` | Mã và tên trạm đo (mỗi trạm đo một hướng) |
| `ZSID`, `ZSName` | Mã và tên điểm đếm |
| `Achse`, `HNr`, `Hoehe` | Trục đường, số nhà, vị trí |
| `EKoord`, `NKoord` | Tọa độ LV95 (EPSG:2056) |
| `Richtung` | Hướng đo |
| `Knummer`, `Kname` | Mã và tên nút giao gần nhất |
| `AnzDetektoren`, `D1ID`…`D4ID` | Số và mã detector |
| `MessungDatZeit` | Thời điểm bắt đầu giờ đo |
| `LieferDat` | Ngày giao số liệu |
| `AnzFahrzeuge`, `AnzFahrzeugeStatus` | Số xe trong giờ và trạng thái (`Gemessen` đo thực, hoặc ước tính) |

## 2. Quy trình xử lý

Theo [zurich.ipynb](zurich.ipynb):

1. **Đọc dữ liệu.** Đọc file Parquet mà `raw/active_input.json` chỉ định, chỉ lấy `MSID`, `ZSName`, `EKoord`, `NKoord`, `Richtung`, `MessungDatZeit`, `AnzFahrzeuge`, và kiểm tra SHA-256 với `.metadata.json` đi kèm. Bật `DOWNLOAD` để tải lại bản mọi năm qua catalog.

2. **Thời gian địa phương.** Đổi `MessungDatZeit` sang giờ Europe/Zurich rồi bỏ múi giờ; `year` lấy theo giờ địa phương. Chỉ xử lý các năm có trong 2015–2025.

3. **Tính AADT, AAWT từ số liệu giờ.** Với mỗi năm, lấy trung bình các dòng trùng cùng trạm, giờ, hướng, rồi `hourly_to_aadt` theo `MSID`: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

4. **Vị trí theo năm.** Lấy một dòng cho mỗi `MSID` trong năm, tạo điểm từ `EKoord`, `NKoord` (EPSG:2056) rồi đổi sang EPSG:4326; nối với số liệu năm theo trạm và năm. `ZSName` → `raw_name`, `Richtung` → `raw_direction`, `raw_oneway=True`, `station_id` là `MSID`.

5. **Ghép OSM.** Lấy một dòng cho mỗi vị trí, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo hình học (`inner`).

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Zurich_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm đo `MSID` |
| `year` | Năm |
| `AADT` | Trung bình lưu lượng ngày một hướng trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu hợp lệ |
| `raw_name` | Tên điểm đếm `ZSName` |
| `raw_oneway` | `True`: trạm đo một hướng |
| `raw_direction` | Hướng `Richtung` |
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
| `geometry` | Điểm trạm, nằm ngoài properties |

`s85`, `savg`, `raw_lanes`, `raw_techno`, `quality_flags` có trong schema chung nhưng luôn trống ở Zurich.

## 4. Một bản ghi mẫu

[Zurich_AADT_AAWT_2025.geojson](treated/Zurich_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "Z008M002",
    "year": 2025,
    "AADT": 5739.289041095891,
    "AAWT": 6231.521072796935,
    "AADT_aashto": 5745.652083333333,
    "s85": null,
    "savg": null,
    "raw_name": "Limmattalstrasse (Frankentalerstrasse)",
    "raw_oneway": true,
    "raw_direction": "einwärts",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "708073572",
    "osm_name": "Limmattalstrasse",
    "osm_type": "secondary",
    "osm_lanes": 3.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": 6.997052574246609,
    "osm_nearest_distance": 6.997052574246609,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 365,
    "n_expected_days": 365,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://data.stadt-zuerich.ch/dataset/sid_dav_verkehrszaehlung_miv_od2031",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      8.47907477755583,
      47.40506052654081
    ]
  }
}
```
