# Dữ liệu giao thông — Bordeaux

## Phạm vi xử lý

- Notebook thực hiện: [bordeaux.ipynb](bordeaux.ipynb).

Notebook hiện xử lý **2019–2025**, lấy lưu lượng trung bình ngày làm việc từ CSV và ghép với vị trí sensor. Đầu ra được chuẩn hóa thành **AAWT** (Annual Average Weekday Traffic), đơn vị lượt xe/ngày làm việc. Notebook sử dụng chỉ số đã có của nguồn, không tự tính lại từ dữ liệu đếm theo giờ hoặc theo 5 phút.

## Dữ liệu ban đầu gồm hai phần

### 1. CSV đếm giao thông theo năm

Đường dẫn: `raw/comptage_trafic_YYYY.csv`, với `YYYY` từ 2019 đến 2025. Các file dùng dấu `;` để phân cách cột. Mỗi hàng là số liệu của một mã sensor trong năm tương ứng; cùng mã có thể xuất hiện ở nhiều năm.

| Trường | Nội dung | Cách sử dụng trong notebook |
|---|---|---|
| `IDENT` | Mã sensor | Đổi thành `ident` để ghép bảng vị trí |
| `HPM_VAL` | Giá trị lưu lượng giờ cao điểm sáng | Không đưa vào đầu ra |
| `HPS_VAL` | Giá trị lưu lượng giờ cao điểm chiều | Không đưa vào đầu ra |
| `MJO_VAL` | Lưu lượng trung bình ngày làm việc | Đổi thành `AAWT`, lượt xe/ngày làm việc |
| `HPM_%`, `HPS_%`, `MJO_%` | Các chỉ số phần trăm đi kèm lưu lượng | Không đưa vào đầu ra; có thể âm, không được dùng làm tỷ lệ thành phần xe |
| `PL_VAL` | Lưu lượng xe hạng nặng (`poids lourds`) | Đổi thành `TR_AAWT`, lượt xe/ngày làm việc |
| `PL_%` | Chỉ số phần trăm đi kèm số liệu xe hạng nặng | Không dùng; notebook không diễn giải là tỷ lệ xe tải trong tổng lưu lượng |
| `VIT_VAL` | Vận tốc trung bình | Đổi thành `savg`, km/h; có thể thiếu |
| `VIT_EVO` | Chỉ số biến động vận tốc | Không đưa vào đầu ra |
| `V85_VL` | Vận tốc phân vị 85 của xe nhẹ | Không đưa vào đầu ra |
| `V85_PL` | Vận tốc phân vị 85 của xe hạng nặng | Không đưa vào đầu ra |
| `COMMENT` | Ghi chú từ nguồn | Không đưa vào đầu ra |
| `NOM_VOIE` | Tên đường/vị trí đếm | Đổi thành `raw_name` |
| `SENS_CIR` | Hướng lưu thông được đo | Đổi thành `raw_direction` |

Notebook thêm cột `year` dựa vào tên file trước khi nối các CSV. Cột này không cần có sẵn trong CSV nguồn.

Ví dụ, `MJO_VAL = 4913` được xuất thành `AAWT = 4913`; `PL_VAL = 184` được xuất thành `TR_AAWT = 184`. Đây đều là lưu lượng, không phải phần trăm. Các cột có hậu tố `%` không được dùng để tính lại hai giá trị này.

### 2. GeoJSON vị trí sensor

File đang dùng: [raw/pc_capte_p.geojson](raw/pc_capte_p.geojson).

Dữ liệu hiện có có **622 mã sensor khác nhau**, không thiếu tọa độ. Hình học là `Point`, hệ WGS 84 (`EPSG:4326`), tọa độ theo thứ tự `[kinh độ, vĩ độ]`.

