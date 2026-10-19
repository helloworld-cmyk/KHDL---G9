# Data contract - Dữ liệu giao thông sau xử lý

Quy định cấu trúc, ý nghĩa các trường và nguyên tắc xử lý dữ liệu giao thông chuẩn hóa.

## 1. Cấu trúc đầu ra

- **Định dạng:** GeoJSON `FeatureCollection`, lưu tại `datasets/<quốc gia>/<thành phố>/treated/`.
- **Tên file:** `<City>_AADT_<year>.geojson`, `<City>_AAWT_<year>.geojson` hoặc `<City>_AADT_AAWT_<year>.geojson`, tùy chỉ tiêu có sẵn.
- **Một feature:** số liệu của một điểm/đoạn đường trong một năm, có thể riêng một chiều hoặc tổng hai chiều. Không phải từng lượt xe hay chuỗi số đếm theo giờ.
- **Không gian:** `Point` hoặc `LineString`, WGS 84 (EPSG:4326), tọa độ theo thứ tự **kinh độ, vĩ độ**.
- **Ngữ cảnh:** thành phố và năm nằm trong đường dẫn/tên file, không bắt buộc có cột riêng. Khi nối nhiều file, cần bổ sung chúng thành cột.

## 2. Các trường dữ liệu

### Bắt buộc

| Trường | Kiểu / đơn vị | Ý nghĩa |
|---|---|---|
| `geometry` | `Point` / `LineString` | Vị trí điểm đo hoặc đoạn đường được đo |
| `AADT` hoặc `AAWT` | Số, lượt xe/ngày | Phải có ít nhất một chỉ tiêu: `AADT` là trung bình ngày của năm; `AAWT` là trung bình ngày từ thứ Hai đến thứ Sáu, theo cách xác định của nguồn |
| `osmid` | Mã số | Mã đường OSM được ghép; có thể thiếu nếu ghép không thành công |
| `osm_name`, `osm_type` | Chuỗi | Tên đường và loại đường `highway` trong OSM |
| `osm_lanes`, `osm_maxspeed` | Số làn, km/h | Số làn và giới hạn tốc độ theo OSM |
| `osm_oneway` | Boolean | Đường OSM có lưu thông một chiều hay không |

Các cột OSM thuộc cấu trúc đầu ra chung và cho phép giá trị thiếu. Một số notebook hiện vẫn giữ nhãn OSM dạng chuỗi; cần chuẩn hóa trước khi dùng như số. `osmid` không phải khóa duy nhất: nhiều phép đo, chiều đo hoặc đoạn hình học có thể cùng mã OSM.

### Các trường bổ sung

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `TR_AADT`, `TR_AAWT` | Lưu lượng xe hạng nặng, lượt xe/ngày |
| `2W_AADT`, `2W_AAWT` | Lưu lượng xe hai bánh, lượt xe/ngày |
| `TR_pct_AADT`, `TR_pct_AAWT` | Tỷ lệ xe hạng nặng, **%**, khác với số lượt xe |
| `savg`, `s85` | Tốc độ trung bình và phân vị 85 của tốc độ, km/h |
| `raw_name`, `raw_lanes`, `raw_techno` | Tên đoạn đường, số làn được đo, kỹ thuật đếm theo nguồn |
| `raw_oneway`, `raw_direction` | Có đo riêng một chiều không và chiều tương ứng; khi tổng hai chiều thì `raw_oneway=False`, hướng để thiếu |
| `osm_distance` | Khoảng cách điểm đo đến đường OSM được ghép, mét; chỉ áp dụng cho dữ liệu điểm |

`raw_*` mô tả dữ liệu đo của địa phương; `osm_*` mô tả đường được ghép. **`raw_oneway=True` không đồng nghĩa `osm_oneway=True`.** Không tự chia đôi lưu lượng hai chiều nếu chưa xác định được ý nghĩa và đường tương ứng.

## 3. Quy trình xử lý chung

1. **Đọc raw và tham chiếu:** nối số đếm với tọa độ/hình học bằng mã nguồn nếu chúng nằm ở hai file; chọn phạm vi thành phố và loại xe cần nghiên cứu.
2. **Làm sạch:** chuẩn hóa tên cột, kiểu số, thời gian, mã định danh; xử lý trùng và giá trị thiếu theo nguồn.
3. **Tổng hợp về đoạn đường/năm:** dùng chỉ tiêu năm có sẵn hoặc tính từ dữ liệu giờ/ngày. Với dữ liệu giờ, hàm chung nội suy có giới hạn, giữ ngày đủ giờ rồi cộng thành lưu lượng ngày; lấy trung bình các ngày cho `AADT`, các ngày thứ Hai–thứ Sáu cho `AAWT`. Chỉ cộng làn/chiều khi xác định được chúng bổ sung cho nhau, tránh cộng lại tổng có sẵn.
4. **Chuẩn hóa không gian và thuộc tính:** đưa về WGS 84, đổi tên chỉ tiêu theo bảng trên; ghép OSM bằng `points_matching`/`lines_matching`, hoặc nối bảng đường cục bộ đã có mã OSM.
5. **Kiểm tra:** dùng [validate_dataset.py](../assets/validate_dataset.py) loại thiếu hình học/chỉ tiêu chính và giữ lưu lượng chính trong **[2, 200.000] lượt xe/ngày**. Mặc định kiểm tra `AADT` nếu có, nếu không dùng `AAWT`; các trường khác cần kiểm tra theo từng nguồn.
6. **Xuất `treated/`:** mỗi thành phố/năm một file, chỉ giữ các trường chuẩn có dữ liệu. Cách lọc và tổng hợp cụ thể được ghi trong tài liệu thành phố.

## 4. Quy tắc sử dụng

- Giá trị thiếu được xuất là `null`; cột tùy chọn có thể không xuất hiện. **Thiếu không có nghĩa là 0**, và không tự suy ra `AADT` từ `AAWT`.
- Hình học đầu ra mô tả vị trí/đoạn đo; ghép OSM không mặc định thay nó bằng hình học đường OSM.
- Năm trong tên file là năm tham chiếu; mức độ bao phủ thời gian có thể khác nhau giữa các điểm đo.
- Số feature không nhất thiết là số cảm biến độc lập. Trước khi cộng lưu lượng hoặc nối các thành phố, kiểm tra năm, chiều đo và các đoạn dùng chung một phép đo.
