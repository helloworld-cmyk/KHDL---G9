# Dữ liệu giao thông hài hòa

Bộ dữ liệu AADT/AAWT theo điểm đo hoặc đoạn đường cho 35 thành phố châu Âu, năm 2015–2025. Mỗi thành phố được xử lý bằng notebook trong `datasets/{Country}/{City}/`, ghi file theo năm vào `treated/`, rồi ghép lại ở đây.

## File

| File | Nội dung |
|---|---|
| `traffic_paper_v2.geojson.gz` | **Lớp 1:** dữ liệu theo schema chung, ghép 35 thành phố (158.278 dòng), thêm `city`, `country`; EPSG:4326 |
| `traffic_paper_v2_counts.csv` | Số dòng lớp 1 theo thành phố × năm |
| `traffic_paper_v2_dropped.csv` | Dòng bị bỏ khi ghép (8 dòng trùng y hệt, 1 hình học hỏng) và lý do |
| `traffic_clean.parquet` | **Lớp 2:** bảng sạch cho thống kê và ML (344.193 dòng; 186.373 dòng `ml_label_ok`) |
| `quality_by_city.csv` | Chất lượng từng thành phố: số dòng, năm, tỷ lệ thiếu, tỷ lệ ghép OSM, độ phủ, số dòng trùng khóa |
| [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md) | Ý nghĩa từng cột của lớp 1, lớp 2 và các cờ chất lượng |

Tạo lại từ gốc repository:

```powershell
python -m assets.check_treated --all
python -m assets.merge_treated
python -m assets.build_dataset
```

## Đọc dữ liệu

```python
import geopandas as gpd
from assets.build_dataset import read_merged

layer1 = read_merged("harmonized_traffic_data/traffic_paper_v2.geojson.gz")  # đúng kiểu cột của schema
clean = gpd.read_parquet("harmonized_traffic_data/traffic_clean.parquet")
labels = clean[clean.ml_label_ok]
```

- `gpd.read_file` thuần đọc cột bool có ô rỗng thành `1.0/0.0/NaN`; `read_merged` (file ghép) và `assets.schema.read_treated` (file từng thành phố) trả về đúng kiểu.
- Không cần hình học thì đọc lớp 2 bằng `pandas.read_parquet`.

## Lưu ý khi dùng

- **Lớp 1** để trực quan hóa và mô tả. **Lớp 2** để thống kê, xu hướng và ML: mỗi dòng là một bộ `(city, location_id, year, direction, metric_type)`, các chỉ tiêu `TR_*`, `2W_*` là dòng riêng.
- **Không trộn chỉ tiêu:** `AAWT_as_AADT` (Stockholm), `AADT_weekday_proxy` (Helsinki, Malmö), `AADT_modelled` (Amsterdam, Marseille) khác AADT; lọc theo `metric_type`.
- **`ml_label_ok`** loại số liệu mô hình hoặc do nhà cung cấp ước tính (phần lớn dòng UK), giá trị ngoài 2–200.000, dòng trùng khóa khác giá trị, và dòng theo chiều của Stockholm khi đã có dòng "Totalt". Với nhóm trùng khóa cùng giá trị (cờ `same_value_copies`, chủ yếu Montpellier và Madrid), chỉ dòng đầu là nhãn.
- **Chia train/test theo `location_id`** (hoặc theo `city`), không chia ngẫu nhiên theo dòng: chép AADT năm trước của cùng trạm đã đạt R² 0,92–0,995.
- **Lọc theo độ phủ:** thành phố có số liệu năm do nguồn công bố sẵn không có `months_covered`; lọc đúng là `df[df.months_covered.isna() | (df.months_covered >= 9)]`. `months_covered` đếm tháng có ít nhất 1 ngày hợp lệ, nên 113 nhãn `AADT` qua bộ lọc này vẫn có dưới 180 ngày hợp lệ (Berlin 55, Madrid 42, Paris 15, Zurich 1); xem thêm `n_valid_days` khi cần.
- **Thống kê không gian và bản đồ:** lớp 1 và lớp 2 có các bản sao cùng giá trị của một số đo (`same_value_copies`, chủ yếu Montpellier và Madrid), ở Madrid phần lớn trùng cả vị trí. Trước khi tính Moran's I, LISA hay vẽ bản đồ, lọc `ml_label_ok` hoặc bỏ trùng theo `(city, location_id, year, direction, metric_type)`.
- **Hai cột oneway:** `osm_oneway` theo cách hiểu của code gốc (để so sánh), `osm_oneway_implied` theo quy ước OSM (để phân tích và làm đặc trưng).
- **Thuộc tính OSM** phản ánh ngày tải OSM (`osm_download_date`), không phải năm của số liệu.

