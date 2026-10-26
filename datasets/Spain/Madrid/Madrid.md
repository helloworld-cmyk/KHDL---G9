# Dữ liệu giao thông Madrid

**Nguồn dữ liệu gốc:**

- [Ayuntamiento de Madrid — Histórico de datos del tráfico desde 2013](https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico)
- [Ayuntamiento de Madrid — Ubicación de los puntos de medida del tráfico](https://datos.madrid.es/dataset/202468-0-intensidad-trafico)

## 1. Trường đầu vào

- `raw/historico/YYYY_MM.zip`, đủ 12 tháng cho 2022–2025: số liệu 15 phút của mọi điểm đo; không có trên Git, xem [LARGE_FILES.md](raw/LARGE_FILES.md); cấu trúc trong [historico_estructura.pdf](raw/docs/historico_estructura.pdf)
- `raw/ubicacion_shp/YYYY_MM.zip`: shapefile vị trí điểm đo theo tháng, mỗi điểm là một đa giác hình mũi tên chỉ chiều xe chạy; cấu trúc trong [ubicacion_estructura.pdf](raw/docs/ubicacion_estructura.pdf)

| Trường | Ý nghĩa |
|---|---|
| `id` | Mã điểm đo; khóa nối hai nguồn |
| `fecha` | Thời điểm bắt đầu kỳ 15 phút |
| `tipo_elem` | Loại điểm đo (đường đô thị, đường vành đai M30) |
| `intensidad` | Lưu lượng trong kỳ 15 phút, quy ra xe/giờ; âm là không có số liệu |
| `ocupacion`, `carga` | Tỷ lệ chiếm dụng, mức tải |
| `vmed` | Vận tốc trung bình, km/h (chỉ có ở M30) |
| `error`, `periodo_integracion` | Cờ lỗi, số mẫu trong kỳ |
| `tipo_elem`, `distrito`, `cod_cent`, `nombre` | Loại, quận, mã trung tâm và tên điểm đo trong shapefile |
| `utm_x`, `utm_y`, `longitud`, `latitud`, `geometry` | Tọa độ và đa giác mũi tên |

Danh sách 98 file cần tải nằm trong [official_download_list.csv](official_download_list.csv). datos.madrid.es chặn IP Việt Nam (lỗi 403), nên cần bật VPN có IP châu Âu cho toàn máy rồi chạy `python datasets/Spain/Madrid/download_official.py`; script bỏ qua file đã có trong `raw/`.

## 2. Quy trình xử lý

Theo [madrid.ipynb](madrid.ipynb):

1. **Chọn năm.** Chỉ xử lý các năm trong 2015–2025 có đủ 12 file `raw/historico/YYYY_MM.zip` (hiện là 2022–2025); dừng nếu năm đó không có shapefile vị trí. Kiểm tra SHA-256 mọi file với `.metadata.json` đi kèm.

2. **Đọc số liệu 15 phút.** Mỗi tháng chỉ đọc `id`, `fecha`, `intensidad`, `vmed` (dấu `;`). `intensidad < 0` và `vmed <= 0` thành thiếu. Theo từng `id`, lấy trung bình `intensidad` và `vmed` trong mỗi giờ; vì `intensidad` đã quy ra xe/giờ nên trung bình bốn kỳ là số xe trong giờ.

3. **Tính AADT, AAWT từ số liệu giờ.** `hourly_to_aadt`: lấp chỗ trống tối đa 4 giờ liên tiếp bằng nội suy tuyến tính, chỉ giữ ngày đủ 24 giờ, cộng thành lưu lượng ngày, vận tốc ngày là trung bình cân theo lưu lượng giờ; `AADT` là trung bình mọi ngày hợp lệ, `AAWT` là trung bình các ngày thứ Hai–Sáu hợp lệ (không loại ngày lễ). Vận tốc 0 thành thiếu. `hourly_coverage` tính trên cùng các ngày đó `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells` và `AADT_aashto`.

4. **Vị trí theo năm.** Đọc mọi shapefile của năm bằng UTF-8, đưa tên cột về chữ thường, bỏ dòng trùng `id`, `cod_cent`, `nombre`, đổi sang EPSG:4326. Mỗi mũi tên được đổi thành một đường có hướng: từ trung điểm cạnh ngắn nhất qua tâm đa giác, kéo dài thêm năm lần vector đó.

5. **Nối số liệu với vị trí.** Nối `inner` theo `id`; `nombre` → `raw_name`, `vmed` → `savg`; `station_id` là `id`; `raw_oneway=True` vì mỗi điểm đo một chiều. Khi `nombre` hoặc `cod_cent` đổi trong năm, một `id` có 2–3 dòng cùng giá trị (816 trạm-năm); lớp 2 gắn cờ `same_value_copies` và chỉ lấy dòng đầu làm nhãn.

6. **Ghép OSM.** Lấy một dòng cho mỗi hình học, gọi `lines_matching`: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Nối kết quả về mọi năm theo hình học (`inner`).

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Madrid_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã điểm đo `id` |
| `year` | Năm |
| `AADT` | Trung bình lưu lượng ngày trên mọi ngày hợp lệ, lượt xe/ngày |
| `AAWT` | Như `AADT`, trên các ngày thứ Hai–Sáu hợp lệ |
| `savg` | Vận tốc trung bình, cân theo lưu lượng, km/h; chỉ có ở M30 |
| `raw_name` | Tên điểm đo `nombre` |
| `raw_oneway` | `True`: điểm đo một chiều |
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
| `geometry` | Đường có hướng dựng từ mũi tên vị trí, nằm ngoài properties |

`s85`, `raw_direction`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `quality_flags` có trong schema chung nhưng luôn trống ở Madrid.

Một số điểm đo có hai tên hoặc hai vị trí trong cùng năm (shapefile đổi giữa các tháng), nên có thể xuất hiện nhiều dòng cùng `station_id` và `year`.

## 4. Một bản ghi mẫu

[Madrid_AADT_AAWT_2025.geojson](treated/Madrid_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "1019",
    "year": 2025,
    "AADT": 58933.41579849013,
    "AAWT": 61529.16481854839,
    "AADT_aashto": 59029.79464789812,
    "s85": null,
    "savg": 65.29402188783254,
    "raw_name": "13XL49PM01",
    "raw_oneway": true,
    "raw_direction": null,
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "23061844",
    "osm_name": "Calle 30",
    "osm_type": "motorway",
    "osm_lanes": 3.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 90.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": "2026-10-25",
    "n_valid_days": 350,
    "n_expected_days": 365,
    "months_covered": 12,
    "dow_month_cells": 84,
    "coverage_known": true,
    "derivation_class": "computed_from_hourly",
    "network_scope": "unverified",
    "source_url": "https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        -3.69678272832403,
        40.38741180144547
      ],
      [
        -3.69670893310916,
        40.38734507198889
      ],
      [
        -3.696339957034808,
        40.387011424706
      ]
    ]
  }
}
```
