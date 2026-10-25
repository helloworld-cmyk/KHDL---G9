# Dữ liệu giao thông Milan

**Nguồn dữ liệu gốc:**

- [Comune di Milano — Area C, accessi mensili](https://dati.comune.milano.it/dataset/ds2850_area-c-accessi-mensili-settembre-2024)
- [Comune di Milano — Varchi elettronici, localizzazione](https://dati.comune.milano.it/dataset/ds82_infogeo_varchi_elettronici_localizzazione_)

## 1. Trường đầu vào

- Các ZIP trong [raw](raw/), tên dạng `dsNNNN_ingressi_areac_YYYY_MM.zip`, mỗi file chứa `ingressi_areac_YYYY_MM.csv`: số lượt xe qua cổng mỗi 30 phút
- [ingressi_areac_varchi.shp](raw/ingressi_areac_varchi_shp/ingressi_areac_varchi.shp): vị trí cổng, EPSG:4326

| Năm | File raw hiện có |
|---|---|
| 2023 | 12 tháng, tháng 1–12 |
| 2024 | 11 tháng, tháng 1–11 |

| Trường | Ý nghĩa |
|---|---|
| `dataora` | Thời điểm đo |
| `id_varco` | Mã cổng, dùng để tổng hợp và nối với bảng vị trí |
| `numero_transiti` | Số lượt xe đi qua trong kỳ đo của dòng, theo từng loại xe |
| `id_amat` | Mã cổng trong shapefile, tương ứng `id_varco` |
| `label` | Tên cổng/vị trí đo |
| `geometry` | Điểm cổng |

Các cổng nằm trên ranh giới Area C (vùng thu phí trung tâm) và đếm xe đi vào vùng.

## 2. Quy trình xử lý

Theo [milan.ipynb](milan.ipynb):

1. **Đọc số đếm 30 phút.** Với 2023 và 2024, đọc mọi ZIP của năm (tháng thiếu được bỏ qua, không ngoại suy), chỉ lấy `dataora`, `id_varco`, `numero_transiti` và cộng mọi loại xe tại mỗi cổng, mỗi thời điểm. Bỏ phần múi giờ của `dataora`.

2. **Cộng thành số liệu giờ.** Theo từng năm và cổng, cộng các kỳ 30 phút thành giờ; giờ không có bản ghi nào để thiếu.

3. **Tính AADT, AAWT từ số liệu giờ.** Theo từng năm, `hourly_to_aadt`: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

4. **Nối với vị trí.** Đọc shapefile, `label` → `raw_name`, nối `inner` với số liệu từng năm theo `id_amat`.

5. **Ghép OSM.** Gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** Năm chỉ có file tháng 1–11 nhận cờ `partial_year_jan_nov`. Đổi `id_amat` → `station_id`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Milan_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã cổng `id_amat` |
| `year` | Năm |
| `AADT` | Trung bình số lượt xe vào vùng mỗi ngày trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu hợp lệ |
| `raw_name` | Tên cổng `label` |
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
| `network_scope` | `area_c_gates` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `quality_flags` | Cờ chất lượng: `partial_year_jan_nov` |
| `geometry` | Điểm cổng, nằm ngoài properties |

`s85`, `savg`, `raw_oneway`, `raw_direction`, `raw_lanes`, `raw_techno` có trong schema chung nhưng luôn trống ở Milan.

`partial_year_jan_nov`: năm 2024 thiếu file tháng 12, số liệu chỉ tính trên tháng 1–11. `network_scope = area_c_gates`: các điểm đo chỉ là cổng vào Area C.

## 4. Một bản ghi mẫu

[Milan_AADT_AAWT_2024.geojson](treated/Milan_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "71",
    "year": 2024,
    "AADT": 6936.862686567164,
    "AAWT": 7338.083333333333,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "PORTA VITTORIA",
    "raw_oneway": null,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "4018848",
    "osm_name": "Corso di Porta Vittoria",
    "osm_type": "tertiary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
    "osm_distance": 6.060516467107981,
    "osm_nearest_distance": 6.060516467107981,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 335,
    "n_expected_days": 366,
    "months_covered": 11,
    "dow_month_cells": 77,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "area_c_gates",
    "source_url": "https://dati.comune.milano.it/dataset/ds2850_area-c-accessi-mensili-settembre-2024 ; https://dati.comune.milano.it/dataset/ds82_infogeo_varchi_elettronici_localizzazione_",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": "partial_year_jan_nov"
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      9.206365640644183,
      45.46239626897209
    ]
  }
}
```
