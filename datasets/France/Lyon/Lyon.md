# Dữ liệu giao thông — Lyon

## Phạm vi xử lý

- Notebook xử lý: [lyon.ipynb](lyon.ipynb).
- Dữ liệu đầu vào: [raw/metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json](raw/metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json).
- Thuộc tính đường được bổ sung từ OpenStreetMap qua [map_matching_OSM.py](../../../assets/map_matching_OSM.py).

Notebook sử dụng trường lưu lượng trung bình ngày làm việc `moyennejoursouvrable`, tổng hợp theo mã điểm đo và năm tham chiếu, chuẩn hóa thành `AAWT`. Đơn vị lưu lượng là lượt xe/ngày làm việc. Đầu ra hiện có **6 file cho 2019–2024**, tổng cộng **1.695 điểm**; không có dữ liệu năm 2025 hoặc 2026 trong raw hiện tại.

Năm trong file đầu ra được xác định bằng `anneereference`.

## Dữ liệu đầu vào

File `.json` có nội dung GeoJSON `FeatureCollection`, nên đọc trực tiếp bằng `gpd.read_file` mà không cần đổi đuôi. Bảng đọc được có **2.799 dòng, 16 cột**, hình học `Point`, CRS nguồn **EPSG:4171 (RGF93 v1)**.

| Trường | Ý nghĩa / cách dùng trong notebook |
|---|---|
| `id`, `gid` | Định danh bản ghi nguồn; không xuất cuối cùng |
| `identifiantptm` | Mã điểm đo PTM; khóa nhóm cùng với năm tham chiếu |
| `identifiantcontroleur` | Mã bộ điều khiển theo nguồn; không sử dụng khi tổng hợp |
| `anneereference` | Năm tham chiếu; đổi thành `year` |
| `nom` | Tên điểm đo; lấy giá trị đầu tiên trong nhóm thành `raw_name` |
| `positionnement` | Thông tin bố trí theo nguồn; chỉ xem trong cell kiểm tra |
| `distancelignearret` | Thuộc tính khoảng cách đến vạch dừng theo nguồn; không đưa vào đầu ra |
| `typepostemesure` | Loại điểm đo; dùng giữ `Comptage tous véhicules` |
| `typecapteur` | Loại cảm biến; xem các giá trị trong cell kiểm tra |
| `nbvoies` | Số làn theo nguồn; lấy giá trị đầu tiên trong nhóm thành `raw_lanes` |
| `moyennejoursouvrable` | Lưu lượng trung bình ngày làm việc; cộng trong từng nhóm thành `AAWT` |
| `debithorairemax`, `horairedebitmax` | Lưu lượng giờ lớn nhất và giờ tương ứng; không sử dụng trong đầu ra |
| `estvalide` | Thuộc tính xác nhận theo nguồn; notebook chỉ xem giá trị, không dùng lọc |
| `geometry` | Vị trí điểm đo; dùng tính vị trí trung bình của nhóm |

### Phạm vi năm trong raw

| `anneereference` | Số dòng raw |
|---|---:|
| 2019 | 18 |
| 2020 | 38 |
| 2021 | 31 |
| 2022 | 86 |
| 2023 | 192 |
| 2024 | 2.246 |
| Thiếu năm | 188 |
| **Tổng** | **2.799** |

Trong toàn bộ raw có 2.518 dòng `Comptage tous véhicules`, 261 dòng `Comptage vélo` và 20 dòng thiếu loại điểm đo. Sau khi bỏ năm thiếu và chỉ giữ đếm tất cả xe cơ giới, còn 2.407 dòng; tất cả có `typecapteur = 'Capteur inductif Criter'`.

## Lọc và tổng hợp lưu lượng

