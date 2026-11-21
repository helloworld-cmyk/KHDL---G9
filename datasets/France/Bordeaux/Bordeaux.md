# Dữ liệu giao thông Bordeaux

**Nguồn dữ liệu gốc:**

- [Bordeaux Métropole — Comptage trafic](https://opendata.bordeaux-metropole.fr/explore/dataset/comptage_trafic_2019/)
- [Bordeaux Métropole — Capteurs de trafic](https://opendata.bordeaux-metropole.fr/explore/dataset/pc_capte_p/)

## 1. Trường đầu vào

- [comptage_trafic_2019.csv](raw/comptage_trafic_2019.csv) … [comptage_trafic_2025.csv](raw/comptage_trafic_2025.csv)
- [pc_capte_p.geojson](raw/pc_capte_p.geojson)

| Trường | Ý nghĩa |
|---|---|
| `IDENT` | Mã sensor trong các CSV `comptage_trafic_YYYY.csv` |
| `MJO_VAL`, `PL_VAL` | Lưu lượng trung bình ngày làm việc của tất cả xe và xe hạng nặng |
| `HPM_VAL`, `HPS_VAL`, `HPM_%`, `HPS_%`, `MJO_%`, `PL_%` | Lưu lượng giờ cao điểm và các chỉ số phần trăm đi kèm |
| `VIT_VAL`, `VIT_EVO`, `V85_VL`, `V85_PL` | Vận tốc trung bình, biến động và V85 theo nhóm xe |
| `NOM_VOIE`, `SENS_CIR`, `COMMENT` | Tên đường, hướng đo, ghi chú |
| `ident`, `gid`, `type`, `zone` | Mã sensor, mã bản ghi, thiết bị và vùng trong GeoJSON vị trí |
| `comptage_5m`, `cdate`, `mdate`, `code_commune`, `commune` | Số đếm 5 phút, thời gian tạo/cập nhật, mã và tên địa phương |
| `geo_point_2d`, `geometry` | Tọa độ và hình học điểm sensor |

Giá trị năm (`MJO_VAL`) là trung bình ngày làm việc tính trên tám tuần tham chiếu ngoài kỳ nghỉ học.

## 2. Quy trình xử lý

Theo [bordeaux.ipynb](bordeaux.ipynb):

1. **Nối dữ liệu nhiều năm.** Đọc bảy CSV `comptage_trafic_YYYY.csv` cho 2019–2025 bằng dấu `;`, thêm `year` theo tên file rồi nối các bảng theo hàng.

2. **Ghép vị trí sensor.** Đọc `pc_capte_p.geojson`; đổi `IDENT` thành `ident`, đặt mã này làm index ở cả hai bảng và nối `inner`. Bản ghi lưu lượng không tìm thấy mã sensor trong bảng vị trí bị loại.

3. **Làm sạch lưu lượng.** Đặt `MJO_% < 0` thành thiếu nhưng không dùng cột này để tính lưu lượng. Đặt `MJO_VAL <= 0` thành thiếu; sau khi đổi tên, bỏ dòng thiếu `AAWT`. Không loại dòng chỉ vì thiếu vận tốc hoặc lưu lượng xe hạng nặng.

4. **Chuẩn hóa thuộc tính.** Đổi `MJO_VAL` → `AAWT`, `PL_VAL` → `TR_AAWT`, `VIT_VAL` → `savg`, `NOM_VOIE` → `raw_name`, `SENS_CIR` → `raw_direction`, `type` → `raw_techno`. Giữ năm, hình học và các cột này, tạo GeoDataFrame EPSG:4326. `V85_VL`, `V85_PL` toàn trống nên không dùng.

5. **Ghép OSM một lần mỗi sensor.** Giữ dòng đầu của mỗi `ident`, gọi `points_matching` với `retries=2`: tải đường OSM của cả vùng trong một truy vấn (không chia ô, không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách.

6. **Đưa OSM về bảng nhiều năm.** Nối các cột OSM về bảng ban đầu theo `ident` (`inner`); mỗi sensor dùng chung kết quả OSM qua các năm. Gán `raw_oneway=True` cho mọi dòng vì mỗi sensor đo một chiều.

7. **Kiểm tra.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ dòng thiếu lưu lượng hoặc hình học, giữ `2 <= AAWT <= 200000`. Không bắt buộc có `TR_AAWT`, `savg` hoặc `osmid`.

8. **Xuất.** Đổi index `ident` → `station_id`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Bordeaux_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã sensor `ident` |
| `year` | Năm |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng xe hạng nặng ngày làm việc, lượt xe/ngày làm việc |
| `savg` | Vận tốc trung bình, km/h |
| `raw_name` | Tên đường từ nguồn |
| `raw_oneway` | `True`: sensor đo một chiều |
| `raw_direction` | Hướng đo `SENS_CIR` từ nguồn |
| `raw_techno` | Loại sensor (`BOUCLE`: vòng từ) |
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
| `metric_type` | `AAWT` |
| `geometry` | Điểm sensor, nằm ngoài properties |

`AADT_aashto`, `s85`, `raw_lanes`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Bordeaux.

## 4. Một bản ghi mẫu

[Bordeaux_AAWT_2025.geojson](treated/Bordeaux_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "Z11CT12",
    "year": 2025,
    "AAWT": 14500.0,
    "TR_AAWT": null,
    "AADT_aashto": null,
    "s85": null,
    "savg": null,
    "raw_name": "Bordeaux Blvd Roosevelt avant Jaurès",
    "raw_oneway": true,
    "raw_direction": "Sud > Nord",
    "raw_lanes": null,
    "raw_techno": "BOUCLE",
    "osmid": "590831289",
    "osm_name": "Boulevard du Président Franklin Roosevelt",
    "osm_type": "primary",
    "osm_lanes": 2.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 50.0,
    "osm_distance": 0.6976892414550895,
    "osm_nearest_distance": 0.6976892414550895,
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
    "source_url": "https://opendata.bordeaux-metropole.fr/explore/dataset/comptage_trafic_2019/ ; https://opendata.bordeaux-metropole.fr/explore/dataset/pc_capte_p/",
    "data_kind": "observed",
    "metric_type": "AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -0.5741,
      44.8157049
    ]
  }
}
```