## Nhãn AADT cho mô hình

```python
cov = clean.months_covered.isna() | (clean.months_covered >= 9)
labels = clean[clean.ml_label_ok & (clean.metric_type == "AADT") & cov]
```

| Thành phố | Năm | Dòng nhãn | `location_id` | `whole_road` | `one_direction` | `both_on_oneway_way` | `unknown` |
|---|---|---|---|---|---|---|---|
| Madrid | 2022–2025 | 17.700 | 4.787 | 61% | 39% | 0% | 0% |
| London | 2015–2025 | 8.046 | 2.587 | 69% | 0% | 30% | 1% |
| Brno | 2015–2023 | 5.296 | 589 | 0% | 0% | 0% | 100% |
| Oslo | 2015–2025 | 4.216 | 861 | 52% | 48% | 0% | 0% |
| Rennes | 2015–2025 | 4.062 | 2.133 | 71% | 1% | 28% | 1% |
| Montpellier | 2015–2025 | 3.672 | 1.746 | 78% | 5% | 17% | 0% |
| Hamburg | 2015–2025 | 3.429 | 364 | 48% | 0% | 50% | 1% |
| Rouen | 2015–2025 | 2.485 | 1.747 | 90% | 1% | 9% | 0% |
| Barcelona | 2017–2025 | 2.118 | 509 | 63% | 23% | 14% | 0% |
| Zurich | 2015–2025 | 1.888 | 214 | 47% | 53% | 0% | 0% |
| Paris | 2023 | 1.556 | 1.556 | 57% | 43% | 0% | 0% |
| Luxembourg | 2016–2025 | 1.366 | 218 | 81% | 0% | 12% | 7% |
| Birmingham | 2015–2025 | 1.155 | 329 | 72% | 0% | 26% | 2% |
| Vienna | 2016–2025 | 684 | 71 | 57% | 3% | 37% | 3% |
| Manchester | 2015–2025 | 656 | 228 | 63% | 0% | 35% | 2% |
| Glasgow | 2015–2025 | 646 | 206 | 24% | 0% | 72% | 4% |
| Dublin | 2023 | 545 | 545 | 70% | 0% | 28% | 1% |
| Geneva | 2015–2025 | 525 | 525 | 47% | 53% | 0% | 0% |
| Copenhagen | 2015–2025 | 482 | 482 | 61% | 0% | 36% | 3% |
| Cardiff | 2015–2025 | 463 | 136 | 76% | 0% | 24% | 0% |
| Berlin | 2023–2024 | 358 | 202 | 72% | 28% | 0% | 0% |
| Edinburgh | 2015–2025 | 329 | 118 | 54% | 0% | 41% | 5% |
| Grenoble | 2022 | 113 | 113 | 67% | 33% | 0% | 0% |
| Milan | 2023–2024 | 80 | 40 | 70% | 30% | 0% | 0% |
| Lisbon | 2022–2023 | 12 | 3 | 33% | 67% | 0% | 0% |
| **Tổng** | | **61.882** | **20.309** | | | | |

- Không có nhãn `AADT`:
  - chỉ có `AAWT`: Bordeaux, Lille, Lyon, Toulouse, Valencia;
  - chỉ tiêu khác: Stockholm (`AAWT_as_AADT`), Helsinki và Malmö (`AADT_weekday_proxy`);
  - số liệu mô hình: Amsterdam, Marseille.
- Brno không có thông tin chiều đếm nên toàn bộ `flow_scope` là `unknown`.
- Lọc độ phủ bỏ 1.033 dòng Madrid, 397 Barcelona, 331 Paris, 134 Zurich, 65 Berlin, 54 Luxembourg, 20 Lisbon và 1 Dublin.

