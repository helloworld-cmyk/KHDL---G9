# Dữ liệu giao thông Glasgow

**Nguồn dữ liệu gốc:**

- [Department for Transport — Road traffic statistics, downloads](https://roadtraffic.dft.gov.uk/downloads)

## 1. Trường đầu vào

- `datasets/_shared/dft/raw/dft_traffic_counts_aadf.zip`: AADF của mọi điểm đếm ở Anh, Scotland và Wales; sáu thành phố Anh dùng chung file này
- [dft_aadf.csv](raw/dft_aadf.csv): bản trích của Glasgow, giữ để tra cứu; notebook không đọc

| Trường | Ý nghĩa |
|---|---|
| `count_point_id` | Mã điểm đếm |
| `year` | Năm |
| `region_id`, `region_name`, `region_ons_code` | Vùng |
| `local_authority_id`, `local_authority_name`, `local_authority_code` | Chính quyền địa phương |
| `road_name`, `road_category`, `road_type` | Tên/số hiệu đường, hạng và loại đường |
| `start_junction_road_name`, `end_junction_road_name` | Đường tại nút đầu và nút cuối của đoạn |
| `easting`, `northing`, `latitude`, `longitude` | Tọa độ British National Grid và WGS84 |
| `link_length_km`, `link_length_miles` | Chiều dài đoạn |
| `estimation_method`, `estimation_method_detailed` | Cách có số liệu: đếm (`Counted`) hay ước tính (`Estimated`), và mô tả chi tiết |
| `pedal_cycles`, `two_wheeled_motor_vehicles`, `cars_and_taxis`, `buses_and_coaches`, `LGVs` | AADF theo nhóm xe |
| `HGVs_*`, `all_HGVs` | AADF xe tải nặng theo số trục và tổng |
| `all_motor_vehicles` | AADF tất cả xe cơ giới |

AADF (annual average daily flow) là lưu lượng trung bình ngày năm, hai chiều, trên đoạn giữa hai nút. Với đoạn chỉ đếm tay một ngày, DfT nhân hệ số để ra trung bình năm; với năm không đếm, DfT ước tính từ năm trước hoặc từ đoạn lân cận.

## 2. Quy trình xử lý

Theo [glasgow.ipynb](glasgow.ipynb):

1. **Đọc dữ liệu.** Đọc `dft_traffic_counts_aadf.csv` trong file ZIP dùng chung, kiểm tra SHA-256 với `.metadata.json` đi kèm. Bật `DOWNLOAD` để tải lại từ DfT.

2. **Chọn Glasgow.** Giữ các dòng có `local_authority_name == 'Glasgow City'` (chính quyền địa phương (local authority)).
   Sửa tọa độ sai của nguồn: điểm `82039` năm 2021–2023 và `82040` năm 2021 bị lệch khỏi đường so với các năm khác, được đặt lại về vị trí đúng và nhận cờ `coordinate_corrected` (DfT đã tự sửa `82039` từ 2024).

3. **Chuẩn hóa cột.** Đổi `all_motor_vehicles` → `AADT`, `all_HGVs` → `TR_AADT`, `two_wheeled_motor_vehicles` → `2W_AADT`, `road_name` → `raw_name`, `estimation_method_detailed` → `raw_techno`. Tạo điểm từ `longitude`, `latitude`. `raw_direction` = `start_junction_road_name` + `-->` + `end_junction_road_name`; `raw_oneway=False` vì AADF tính cả hai chiều; `station_id` là `count_point_id`.

4. **Loại số liệu theo cách ước tính.** `apply_derivation_map` tra `raw_techno` trong `assets/derivation_map.csv` để gán `data_kind` và cờ chất lượng cho từng dòng (bảng ở mục 3); dừng nếu gặp giá trị chưa có trong bảng.

5. **Ghép OSM.** Lấy một dòng cho mỗi `count_point_id`, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. `maxspeed` không ghi đơn vị được hiểu là mph và đổi sang km/h. Nối kết quả về mọi năm theo `count_point_id` (`inner`), giữ các năm 2015–2025.

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** `finalize_treated` điền các cột cấp thành phố còn trống từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Glasgow_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đếm `count_point_id` |
| `year` | Năm |
| `AADT` | AADF tất cả xe cơ giới, hai chiều, lượt xe/ngày |
| `TR_AADT` | AADF xe tải nặng (`all_HGVs`), lượt xe/ngày |
| `2W_AADT` | AADF xe hai bánh có động cơ, lượt xe/ngày |
| `raw_name` | Tên/số hiệu đường `road_name` |
| `raw_oneway` | `False`: AADF tính cả hai chiều |
| `raw_direction` | Nút đầu --> nút cuối của đoạn; thiếu khi nguồn không ghi tên nút |
| `raw_techno` | Cách có số liệu `estimation_method_detailed` |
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
| `network_scope` | `dft_count_points` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed`, `provider_estimated` |
| `metric_type` | `AADT` |
| `quality_flags` | Cờ chất lượng: `carried_forward`, `coordinate_corrected`, `derived_from_neighbour`, `single_day_count_expanded` |
| `geometry` | Điểm đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_lanes`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` có trong schema chung nhưng luôn trống ở Glasgow.

| `raw_techno` | `data_kind` | Cờ |
|---|---|---|
| `Automatic counter` | `observed` | |
| `Manual count` | `observed` | `single_day_count_expanded`: đếm tay một ngày rồi nhân hệ số lên trung bình năm |
| `Estimated using AADF from previous year on this link` | `provider_estimated` | `carried_forward`: lấy AADF năm trước của đoạn |
| `Estimated from nearby links` | `provider_estimated` | `derived_from_neighbour`: suy từ đoạn lân cận |
| `Dependent on a neighbouring counted link` | `provider_estimated` | `derived_from_neighbour` |
| `Dependent on an automatic counter on a neighbouring link` | `provider_estimated` | `derived_from_neighbour` |

Phần lớn các năm của một điểm đếm là giá trị ước tính, không phải đếm thực. `coordinate_corrected`: tọa độ nguồn đã được sửa tay (bước 2).

## 4. Một bản ghi mẫu

[Glasgow_AADT_2025.geojson](treated/Glasgow_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "10820",
    "year": 2025,
    "AADT": 5528.0,
    "TR_AADT": 76.0,
    "2W_AADT": 11.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "A8",
    "raw_oneway": false,
    "raw_direction": "A730-->A814",
    "raw_lanes": null,
    "raw_techno": "Estimated using AADF from previous year on this link",
    "osmid": "4521172",
    "osm_name": "Victoria Bridge",
    "osm_type": "primary",
    "osm_lanes": 2.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 32.1868,
    "osm_distance": 8.846760739745891,
    "osm_nearest_distance": 8.846760739745891,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-24",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_annual",
    "network_scope": "dft_count_points",
    "source_url": "https://roadtraffic.dft.gov.uk/downloads",
    "data_kind": "provider_estimated",
    "metric_type": "AADT",
    "quality_flags": "carried_forward"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -4.250806835,
      55.85397
    ]
  }
}
```
