# Dữ liệu giao thông Copenhagen

**Nguồn dữ liệu gốc:**

- [Open Data DK — Trafiktal](https://www.opendata.dk/city-of-copenhagen/trafiktal)

## 1. Trường đầu vào

- [trafiktal.geojson](raw/trafiktal.geojson)

| Trường | Ý nghĩa |
|---|---|
| `t_nr`, `ogc_fid` | Mã đếm và mã bản ghi |
| `vejnavn`, `beskrivelse`, `husnummer` | Tên đường, mô tả vị trí, số nhà |
| `type`, `taelling_type` | Mã và mô tả loại đếm |
| `aar`, `taelle_dato`, `link` | Năm, ngày đếm, liên kết báo cáo |
| `ktj_7_19`, `aadt_koretojer`, `hvdt_koretojer` | Số xe cơ giới 7–19 giờ, lưu lượng trung bình ngày năm và ngày làm việc |
| `tung_pct`, `tung_pct_real`, `lastbiler_7_19`, `lastbiler_pct`, `andre_busser_7_19` | Tỷ lệ xe hạng nặng, số/tỷ lệ xe tải và số xe buýt khác |
| `cykler_7_19`, `aadt_cykler`, `hvdt_cykler`, `ladcykler_pct`, `ladcykler_pct_real` | Lưu lượng xe đạp và tỷ lệ xe đạp chở hàng |
| `fod_7_19`, `fod_7_21`, `fod_7_24`, `aadt_fod_*`, `hvdt_fod_*`, `aadt_fod_label` | Lưu lượng người đi bộ theo khung giờ và nhãn chỉ số |
| `elloebehjul_7_19`, `elloebehjul_pct` | Số lượng và tỷ lệ scooter điện |
| `geometry` | Vị trí điểm đếm |

## 2. Quy trình xử lý

Theo [copenhagen.ipynb](copenhagen.ipynb):

1. **Đọc và chọn chỉ số.** Đọc `trafiktal.geojson`; chọn `aadt_koretojer` cho lưu lượng xe cơ giới và `tung_pct_real` cho tỷ lệ xe hạng nặng. Các chỉ số xe đạp, người đi bộ, scooter và HVDT không tham gia đầu ra.

2. **Chuẩn hóa cột.** Đổi `t_nr` → `ID`, `vejnavn` → `raw_name`, `beskrivelse` → `Description`, `aadt_koretojer` → `AADT`, `tung_pct_real` → `TR_pct_AADT`, `aar` → `Year`. Chỉ giữ các cột này và `geometry`.

3. **Bỏ dữ liệu thiếu.** Loại dòng thiếu `AADT` hoặc hình học trước khi ghép OSM. Không bắt buộc có tỷ lệ xe hạng nặng và không thay giá trị thiếu bằng 0.

4. **Ghép OSM.** Gọi `points_matching` trên toàn bộ bảng đã lọc, không tạo bảng đại diện riêng theo mã đếm: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

5. **Kiểm tra.** Bỏ `AADT == 0`, sau đó gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`. Dòng không ghép được OSM vẫn được giữ.

6. **Xuất.** Đổi `ID` → `station_id`, `Year` → `year`, giữ các năm 2015–2025; không cộng hoặc lấy trung bình các bản ghi cùng vị trí/năm. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Copenhagen_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã đếm `t_nr` |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe hạng nặng trong AADT, % |
| `raw_name` | Tên đường từ nguồn |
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
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT` |
| `quality_flags` | Cờ chất lượng: `not_for_trend` |
| `geometry` | Điểm đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` có trong schema chung nhưng luôn trống ở Copenhagen.

Phần lớn là đếm tạm thời. Nguồn chỉ giữ lần đếm mới nhất của mỗi mã đếm `t_nr`: khi một điểm được đếm lại, dòng của năm cũ bị thay bằng dòng mới, nên mỗi mã chỉ còn một năm và số dòng của các năm cũ giảm dần theo thời điểm tải. Mọi dòng mang cờ `not_for_trend`: không dùng để so sánh xu hướng theo năm.

## 4. Một bản ghi mẫu

[Copenhagen_AADT_2025.geojson](treated/Copenhagen_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "25",
    "year": 2025,
    "AADT": 28900.0,
    "TR_pct_AADT": 4.3,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Kalvebod Brygge",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "2371124",
    "osm_name": "Kalvebod Brygge",
    "osm_type": "primary",
    "osm_lanes": 3.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 5.7145139468035335,
    "osm_nearest_distance": 5.7145139468035335,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://www.opendata.dk/city-of-copenhagen/trafiktal",
    "data_kind": "observed",
    "metric_type": "AADT",
    "quality_flags": "not_for_trend"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      12.571198,
      55.66775458
    ]
  }
}
```