| Trường | Nội dung |
|---|---|
| `ident` | Mã sensor, khóa ghép với `IDENT` trong CSV |
| `gid` | Mã định danh của bản ghi địa lý |
| `geo_point_2d` | Tọa độ ở dạng đối tượng gồm kinh độ và vĩ độ |
| `type` | Loại thiết bị, ví dụ `BOUCLE`, `SIREDO`; đổi thành `raw_techno` |
| `zone` | Mã vùng theo nguồn |
| `comptage_5m` | Giá trị đếm trong khoảng 5 phút; notebook không sử dụng |
| `cdate` | Thời điểm tạo bản ghi |
| `mdate` | Thời điểm cập nhật bản ghi |
| `code_commune` | Mã đơn vị hành chính |
| `commune` | Tên đơn vị hành chính |
| `geometry` | Vị trí điểm sensor; nằm ngoài `properties` trong GeoJSON |

`BOUCLE` là thiết bị dùng vòng từ trên mặt đường; các trạm SIREDO có thể phân biệt nhóm xe và đo vận tốc. Các giá trị đếm 5 phút và thời điểm cập nhật có thể thay đổi giữa những lần tải bảng vị trí, nhưng không tham gia tính AAWT trong notebook này.

## Ghép bảng và làm sạch dữ liệu

1. Đọc bảy CSV 2019–2025, thêm `year`, rồi nối theo hàng bằng `pd.concat`.
2. Đổi `IDENT` thành `ident`, dùng mã này làm index và ghép với bảng vị trí bằng `how='inner'`. Chỉ giữ bản ghi có mã trong cả hai nguồn.
3. Đặt `MJO_% < 0` thành giá trị thiếu. Cột này sau đó không được giữ trong đầu ra.
4. Đặt `MJO_VAL <= 0` thành giá trị thiếu, đổi tên các cột và bỏ hàng thiếu `AAWT`.
5. Giữ các trường lưu lượng, vận tốc, năm, vị trí và thông tin nguồn cần thiết; tạo GeoDataFrame WGS 84.

Với các file hiện tại, số hàng thay đổi như sau:

| Giai đoạn | Số bản ghi |
|---|---:|
| Tổng bảy CSV 2019–2025 | 2.890 |
| Sau ghép với bảng vị trí | 2.883 |
| Sau bỏ lưu lượng không dương hoặc thiếu | 2.774 |

2.774 bản ghi hợp lệ thuộc **546 mã sensor khác nhau**. Đây là số sensor trên toàn khoảng năm; số bản ghi mỗi năm có thể khác nhau. Notebook không điền thêm dữ liệu cho năm sensor không có số liệu.

### Độ bao phủ khi ghép bảng

Có bảy bản ghi thuộc bốn mã sensor không tìm được vị trí tương ứng. Phép nối `inner` loại các bản ghi này trước bước ghép OSM.

## Ghép đường OpenStreetMap một lần cho mỗi sensor

Các bản ghi nhiều năm được giữ trong `jf`. Notebook tạo `gdf = jf[~jf.index.duplicated()]` để chỉ ghép OSM một lần cho mỗi mã sensor, rồi nối kết quả trở lại `jf` theo index. Nhờ đó, một sensor dùng chung thông tin OSM cho các năm nó xuất hiện.

Cấu hình hiện dùng:

```python
gdf = map_matching_OSM.points_matching(
    gdf.copy(),
    cache_dir=Path('raw/.osm_cache'),
    tile_size=None,
    retries=2
)
```

- `tile_size=None`: tải đường cho một vùng bao lớn quanh toàn bộ sensor, không chia thành nhiều ô.
- `retries=2`: tối đa hai lần thử tổng cộng giữa các máy chủ Overpass được cấu hình, dừng ngay khi thành công.
- `cache_dir`: lưu phản hồi tải thành công theo truy vấn. Chạy lại cùng truy vấn sẽ đọc cache; lần đầu vẫn cần kết nối mạng.

Hàm tìm đường quanh từng điểm, bắt đầu ở bán kính 3 m và tăng mỗi lần 3 m. Với tham số mặc định, lần tìm cuối là 18 m trước khi vượt ngưỡng 20 m. Trong tập ứng viên đầu tiên có kết quả, hàm ưu tiên thứ hạng loại đường rồi khoảng cách. Tọa độ sensor gốc được giữ nguyên, không chuyển thành hình học đường OSM.

