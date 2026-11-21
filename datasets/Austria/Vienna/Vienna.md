# Dữ liệu giao thông Vienna

**Nguồn dữ liệu gốc:**

- [Stadt Wien — Verkehrszählstellen Zählwerte Wien](https://www.data.gv.at/katalog/dataset/4707e82a-154f-48b2-864c-89fffc6334e1)
- [Stadt Wien — Verkehrszählstellen Standorte Wien](https://www.data.gv.at/datasets/3d66f423-def8-467e-af82-2fa98146b967?locale=de)

## 1. Trường đầu vào

- [DAUERZAEHLOGDPoint.shp](raw/DAUERZAEHLOGD/DAUERZAEHLOGDPoint.shp)
- [dauerzaehlstellen.csv](raw/dauerzaehlstellen.csv)

| Trường | Ý nghĩa |
|---|---|
| `ZST_ID`, `ZST_NAME` | Mã và tên trạm trong bảng vị trí |
| `STR_NR`, `BETRIEBNAH`, `RICHTUNG_1`, `RICHTUNG_2`, `LAGE`, `GERAETEART`, `GERAETEAR0` | Số hiệu đường, thông tin hoạt động, hướng, vị trí và thiết bị |
| `JAHR`, `MONAT`, `ZNR`, `ZNAME` | Năm, tháng, mã và tên trạm trong CSV |
| `STRTYP`, `STRNR`, `RINAME`, `FZTYP` | Loại đường, số hiệu đường, hướng đo, nhóm xe |
| `DTVMS`, `DTVMF` | Lưu lượng trung bình ngày mọi ngày và ngày thứ Hai–thứ Sáu không gồm ngày lễ |
| `DTVMO`, `DTVDD`, `DTVFR`, `DTVSA`, `DTVSF` | Lưu lượng theo các nhóm ngày trong tuần |
| `TVMAX`, `TVMAXT` | Lưu lượng ngày lớn nhất và ngày tương ứng |
| `geometry` | Vị trí điểm đếm trong shapefile |

Giá trị âm (`-29`) trong CSV là không có số liệu.

## 2. Quy trình xử lý

Theo [vienna.ipynb](vienna.ipynb):

1. **Đọc hai nguồn.** Đọc shapefile vị trí trạm và CSV `dauerzaehlstellen.csv` với dấu phân cách `;`, mã hóa Latin-1. `ZST_ID` của bảng vị trí tương ứng `ZNR` trong bảng lưu lượng.

2. **Làm sạch và chuẩn hóa.** Chỉ giữ `DTVMS >= 0`; đổi `JAHR` → `Year`, `MONAT` → `Month`, `RINAME` → `Direction`, `FZTYP` → `Vehicle_type`, `DTVMS` → `AADT`, `DTVMF` → `AAWT`. Chỉ giữ các trường cần cho tổng hợp; không có bước riêng loại `DTVMF` âm.

3. **Chọn hướng đo.** Xét từng cặp `ZNR`, `Year`: nếu có `Gesamt` thì chỉ giữ các dòng tổng này, bỏ dòng hướng riêng; nếu không có thì giữ các hướng hiện có. `Gesamt` được gán `raw_oneway=False`, hướng để thiếu; các hướng khác nhận `True` và giữ nhãn.

4. **Tổng hợp tháng thành năm.** Nhóm theo `Year`, `ZNR`, `Vehicle_type`, lấy trung bình cộng `AADT`, `AAWT`; tên và hướng lấy từ dòng đầu nhóm. Không cân theo số ngày trong tháng. Khi không có `Gesamt`, các dòng nhiều hướng cùng nhóm cũng được lấy trung bình, không cộng.

5. **Tách nhóm xe thành cột.** Dùng `unstack` cho `Vehicle_type`: `Kfz` tạo `AADT`, `AAWT`; `LkwÄ` tạo `TR_AADT`, `TR_AAWT`. Thông tin tên và hướng lấy theo nhóm `Kfz`.

6. **Ghép OSM cho vị trí.** Đổi `ZST_NAME` thành `raw_name`, gọi `points_matching` trên bảng vị trí: tải đường OSM của cả vùng trong một truy vấn (tối đa 5 lần thử, không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. `maxspeed` không ghi đơn vị được hiểu là km/h. Thuộc tính OSM của một trạm được dùng chung cho các năm.

7. **Nối lưu lượng với vị trí.** Bỏ các cột tên/hướng lặp của `LkwÄ`, đổi `ZST_ID` thành `ZNR`, nối `inner` theo mã trạm để lấy hình học, tên trạm và thuộc tính OSM. Mã không có vị trí bị loại; tạo GeoDataFrame EPSG:4326 và bỏ tên đường trung gian `Street_name`.

8. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`. Không kiểm tra ngưỡng riêng cho `AAWT` hoặc lưu lượng `LkwÄ`.

9. **Xuất.** Đổi `Year` → `year`, `ZNR` → `station_id`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Vienna_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm `ZNR` |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AADT` | Lưu lượng nhóm LkwÄ theo nguồn, lượt xe/ngày tương ứng |
| `TR_AAWT` | Lưu lượng nhóm LkwÄ theo nguồn, lượt xe/ngày tương ứng |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `raw_oneway` | `False` với `Gesamt`, `True` với dòng một hướng |
| `raw_direction` | Nhãn hướng đo từ nguồn, thiếu với `Gesamt` |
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
| `coverage_known` | `False`: nguồn chỉ có số liệu tháng, không biết số ngày đo |
| `derivation_class` | `computed_from_monthly` |
| `network_scope` | `unverified` |
| `source_url` | Hai trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `quality_flags` | Cờ chất lượng; trống ở Vienna |
| `geometry` | Điểm đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` có trong schema chung nhưng luôn trống ở Vienna.

## 4. Một bản ghi mẫu

[Vienna_AADT_AAWT_2024.geojson](treated/Vienna_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "1180",
    "year": 2024,
    "AADT": 10269.0,
    "AAWT": 11256.833333333334,
    "TR_AADT": 469.75,
    "TR_AAWT": 586.5,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Hochstraße",
    "raw_oneway": false,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "504535627",
    "osm_name": "Hochstraße",
    "osm_type": "primary",
    "osm_lanes": 3.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": 1.0709555835038542,
    "osm_nearest_distance": 1.0709555835038542,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "computed_from_monthly",
    "network_scope": "unverified",
    "source_url": "https://www.data.gv.at/katalog/dataset/4707e82a-154f-48b2-864c-89fffc6334e1 ; https://www.data.gv.at/datasets/3d66f423-def8-467e-af82-2fa98146b967",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      16.258624197268464,
      48.132038939536706
    ]
  }
}
```

