# Dữ liệu giao thông — Paris

## Phạm vi xử lý

- Notebook: [paris.ipynb](paris.ipynb).
- Đầu ra: [Paris_AADT_AAWT_2023.geojson](treated/Paris_AADT_AAWT_2023.geojson).

Notebook tổng hợp số đếm theo giờ thành lưu lượng trung bình ngày (`AADT`) và trung bình ngày từ thứ Hai đến thứ Sáu (`AAWT`), rồi ghép hình học và thuộc tính đường OSM.

File kết quả hiện có **1.887 bản ghi**, hình học `LineString`, hệ tọa độ WGS 84.

## Dữ liệu đầu vào

### Các file đếm theo giờ

Thư mục [raw/opendata_txt_2023](raw/opendata_txt_2023/) hiện có **68 file**, tổng dung lượng khoảng **7,56 GB**. Notebook đọc tất cả file trong thư mục bằng dấu phân cách `;`, chỉ lấy ba cột:

| Trường | Cách sử dụng |
|---|---|
| `iu_ac` | Mã đoạn đo, dùng nối với bảng tham chiếu |
| `t_1h` | Thời điểm quan sát theo giờ; đổi thành `time` |
| `q` | Số đếm xe trong giờ, dùng tính lưu lượng |

Các trường khác như `k`, `etat_trafic`, `etat_barre` không được đọc vào bước tổng hợp. Code hiện tại không lọc chất lượng theo các trạng thái này.

### Bảng tham chiếu đoạn đo

[referentiel-comptages-routiers.geojson](raw/referentiel-comptages-routiers.geojson) có **3.739 feature `LineString`**. Các trường chính:

- `iu_ac`: mã đoạn đo, được đổi sang số nguyên để nối.
- `libelle`: tên đoạn đo, xuất thành `raw_name`.
- `libelle_nd_amont`, `libelle_nd_aval`: tên nút đầu/cuối, ghép thành `raw_direction` dạng `đầu --> cuối`.
- `date_debut`, `date_fin`: thời gian hiệu lực trong nguồn; notebook không dùng chúng để lọc quan sát theo thời gian.
- `geometry`: hình học đường của bộ đếm.

Notebook đặt `raw_oneway=True` cho các đoạn đo theo chiều. Điều này mô tả hướng của phép đếm, không chứng minh đường chỉ cho phép xe đi một chiều; thuộc tính đường tương ứng là `osm_oneway`.

## Chuẩn bị số đếm

1. Đọc từng file giờ, bỏ dòng thiếu `q`, rồi nối các bảng.
2. Chuyển `t_1h` sang thời gian, đổi tên thành `time`, sắp xếp.
3. Loại bản ghi trùng hoàn toàn trên ba cột `iu_ac`, `time`, `q`.
4. Chỉ giữ các đoạn tham chiếu có mã xuất hiện trong dữ liệu đếm.
5. Ghép OSM cho bảng tham chiếu, sau đó giữ một dòng tham chiếu đầu tiên cho mỗi `iu_ac`.
6. Đặt chỉ mục số đếm thành cặp `iu_ac`, `time` để tổng hợp.

Một số file có khoảng thời gian chồng lấn nên bước bỏ trùng là cần thiết. Nếu cùng mã và giờ nhưng có hai giá trị `q` khác nhau, chúng không phải bản ghi trùng hoàn toàn; code hiện tại chưa giải quyết xung đột này trước bước tạo chỉ mục đầy đủ.

## Tính AADT và AAWT

Notebook gọi [hourly_to_aadt](../../../assets/temporal_agg.py) với mặc định `limit_hours=4`, `minimum_hours=24`.

### Từ giờ sang ngày

1. Tạo lưới đầy đủ mọi mã đoạn đo × mọi giờ, từ thời điểm nhỏ nhất đến lớn nhất trong dữ liệu.
2. Chèn giá trị thiếu vào các giờ chưa có bản ghi.
3. Nội suy tuyến tính riêng từng mã với `limit=4`: điền tối đa bốn giá trị thiếu liên tiếp theo hành vi của Pandas. Một chuỗi thiếu dài hơn bốn giờ vẫn có thể được điền một phần; không phải chỉ các khoảng thiếu ngắn mới được xử lý.
4. Sau nội suy, chỉ giữ các ngày có đúng 24 giờ có số liệu.
5. Cộng `q` của các giờ trong ngày thành lưu lượng ngày.

