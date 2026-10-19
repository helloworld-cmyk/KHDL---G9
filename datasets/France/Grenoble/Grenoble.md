# Dữ liệu giao thông — Grenoble

## Phạm vi xử lý

- Notebook thực hiện: [grenoble.ipynb](grenoble.ipynb).
- Thuộc tính đường được bổ sung từ OpenStreetMap qua [map_matching_OSM.py](../../../assets/map_matching_OSM.py).

Notebook hiện xử lý **năm 2022**, sử dụng chỉ số TMJA có sẵn trong CSV làm `AADT`, đơn vị lượt xe/ngày. Đầu ra là các điểm đếm với lưu lượng, thông tin nguồn và thuộc tính đường OSM. Notebook không tạo `AAWT`, lưu lượng xe tải hoặc các năm khác.

## Dữ liệu ban đầu

File: [raw/c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv](raw/c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv).

CSV có **157 dòng, 28 cột**, phân cách bằng dấu phẩy. Có 157 giá trị `boucle` khác nhau. Dữ liệu gồm thông tin điểm đếm, vị trí, cấu hình làn/hướng, độ tin cậy và lưu lượng theo tháng, năm.

| Trường nguồn | Ý nghĩa / cách sử dụng |
|---|---|
| `_id`, `id`, `ogc_fid`, `uid_filaire`, `fid` | Các trường định danh trong nguồn; không giữ trong bảng đầu ra |
| `boucle` | Mã vòng đếm trong nguồn; không được giữ lại khi tạo GeoDataFrame |
| `emplacement` | Tên đường hoặc vị trí điểm đếm; đổi thành `raw_name` |
| `orientation` | Giá trị hướng theo nguồn; giữ nguyên thành `raw_direction` |
| `type` | Mô tả cấu hình làn/hướng; ánh xạ thành `raw_lanes` |
| `fiabilite` | Nhãn độ tin cậy; dùng loại điểm không dùng được cho đếm xe |
| `orien_etiq`, `commentaire` | Thông tin nhãn hướng và ghi chú; không đưa vào đầu ra |
| `x`, `y` | Tọa độ có sẵn trong nguồn; notebook không sử dụng |
| `geo_point_2d` | Chuỗi `vĩ độ, kinh độ`; dùng tạo hình học điểm WGS 84 |
| `tmja_2022_mois1` … `tmja_2022_mois12` | Các chỉ số lưu lượng tháng; dùng đối chiếu với chỉ số năm |
| `tmja_2022_moistmja_2022` | Chỉ số lưu lượng năm 2022; đổi thành `AADT` |

Notebook lấy kinh độ từ phần tử thứ hai và vĩ độ từ phần tử thứ nhất của `geo_point_2d`, tạo `Point` với hệ tọa độ `EPSG:4326`. Các điểm này được giữ nguyên khi ghép OSM.

### Lưu lượng năm và số liệu tháng

Cell đối chiếu tính trung bình cộng của 12 cột tháng bằng `mean(axis=1)` rồi so sánh với `tmja_2022_moistmja_2022`. Trên 156 dòng có đủ giá trị để đối chiếu, tổng chênh lệch tuyệt đối xấp xỉ `5,52 × 10⁻¹¹`, ở mức sai số số thực.

Cell này chỉ kiểm tra; giá trị xuất thành `AADT` vẫn lấy trực tiếp từ cột năm của nguồn. Notebook không tính lại AADT từ dữ liệu đếm theo giờ hoặc theo ngày và không áp dụng trọng số theo số ngày trong tháng.

## Độ tin cậy và số làn theo nguồn

### Lọc độ tin cậy

| Giá trị `fiabilite` | Số dòng | Cách xử lý |
|---|---:|---|
| `Bonne fiabilite. Utilisable pour les comptages` | 42 | Giữ |
| `Inconnue` | 71 | Giữ |
| `Inutilisable pour les comptages` | 44 | Loại |
| **Tổng** | **157** | **Còn 113 dòng** |

113 điểm đầu ra bao gồm 71 điểm có độ tin cậy chưa xác định (`Inconnue`). Bộ lọc không yêu cầu mọi điểm phải được đánh giá là có độ tin cậy tốt.

### Ánh xạ `type` thành `raw_lanes`

| Giá trị `type` | `raw_lanes` được gán |
|---|---:|
| `simple droit`, `droit large` | 1 |
| `tourne a droite`, `tourne a gauche`, `tourne a gauche simple` | 1 |
| `double droit large`, `double droit etroit` | 2 |
| `tourne a droite double`, `tourne a gauche double` | 2 |
| `triple droit` | 3 |

Đây là số làn **suy ra bằng ánh xạ trong code** từ cấu hình điểm đếm. Nó có thể biểu diễn số làn được theo dõi, không xác nhận tổng số làn của cả đường. `osm_lanes` là thuộc tính riêng lấy từ OSM.

Trong đầu ra hiện có, 54 điểm được gán `raw_lanes = 1`, 51 điểm được gán 2 và 8 điểm được gán 3. Nếu CSV mới có giá trị `type` ngoài danh sách, cell dùng `d[x]` sẽ cần bổ sung ánh xạ.

## Quy trình xử lý

