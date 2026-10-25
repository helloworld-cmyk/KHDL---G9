# Dữ liệu giao thông Berlin

**Nguồn dữ liệu gốc:**

- [Verkehrsinformationszentrale Berlin — Verkehrsdetektion](https://api.viz.berlin.de/daten/verkehrsdetektion)

## 1. Trường đầu vào

- `raw/mq_hr_YYYY_MM.csv.gz`: số liệu giờ theo mặt cắt (MQ, tổng các làn của một chiều), đủ 12 tháng cho 2023 và 2024, dấu phân cách `;`
- [Stammdaten_Verkehrsdetektion_2022_07_20.xlsx](raw/Stammdaten_Verkehrsdetektion_2022_07_20.xlsx): bảng vị trí

| Trường | Ý nghĩa |
|---|---|
| `mq_name` | Mã ngắn của mặt cắt đo; khóa nối với bảng vị trí |
| `tag`, `stunde` | Ngày và giờ địa phương; giờ 8 tương ứng 08:00–08:59 |
| `qualitaet` | Chất lượng giờ đo |
| `q_kfz_mq_hr`, `q_pkw_mq_hr`, `q_lkw_mq_hr` | Số tất cả xe cơ giới, xe con, xe tải trong giờ |
| `v_kfz_mq_hr`, `v_pkw_mq_hr`, `v_lkw_mq_hr` | Vận tốc trung bình tương ứng của ba nhóm xe, km/h |
| `MQ_KURZNAME`, `MQ_ID15` | Mã ngắn và mã định danh mặt cắt trong bảng vị trí |
| `DET_NAME_ALT`, `DET_NAME_NEU`, `DET_ID15` | Tên cũ, tên mới và mã detector thuộc mặt cắt |
| `STRASSE`, `POSITION`, `POS_DETAIL` | Tên đường, vị trí và mô tả chi tiết |
| `RICHTUNG`, `SPUR` | Hướng đo và thông tin làn |
| `LÄNGE (WGS84)`, `BREITE (WGS84)` | Kinh độ, vĩ độ |
| `INBETRIEBNAHME`, `ABBAUDATUM`, `DEINSTALLIERT` | Thời điểm hoạt động, tháo dỡ và trạng thái ngừng lắp đặt |
| `annotation`, `KOMMENTAR` | Ghi chú nguồn |

## 2. Quy trình xử lý

Theo [berlin.ipynb](berlin.ipynb):

1. **Đọc bảng vị trí.** Đọc file Excel, tạo điểm từ `LÄNGE (WGS84)`, `BREITE (WGS84)` (EPSG:4326). Mỗi detector là một dòng nên chỉ giữ dòng đầu của mỗi `MQ_KURZNAME`. `STRASSE` → `raw_name`, `RICHTUNG` → `raw_direction`.

2. **Chọn năm.** Chỉ xử lý các năm trong 2015–2025 có đủ 12 file tháng trong `raw/` (hiện là 2023 và 2024).

3. **Đọc số liệu giờ.** Với mỗi năm, đọc 12 file, ghép `tag` + `stunde` thành thời điểm, chỉ giữ giờ thuộc năm đó. Vận tốc âm thành thiếu. Đổi `q_kfz_mq_hr` → `flow`, `q_pkw_mq_hr` → `flow_cars`, `q_lkw_mq_hr` → `flow_trucks` và các vận tốc tương ứng.

4. **Tính AADT, AAWT từ số liệu giờ.** `hourly_to_aadt` theo từng năm: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày, vận tốc ngày là trung bình cân theo lưu lượng giờ; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). Giữ `AADT`, `AAWT` (tất cả xe), `TR_AADT`, `TR_AAWT` (xe tải), `savg`, `TR_savg`. `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

5. **Nối với vị trí.** Gộp các năm, nối `inner` với bảng vị trí theo `mq_name`. `raw_oneway=True` vì mỗi mặt cắt đo một chiều.

6. **Ghép OSM.** Gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** Đổi `mq_name` → `station_id`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Berlin_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã mặt cắt `mq_name` |
| `year` | Năm |
| `AADT` | Trung bình lưu lượng ngày trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Trung bình lưu lượng ngày trên các ngày thứ Hai–Sáu hợp lệ, lượt xe/ngày |
| `TR_AADT` | Như `AADT`, cho xe tải |
| `TR_AAWT` | Như `AAWT`, cho xe tải |
| `TR_savg` | Vận tốc trung bình xe tải, cân theo lưu lượng, km/h |
| `savg` | Vận tốc trung bình tất cả xe, cân theo lưu lượng, km/h |
| `raw_name` | Tên đường `STRASSE` |
| `raw_oneway` | `True`: mặt cắt đo một chiều |
| `raw_direction` | Hướng `RICHTUNG` từ nguồn |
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
| `geometry` | Điểm mặt cắt, nằm ngoài properties |

`s85`, `raw_lanes`, `raw_techno`, `quality_flags` có trong schema chung nhưng luôn trống ở Berlin.

## 4. Một bản ghi mẫu

[Berlin_AADT_AAWT_2024.geojson](treated/Berlin_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "TE012",
    "year": 2024,
    "AADT": 14876.132211538461,
    "AAWT": 15939.00625,
    "TR_AADT": 761.9508928571429,
    "TR_AAWT": 876.3947115384616,
    "TR_savg": 44.133098353954786,
    "AADT_aashto": 14892.112177579365,
    "s85": null,
    "savg": 44.70398923087171,
    "raw_name": "Mariendorfer Damm",
    "raw_oneway": true,
    "raw_direction": "Süd",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "1426352140",
    "osm_name": "Mariendorfer Damm",
    "osm_type": "primary",
    "osm_lanes": 2.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 0.9161315503804524,
    "osm_nearest_distance": 0.9161315503804524,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-24",
    "n_valid_days": 364,
    "n_expected_days": 366,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://api.viz.berlin.de/daten/verkehrsdetektion",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      13.4000522,
      52.41615714
    ]
  }
}
```
