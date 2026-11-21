# Dữ liệu giao thông Barcelona

**Nguồn dữ liệu gốc:**

- [Open Data BCN — Aforaments detall](https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id=aforaments-detall)
- [Open Data BCN — Aforaments descriptiu](https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id=aforaments-descriptiu)

## 1. Trường đầu vào

- `raw/official_aforaments/YYYY_values.csv`, 2017–2025: lưu lượng trung bình ngày của từng máy đếm theo tháng và nhóm ngày
- `raw/official_aforaments/YYYY_equipment.csv`, 2017–2025: danh mục máy đếm và tọa độ
- [official_aforaments.json](raw/official_aforaments.json): danh sách file, URL và SHA-256; [collect_official_aforaments.py](collect_official_aforaments.py) tải lại từ API

| Trường | Ý nghĩa |
|---|---|
| `Id_aforament` | Mã máy đếm; khóa nối hai bảng |
| `Any`, `Mes` | Năm, tháng |
| `Codi_tipus_dia`, `Desc_tipus_dia` | Nhóm ngày: 1 thứ Hai, 2 thứ Ba–Năm, 3 thứ Sáu, 4 thứ Bảy, 5 Chủ nhật |
| `Valor_IMD` | Lưu lượng trung bình ngày (IMD) của máy đếm trong tháng và nhóm ngày |
| `Desc_aforament` | Tên máy đếm, hướng ghi trong ngoặc cuối |
| `Codi_tipus_aforament`, `Desc_tipus_aforament` | Loại máy đếm: 1 giao thông, 3 đường vành đai, còn lại là xe đạp |
| `Num_carrils` | Số làn |
| `Codi_tipus_equip_mesura`, `Desc_tipus_equip_mesura` | Thiết bị đo (`Espira` vòng từ, `Infraroig`, `Visió Artificial`) |
| `Longitud`, `Latitud`, `X_ETRS89`, `Y_ETRS89` | Tọa độ WGS84 và ETRS89 |
| `Codi_districte`, `Codi_Barri` | Mã quận và phường |

## 2. Quy trình xử lý

Theo [barcelona.ipynb](barcelona.ipynb):

1. **Đọc dữ liệu.** Với mỗi năm 2015–2025 có `YYYY_values.csv`, đọc file giá trị và danh mục máy đếm, kiểm tra SHA-256 với `.metadata.json` đi kèm.

2. **Chuẩn bị ô tháng × nhóm ngày.** Giữ dòng của đúng năm, tháng 1–12, nhóm ngày 1–5 và có `Valor_IMD`; dừng nếu một máy đếm có nhiều giá trị cho cùng tháng và nhóm ngày. Mỗi ô nhận trọng số là số ngày lịch thuộc nhóm đó trong tháng, tính cả ngày lễ.

3. **Tính AAWT và AADT.** `AAWT` là trung bình có trọng số của các ô nhóm 1–3 (thứ Hai–Sáu), `AADT` là trung bình có trọng số của các ô nhóm 1–5. Tháng thiếu một nhóm ngày nào bị bỏ (cần đủ 3 nhóm cho `AAWT`, đủ 5 nhóm cho `AADT`); `months_covered` là số tháng dùng cho `AADT`.

4. **Gắn máy đếm.** Chỉ giữ máy đếm loại 1 và 3 (bỏ xe đạp); dừng nếu một máy có nhiều vị trí. Nối với số liệu năm theo `Id_aforament` (`inner`, một-một), tạo điểm từ `Longitud`, `Latitud`.

5. **Chuẩn hóa cột.** `station_id` là `Id_aforament`; `Desc_aforament` → `raw_name`; `raw_direction` là chữ trong ngoặc cuối của tên, `raw_oneway=True` khi có hướng, thiếu khi không; `Num_carrils` → `raw_lanes`; `Desc_tipus_equip_mesura` → `raw_techno`; `coverage_known=True`.

6. **Ghép OSM.** Lấy một dòng cho mỗi vị trí, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo hình học (`inner`).

7. **Kiểm tra.** `validate_dataset` kiểm tra `AAWT`: bỏ thiếu `AAWT` hoặc hình học, giữ `2 <= AAWT <= 200000`.

8. **Xuất.** `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Barcelona_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã máy đếm `Id_aforament` |
| `year` | Năm |
| `AADT` | Trung bình IMD năm theo trọng số số ngày, mọi nhóm ngày, lượt xe/ngày |
| `AAWT` | Trung bình IMD năm theo trọng số số ngày, thứ Hai–Sáu, lượt xe/ngày |
| `raw_name` | Tên máy đếm `Desc_aforament` |
| `raw_oneway` | `True` khi tên máy đếm ghi hướng; thiếu khi không |
| `raw_direction` | Hướng trong ngoặc cuối của tên |
| `raw_lanes` | Số làn `Num_carrils` |
| `raw_techno` | Thiết bị đo `Desc_tipus_equip_mesura` |
| `months_covered` | Số tháng đủ năm nhóm ngày, dùng cho `AADT` |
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
| `coverage_known` | `True`: biết số ngày đo |
| `derivation_class` | `computed_from_monthly` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `geometry` | Điểm máy đếm, nằm ngoài properties |

`AADT_aashto`, `s85`, `savg`, `n_valid_days`, `n_expected_days`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Barcelona.

Nguồn không cho biết ngày lễ được xếp vào nhóm ngày nào; vì trọng số tính cả ngày lễ vào thứ Hai–Sáu, `AAWT` có thể cao hơn khoảng 2%. Số máy đếm thay đổi mạnh giữa các năm (2021–2024 ít hơn hẳn).

## 4. Một bản ghi mẫu

[Barcelona_AADT_AAWT_2025.geojson](treated/Barcelona_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "14-SMD-2",
    "year": 2025,
    "AADT": 67519.41391941391,
    "AAWT": 69459.6530612245,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "RONDA DE DALT - SANT GERVASI (Trinitat)",
    "raw_oneway": true,
    "raw_direction": "Trinitat",
    "raw_lanes": 3.0,
    "raw_techno": "Espira",
    "osmid": "1393379510",
    "osm_name": "Ronda de Dalt",
    "osm_type": "trunk",
    "osm_lanes": 3.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 80.0,
    "osm_distance": 3.7555671033300912,
    "osm_nearest_distance": 3.7555671033300912,
    "osm_n_candidates": 1,
    "importance_override": false,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": 9,
    "dow_month_cells": null,
    "coverage_known": true,
    "derivation_class": "computed_from_monthly",
    "network_scope": "unverified",
    "source_url": "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id=aforaments-detall",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      2.1263,
      41.4107
    ]
  }
}
```