1. Đọc CSV và ánh xạ cấu hình `type` thành `raw_lanes`.
2. Đối chiếu lưu lượng năm với trung bình các cột tháng, xem các nhãn độ tin cậy.
3. Loại các dòng có `fiabilite = 'Inutilisable pour les comptages'`.
4. Tạo GeoDataFrame WGS 84 từ `geo_point_2d`; giữ lưu lượng năm, tên vị trí, hướng và số làn suy ra.
5. Đổi tên thành `AADT`, `raw_name`, `raw_direction`, `raw_lanes`; bỏ dòng thiếu `AADT` hoặc hình học và dòng có `AADT = 0`.
6. Ghép điểm với đường OpenStreetMap bằng `points_matching(gdf)`.
7. Gán `raw_oneway = True` cho mọi dòng và chọn các thuộc tính đầu ra.
8. Chạy `validate_dataset(gdf)` rồi ghi GeoJSON.

`raw_oneway = True` là giá trị gán trong notebook, không phải kết quả xác minh từng tuyến đường. Notebook cũng không gộp các điểm theo đường hoặc cộng lưu lượng các hướng đối diện.

### Ghép đường OSM

Cell hiện tại gọi:

```python
gdf = points_matching(gdf)
```

Hàm tải đường cho một bounding box chứa toàn bộ điểm, không chia ô vì `tile_size=None`. Mặc định hiện tại bật cache tại `.osm_cache/points`, thử tải tối đa 3 lần và chờ 15 rồi 30 giây giữa các lần lỗi. Nếu cùng truy vấn đã có cache hợp lệ thì không tải lại.

Với tham số mặc định, hàm tìm quanh từng điểm từ bán kính 3 m, tăng mỗi lần 3 m; lần tìm cuối là 18 m trước khi vượt ngưỡng 20 m. Trong tập ứng viên đầu tiên có kết quả, hàm ưu tiên thứ hạng loại đường rồi đến khoảng cách. Vì vậy, kết quả không nhất thiết là đường gần nhất nếu chỉ xét khoảng cách.

Điểm không ghép được đường vẫn được giữ nếu lưu lượng và hình học hợp lệ. Các thuộc tính OSM dùng dữ liệu tại thời điểm tải, không phải mạng đường lịch sử được khôi phục riêng cho năm 2022.

### Kiểm tra dữ liệu cuối

[validate_dataset.py](../../../assets/validate_dataset.py) bỏ dòng thiếu `AADT` hoặc hình học, rồi giữ các dòng thỏa mãn `2 <= AADT <= 200000`. Hàm không bắt buộc có `osmid`, `osm_maxspeed` hay các thuộc tính OSM khác.

| Giai đoạn | Số bản ghi |
|---|---:|
| CSV ban đầu | 157 |
| Sau loại điểm không dùng được cho đếm xe | 113 |
| Sau bỏ dữ liệu thiếu và lưu lượng bằng 0 | 113 |
| File GeoJSON hiện có | 113 |
| Trong đó chưa ghép được đường OSM | 3 |

## Đầu ra năm 2022

File: [treated/Grenoble_AADT_2022.geojson](treated/Grenoble_AADT_2022.geojson).

File hiện có **113 bản ghi, 113 vị trí tọa độ khác nhau**, hình học `Point`, hệ WGS 84. `AADT` nằm trong khoảng **24,83–26.373,42 lượt xe/ngày**. Có 110 điểm có `osmid` và 3 điểm thiếu `osmid`.

| Trường đầu ra | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm 2022 từ cột năm của nguồn, lượt xe/ngày |
| `raw_name` | Tên đường hoặc vị trí theo `emplacement` |
| `raw_oneway` | Giá trị `True` gán cho mọi dòng trong notebook |
| `raw_direction` | Giá trị `orientation` giữ nguyên từ nguồn |
| `raw_lanes` | Số làn suy ra từ `type` |
| `osm_name` | Tên đường OSM được ghép |
| `osm_type` | Phân loại `highway` của đường OSM |
| `osm_lanes` | Số làn theo kết quả xử lý thẻ OSM |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM; file hiện có có thể lưu dạng chuỗi như `"True"` |
| `osm_distance` | Khoảng cách tới phần đường ứng viên sau phép chiếu EPSG:6933, đơn vị mét, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM sau xử lý, km/h; có thể thiếu |
| `osmid` | Mã đường OSM được chọn; có thể thiếu |
| `geometry` | Điểm đếm gốc, nằm ngoài `properties` trong GeoJSON |

Các mã định danh của nguồn đã bị loại khi tạo GeoDataFrame. Năm được thể hiện trong tên file; bảng đầu ra không có cột năm riêng.

## Hiển thị bản đồ và chạy lại

Mở notebook với thư mục làm việc là `datasets/France/Grenoble`, bảo đảm CSV nằm trong `raw` và thư mục `treated` tồn tại trước khi lưu.

Cell vẽ bản đồ hiện sử dụng `CartoDB.VoyagerNoLabels` và `CartoDB.VoyagerOnlyLabels` qua `contextily`, theo cấu hình ban đầu đã khôi phục. Cell chưa truyền API key; máy chủ CARTO có thể trả ảnh `API KEY REQUIRED` hoặc gặp lỗi kết nối. Bản đồ nền chỉ dùng minh họa, không tham gia tính `AADT` hoặc ghép đường OSM. Nếu cell nền bản đồ lỗi, có thể bỏ qua cell này rồi tiếp tục các cell xử lý phía sau; bước ghép OSM vẫn cần kết nối riêng tới Overpass.

Khi thay dữ liệu đầu vào hoặc module xử lý, chạy lại các bước liên quan để tạo lại đầu ra. Chỉ số năm và tên file hiện được viết cố định cho 2022; muốn thêm năm khác cần có dữ liệu tương ứng và cập nhật các cột, tên file trong notebook.
