# Dữ liệu giao thông Dublin

**Nguồn dữ liệu gốc:**

- [Smart Dublin — DCC SCATS detector volume, Jan–Jun 2023](https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jan-jun-2023)
- [Smart Dublin — DCC SCATS detector volume, Jul–Dec 2023](https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jul-dec-2023)

## 1. Trường đầu vào

- 12 file `raw/scats<month>2023.zip`, từ tháng 1 đến tháng 12/2023; mỗi ZIP chứa một CSV, ví dụ [scatsjanuary2023.zip](raw/scatsjanuary2023.zip) chứa `SCATSJanuary2023.csv`
- [dcc_traffic_signal_sites_20221130.geojson](raw/dcc_traffic_signal_sites_20221130.geojson): bảng vị trí

| Trường | Ý nghĩa |
|---|---|
| `End_Time` | Thời điểm kết thúc giờ đo, định dạng `YYYYMMDDHHMMSS` |
| `Region` | Mã khu vực của trạm |
| `Site` | Mã trạm SCATS, dùng để tổng hợp và nối với bảng vị trí |
| `Detector` | Mã detector thuộc trạm |
| `Sum_Volume` | Tổng số xe detector ghi nhận trong giờ |
| `Avg_Volume`, `Weighted_Avg`, `Weighted_Var`, `Weighted_Std_Dev` | Các thống kê bổ sung; không đọc vì chỉ lấy năm cột đầu |
| `SiteID` | Mã trạm trong bảng vị trí, tương ứng `Site` |
| `Site_Description_Cap`, `Site_Description_Lower` | Mô tả vị trí viết hoa và viết thường |
| `Lat`, `Long` | Vĩ độ, kinh độ |
| `Site_Type` | `SCATS Site`: có detector SCATS và đèn tín hiệu; `Signal Site`: chỉ có đèn tín hiệu |
| `geometry` | Điểm EPSG:4326 |

## 2. Quy trình xử lý

Theo [dublin.ipynb](dublin.ipynb):

1. **Đọc số đếm giờ.** Mở từng file ZIP của 2023, đọc năm cột đầu của CSV bên trong, chuyển `End_Time` sang thời điểm. Cộng `Sum_Volume` của mọi detector cùng `Site`, cùng giờ.

2. **Tính AADT, AAWT từ số liệu giờ.** `hourly_to_aadt`: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

3. **Nối với vị trí.** Từ bảng vị trí, chỉ giữ `Site_Type == 'SCATS Site'`; `SiteID` làm khóa, `Site_Description_Lower` → `Street_name`, rồi nối số liệu năm theo mã trạm.

4. **Ghép OSM.** Gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` (trạm không có số đếm) hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** `Street_name` → `raw_name`, mã trạm → `station_id`, gán `year = 2023`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Dublin_AADT_AAWT_2023.geojson`. `check_city` kiểm tra lại file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm SCATS |
| `year` | Năm (2023) |
| `AADT` | Trung bình lưu lượng ngày trên mọi ngày hợp lệ, cộng mọi detector của trạm, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu hợp lệ |
| `raw_name` | Mô tả vị trí `Site_Description_Lower` |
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
| `geometry` | Điểm trạm (nút giao có đèn tín hiệu), nằm ngoài properties |

`s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `quality_flags` có trong schema chung nhưng luôn trống ở Dublin.

Một trạm SCATS là một nút giao; `AADT` cộng mọi detector của nút, không phải lưu lượng của một đoạn đường.

## 4. Một bản ghi mẫu

[Dublin_AADT_AAWT_2023.geojson](treated/Dublin_AADT_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "356",
    "year": 2023,
    "AADT": 27276.772602739726,
    "AAWT": 28299.89230769231,
    "AADT_aashto": 27280.030059523808,
    "s85": null,
    "savg": null,
    "raw_name": "memorial bridge @ georges quay",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "30460985",
    "osm_name": "Moss Street",
    "osm_type": "secondary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
    "osm_distance": 0.10679304815079263,
    "osm_nearest_distance": 0.10679304815079263,
    "osm_n_candidates": 2,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 365,
    "n_expected_days": 365,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jan-jun-2023 ; https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jul-dec-2023",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -6.25179,
      53.34746
    ]
  }
}
```
