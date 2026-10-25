# Dữ liệu giao thông Stockholm

**Nguồn dữ liệu gốc:**

- [Stockholms stad — Öppna geodata, Årstrafik](https://openstreetgs.stockholm.se/Home/Data/), qua OGC API (cần `STOCKHOLM_API_KEY`)

## 1. Trường đầu vào

- `raw/annual_traffic.geojson`: lớp Årstrafik lấy qua API; không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md)
- `raw/api_pages/`: các trang trả về của API (đã che khóa), giữ để truy nguyên

| Trường | Ý nghĩa |
|---|---|
| `TRAFFIC_TYPES` | Loại mạng: `Bilnät` là xe cơ giới |
| `Namn` | Tên đường kèm năm và nhãn `ÅMVD`, `Totalt` |
| `Mätplats` | Điểm đo |
| `NET_ELEMENT_OBJECT_ID`, `START_POSITION`, `END_POSITION` | Phần tử mạng đường và vị trí đầu/cuối của đoạn đo trên phần tử |
| `DIRECTION`, `Riktningsuppdelad`, `Riktningsbeskrivning` | Hướng, có tách hướng hay không (`Ja`/`Nej`), mô tả hướng |
| `Datum_för_start_av_perioden`, `Datum_för_slut_av_perioden` | Ngày đầu và cuối kỳ đo |
| `Trafikflöde__fordon_dygn__alla_fordon` | Lưu lượng ngày (ÅMVD), tất cả xe |
| `Trafikflöde__fordon_dygn__tunga_fordon` | Lưu lượng ngày, xe nặng |
| `Trafikflöde_andel_____tunga_fordon` | Tỷ lệ xe nặng, % |
| `Hastighet_85_percentil`, `Hastighet_medel`, `Hastighet_median` | Vận tốc phân vị 85, trung bình, trung vị, km/h |
| `Metod_för_datainsamling` | Cách lấy số liệu: đo trực tiếp, hoặc đo rồi hiệu chỉnh theo chỉ số của vị trí |
| `CHANGE_DATE`, `CID`, `CREATE_DATE` | Thông tin quản lý bản ghi |
| `geometry` | Đoạn đường đo |

ÅMVD là lưu lượng trung bình ngày thứ Hai–Sáu không phải ngày lễ, không phải trung bình mọi ngày.

## 2. Quy trình xử lý

Theo [stockholm.ipynb](stockholm.ipynb):

1. **Đọc dữ liệu.** Đọc `raw/annual_traffic.geojson` và kiểm tra SHA-256 với `.metadata.json` đi kèm. Bật `DOWNLOAD` để lấy lại qua OGC API (theo trang 1.000 bản ghi, kiểm tra tổng số và mã không trùng).

2. **Chọn xe cơ giới.** Chỉ giữ `TRAFFIC_TYPES == 'Bilnät'`. Dòng có `Totalt` trong `Namn` là tổng các hướng của một phép đo, nhận cờ `source_total_of_directions`. Bỏ chữ số, `ÅMVD`, `Totalt` khỏi `Namn`.

3. **Mã trạm.** `station_id` = `Mätplats` + `|segment:` + phần tử mạng đường + vị trí đầu + vị trí cuối, vì một phép đo có thể trải qua nhiều phần tử. Thiếu phần tử thì dùng mã băm của hình học; thiếu giá trị khác thì ghi `unknown`.

4. **Chuẩn hóa cột.** Đổi sang EPSG:4326 và bỏ tọa độ thứ ba. `year` là năm của ngày đầu kỳ đo. `raw_oneway=True` khi `Riktningsuppdelad == 'Ja'`. Đổi lưu lượng tất cả xe → `AADT`, xe nặng → `TR_AADT`, tỷ lệ xe nặng → `TR_pct_AADT`, `Hastighet_85_percentil` → `s85`, `Hastighet_medel` → `savg`, `Riktningsbeskrivning` → `raw_direction`, `Metod_för_datainsamling` → `raw_techno`, `Namn` → `raw_name`. Vận tốc trung vị gần bằng trung bình nên không giữ.

5. **Ghép OSM.** Giữ các năm 2015–2025, lấy một dòng cho mỗi hình học, gọi `lines_matching`: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Nối kết quả về mọi năm theo hình học (`inner`). `raw_direction` để thiếu khi không tách hướng.

6. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

7. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Stockholm_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Điểm đo và đoạn của phần tử mạng đường |
| `year` | Năm bắt đầu kỳ đo |
| `AADT` | ÅMVD tất cả xe (thứ Hai–Sáu không phải ngày lễ), lượt xe/ngày |
| `TR_AADT` | ÅMVD xe nặng, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe nặng, % |
| `s85` | Vận tốc phân vị 85, km/h |
| `savg` | Vận tốc trung bình, km/h |
| `raw_name` | Tên đường đã bỏ năm và nhãn |
| `raw_oneway` | `True` khi phép đo tách hướng, `False` khi không |
| `raw_direction` | Mô tả hướng; thiếu khi không tách hướng |
| `raw_techno` | Cách lấy số liệu `Metod_för_datainsamling` |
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
| `metric_type` | `AAWT_as_AADT` |
| `quality_flags` | Cờ chất lượng: `source_total_of_directions` |
| `geometry` | Đoạn đường đo, nằm ngoài properties |

`AADT_aashto`, `raw_lanes`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` có trong schema chung nhưng luôn trống ở Stockholm.

Cột `AADT` ở Stockholm chứa ÅMVD, tức trung bình ngày làm việc (`metric_type = AAWT_as_AADT`). `source_total_of_directions`: dòng `Totalt` là tổng các hướng của cùng phép đo, nên một phép đo có thể có cả dòng tổng lẫn dòng từng hướng.

## 4. Một bản ghi mẫu

[Stockholm_AADT_2025.geojson](treated/Stockholm_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "03160304|segment:7140506_0.0_1.0",
    "year": 2025,
    "AADT": 7200.0,
    "TR_AADT": 680.0,
    "TR_pct_AADT": 9.0,
    "AADT_aashto": null,
    "s85": 36.0,
    "savg": 29.0,
    "raw_name": "Folkungagatan Från Erstagatan till Sågargatan",
    "raw_oneway": true,
    "raw_direction": "Från Erstagatan till Sågargatan",
    "raw_lanes": null,
    "raw_techno": "Uppmätt trafik",
    "osmid": "41514561",
    "osm_name": "Folkungagatan",
    "osm_type": "tertiary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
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
    "source_url": "https://openstreetgs.stockholm.se/Home/Data/",
    "data_kind": "observed",
    "metric_type": "AAWT_as_AADT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        18.08996,
        59.31563
      ],
      [
        18.091565,
        59.315639
      ]
    ]
  }
}
```
