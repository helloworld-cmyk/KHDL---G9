# Từ điển dữ liệu

Schema chung nằm ở [`assets/schema.py`](../assets/schema.py). Cách đọc file và lưu ý khi dùng xem [README.md](README.md).

## Lớp 1

File từng thành phố `datasets/{Country}/{City}/treated/{City}_{AADT|AAWT|AADT_AAWT}_{year}.geojson` và file ghép `traffic_paper_v2.geojson.gz` (thêm `city`, `country`). EPSG:4326.

### Cột gốc

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `AADT`, `AAWT` | số thực | Lưu lượng trung bình ngày năm / ngày làm việc (xe/ngày). Định nghĩa thật của từng thành phố nằm ở `metric_type` |
| `TR_*`, `2W_*` | số thực | Xe nặng / xe hai bánh: lưu lượng (`TR_AADT`…), tỷ lệ % (`TR_pct_*`), tốc độ (`TR_savg`, `TR_s85`) |
| `s85`, `savg` | số thực | Tốc độ phân vị 85 và trung bình (km/h) |
| `raw_name`, `raw_direction`, `raw_lanes`, `raw_techno` | chuỗi / số thực | Tên, hướng, số làn, cách đo theo nguồn |
| `raw_oneway` | bool hoặc rỗng | `True`: số đo một chiều; `False`: cả hai chiều |
| `osmid`, `osm_name`, `osm_type`, `osm_lanes`, `osm_maxspeed`, `osm_distance` | chuỗi / số thực | Đường OSM được ghép. `osm_distance` tính bằng mét (AEQD đặt tâm tại cảm biến), chỉ có ở dữ liệu dạng điểm |
| `osm_oneway` | bool hoặc rỗng | Theo code gốc: tag `oneway`; không có tag nhưng có `lanes:forward` + `lanes:backward` → `False`; còn lại để trống. Không điền khuyết |
| `geometry` | Point / LineString | Vị trí của nguồn (theo `geometry_type` trong `assets/cities_metadata.csv`), không thay bằng đường OSM |

### Cột bổ sung

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `station_id` | chuỗi | Mã của nguồn, là khóa `groupby` của notebook. Rỗng khi nguồn không có mã (Marseille) |
| `year` | số nguyên | Năm của số liệu, 2015–2025 |
| `n_valid_days`, `n_expected_days` | số nguyên | Số ngày đủ dữ liệu mà `hourly_to_aadt` dùng / số ngày của năm |
| `months_covered`, `dow_month_cells` | số nguyên | Số tháng có ít nhất 1 ngày hợp lệ; số ô tháng × thứ (tối đa 84) |
| `AADT_aashto` | số thực | AADT theo FHWA TMG 2022 phụ lục L, chỉ có khi đủ 84 ô |
| `coverage_known` | bool | Có thông tin độ phủ hay không. Thành phố có số liệu năm do nguồn công bố sẵn thì không có |
| `osm_oneway_implied` | bool hoặc rỗng | Quy ước OSM: không có tag là hai chiều, trừ `motorway`, `motorway_link` và vòng xuyến |
| `osm_nearest_distance`, `osm_n_candidates`, `importance_override` | số / bool | Chẩn đoán bước ghép điểm: khoảng cách tới đường gần nhất, số đường trong vùng tìm, đường được chọn không phải đường gần nhất |
| `osm_download_date` | ngày | Ngày tải OSM; thuộc tính OSM phản ánh ngày này, không phải năm của số liệu |
| `metric_type` | chuỗi | Chỉ tiêu thật: `AADT;AAWT`, `AAWT_as_AADT` (Stockholm), `AADT_weekday_proxy` (Malmö, Helsinki), `AADT_modelled` (Amsterdam, Marseille)… |
| `data_kind` | chuỗi | `observed`, `provider_estimated`, `modelled`, `proxy` |
| `derivation_class` | chuỗi | `computed_from_hourly`, `computed_from_daily`, `computed_from_monthly`, `provider_annual`, `provider_model`, `representative_day` |
| `network_scope`, `source_url` | chuỗi | Mạng đo, nguồn (`unverified` khi chưa xác minh) |
| `quality_flags` | chuỗi | Các cờ, phân tách bằng `;` |

## Lớp 2 (`traffic_clean.parquet`)

Mỗi dòng ứng với một bộ `(city, location_id, year, direction, metric_type)`.

