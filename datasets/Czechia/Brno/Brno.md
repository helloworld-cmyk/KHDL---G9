# Dữ liệu giao thông Brno

**Nguồn dữ liệu gốc:**

- [Brno Datahub — Vehicle traffic intensity](https://datahub.brno.cz/datasets/612362a83ce446ae8d1223959c2e865c_0/)

## 1. Trường đầu vào

- [intenzita_dopravy_pentlogramy_-4058102402693470083.geojson](raw/intenzita_dopravy_pentlogramy_-4058102402693470083.geojson)

| Trường | Ý nghĩa |
|---|---|
| `id`, `ObjectId`, `GlobalID` | Các mã định danh đoạn đường/bản ghi |
| `car_YYYY` | Lưu lượng xe cơ giới năm 2010–2023, nghìn lượt xe/24 giờ |
| `truc_YYYY` | Tỷ lệ xe tải và xe buýt của năm tương ứng, % |
| `datum_exportu` | Ngày xuất dữ liệu |
| `geometry` | Hình học đoạn đường LineString |

## 2. Quy trình xử lý

Theo [brno.ipynb](brno.ipynb):

1. **Đọc dữ liệu đoạn đường.** Đọc GeoJSON chứa hình học `LineString`, các cột `car_YYYY` và `truc_YYYY`. Mỗi đoạn đã có sẵn chỉ số lưu lượng của nhiều năm trong một dòng.

2. **Chọn khoảng năm.** Bỏ các cặp cột `car_YYYY`, `truc_YYYY` của 2010–2014.

3. **Chuyển đơn vị.** Nhân các cột có tên chứa `car` với 1.000, đổi nghìn lượt xe/24 giờ thành lượt xe/24 giờ. Giữ nguyên `truc_YYYY` vì đây là tỷ lệ xe tải và xe buýt, đơn vị %.

4. **Ghép OSM.** Gọi `lines_matching` một lần trên toàn bộ bảng trước khi chia năm: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Giữ hình học nguồn; các năm dùng chung kết quả ghép.

5. **Tạo bảng từng năm.** Với mỗi năm 2015–2025 có cột `car_YYYY`, chọn `car_YYYY`, `truc_YYYY`, `id`, hình học và các cột OSM, đổi hai chỉ số thành `AADT`, `TR_pct_AADT`. Không tính lại trung bình năm từ số đếm ngày.

6. **Kiểm tra.** Gọi `validate_dataset` riêng cho từng bảng năm: bỏ dòng thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`. Không yêu cầu ghép được OSM và không kiểm tra ngưỡng riêng cho tỷ lệ xe tải/xe buýt.

7. **Xuất.** Gộp các năm, gán `station_id` từ `id`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Brno_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã đoạn `id` của nguồn |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe tải và xe buýt, % |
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
| `metric_type` | `AADT` |
| `geometry` | Đoạn đường của nguồn, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_name`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Brno.

## 4. Một bản ghi mẫu

[Brno_AADT_2023.geojson](treated/Brno_AADT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "1",
    "year": 2023,
    "AADT": 11000.0,
    "TR_pct_AADT": 7.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": null,
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "10416853",
    "osm_name": "Kounicova",
    "osm_type": "tertiary",
    "osm_lanes": 3.0,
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
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://datahub.brno.cz/datasets/612362a83ce446ae8d1223959c2e865c_0/",
    "data_kind": "observed",
    "metric_type": "AADT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        16.5960166,
        49.20685
      ],
      [
        16.5973041,
        49.2056011
      ]
    ]
  }
}
```