## Chuỗi trạm qua nhiều năm

Chuỗi là một cặp `(location_id, direction)` của một `metric_type`, chỉ lấy mã của nguồn và bỏ các dòng có cờ ảnh hưởng tới so sánh giữa các năm:

```python
flags = clean.quality_flags.fillna("")
panel = clean[
    clean.ml_label_ok
    & ~clean.metric_type.str.match(r"^(TR|2W)_")
    & (clean.months_covered.isna() | (clean.months_covered >= 9))
    & (clean.location_id_kind == "source_id")
    & ~flags.str.contains("not_for_trend|id_not_stable_across_years|station_moved|partial_year_jan_nov")
]
```

| Thành phố | `metric_type` | Năm | Chuỗi | ≥ 5 năm | Đủ 2019–2022 |
|---|---|---|---|---|---|
| London | `AADT` | 2015–2025 | 2.464 | 684 | 226 |
| Brno | `AADT` | 2015–2023 | 589 | 589 | 587 |
| Stockholm | `AAWT_as_AADT` | 2015–2025 | 3.718 | 542 | 461 |
| Oslo | `AADT` | 2015–2025 | 861 | 412 | 350 |
| Hamburg | `AADT` | 2015–2025 | 364 | 362 | 192 |
| Bordeaux | `AAWT` | 2019–2025 | 580 | 337 | 292 |
| Zurich | `AADT` | 2015–2025 | 211 | 181 | 152 |
| Montpellier | `AADT` | 2015–2025 | 1.888 | 152 | 127 |
| Malmo | `AADT_weekday_proxy` | 2015–2025 | 790 | 147 | 39 |
| Barcelona | `AADT` | 2017–2025 | 678 | 143 | 20 |
| Luxembourg | `AADT` | 2016–2025 | 191 | 139 | 58 |
| Rennes | `AADT` | 2015–2025 | 2.186 | 124 | 66 |
| Lille | `AAWT` | 2015–2025 | 6.506 | 108 | 3 |
| Birmingham | `AADT` | 2015–2025 | 296 | 105 | 19 |
| Rouen | `AADT` | 2015–2025 | 1.746 | 85 | 0 |
| Vienna | `AADT` | 2016–2025 | 71 | 71 | 71 |
| Manchester | `AADT` | 2015–2025 | 220 | 59 | 12 |
| Helsinki | `AADT_weekday_proxy` | 2015–2024 | 55 | 55 | 55 |
| Glasgow | `AADT` | 2015–2025 | 186 | 53 | 7 |
| Cardiff | `AADT` | 2015–2025 | 110 | 47 | 7 |
| Valencia | `AAWT` | 2016–2022 | 32 | 32 | 30 |
| Edinburgh | `AADT` | 2015–2025 | 101 | 24 | 3 |

- Mỗi thành phố lấy một chỉ tiêu, theo thứ tự ưu tiên `AADT`, `AAWT_as_AADT`, `AADT_weekday_proxy`, `AAWT`.
- Thành phố UK chỉ còn năm có đếm thật; năm DfT ước tính không có `ml_label_ok`.
- Brno: mỗi đoạn có giá trị cho mọi năm do nguồn công bố sẵn (`provider_annual`); cách nguồn tạo số liệu chưa được xác minh.
- Luxembourg: mạng đếm trong vùng FUA tăng từ khoảng 110 trạm (2016–2020) lên khoảng 180 (từ 2021); so sánh cấp thành phố theo năm cần dùng tập trạm cố định.
- `station_moved` loại cả chuỗi của mã. Ở Zurich, Luxembourg và Madrid phần lớn là tọa độ được cập nhật, lưu lượng vẫn liên tục; có thể giữ lại các chuỗi này để kiểm tra độ nhạy.
- Không dùng cho xu hướng:
  - Copenhagen (`not_for_trend`) và Geneva (`id_not_stable_across_years`): nguồn chỉ giữ lần đếm gần nhất của mỗi điểm;
  - Lyon: nguồn chỉ giữ năm đếm gần nhất;
  - Toulouse: mã trạm có tối đa 3 năm;
  - Madrid, Berlin, Milan, Lisbon, Paris, Dublin, Grenoble: dưới 5 năm;
  - Amsterdam, Marseille: số liệu mô hình.

