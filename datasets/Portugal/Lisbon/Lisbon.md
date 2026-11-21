# Dữ liệu giao thông Lisbon

**Nguồn dữ liệu gốc:**

- [Câmara Municipal de Lisboa — Monitorização de parâmetros ambientais da cidade de Lisboa, histórico 15/07/2021–15/01/2024](https://dados.cm-lisboa.pt/dataset/monitorizacao-de-parametros-ambientais-da-cidade-de-lisboa-historico-15-07-2021-a-15-01-2024)

## 1. Trường đầu vào

- [trafegoall.csv](raw/trafegoall.csv): số xe theo giờ của từng cảm biến, cả hai hướng; mô tả trong [daemetainformacaofinalrevisto05-04-24.pdf](raw/daemetainformacaofinalrevisto05-04-24.pdf)
- [referential_lisbon_custom.geojson](raw/referential_lisbon_custom.geojson): đoạn đường vẽ tay cho từng cảm biến và hướng

| Trường | Ý nghĩa |
|---|---|
| `DTM_UTC`, `DTM_LOCAL` | Thời điểm đo theo UTC và giờ địa phương |
| `TEMATICA`, `COD_PARAMETRO`, `PARAMETRO`, `UNIDADE` | Chủ đề, mã và tên thông số, đơn vị |
| `NR_ESTACAO`, `COD_SENSOR`, `slo_id`, `LOCAL` | Số trạm, mã cảm biến, mã vị trí, tên vị trí |
| `LATITUDE`, `LONGITUDE` | Tọa độ cảm biến |
| `SLO_FROMTO`, `SLO_TOFROM` | Nhãn hai hướng đo |
| `SMO_FROMTO_TOTAL`, `SMO_TOFROM_TOTAL` | Tổng số xe trong giờ theo từng hướng |
| `SMO_*_L`, `SMO_*_M`, `SMO_*_P` | Số xe nhẹ, hạng trung, hạng nặng theo từng hướng |
| `name`, `COD_SENSOR`, `direction`, `geometry` | Tên đường, mã cảm biến, hướng và đoạn đường trong file vẽ tay |

Tọa độ cảm biến trong CSV không đủ chính xác, nên mỗi cảm biến và hướng được gán một đoạn đường vẽ tay.

## 2. Quy trình xử lý

Theo [lisbon.ipynb](lisbon.ipynb):

1. **Đọc dữ liệu.** Đọc `trafegoall.csv` và file đoạn vẽ tay, kiểm tra SHA-256 của mỗi file với `.metadata.json` đi kèm. Bật `DOWNLOAD` để tải lại CSV.

2. **Cộng thành số liệu giờ.** Chuyển `DTM_LOCAL` sang thời điểm, với mỗi `COD_SENSOR` cộng `SMO_FROMTO_TOTAL`, `SMO_FROMTO_P`, `SMO_TOFROM_TOTAL`, `SMO_TOFROM_P` theo giờ; giờ không có bản ghi nào để thiếu (`sum(min_count=1)`), không thành 0.

3. **Tính AADT, AAWT từ số liệu giờ.** Theo từng năm có số liệu trong 2015–2025, `hourly_to_aadt` trên bốn cột: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). `hourly_coverage` tính `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` trên cùng các ngày đó, và `AADT_aashto` riêng cho tổng của mỗi hướng. Bỏ cảm biến-năm có `SMO_FROMTO_TOTAL == 0`.

4. **Tách hai hướng.** Mỗi cảm biến-năm thành hai dòng: hướng `FROMTO` lấy `SMO_FROMTO_TOTAL` → `AADT`, `SMO_FROMTO_P` → `TR_AADT` và các giá trị `AAWT` tương ứng, nhãn `SLO_FROMTO` → `direction`; hướng `TOFROM` tương tự.

5. **Gắn đoạn đường.** Nối với file vẽ tay theo `COD_SENSOR` và `direction` (`inner`); cảm biến không có đoạn vẽ tay bị loại. `name` → `raw_name`, `direction` → `raw_direction`, `raw_oneway=True`, `station_id` là `COD_SENSOR`.

6. **Ghép OSM.** Lấy một dòng cho mỗi đoạn, gọi `lines_matching` với vùng `Lisbon, Portugal`: tải đồ thị đường `drive` của OSM theo tên vùng (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Nối kết quả về mọi năm theo hình học (`inner`).

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Lisbon_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã cảm biến `COD_SENSOR` |
| `year` | Năm |
| `AADT` | Trung bình lưu lượng ngày một hướng trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu hợp lệ |
| `TR_AADT` | Như `AADT`, cho xe hạng nặng |
| `TR_AAWT` | Như `AAWT`, cho xe hạng nặng |
| `raw_name` | Tên đường trong file vẽ tay |
| `raw_oneway` | `True`: mỗi dòng là một hướng |
| `raw_direction` | Nhãn hướng `SLO_FROMTO` hoặc `SLO_TOFROM` |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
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
| `geometry` | Đoạn đường vẽ tay theo hướng đo, nằm ngoài properties |

`s85`, `savg`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `quality_flags` có trong schema chung nhưng luôn trống ở Lisbon.

`AADT_aashto` tính riêng cho tổng của mỗi hướng; `n_valid_days` và các cột độ phủ khác là của cảm biến.

## 4. Một bản ghi mẫu

[Lisbon_AADT_AAWT_2024.geojson](treated/Lisbon_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "CT0VTH0069",
    "year": 2024,
    "AADT": 30564.47552447552,
    "AAWT": 32632.890109890108,
    "TR_AADT": 1975.5174825174827,
    "TR_AAWT": 2355.67032967033,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Calçada de Carriche",
    "raw_oneway": true,
    "raw_direction": "Lumiar - Odivelas",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "238054157",
    "osm_name": "Calçada de Carriche",
    "osm_type": "trunk",
    "osm_lanes": 4.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 11,
    "n_expected_days": 366,
    "months_covered": 1,
    "dow_month_cells": 7,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://dados.cm-lisboa.pt/dataset/monitorizacao-de-parametros-ambientais-da-cidade-de-lisboa-historico-15-07-2021-a-15-01-2024",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        -9.16682790682745,
        38.78368672997598
      ],
      [
        -9.16728616740994,
        38.784094307654016
      ]
    ]
  }
}
```