1. Bỏ dòng thiếu `anneereference`.
2. Chỉ giữ `typepostemesure == 'Comptage tous véhicules'`, loại các loại khác gồm đếm xe đạp.
3. Nhóm theo `identifiantptm`, `anneereference`.
4. Cộng `moyennejoursouvrable` trong mỗi nhóm để tạo `AAWT`.
5. Lấy tên và số làn từ dòng đầu tiên của nhóm làm `raw_name`, `raw_lanes`.
6. Lấy trung bình cộng các tọa độ điểm trong nhóm để tạo vị trí đại diện.
7. Đổi tên năm thành `year`, tạo GeoDataFrame rồi ghép OSM.
8. Kiểm tra lưu lượng, hình học và xuất riêng từng năm.

Notebook coi các dòng cùng mã PTM và năm là các thành phần lưu lượng cần cộng. Code không nhân hoặc chia lưu lượng theo `nbvoies`, không lấy trung bình các dòng trong nhóm và không loại trùng bản ghi trước khi cộng.

`raw_lanes` không phải số dòng trong nhóm mà là giá trị `nbvoies` của dòng đầu tiên. Tọa độ đại diện là trung bình số học trong hệ tọa độ địa lý của raw, không phải phép lấy trung điểm sau chiếu sang hệ mét.

Trong 2.407 dòng sau lọc, không thiếu lưu lượng, không có lưu lượng âm và không thiếu mã PTM. `estvalide` đều thiếu và không tham gia quyết định giữ hay loại dòng.

### Ý nghĩa của khoảng năm 2019–2024

Sau tổng hợp có **1.704 cặp PTM/năm và 1.704 mã PTM khác nhau**. Trong dữ liệu hiện có, mỗi mã PTM sau lọc chỉ gắn với một năm tham chiếu; các file năm không tạo thành chuỗi quan sát đầy đủ cho cùng một tập sensor qua sáu năm. Số điểm lớn ở năm 2024 và ít ở các năm trước phản ánh phân bố năm tham chiếu trong nguồn.

### Lưu ý CRS trong code hiện tại

Raw khai báo EPSG:4171. Sau khi tính trung bình tọa độ, notebook tạo GeoDataFrame với `crs='epsg:4326'` mà không có bước `.to_crs(4326)` riêng để chuyển từ CRS nguồn. Đây là cách gán CRS hiện tại của code, không phải phép biến đổi tọa độ tường minh. Các file GeoJSON đầu ra được khai báo WGS 84; khi cần đối chiếu vị trí với độ chính xác cao, cần tính đến cách xử lý này.

## Ghép đường OpenStreetMap

Cell hiện tại gọi trực tiếp:

```python
gdf = points_matching(gdf)
```

Hàm [points_matching](../../../assets/map_matching_OSM.py) tải các đường trong bounding box bao quanh dữ liệu. Mặc định hiện tại không chia ô (`tile_size=None`), bật cache tại `.osm_cache/points` và thử tải tối đa 3 lần, chờ 15 rồi 30 giây giữa các lần lỗi. Nếu cùng truy vấn đã có cache hợp lệ thì không tải lại.

Hàm tìm quanh từng điểm với bán kính ban đầu 3 m, tăng mỗi lần 3 m. Lần tìm cuối với cấu hình mặc định là 18 m trước khi vượt ngưỡng 20 m. Trong tập ứng viên đầu tiên có đường, hàm ưu tiên thứ hạng loại đường rồi khoảng cách. Kết quả vì thế không nhất thiết là đường gần nhất nếu chỉ so khoảng cách.

Notebook gọi ghép trên toàn bộ bảng sau tổng hợp, không có bước riêng loại trùng sensor hoặc hình học trước khi ghép. Trong dữ liệu hiện có, 1.704 vị trí sau tổng hợp đều khác nhau.

Vị trí điểm đại diện được giữ nguyên trong đầu ra, không bị chuyển thành hình học đường OSM. Nếu không tìm được đường, các thuộc tính OSM được để thiếu; bản ghi vẫn có thể được giữ nếu lưu lượng và hình học hợp lệ. Thuộc tính OSM phản ánh thời điểm tải dữ liệu đường, không phải mạng đường lịch sử riêng theo từng năm tham chiếu.

## Kiểm tra dữ liệu cuối

