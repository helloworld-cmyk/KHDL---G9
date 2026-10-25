# Dữ liệu giao thông hài hòa

Bộ dữ liệu AADT/AAWT theo điểm đo hoặc đoạn đường cho 35 thành phố châu Âu, năm 2015–2025. Mỗi thành phố được xử lý bằng notebook trong `datasets/{Country}/{City}/`, ghi file theo năm vào `treated/`, rồi ghép lại ở đây.

## File

| File | Nội dung |
|---|---|
| `traffic_paper_v2.geojson.gz` | **Lớp 1:** dữ liệu theo schema chung, ghép 35 thành phố (157.382 dòng), thêm `city`, `country`; EPSG:4326 |
| `traffic_paper_v2_counts.csv` | Số dòng lớp 1 theo thành phố × năm |
| `traffic_paper_v2_dropped.csv` | Dòng bị bỏ khi ghép (8 dòng trùng y hệt, 1 hình học hỏng) và lý do |
| `traffic_clean.parquet` | **Lớp 2:** bảng sạch cho thống kê và ML (340.827 dòng; 183.007 dòng `ml_label_ok`) |
| `quality_by_city.csv` | Chất lượng từng thành phố: số dòng, năm, tỷ lệ thiếu, tỷ lệ ghép OSM, độ phủ, số dòng trùng khóa |
| `traffic_data_35_cities.geojson.gz` | Bản ghép cũ (161.050 dòng, 34 thành phố), giữ tạm cho các nhóm đang dùng; đọc bằng `gpd.read_file(gzip.open(path))` |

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
- Chuyển từ bản ghép cũ: thay `gpd.read_file("harmonized_traffic_data/traffic_data_35_cities.geojson.gz")` bằng `gpd.read_parquet("harmonized_traffic_data/traffic_clean.parquet")`.

## Lưu ý khi dùng

- **Lớp 1** để trực quan hóa và mô tả. **Lớp 2** để thống kê, xu hướng và ML: mỗi dòng là một bộ `(city, location_id, year, direction, metric_type)`, các chỉ tiêu `TR_*`, `2W_*` là dòng riêng.
- **Không trộn chỉ tiêu:** `AAWT_as_AADT` (Stockholm), `AADT_weekday_proxy` (Helsinki, Malmö), `AADT_modelled` (Amsterdam, Marseille) khác AADT; lọc theo `metric_type`.
- **`ml_label_ok`** loại số liệu mô hình hoặc do nhà cung cấp ước tính (phần lớn dòng UK), giá trị ngoài 2–200.000, dòng trùng khóa khác giá trị, và dòng theo chiều của Stockholm khi đã có dòng "Totalt". Với nhóm trùng khóa cùng giá trị (cờ `same_value_copies`, chủ yếu Montpellier và Madrid), chỉ dòng đầu là nhãn.
- **Chia train/test theo `location_id`** (hoặc theo `city`), không chia ngẫu nhiên theo dòng: chép AADT năm trước của cùng trạm đã đạt R² 0,92–0,995.
- **Lọc theo độ phủ:** thành phố có số liệu năm do nguồn công bố sẵn không có `months_covered`; lọc đúng là `df[df.months_covered.isna() | (df.months_covered >= 9)]`.
- **Hai cột oneway:** `osm_oneway` theo cách hiểu của code gốc (để so sánh), `osm_oneway_implied` theo quy ước OSM (để phân tích và làm đặc trưng).
- **Thuộc tính OSM** phản ánh ngày tải OSM (`osm_download_date`), không phải năm của số liệu.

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
| Luxembourg | Luxembourg | 2023–2025 | 524 | `AADT;AAWT` | observed | 100% |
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
