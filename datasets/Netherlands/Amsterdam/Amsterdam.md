# Dữ liệu giao thông Amsterdam

**Nguồn dữ liệu gốc:**

- [Gemeente Amsterdam — Verkeersprognoses](https://maps.amsterdam.nl/open_geodata/?k=253)

## 1. Trường đầu vào

- [traffic_model_latest.geojson](raw/traffic_model_latest.geojson), được chọn qua [active_input.json](raw/active_input.json)

| Trường | Ý nghĩa |
|---|---|
| `LABEL`, `linknr` | Nhãn và mã link của mô hình |
| `modeljaar` | Năm mô hình: 2019 là năm gốc, 2025–2050 là năm dự báo |
| `naam` | Tên đường |
| `etmaal` | Tổng lưu lượng mô hình trong ngày |
| `daglv`, `avondlv`, `nachtlv` | Xe nhẹ ban ngày, buổi tối, ban đêm |
| `dagmv`, `avondmv`, `nachtmv` | Xe hạng trung theo ba khung thời gian |
| `dagzv`, `avondzv`, `nachtzv` | Xe hạng nặng theo ba khung thời gian |
| `dagmr`, `avondmr`, `nachtmr` | Mô tô theo ba khung thời gian |
| `geometry` | Đoạn link của mô hình |

Đây là số liệu mô hình giao thông theo link, không phải số đếm.

## 2. Quy trình xử lý

Theo [amsterdam.ipynb](amsterdam.ipynb):

1. **Đọc dữ liệu.** Đọc file GeoJSON mà `raw/active_input.json` chỉ định và kiểm tra SHA-256 với file `.metadata.json` đi kèm. Bật `DOWNLOAD` để tải lại từ maps.amsterdam.nl.

2. **Chuẩn hóa cột.** Đặt lại tên các cột sang tiếng Anh; `etmaal` → `AADT`, `naam` → `raw_name`, `linknr` → `station_id`, `modeljaar` → `year`. Tổng ngày `etmaal` không bằng tổng các cột thành phần, nên chỉ dùng `etmaal`.

3. **Chọn năm.** Chỉ giữ năm gốc 2019 và năm mô hình 2025.

4. **Ghép OSM.** Lấy một dòng cho mỗi hình học, gọi `lines_matching`: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Nối kết quả về hai năm theo hình học (`inner`).

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Amsterdam_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã link `linknr` |
| `year` | Năm mô hình (2019 hoặc 2025) |
| `AADT` | Tổng lưu lượng mô hình trong ngày `etmaal`, lượt xe/ngày |
| `raw_name` | Tên đường `naam` |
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
| `geometry` | Đoạn link của mô hình, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Amsterdam.

`AADT` ở Amsterdam là giá trị mô hình (`metric_type = AADT_modelled`, `data_kind = modelled`), không phải số đếm; năm 2025 là năm dự báo của mô hình.

## 4. Một bản ghi mẫu

[Amsterdam_AADT_2025.geojson](treated/Amsterdam_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "20525",
    "year": 2025,
    "AADT": 4375.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Beethovenstraat",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "326103960",
    "osm_name": "Beethovenstraat",
    "osm_type": "secondary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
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
    "source_url": "https://maps.amsterdam.nl/open_geodata/?k=253",
    "data_kind": "modelled",
    "metric_type": "AADT_modelled",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        4.877,
        52.341774
      ],
      [
        4.8767699,
        52.343923
      ]
    ]
  }
}
```