[validate_dataset.py](../../../assets/validate_dataset.py) chọn `AAWT` vì bảng không có `AADT`. Hàm bỏ dòng thiếu `AAWT` hoặc hình học và chỉ giữ `2 <= AAWT <= 200000`. Hàm không bắt buộc có `osmid` và không kiểm tra độc lập tính chính xác của `raw_lanes` hoặc các thuộc tính OSM.

| Giai đoạn | Số bản ghi |
|---|---:|
| Raw ban đầu | 2.799 |
| Sau bỏ năm thiếu | 2.611 |
| Sau giữ `Comptage tous véhicules` | 2.407 |
| Sau nhóm PTM/năm | 1.704 |
| Bị loại do `AAWT > 200000` | 9 |
| Tổng trong các file đầu ra hiện có | 1.695 |
| Trong đó thiếu `osmid` | 3 |

Không có nhóm sau tổng hợp có `AAWT < 2` trong dữ liệu hiện có. Ngưỡng trên được áp dụng sau khi cộng lưu lượng, nên 9 dòng bị loại là các nhóm PTM/năm có tổng vượt 200.000 lượt xe/ngày làm việc.

## Đầu ra

Notebook xuất từng năm có trong `gdf.year.unique()` thành `treated/Lyon_AAWT_YYYY.geojson`. Hình học là `Point`, GeoJSON khai báo WGS 84 với tọa độ theo thứ tự kinh độ, vĩ độ.

| Trường đầu ra | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Tổng `moyennejoursouvrable` của nhóm PTM/năm, lượt xe/ngày làm việc |
| `raw_name` | Giá trị đầu tiên của `nom` trong nhóm |
| `raw_lanes` | Giá trị đầu tiên của `nbvoies` trong nhóm |
| `osm_name` | Tên đường OSM được chọn |
| `osm_type` | Phân loại `highway` của đường OSM |
| `osm_lanes` | Số làn theo kết quả xử lý thẻ OSM; có thể thiếu |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM; file hiện có có thể lưu dạng chuỗi như `"True"` |
| `osm_distance` | Khoảng cách đến phần đường ứng viên sau phép chiếu EPSG:6933, đơn vị mét, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ sau xử lý thẻ OSM, km/h; có thể thiếu |
| `osmid` | Mã đường OSM được chọn; có thể thiếu |
| `geometry` | Điểm đại diện trung bình của nhóm, nằm ngoài `properties` |

Cell lưu không giữ `identifiantptm` hoặc `year` trong các thuộc tính xuất. Năm thể hiện qua tên file. Không có `AADT`, `TR_AAWT`, vận tốc quan sát hoặc hướng đo trong đầu ra hiện tại; `osm_maxspeed` là giới hạn tốc độ đường, không phải vận tốc thực tế của phương tiện.

### Thống kê các file hiện có

| Năm | Nhóm PTM/năm trước kiểm tra | Bản ghi đầu ra | Thiếu `osmid` |
|---|---:|---:|---:|
| 2019 | 10 | 10 | 0 |
| 2020 | 10 | 10 | 0 |
| 2021 | 14 | 14 | 1 |
| 2022 | 26 | 24 | 0 |
| 2023 | 111 | 109 | 1 |
| 2024 | 1.533 | 1.528 | 1 |
| **Tổng** | **1.704** | **1.695** | **3** |

## Chạy lại notebook

Chạy với thư mục làm việc là `datasets/France/Lyon`, bảo đảm file JSON nằm trong `raw` và thư mục `treated` tồn tại trước khi lưu. Chạy lần lượt các cell đọc dữ liệu, lọc và tổng hợp, ghép OSM, kiểm tra rồi xuất file.

Các cell minh họa giữ nguồn `CartoDB.VoyagerNoLabels` và `CartoDB.VoyagerOnlyLabels`. Nếu gặp ảnh `API KEY REQUIRED` hoặc lỗi kết nối, có thể bỏ qua cell vẽ và tiếp tục các bước xử lý. Nền CARTO chỉ dùng minh họa; bước ghép OSM có kết nối dữ liệu đường riêng.
