# Dữ liệu giao thông Rennes

**Nguồn dữ liệu gốc:**

- [Rennes Métropole — Comptages routiers, station](https://data.rennesmetropole.fr/explore/dataset/comptages-routiers-station/)

## 1. Trường đầu vào

- [comptages-routiers-station.geojson](raw/comptages-routiers-station.geojson)

| Trường | Ý nghĩa |
|---|---|
| `code_rm`, `annee` | Mã trạm, năm đo |
| `sens` | Hướng/làn đo: gộp hai chiều, từng chiều, làn 1 hoặc làn 2 |
| `nb_semaines`, `fiabilite`, `wms_time` | Số tuần thu thập, độ tin cậy, thời gian theo nguồn |
| `tmja_tv`, `tmja_pl` | Lưu lượng trung bình ngày năm: tất cả xe, xe hạng nặng |
| `v85_tv`, `v85_pl` | Vận tốc phân vị 85: tất cả xe, xe hạng nặng, km/h |
| `v_moyenne_tv`, `v_moyenne_pl` | Vận tốc trung bình: tất cả xe, xe hạng nặng, km/h |
| `debit_hpm_tv`, `debit_hpm_pl` | Lưu lượng giờ cao điểm sáng 8–9 giờ ngày thường |
| `debit_hps_tv`, `debit_hps_pl` | Lưu lượng giờ cao điểm chiều 17–18 giờ ngày thường |
| Các cột hậu tố `_formate`, `_carto` | Giá trị phục vụ hiển thị và bản đồ |
| `geo_point_2d`, `geo_shape`, `geometry` | Thông tin vị trí/hình học |

## 2. Quy trình xử lý

Theo [rennes.ipynb](rennes.ipynb):

1. **Đọc dữ liệu.** Đọc GeoJSON trạm đếm; bỏ các dòng `sens` là `Voie 1`, `Voie 2` (đếm theo làn).

2. **Chọn hướng đo.** Xét từng cặp `code_rm`, `annee`:
   - Có `Sens cumulés` (tổng hai chiều): giữ dòng này.
   - Không có tổng nhưng có đúng hai chiều: tạo một dòng `Sens cumulés`, cộng `tmja_tv`, `tmja_pl`, lấy trung bình `v85_*`, `v_moyenne_*`; hình học lấy từ dòng đầu.
   - Chỉ có một chiều: giữ dòng đó.

3. **Chuẩn hóa cột.** `raw_oneway=False` với `Sens cumulés`, `True` với một chiều. Đổi `tmja_tv` → `AADT`, `tmja_pl` → `TR_AADT`, `v85_tv` → `s85`, `v85_pl` → `TR_s85`, `v_moyenne_tv` → `savg`, `v_moyenne_pl` → `TR_savg`, `sens` → `raw_direction`. Bỏ dòng thiếu `AADT` hoặc hình học; `raw_direction` để thiếu với tổng hai chiều.

4. **Ghép OSM.** Lấy một dòng cho mỗi vị trí, gọi `points_matching`: tải đường OSM của cả vùng trong một truy vấn (không cache), tìm đường trong bán kính 3 m, tăng mỗi lần 3 m đến 18 m, chọn theo hạng đường rồi đến khoảng cách. Nối kết quả về mọi năm theo `code_rm` (`inner`).

5. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

6. **Xuất.** Đổi `code_rm` → `station_id`, `annee` → `year`, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Rennes_AADT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã trạm `code_rm` |
| `year` | Năm đo |
| `AADT` | Lưu lượng trung bình ngày năm (TMJA), lượt xe/ngày |
| `TR_AADT` | TMJA xe hạng nặng, lượt xe/ngày |
| `TR_s85` | V85 xe hạng nặng, km/h |
| `TR_savg` | Vận tốc trung bình xe hạng nặng, km/h |
| `s85` | V85 tất cả xe, km/h |
| `savg` | Vận tốc trung bình tất cả xe, km/h |
| `raw_oneway` | `False` với tổng hai chiều, `True` với một chiều |
| `raw_direction` | Chiều đo từ nguồn; thiếu với tổng hai chiều |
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
| `geometry` | Điểm trạm, nằm ngoài properties |

`AADT_aashto`, `raw_name`, `raw_lanes`, `raw_techno`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Rennes.

## 4. Một bản ghi mẫu

[Rennes_AADT_2025.geojson](treated/Rennes_AADT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "FSB35.A",
    "year": 2025,
    "AADT": 4309.9,
    "TR_AADT": 54.4,
    "TR_s85": 38.7,
    "TR_savg": 31.1,
    "AADT_aashto": null,
    "s85": 39.8,
    "savg": 33.3,
    "raw_name": null,
    "raw_oneway": true,
    "raw_direction": "Nord-Sud / Ouest-Est",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "391932972",
    "osm_name": "Avenue Aristide Briand",
    "osm_type": "primary",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
    "osm_distance": 2.5509664876712197,
    "osm_nearest_distance": 2.5509664876712197,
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
    "source_url": "https://data.rennesmetropole.fr/explore/dataset/comptages-routiers-station/",
    "data_kind": "observed",
    "metric_type": "AADT",
    "quality_flags": null
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -1.670670703426848,
      48.110220184896164
    ]
  }
}
```
