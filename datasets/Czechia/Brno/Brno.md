# Dữ liệu giao thông Czechia — Brno

## Nguồn dữ liệu

- [Brno Datahub — Intenzita dopravy (pentlogramy)](https://datahub.brno.cz/datasets/612362a83ce446ae8d1223959c2e865c_0/).
- Notebook xử lý: [Brno/brno.ipynb](Brno/brno.ipynb).
- Thông tin đường bổ sung được lấy từ [OpenStreetMap](https://www.openstreetmap.org/) bằng hàm `lines_matching` trong [map_matching_OSM.py](../../assets/map_matching_OSM.py).

## Dữ liệu ban đầu

File: [intenzita_dopravy_pentlogramy_-4058102402693470083.geojson](Brno/raw/intenzita_dopravy_pentlogramy_-4058102402693470083.geojson).

File GeoJSON chứa **589 đoạn đường**, với chỉ số giao thông theo năm từ **2010 đến 2023**. Mỗi `Feature` đại diện cho một đoạn đường, có hình học `LineString` và bảng thuộc tính `properties`. Tọa độ dùng WGS 84 (`EPSG:4326`), theo thứ tự `[kinh độ, vĩ độ]`.

| Trường | Ý nghĩa | Đơn vị / dạng dữ liệu |
|---|---|---|
| `id` | Mã đoạn đường trong dữ liệu nguồn | Số nguyên |
| `car_YYYY` | Lưu lượng xe cơ giới trong 24 giờ của năm `YYYY`, với `YYYY` từ 2010 đến 2023 | Nghìn lượt xe/24 giờ |
| `truc_YYYY` | Tỷ lệ xe tải và xe buýt của năm tương ứng | Phần trăm (%) |
| `datum_exportu` | Ngày xuất dữ liệu | Ngày dạng `YYYY-MM-DD` |
| `ObjectId` | Mã định danh bản ghi của lớp dữ liệu | Số nguyên |
| `GlobalID` | Mã định danh toàn cục của bản ghi | Chuỗi UUID |
| `geometry` | Chuỗi tọa độ biểu diễn đoạn đường; nằm ngoài `properties` trong GeoJSON | `LineString` |

Ví dụ, `car_2023 = 12` nghĩa là khoảng **12.000 lượt xe/24 giờ**; `truc_2023 = 9` nghĩa là xe tải và xe buýt chiếm **9%**. Đây là chỉ số tổng hợp theo năm, không phải chuỗi bản ghi đếm từng ngày. Các thuộc tính đường như tên đường OSM, số làn và giới hạn tốc độ chưa có trong dữ liệu ban đầu.

## Các bước xử lý

1. Đọc GeoJSON vào GeoDataFrame và vẽ các đoạn đường để xem vị trí.
2. Bỏ các cột năm 2010–2015, giữ **2016–2023**.
3. Nhân các cột `car_YYYY` với **1.000** để chuyển sang lượt xe/24 giờ; giữ nguyên tỷ lệ `truc_YYYY`.
4. Ghép hình học từng đoạn đường với mạng đường dành cho xe cơ giới trên OSM bằng `lines_matching`. Hàm chọn đường OSM đại diện rồi bổ sung các thuộc tính; hình học gốc được giữ lại. Trường hợp ghép thất bại nhận giá trị thiếu ở các cột OSM.
5. Tách theo năm, đổi `car_YYYY` thành `AADT` và `truc_YYYY` thành `TR_pct_AADT`, chọn các cột đầu ra.
6. Gọi [validate_dataset.py](../../assets/validate_dataset.py): bỏ hàng thiếu `AADT` hoặc `geometry`, bỏ giá trị `AADT < 2` hoặc `AADT > 200000`. Các hàng chỉ thiếu thông tin OSM vẫn được giữ.
7. Lưu mỗi năm thành một GeoJSON trong thư mục `Brno/treated/`.

Việc ghép OSM thực hiện một lần trước khi tách theo năm. Các file năm dùng chung thuộc tính OSM tại thời điểm chạy, không phản ánh riêng mạng đường lịch sử từng năm. Bản đồ nền CARTO chỉ phục vụ hiển thị, không tham gia tính toán dữ liệu đầu ra.

## Dữ liệu sau xử lý

Đường dẫn: `Brno/treated/Brno_AADT_YYYY.geojson`, với `YYYY` từ **2016 đến 2023**.

Mỗi file chứa dữ liệu của một năm, mỗi hàng là một đoạn đường. Năm được thể hiện trong tên file; không có cột năm trong bảng thuộc tính đầu ra.

| Trường | Ý nghĩa | Đơn vị / dạng dữ liệu |
|---|---|---|
| `AADT` | Lưu lượng xe cơ giới từ `car_YYYY`, đã nhân 1.000 | Lượt xe/24 giờ |
| `TR_pct_AADT` | Tỷ lệ xe tải và xe buýt từ `truc_YYYY` | Phần trăm (%) |
| `osm_name` | Tên đường OSM được ghép | Chuỗi hoặc giá trị thiếu |
| `osm_type` | Loại đường theo thẻ `highway` của OSM | Ví dụ: `primary`, `secondary`, `residential` |
| `osm_lanes` | Số làn đường theo OSM | Số hoặc giá trị thiếu |
| `osm_oneway` | Thuộc tính một chiều theo kết quả ghép OSM | Boolean hoặc giá trị thiếu |
| `osm_maxspeed` | Giới hạn tốc độ; chuỗi không chuyển được sang số sẽ thành giá trị thiếu | Giá trị số từ thẻ OSM `maxspeed` |
| `osmid` | Mã đường OSM đại diện | Số hoặc giá trị thiếu |
| `geometry` | Hình học đoạn đường gốc; nằm ngoài `properties` | `LineString`, tọa độ WGS 84, kinh độ trước vĩ độ |

`AADT` là tên cột chuẩn hóa của dự án (Annual Average Daily Traffic — lưu lượng trung bình ngày trong năm). Notebook chỉ chuyển đơn vị và đổi tên cột nguồn, không tự tính trung bình từ các lần đếm từng ngày. Các mã `id`, `ObjectId`, `GlobalID` và ngày xuất dữ liệu gốc không được đưa vào file sau xử lý.

### Số bản ghi trong các file hiện có

| Năm | Số đoạn đường |
|---|---:|
| 2016 | 589 |
| 2017 | 589 |
| 2018 | 589 |
| 2019 | 589 |
| 2020 | 587 |
| 2021 | 588 |
| 2022 | 589 |
| 2023 | 589 |

Trong mỗi file hiện có, **21 đoạn đường thiếu `osmid`**. Số hàng có thể thay đổi khi dữ liệu nguồn hoặc kết quả ghép OSM thay đổi.
