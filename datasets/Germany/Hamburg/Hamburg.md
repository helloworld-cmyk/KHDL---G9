# Dữ liệu giao thông Hamburg

**Nguồn dữ liệu gốc:**

- [Freie und Hansestadt Hamburg — Verkehrsstärken](https://metaver.de/trefferanzeige?docuuid=6520CBEF-D2A6-11D5-88C8-000102DCCF41)

## 1. Trường đầu vào

Thư mục [raw/verkehrsstaerken_json](raw/verkehrsstaerken_json/) chứa bốn lớp dữ liệu, mỗi lớp có hai bản chiếu EPSG:25832 và EPSG:4326. Chỉ dùng bản EPSG:4326 của lớp trung bình năm ô tô, tránh đọc cả hai bản rồi nhân đôi dữ liệu.

| Lớp JSON, chưa gồm hậu tố hệ tọa độ | Nội dung / cách sử dụng |
|---|---|
| `de_hh_up_verkehrsstaerken_dtv_dtvw` | DTV/DTVw ô tô theo năm, kèm tọa độ; nguồn chính để xuất AADT/AAWT |
| `de_hh_up_kfz_temporaere_zaehlungen` | Số liệu đếm ô tô theo năm và hướng, có cả `Querschnitt` và các hướng riêng; chỉ kiểm kê, không cộng/nối vào lớp năm |
| `de_hh_up_radverkehr_dtv_dtvw` | DTV/DTVw xe đạp; không đưa vào lưu lượng ô tô |
| `de_hh_up_radverkehr_pegel` | Số đếm xe đạp lịch sử theo đợt; không dùng |

File chính: [de_hh_up_verkehrsstaerken_dtv_dtvw_EPSG_4326.json](raw/verkehrsstaerken_json/de_hh_up_verkehrsstaerken_dtv_dtvw_EPSG_4326.json).

| Trường | Ý nghĩa |
|---|---|
| `id` | Mã định danh bản ghi nguồn |
| `zaehlstelle` | Mã trạm; giữ dạng chuỗi để bảo toàn số 0 đầu, dùng làm khóa nối |
| `tensor` | Mã tham chiếu trạm trong nguồn |
| `bezeichnung` | Tên đường/mô tả vị trí trạm |
| `dtv_YYYY` | Lưu lượng trung bình ngày năm, thứ Hai–Chủ nhật, xe cơ giới/24 giờ |
| `dtvw_YYYY` | Lưu lượng trung bình ngày làm việc của năm, thứ Hai–thứ Sáu, xe cơ giới/24 giờ |
| `sv_am_dtvw_YYYY` | Tỷ lệ xe nặng (trên 3,5 tấn) trên DTVw, % |
| `erhebungsmethode_YYYY` | Phương pháp đo của năm: vòng cảm ứng, cảm biến hồng ngoại, đếm thủ công… |
| `anmerkung_YYYY` | Ghi chú theo năm, có thể gồm ảnh hưởng công trường |
| `geometry` | Vị trí điểm đo, EPSG:4326 |

DTV/DTVw đã là chỉ số trung bình năm do nguồn cung cấp; không tính lại từ số đếm giờ/ngày.

## 2. Quy trình xử lý

Theo [hamburg.ipynb](hamburg.ipynb):

1. **Kiểm kê và đọc lớp năm.** Liệt kê các file JSON với số trạm và khoảng năm; đọc `de_hh_up_verkehrsstaerken_dtv_dtvw_EPSG_4326.json`, kiểm tra CRS là EPSG:4326 và `zaehlstelle` không thiếu, không trùng.

2. **Chọn năm.** Năm lấy từ các cột `dtv_YYYY`/`dtvw_YYYY` có giá trị số, không lấy từ tên file. Xử lý từ 2015 đến năm cuối có số liệu (tối đa 2025); năm không có số liệu được báo và không tạo file rỗng.

3. **Chuyển bảng rộng sang bảng dài.** Với mỗi năm, tạo một dòng mỗi trạm: `zaehlstelle` → `Street_id` (chuỗi), `bezeichnung` → `raw_name`, `dtv_YYYY` → `AADT`, `dtvw_YYYY` → `AAWT`, `sv_am_dtvw_YYYY` → `TR_pct_AAWT`, `erhebungsmethode_YYYY` → `raw_techno`. Bỏ dòng trạm-năm thiếu cả `AADT` và `AAWT`. Không loại số đo chỉ vì có ghi chú `anmerkung`.

4. **Ghép OSM.** Chỉ ghép mỗi trạm có số liệu một lần: gọi `points_matching` (`retries=3`, `retry_delay=5`), tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Thuộc tính OSM là tại thời điểm tải, dùng chung cho mọi năm.

5. **Gắn vị trí và kiểm tra.** Nối bảng dài với vị trí trạm theo `Street_id` (`many_to_one`), bỏ hình học không hợp lệ. Gọi `validate_dataset` trên `AADT`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`. `AAWT` ngoài [2, 200000] và `TR_pct_AAWT` ngoài [0, 100] chuyển thành thiếu, không xóa dòng.

6. **Nối OSM về các năm.** Nối các cột OSM theo `Street_id` (`left`, `many_to_one`); trạm không ghép được vẫn giữ.

7. **Xuất.** `station_id` lấy từ `Street_id`. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Hamburg_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm `zaehlstelle` |
| `year` | Năm |
| `AADT` | DTV, lượt xe/ngày |
| `AAWT` | DTVw, lượt xe/ngày làm việc |
| `TR_pct_AAWT` | Tỷ lệ xe nặng trên DTVw, % |
| `raw_name` | Tên đường/vị trí `bezeichnung` |
| `raw_techno` | Phương pháp đo của năm (`Infrarotsensor`, `Induktivschleife`, `Manuelle Zählung`…) |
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
| `metric_type` | `AADT;AAWT` |
| `geometry` | Điểm trạm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Hamburg.

Tập trạm thay đổi giữa các năm, nên trung bình theo năm không đại diện cho xu hướng toàn thành phố trên một tập trạm cố định.

## 4. Một bản ghi mẫu

[Hamburg_AADT_AAWT_2025.geojson](treated/Hamburg_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "0296950",
    "year": 2025,
    "AADT": 31100.0,
    "AAWT": 32600.0,
    "TR_pct_AAWT": 5.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Budapester Straße SO Simon-von-Utrecht-Straße",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": "Infrarotsensor",
    "osmid": "790005551",
    "osm_name": "Budapester Straße",
    "osm_type": "primary",
    "osm_lanes": 4.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 5.806612739591616,
    "osm_nearest_distance": 5.806612739591616,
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
    "source_url": "https://metaver.de/trefferanzeige?docuuid=6520CBEF-D2A6-11D5-88C8-000102DCCF41",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      9.969450728247022,
      53.551002826989
    ]
  }
}
```
