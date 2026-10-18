# Dữ liệu giao thông Denmark — Copenhagen

## Nguồn dữ liệu

- [Open Data DK — Trafiktal, City of Copenhagen](https://www.opendata.dk/city-of-copenhagen/trafiktal).
- Notebook xử lý: [copenhagen.ipynb](copenhagen.ipynb).
- Thông tin đường bổ sung lấy từ [OpenStreetMap](https://www.openstreetmap.org/) bằng hàm `points_matching` trong [map_matching_OSM.py](../../../assets/map_matching_OSM.py).

## Dữ liệu ban đầu

File: [raw/trafiktal.geojson](raw/trafiktal.geojson).

File GeoJSON hiện chứa **1.237 bản ghi**, có năm dữ liệu từ **2009 đến 2025**. Mỗi feature là một bản ghi đếm giao thông tại một vị trí, có bảng thuộc tính `properties` và hình học `Point` (một bản ghi hiện thiếu hình học). Tọa độ dùng WGS 84 (`EPSG:4326`), thứ tự `[kinh độ, vĩ độ]`.

Số bản ghi không đồng nghĩa với số vị trí duy nhất. Dữ liệu bao gồm xe cơ giới, xe đạp, người đi bộ và scooter điện; một bản ghi có thể thiếu chỉ số của một số nhóm. `null` nghĩa là thiếu dữ liệu, không phải bằng 0.

Các quy ước:

- `AADT`: lưu lượng trung bình ngày trong năm (Annual Average Daily Traffic).
- `HVDT`: lưu lượng trung bình ngày làm việc; chú thích “Peak Hour” trong notebook chưa chính xác.
- Hậu tố `7_19`, `7_21`, `7_24`: khung giờ 07:00–19:00, 07:00–21:00, 07:00–24:00.
- Các trường phần trăm dạng chuỗi có thể dùng dấu phẩy thập phân, ví dụ `"4,0"`. Các trường `_real` chứa tỷ lệ dạng số, ví dụ `4` nghĩa là 4%, không phải 0,04.

| Trường | Ý nghĩa | Đơn vị / dạng dữ liệu |
|---|---|---|
| `t_nr` | Mã đếm trong dữ liệu nguồn | Số |
| `vejnavn` | Tên đường | Chuỗi |
| `beskrivelse` | Mô tả vị trí đếm | Chuỗi |
| `husnummer` | Số nhà gần vị trí đếm | Chuỗi |
| `type` | Mã phân loại của nguồn; cần bảng quy ước để diễn giải từng mã | Số |
| `taelling_type` | Mô tả loại đếm | Chuỗi |
| `ktj_7_19` | Số lượt xe cơ giới trong khung 07:00–19:00 | Lượt xe |
| `tung_pct` | Tỷ lệ xe hạng nặng | %, dạng chuỗi |
| `aadt_koretojer` | AADT xe cơ giới | Lượt xe/ngày |
| `hvdt_koretojer` | HVDT xe cơ giới | Lượt xe/ngày làm việc |
| `cykler_7_19` | Số lượt xe đạp trong khung 07:00–19:00 | Lượt xe |
| `ladcykler_pct` | Tỷ lệ xe đạp chở hàng | %, dạng chuỗi |
| `aadt_cykler` | AADT xe đạp | Lượt xe/ngày |
| `hvdt_cykler` | HVDT xe đạp | Lượt xe/ngày làm việc |
| `fod_7_19` | Số lượt người đi bộ trong khung 07:00–19:00 | Lượt người |
| `aadt_fod_7_19` | Lượt người đi bộ trung bình ngày trong năm, khung 07:00–19:00 | Lượt người/khung giờ/ngày |
| `hvdt_fod_7_19` | Lượt người đi bộ trung bình ngày làm việc, khung 07:00–19:00 | Lượt người/khung giờ/ngày làm việc |
| `fod_7_21` | Số lượt người đi bộ trong khung 07:00–21:00 | Lượt người |
| `aadt_fod_7_21` | Lượt người đi bộ trung bình ngày trong năm, khung 07:00–21:00 | Lượt người/khung giờ/ngày |
| `hvdt_fod_7_21` | Lượt người đi bộ trung bình ngày làm việc, khung 07:00–21:00 | Lượt người/khung giờ/ngày làm việc |
| `fod_7_24` | Số lượt người đi bộ trong khung 07:00–24:00 | Lượt người |
| `aadt_fod_7_24` | Lượt người đi bộ trung bình ngày trong năm, khung 07:00–24:00 | Lượt người/khung giờ/ngày |
| `hvdt_fod_7_24` | Lượt người đi bộ trung bình ngày làm việc, khung 07:00–24:00 | Lượt người/khung giờ/ngày làm việc |
| `aadt_fod_label` | Nhãn mô tả chỉ số người đi bộ | Chuỗi |
| `taelle_dato` | Ngày đếm, ví dụ `20220922` là 22/09/2022 | Số dạng `YYYYMMDD` |
| `aar` | Năm dữ liệu | Số nguyên |
| `link` | Liên kết báo cáo chi tiết của bản ghi | URL |
| `tung_pct_real` | Tỷ lệ xe hạng nặng dạng số | % |
| `ladcykler_pct_real` | Tỷ lệ xe đạp chở hàng dạng số | % |
| `lastbiler_7_19` | Số lượt xe tải trong khung 07:00–19:00 | Lượt xe |
| `lastbiler_pct` | Tỷ lệ xe tải | %, dạng chuỗi |
| `elloebehjul_7_19` | Số lượt scooter điện trong khung 07:00–19:00 | Lượt xe |
| `elloebehjul_pct` | Tỷ lệ scooter điện | % |
| `andre_busser_7_19` | Số lượt xe buýt thuộc nhóm “khác” trong khung 07:00–19:00 | Lượt xe |
| `ogc_fid` | Mã định danh bản ghi trong lớp dữ liệu | Số nguyên |
| `geometry` | Tọa độ vị trí đếm; nằm ngoài `properties` trong GeoJSON | `Point` hoặc `null` |

Ví dụ, `aadt_koretojer = 47900` là **47.900 lượt xe/ngày**; `tung_pct_real = 4` là **4% xe hạng nặng**. Lưu lượng đã có đơn vị lượt xe/ngày nên không cần nhân 1.000 như dữ liệu Brno.

## Các bước xử lý

1. Đọc `raw/trafiktal.geojson` vào GeoDataFrame và vẽ vị trí đếm. Bản đồ nền CARTO chỉ phục vụ hiển thị.
2. Đổi tên và chọn các cột cần dùng: `vejnavn` → `raw_name`, `beskrivelse` → `Description`, `aadt_koretojer` → `AADT`, `tung_pct_real` → `TR_pct_AADT`, `aar` → `Year`, cùng `geometry`.
3. Bỏ hàng thiếu `AADT` hoặc `geometry`. File hiện tại còn **640 bản ghi** ở bước này, bao gồm cả các năm trước 2015.
4. Gọi `points_matching` để tải mạng đường OSM trong vùng bao dữ liệu. Với mỗi điểm, hàm tìm đường trong bán kính bắt đầu 3 m, tăng mỗi lần 3 m; với tham số mặc định, lần tìm cuối là 18 m trước khi vượt ngưỡng 20 m.
5. Trong các đường tìm được ở vòng tìm kiếm có kết quả đầu tiên, hàm ưu tiên thứ hạng loại đường (`highway_importance`), rồi mới xét khoảng cách. Hàm giữ nguyên tọa độ điểm gốc và thêm thông tin đường được chọn. Điểm không ghép được nhận giá trị thiếu ở các cột OSM.
6. Bỏ hàng có `AADT = 0`, rồi gọi [validate_dataset.py](../../../assets/validate_dataset.py): loại hàng thiếu `AADT` hoặc `geometry`, loại `AADT < 2` hoặc `AADT > 200000`. Thiếu thuộc tính OSM không tự làm hàng bị loại.
7. Chọn các năm thực tế có trong dữ liệu sau lọc với `Year >= 2015`. Bỏ cột `Year` và `Description`, lưu mỗi năm vào một file GeoJSON. Hiện đầu ra có các năm **2015–2025**.

Thông tin OSM được lấy tại thời điểm chạy, không phải dữ liệu đường lịch sử tương ứng với từng năm đếm. Các phiên bản dữ liệu nguồn có thể cập nhật ngày/năm đếm của cùng mã `t_nr`, nên số bản ghi theo năm có thể thay đổi; file mới không nhất thiết chỉ nối thêm các năm vào dữ liệu cũ.

## Dữ liệu sau xử lý

Đường dẫn: `treated/Copenhagen_AADT_YYYY.geojson`, hiện có `YYYY` từ **2015 đến 2025**.

Mỗi file chứa các bản ghi đếm của một năm. Năm nằm trong tên file; không có cột năm trong bảng thuộc tính đầu ra. Hình học là điểm đếm gốc, không phải hình học đoạn đường OSM.

| Trường | Ý nghĩa | Đơn vị / dạng dữ liệu |
|---|---|---|
| `raw_name` | Tên đường từ `vejnavn` của nguồn | Chuỗi |
| `AADT` | Lưu lượng trung bình ngày trong năm, từ `aadt_koretojer` | Lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe hạng nặng, từ `tung_pct_real` | % |
| `osm_name` | Tên đường được ghép trên OSM | Chuỗi hoặc giá trị thiếu |
| `osm_type` | Loại đường theo thẻ `highway` của OSM | Ví dụ: `primary`, `residential` |
| `osm_lanes` | Số làn đường theo kết quả xử lý thẻ OSM `lanes` | Số hoặc giá trị thiếu |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM | Boolean hoặc giá trị thiếu |
| `osm_distance` | Khoảng cách tính giữa điểm và phần đường ứng viên trong vùng tìm kiếm, sau khi chiếu sang EPSG:6933 | Mét, giá trị xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM; giá trị không chuyển được sang số thành giá trị thiếu | Số hoặc giá trị thiếu; hàm có xử lý chuyển mph sang km/h |
| `osmid` | Mã đường OSM được chọn | Số hoặc giá trị thiếu |
| `geometry` | Vị trí đếm gốc; nằm ngoài `properties` | `Point`, WGS 84, kinh độ trước vĩ độ |

`TR_pct_AADT` giữ ý nghĩa **xe hạng nặng** của trường nguồn, không phải chỉ riêng xe tải trong `lastbiler_pct`. Notebook không tự tính lại AADT từ các lần đếm theo giờ. Các trường xe đạp, người đi bộ, scooter, ngày đếm chi tiết, liên kết báo cáo và mã nguồn không được giữ trong đầu ra.

### Số bản ghi trong các file hiện có

| Năm | Số bản ghi | Số bản ghi thiếu `osmid` |
|---|---:|---:|
| 2015 | 32 | 0 |
| 2016 | 40 | 0 |
| 2017 | 17 | 0 |
| 2018 | 14 | 2 |
| 2019 | 14 | 0 |
| 2020 | 2 | 0 |
| 2021 | 34 | 2 |
| 2022 | 38 | 0 |
| 2023 | 98 | 3 |
| 2024 | 101 | 7 |
| 2025 | 93 | 0 |

Các số trên được đọc từ file hiện có trong `treated/`, có thể thay đổi khi dữ liệu nguồn hoặc kết quả ghép OSM thay đổi.