### Từ ngày sang chỉ tiêu năm

- `AADT`: trung bình cộng lưu lượng của các ngày hợp lệ còn lại.
- `AAWT`: trung bình cộng lưu lượng của các ngày hợp lệ từ thứ Hai đến thứ Sáu.

Đơn vị đầu ra là lượt xe/ngày. Ngày thiếu bị loại không được coi là ngày có lưu lượng bằng 0. Code không loại riêng ngày lễ, không bù theo mùa và không yêu cầu mỗi đoạn phải có đủ 365 ngày hợp lệ.

Hàm trả thêm `hourly_capture_rate` và `daily_capture_rate` để quan sát mức đầy đủ. Tỷ lệ giờ tính trên lưới đầy đủ trước nội suy; tỷ lệ ngày dùng tập ngày xuất hiện trong bảng sau xử lý. Các tỷ lệ này không được ghi vào file cuối và không tạo thêm ngưỡng loại đoạn đo theo tỷ lệ bao phủ cả năm.

Tên thư mục/file đầu ra cố định là năm 2023, nhưng hàm tổng hợp nhóm theo mã đoạn, không tự chia năm hoặc lọc ngày ngoài năm. Khi thay raw hoặc thêm các file giáp năm, cần kiểm tra khoảng thời gian thực tế; không trộn nhiều năm rồi coi kết quả là riêng năm 2023.

## Ghép OpenStreetMap

Cell hiện tại dùng:

```python
gdf = lines_matching(gdf.to_crs(epsg=4326))
```

[lines_matching](../../../assets/map_matching_OSM.py) tải mạng đường theo bounding box của dữ liệu. Bước tải mạng đường qua Overpass vẫn cần mạng nếu chưa có cache.

Mặc định hàm bật cache `.osm_cache/lines`, thử tải tối đa 3 lần, chờ 15 rồi 30 giây khi lỗi, dừng khi thành công. Cache được tính từ thư mục chạy notebook. Hàm bổ sung `osm_name`, `osm_type`, `osm_oneway`, `osm_lanes`, `osmid`, `osm_maxspeed`, giữ hình học đoạn đo nguồn.

File cuối hiện có **50 bản ghi thiếu `osmid`**. Không ghép được OSM không tự động loại bản ghi; thuộc tính OSM có thể để thiếu. Dữ liệu OSM là dữ liệu tại thời điểm tải, không phải mạng đường lịch sử năm 2023.

## Kiểm tra và xuất kết quả

Sau tổng hợp, notebook nối `inner` với tham chiếu theo `iu_ac`, rồi gọi [validate_dataset](../../../assets/validate_dataset.py). Bước này bỏ thiếu `AADT`, thiếu hình học và giữ `2 <= AADT <= 200000`; không áp dụng ngưỡng riêng cho `AAWT`.

File cuối có các trường:

```text
AADT, AAWT, geometry,
raw_name, raw_oneway, raw_direction,
osm_name, osm_type, osm_oneway, osm_lanes, osmid, osm_maxspeed
```

`iu_ac` là chỉ mục trong bước xử lý nhưng không được xuất vì notebook dùng `index=False`. Các tỷ lệ bao phủ và số ngày hợp lệ cũng không được xuất, nên chỉ file cuối chưa đủ để đánh giá đầy đủ chất lượng chuỗi thời gian của từng đoạn.

## Chạy notebook

Mở notebook với thư mục làm việc là `datasets/France/Paris`, giữ các file giờ trong `raw/opendata_txt_2023/` và file tham chiếu tại đúng đường dẫn. Tạo thư mục `treated/` nếu chưa có, vì cell xuất hiện tại không tự tạo thư mục này.

Quy trình đọc toàn bộ dữ liệu giờ vào bộ nhớ, sau đó tạo lưới giờ đầy đủ nên có thể cần nhiều RAM hơn dung lượng các cột đã đọc. Các cell Contextily/CARTO chỉ phục vụ hiển thị bản đồ; nếu lỗi tải nền, có thể bỏ qua chúng để tiếp tục xử lý.