| Cột | Ý nghĩa |
|---|---|
| `city`, `country`, `year`, `data_kind` | Lấy từ lớp 1 |
| `location_id`, `location_id_kind` | Mã của nguồn (`source_id`); nếu nguồn không có mã thì là ô lưới 10 m (EPSG:3035) của điểm đại diện kèm hướng (`geometry_derived`) |
| `direction` | `both` (đếm cả hai chiều), giá trị `raw_direction` (đếm một chiều) hoặc `unknown` |
| `metric_type`, `value` | Chỉ tiêu và giá trị (xe/ngày). `TR_*`, `2W_*` là dòng riêng, ví dụ `TR_AADT`, `TR_AAWT_as_AADT` |
| `flow_scope`, `flow_scope_source` | Xem bảng dưới |
| `osm_*`, `osm_match_status` | Lấy từ lớp 1. `osm_match_status`: `matched`, `no_candidate`, `not_run` |
| `n_valid_days`, `n_expected_days`, `months_covered`, `coverage_known` | Lấy từ lớp 1 |
| `s85`, `savg`, `tr_pct`, `tr_savg`, `tr_s85` | Chỉ có ở dòng tổng lưu lượng; không quy đổi % thành xe/ngày |
| `geometry`, `lon`, `lat` | `lon`, `lat` là điểm đại diện (điểm giữa nếu là đường), dùng để hiển thị |
| `quality_flags` | Cờ của lớp 1, thêm `duplicate_key`, `same_value_copies`, `station_moved`, `multi_geometry_id` |
| `ml_label_ok` | Dòng dùng được làm nhãn huấn luyện |

`flow_scope` ghép từ số đo một chiều hay hai chiều (`raw_oneway`, thiếu thì lấy `direction` cấp thành phố; nguồn ghi ở `flow_scope_source`) và đường một chiều hay hai chiều (`osm_oneway_implied`):

| Số đo | Đường | `flow_scope` |
|---|---|---|
| hai chiều | hai chiều | `whole_road` |
| hai chiều | một chiều | `both_on_oneway_way` (ví dụ đường đôi vẽ thành hai way) |
| một chiều | hai chiều hoặc chưa biết | `one_direction` |
| một chiều | một chiều | `whole_road` |
| chưa biết | bất kỳ | `unknown` |

Giá trị không bị chia đôi hay nhân đôi theo `flow_scope`.

`ml_label_ok = True` khi đủ mọi điều kiện:
- năm trong 2015–2025;
- `data_kind` không phải `modelled` hay `provider_estimated`;
- dòng tổng có giá trị trong 2–200.000; dòng `TR_*`, `2W_*` có giá trị ≥ 0 và không lớn hơn dòng tổng cùng khóa;
- có hình học và `location_id`;
- không trùng khóa, hoặc là dòng đầu (theo thứ tự lớp 1) của một nhóm `same_value_copies`;
- không phải dòng theo chiều của một trạm-năm đã có dòng tổng hai chiều (`source_total_of_directions`).

Dòng proxy vẫn có thể là `True`; lọc thêm theo `metric_type` khi cần.

## Cờ (`quality_flags`)

| Cờ | Ý nghĩa |
|---|---|
| `not_for_trend` | Copenhagen: nguồn chỉ giữ lần đếm mới nhất của mỗi mã đếm, mỗi mã chỉ còn một năm |
| `id_not_stable_across_years` | Geneva: nguồn chỉ giữ năm đếm gần nhất của mỗi điểm, mỗi mã chỉ có một năm |
| `partial_year_jan_nov` | Milan 2024: chỉ có tháng 1–11, không ngoại suy |
| `network_change` | Luxembourg 2025: không còn nhóm máy đếm PC |
| `single_day_count_expanded`, `carried_forward`, `derived_from_neighbour` | UK: cách DfT tạo số liệu (`assets/derivation_map.csv`) |
| `coordinate_corrected` | Glasgow: tọa độ đã sửa |
| `source_total_of_directions` | Stockholm: dòng "Totalt" (tổng hai chiều) |
| `duplicate_key` | Lớp 2: trùng khóa; giữ mọi dòng, không lấy trung bình, `ml_label_ok = False` (trừ `same_value_copies`) |
| `same_value_copies` | Lớp 2: các dòng trùng khóa cùng giá trị và cùng `osmid`, tức bản sao của một số đo trên nhiều đoạn đường (Montpellier, Madrid, Marseille, Toulouse); chỉ dòng đầu là nhãn |
| `station_moved` | Lớp 2: cùng mã nguồn và hướng, mỗi năm một vị trí, nhưng vị trí giữa các năm lệch quá 18 m. Cờ gắn cho mọi năm của mã. Ở Zurich, Luxembourg và Madrid phần lớn là tọa độ được cập nhật, lưu lượng vẫn liên tục |
| `multi_geometry_id` | Lớp 2: một mã nguồn có nhiều vị trí cách nhau quá 18 m trong cùng một năm (một mã gắn nhiều đoạn đường); không gắn `station_moved` |