## 35 thành phố

| Quốc gia | Thành phố | Năm | Dòng lớp 1 | `metric_type` | `data_kind` | `ml_label_ok` (lớp 2) |
|---|---|---|---|---|---|---|
| Austria | Vienna | 2016–2025 | 684 | `AADT;AAWT` | observed | 100% |
| Czechia | Brno | 2015–2023 | 5.296 | `AADT` | observed | 100% |
| Denmark | Copenhagen | 2015–2025 | 482 | `AADT` | observed | 100% |
| Finland | Helsinki | 2015–2024 | 560 | `AADT_weekday_proxy` | proxy | 100% |
| France | Bordeaux | 2019–2025 | 2.774 | `AAWT` | observed | 100% |
| France | Grenoble | 2022 | 113 | `AADT` | observed | 100% |
| France | Lille | 2015–2025 | 8.441 | `AAWT` | observed | 100% |
| France | Lyon | 2019–2024 | 1.695 | `AAWT` | observed | 100% |
| France | Marseille | 2020 | 10.393 | `AADT_modelled` | modelled | 0% |
| France | Montpellier | 2015–2025 | 16.285 | `AADT;AAWT` | observed | 22% |
| France | Paris | 2023 | 1.887 | `AADT;AAWT` | observed | 100% |
| France | Rennes | 2015–2025 | 4.062 | `AADT` | observed | 100% |
| France | Rouen | 2015–2025 | 2.485 | `AADT;AAWT` | observed | 100% |
| France | Toulouse | 2018–2023 | 5.376 | `AAWT` | observed | 87% |
| Germany | Berlin | 2023–2024 | 423 | `AADT;AAWT` | observed | 100% |
| Germany | Hamburg | 2015–2025 | 3.429 | `AADT;AAWT` | observed | 100% |
| Ireland | Dublin | 2023 | 546 | `AADT;AAWT` | observed | 100% |
| Italy | Milan | 2023–2024 | 80 | `AADT;AAWT` | observed | 100% |
| Luxembourg | Luxembourg | 2016–2025 | 1.420 | `AADT;AAWT` | observed | 100% |
| Netherlands | Amsterdam | 2019; 2025 | 9.790 | `AADT_modelled` | modelled | 0% |
| Norway | Oslo | 2015–2025 | 4.216 | `AADT` | observed | 100% |
| Portugal | Lisbon | 2021–2024 | 32 | `AADT;AAWT` | observed | 100% |
| Spain | Barcelona | 2017–2025 | 2.515 | `AADT;AAWT` | observed | 100% |
| Spain | Madrid | 2022–2025 | 19.563 | `AADT;AAWT` | observed | 96% |
| Spain | Valencia | 2016–2022 | 222 | `AAWT` | observed | 100% |
| Sweden | Malmo | 2015–2025 | 2.135 | `AADT_weekday_proxy` | proxy | 100% |
| Sweden | Stockholm | 2015–2025 | 17.740 | `AAWT_as_AADT` | observed | 53% |
| Switzerland | Geneva | 2015; 2017; 2019; 2021–2025 | 525 | `AADT;AAWT` | observed | 100% |
| Switzerland | Zurich | 2015–2025 | 2.022 | `AADT;AAWT` | observed | 100% |
| United Kingdom | Birmingham | 2015–2025 | 2.694 | `AADT` | observed | 43% |
| United Kingdom | Cardiff | 2015–2025 | 1.019 | `AADT` | observed | 45% |
| United Kingdom | Edinburgh | 2015–2025 | 1.164 | `AADT` | observed | 28% |
| United Kingdom | Glasgow | 2015–2025 | 2.236 | `AADT` | observed | 29% |
| United Kingdom | London | 2015–2025 | 23.893 | `AADT` | observed | 34% |
| United Kingdom | Manchester | 2015–2025 | 2.081 | `AADT` | observed | 32% |

`data_kind` ở đây là mức thành phố; với UK, cách DfT tạo số liệu của từng dòng nằm ở `raw_techno` và `quality_flags`. Chi tiết nguồn và cách xử lý của từng thành phố nằm trong `datasets/{Country}/{City}/{City}.md`.