Nếu không tìm được đường, các trường OSM nhận giá trị thiếu; bản ghi vẫn có thể được lưu nếu lưu lượng và hình học hợp lệ. Lỗi tải HTTP 500/502 hoặc timeout là lỗi ở bước lấy dữ liệu mạng; khi không có cache dùng được và mọi lần tải đều thất bại, hàm dừng để tránh tạo đầu ra từ dữ liệu đường chưa đầy đủ.

## Chuẩn hóa và xuất kết quả 2019–2025

Notebook gán `raw_oneway = True` cho mọi hàng. Đây là giá trị **gán trong code**, cần phân biệt với `osm_oneway` lấy từ OSM; nó không phải kết quả kiểm tra từng tuyến đường.

Sau đó [validate_dataset.py](../../../assets/validate_dataset.py) chọn kiểm tra `AAWT` vì bảng không có `AADT`: bỏ hàng thiếu `AAWT` hoặc hình học và chỉ giữ `2 <= AAWT <= 200000`. Việc kiểm tra không buộc phải có `TR_AAWT`, `savg` hay thuộc tính OSM, và không tự xác minh các chỉ số này.

Mỗi năm được ghi thành `treated/Bordeaux_AAWT_YYYY.geojson`, với `YYYY` từ **2019 đến 2025**. `year` dùng để tách file, không nằm trong thuộc tính đầu ra; mã sensor cũng không được xuất vì notebook dùng `index=False`.

| Trường đầu ra | Nguồn / ý nghĩa | Đơn vị hoặc dạng |
|---|---|---|
| `AAWT` | `MJO_VAL`, lưu lượng trung bình ngày làm việc | Lượt xe/ngày làm việc |
| `TR_AAWT` | `PL_VAL`, lưu lượng xe hạng nặng | Lượt xe/ngày làm việc, có thể thiếu |
| `savg` | `VIT_VAL`, vận tốc trung bình | km/h, có thể thiếu |
| `raw_name` | `NOM_VOIE`, tên đường/vị trí theo nguồn | Chuỗi |
| `raw_oneway` | Giá trị `True` gán trong notebook | Boolean |
| `raw_direction` | `SENS_CIR`, hướng lưu thông được đo | Chuỗi |
| `raw_techno` | `type` từ bảng vị trí, loại thiết bị | Chuỗi |
| `osm_name` | Tên đường được ghép | Chuỗi hoặc giá trị thiếu |
| `osm_type` | Phân loại `highway` của OSM | Chuỗi hoặc giá trị thiếu |
| `osm_lanes` | Số làn theo kết quả xử lý thẻ OSM | Số hoặc giá trị thiếu |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM | Boolean hoặc giá trị thiếu |
| `osm_distance` | Khoảng cách từ điểm đến phần đường ứng viên, tính sau phép chiếu EPSG:6933 | Mét, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ theo kết quả xử lý OSM | Số hoặc giá trị thiếu |
| `osmid` | Mã đường OSM được chọn | Số hoặc giá trị thiếu |
| `geometry` | Vị trí điểm đếm gốc, nằm ngoài `properties` | `Point`, WGS 84 |

### Thống kê các file đã tạo

| Năm | Số hàng CSV ban đầu | Số hàng trong `treated` | Số hàng thiếu `osmid` |
|---|---:|---:|---:|
| 2019 | 534 | 467 | 0 |
| 2020 | 549 | 503 | 3 |
| 2021 | 440 | 437 | 2 |
| 2022 | 408 | 408 | 1 |
| 2023 | 345 | 345 | 1 |
| 2024 | 310 | 310 | 0 |
| 2025 | 304 | 304 | 0 |
| **Tổng** | **2.890** | **2.774** | **7** |

Số bản ghi theo năm có thể bao gồm cùng một sensor ở nhiều năm. Thuộc tính OSM phản ánh dữ liệu tải tại thời điểm tạo cache, không phải mạng đường lịch sử riêng cho từng năm. Khi cập nhật nguồn hoặc muốn làm mới OSM, cần chạy lại các bước liên quan và tạo lại đầu ra; muốn tải OSM mới cho cùng truy vấn thì bỏ cache tương ứng trước.
