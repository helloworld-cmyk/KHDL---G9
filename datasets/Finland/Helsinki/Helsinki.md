# Dữ liệu giao thông Helsinki

**Nguồn dữ liệu gốc:**

- [Helsinki Region Infoshare — Liikennemäärät Helsingissä](https://hri.fi/data/en_GB/dataset/liikennemaarat-helsingissa)

## 1. Trường đầu vào

- [hki_liikennemaarat_latest.csv](raw/hki_liikennemaarat_latest.csv), được chọn qua [active_input.json](raw/active_input.json)

| Trường | Ý nghĩa |
|---|---|
| `piste`, `nimi` | Mã và tên điểm đếm |
| `x_gk25`, `y_gk25` | Tọa độ ETRS-GK25 (EPSG:3879) |
| `suunta` | Hướng đo (1, 2) |
| `aika` | Khung giờ đếm (giờ; 6–9 giờ và 15–18 giờ theo 15 phút) |
| `vuosi` | Năm |
| `ha`, `pa`, `ka`, `ra`, `la`, `mp`, `rv` | Số xe con, xe van, xe tải, xe đầu kéo, xe buýt, mô tô, tàu điện trong khung giờ |
| `autot` | Tổng xe cơ giới trong khung giờ |

Mỗi điểm được đếm trong một ngày thường đại diện mỗi năm.

## 2. Quy trình xử lý

Theo [helsinki.ipynb](helsinki.ipynb):

1. **Đọc dữ liệu.** Đọc file CSV mà `raw/active_input.json` chỉ định, dấu phân cách `;`, và kiểm tra SHA-256 với file `.metadata.json` đi kèm. Bật `DOWNLOAD` để tải lại từ hel.fi.

2. **Chuẩn hóa cột.** Đổi `piste` → `ID`, `nimi` → `Street_name`, `vuosi` → `year`; `AADT` lấy từ `autot`, `TR_AADT` = `ka` + `ra`.

3. **Cộng thành lưu lượng ngày.** Nhóm theo `ID`, `year`, cộng `AADT` và `TR_AADT` qua mọi khung giờ và cả hai hướng. Tọa độ và tên lấy từ dòng đầu nhóm. Kết quả là lưu lượng của ngày đếm đại diện, không phải trung bình năm.

4. **Hướng và tọa độ.** Gán `raw_oneway=False` vì đã cộng hai hướng, riêng điểm `C18` để thiếu. Tạo điểm từ `x_gk25`, `y_gk25` trong EPSG:3879 rồi đổi sang EPSG:4326.

5. **Ghép OSM.** Lấy một dòng cho mỗi `ID`, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo `ID` (`inner`).

6. **Kiểm tra.** Đổi `ID` → `station_id`, giữ các năm 2015–2025, gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Helsinki_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đếm `piste` |
| `year` | Năm |
| `AADT` | Tổng xe cơ giới hai hướng của ngày đếm đại diện, lượt xe/ngày |
| `TR_AADT` | Xe tải và xe đầu kéo của ngày đếm đại diện, lượt xe/ngày |
| `raw_name` | Tên điểm đếm từ nguồn |
| `raw_oneway` | `False` vì đã cộng hai hướng; thiếu ở `C18` |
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
| `derivation_class` | `representative_day` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `proxy` |
| `metric_type` | `AADT_weekday_proxy` |
| `geometry` | Điểm đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_direction`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Helsinki.

`AADT` ở Helsinki là đếm một ngày thường đại diện (`metric_type = AADT_weekday_proxy`, `data_kind = proxy`), không phải trung bình cả năm.

## 4. Một bản ghi mẫu

[Helsinki_AADT_2024.geojson](treated/Helsinki_AADT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "C10",
    "year": 2024,
    "AADT": 17129.0,
    "TR_AADT": 351.0,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "TAMMISTON KAUPPATIE",
    "raw_oneway": false,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "54588507",
    "osm_name": "Tammiston kauppatie",
    "osm_type": "primary",
    "osm_lanes": 3.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 4.363843087598422,
    "osm_nearest_distance": 4.363843087598422,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "representative_day",
    "network_scope": "unverified",
    "source_url": "https://hri.fi/data/en_GB/dataset/liikennemaarat-helsingissa",
    "data_kind": "proxy",
    "metric_type": "AADT_weekday_proxy",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      24.9729185674255,
      60.26592464653529
    ]
  }
}
```
