# Dữ liệu giao thông Luxembourg

**Nguồn dữ liệu gốc:**

- [Administration des ponts et chaussées — Comptage trafic](https://data.public.lu/fr/datasets/pch-comptage-trafic/)

## 1. Trường đầu vào

- `raw/donneestrafic-YYYY.xlsx` cho 2016–2025: tổng lưu lượng ngày theo trạm, hướng và nhóm xe; không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md). File 2019 có thêm cột `Unnamed: 36`, `Unnamed: 37` vì dấu phẩy thập phân tách tọa độ; file 2021 đổi tên `SENS` thành `DIRECTION_1` (không dùng)
- [annual_sources.json](raw/annual_sources.json): danh sách file năm, URL và SHA-256
- [fua_boundary.geojson](raw/fua_boundary.geojson): ranh giới vùng đô thị chức năng (FUA, GHSL) của Luxembourg

| Trường | Ý nghĩa |
|---|---|
| `POSTE_ID` | Mã trạm đếm |
| `DATECOM` | Ngày đếm |
| `DIRECTION` | Hướng: 1, 2 là từng chiều, 3 là tổng hai chiều |
| `VEHICULE` | Nhóm xe: `U` tất cả xe, `C` xe tải |
| `SUM_TRAF` | Tổng lưu lượng trong ngày |
| `COORD_X`, `COORD_Y` | Tọa độ trạm, LUREF (EPSG:2169) |
| `ROUTE` | Tên/số hiệu đường |
| `eFUA_name`, `geometry` | Tên và ranh giới FUA trong `fua_boundary.geojson` |

## 2. Quy trình xử lý

Theo [luxembourg.ipynb](luxembourg.ipynb):

1. **Đọc dữ liệu.** Đọc các file năm trong 2015–2025 có trong `annual_sources.json`, kiểm tra SHA-256 của từng file. Bật `DOWNLOAD` để tải lại file năm và ranh giới FUA. Lấy đa giác FUA có `eFUA_name == 'Luxembourg'`.

2. **Tính AADT, AAWT từ số liệu ngày.** Với mỗi năm, chỉ giữ ngày thuộc năm đó và dòng `DIRECTION == 3` (tổng hai chiều). `daily_to_aadt` trên `SUM_TRAF`: `AADT` là trung bình mọi ngày có số liệu, `AAWT` là trung bình các ngày thứ Hai–Sáu có số liệu (không loại ngày lễ); làm riêng cho `VEHICULE == 'U'` và `VEHICULE == 'C'` (`TR_AADT`, `TR_AAWT`). `SUM_TRAF` âm (ngày đổi giờ: 3 dòng năm 2021, 6 dòng năm 2022) coi là thiếu. `daily_coverage` trên số liệu ngày của tất cả xe tính `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

3. **Vị trí trạm.** Năm 2019 lấy `Unnamed: 36` làm `COORD_Y` khi cột này có giá trị (phần nguyên của tọa độ, sai số dưới 1,5 m). Lấy `POSTE_ID`, `COORD_X`, `COORD_Y`, `ROUTE` không trùng; trạm có nhiều vị trí trong một năm bị bỏ ở năm đó (trạm 474 năm 2021: mọi dòng lặp lại ở hai vị trí cách nhau 383 m). Tạo điểm trong EPSG:2169, đổi sang EPSG:4326, nối với số liệu năm (`left`) rồi cắt theo ranh giới FUA.

4. **Chuẩn hóa cột.** `raw_oneway=False` vì đã lấy tổng hai chiều; `ROUTE` → `raw_name`; `station_id` là `POSTE_ID`. Năm 2025 nhận cờ `network_change`.

5. **Ghép OSM.** Lấy một dòng cho mỗi vị trí, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo hình học (`inner`).

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Luxembourg_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm `POSTE_ID` |
| `year` | Năm |
| `AADT` | Trung bình lưu lượng ngày hai chiều trên mọi ngày có số liệu, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu |
| `TR_AADT` | Như `AADT`, cho xe tải |
| `TR_AAWT` | Như `AAWT`, cho xe tải |
| `raw_name` | Tên/số hiệu đường `ROUTE` |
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
| `AADT_aashto` | AADT theo AASHTO: trung bình từng ô tháng × thứ, rồi 7 thứ, rồi 12 tháng; thiếu nếu không đủ 84 ô, lượt xe/ngày |
| `n_valid_days` | Số ngày hợp lệ dùng để tính |
| `n_expected_days` | Số ngày của năm |
| `months_covered` | Số tháng có ít nhất một ngày hợp lệ |
| `dow_month_cells` | Số ô tháng × thứ trong tuần có ngày hợp lệ, tối đa 84 |
| `coverage_known` | `True`: biết số ngày đo |
| `derivation_class` | `computed_from_daily` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `quality_flags` | Cờ chất lượng: `network_change` |
| `geometry` | Điểm trạm, nằm ngoài properties |

`s85`, `savg`, `raw_direction`, `raw_lanes`, `raw_techno` có trong schema chung nhưng luôn trống ở Luxembourg.

`network_change`: bản 2025 của nguồn không còn nhóm máy đếm PC, nên tập trạm năm 2025 khác các năm trước.

Số trạm trong vùng FUA: khoảng 110 mỗi năm 2016–2020, khoảng 180 từ 2021. Có 28 lần một trạm đổi tọa độ quá 18 m giữa hai năm, phần lớn giữa 2018 và 2019; lưu lượng vẫn liên tục (tỷ số với năm trước 0,83–1,47). Lớp 2 gắn cờ `station_moved` cho các trạm này.

## 4. Một bản ghi mẫu

[Luxembourg_AADT_AAWT_2025.geojson](treated/Luxembourg_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "502",
    "year": 2025,
    "AADT": 895.3529411764706,
    "AAWT": 966.913725490196,
    "TR_AADT": 76.9187675070028,
    "TR_AAWT": 87.6078431372549,
    "AADT_aashto": 895.5253968253968,
    "s85": null,
    "savg": null,
    "raw_name": "CR123",
    "raw_oneway": false,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "157601570",
    "osm_name": "Route de Hunsdorf",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": 2.3823752312760367,
    "osm_nearest_distance": 2.3823752312760367,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-26",
    "n_valid_days": 357,
    "n_expected_days": 365,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_daily",
    "network_scope": "unverified",
    "source_url": "https://data.public.lu/fr/datasets/pch-comptage-trafic/",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": "network_change"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      6.119687502353482,
      49.7185716930161
    ]
  }
}
```
