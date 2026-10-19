# Dữ liệu giao thông — Montpellier

## Phạm vi xử lý

- Notebook: [montpellier.ipynb](montpellier.ipynb).
- Đầu vào: [MMM_MMM_Comptage.csv](raw/MMM_MMM_Comptage.csv) và [OSM_MMM_Filaire.csv](raw/OSM_MMM_Filaire.csv).
- Đầu ra: thư mục [treated](treated/), mỗi năm một GeoJSON `Montpellier_AADT_AAWT_<năm>.geojson`.

Notebook xử lý dữ liệu đếm xe, tổng hợp theo mã đường OSM, năm và chiều đo, rồi nối với bảng đường có sẵn. Quy trình này **không gọi Overpass để ghép đường**. Kết quả hiện có **17 file cho 2010–2026**, tổng cộng **20.983 bản ghi đoạn đường**.

Năm ghi nhận không bảo đảm dữ liệu bao phủ đầy đủ cả năm.

## Hai bảng đầu vào

### Bảng lưu lượng

`MMM_MMM_Comptage.csv` có **12.247 dòng, 38 cột**, với 2.091 mã `osm_id` khác nhau.

| Trường | Cách sử dụng |
|---|---|
| `osm_id` | Khóa nối với bảng đường |
| `annee` | Năm dữ liệu, dùng chia file xuất |
| `libelle_groupage` | Nhãn chiều đo hoặc tổng hai chiều `Sens cumulés` |
| `type_compteur` | Loại đếm; dùng loại dữ liệu xe đạp và tạo `raw_techno` |
| `mja_tcj` | Trung bình ngày tất cả các ngày; đổi thành `AADT` |
| `mja_jo` | Trung bình ngày làm việc; đổi thành `AAWT` |
| `mja_pl_tcj` | Trung bình ngày xe hạng nặng; đổi thành `TR_AADT` |
| `v85ma_tcj` | Chỉ tiêu V85 của nguồn; đổi thành `s85` |
| `vtma_tcj` | Tốc độ trung bình của nguồn; đổi thành `savg` |

Các chỉ tiêu trung bình ngày đã có trong nguồn. Notebook xử lý và gộp chúng, không tái dựng từ số đếm theo giờ.

### Bảng đường

`OSM_MMM_Filaire.csv` có **122.098 dòng, 98 cột**, với **60.043 mã OSM khác nhau**. Một mã OSM có thể xuất hiện ở nhiều đoạn đường.

Notebook lấy `name`, `highway`, `lanes`, `oneway`, `maxspeed`, mã OSM và tọa độ hai đầu `x1`, `y1`, `x2`, `y2`. Hình học được tạo bằng đường thẳng nối hai đầu, CRS **EPSG:4326**; không tái dựng toàn bộ các đỉnh uốn của đường OSM.

## Làm sạch và chọn dữ liệu xe cơ giới

1. Loại các dòng có `type_compteur` chứa `vélo`, không phân biệt hoa thường. Trong raw hiện có 504 dòng loại này; còn 11.743 dòng sau lọc.
2. Chuyển năm chỉ tiêu lưu lượng/tốc độ trong bảng trên sang số; giá trị không đọc được, vô hạn và âm được coi là thiếu.
3. Đổi giá trị 0 thành thiếu đối với `mja_jo`, `mja_tcj` và hai chỉ tiêu tốc độ. Riêng xe hạng nặng có thể hợp lệ bằng 0 nên giữ lại.
4. Bỏ dòng thiếu `osm_id`, `annee`, `libelle_groupage`, `mja_jo` hoặc `mja_tcj`.

Phép đếm xe cơ giới trên đường có làn xe đạp vẫn được giữ. Việc lựa chọn dựa trên loại phép đếm trong `type_compteur`.

## Xử lý chiều đo và tổng hợp

Trong mỗi nhóm `osm_id` và `annee`:

1. Nếu nguồn đã có `Sens cumulés`, ưu tiên các dòng tổng này, không cộng thêm các dòng từng chiều.
2. Nếu chưa có tổng, lấy trung bình các phép đếm lặp lại cho từng nhãn chiều.
3. Chỉ cộng hai chiều nếu nhóm có đúng hai nhãn xác định được là ngược nhau, dạng `A_B`/`B_A` hoặc `A-B`/`B-A`; code cũng hỗ trợ tiền tố `C_`/`D_`.
4. Với cặp ngược chiều được nhận diện: cộng `AADT` và `AAWT`; xe hạng nặng chỉ cộng khi cả hai chiều có số liệu; tốc độ trung bình lấy trung bình có trọng số theo lưu lượng.
5. Không suy ra V85 tổng từ hai V85 riêng: `s85` của dòng tổng tự tạo được để thiếu.
6. Với một chiều hoặc nhóm không nhận diện chắc chắn, giữ các dòng từng chiều, không tự cộng thành tổng.

Sau đó notebook nhóm theo mã đường, năm và nhãn chiều, lấy trung bình các chỉ tiêu thành `AADT`, `AAWT`, `TR_AADT`, `s85`, `savg`. Đây là trung bình các giá trị nguồn, không có bước cân trọng số theo số ngày khảo sát.

`raw_oneway=False` cho dòng `Sens cumulés`, `True` cho dòng từng chiều; `raw_direction` được để thiếu khi đã tổng hai chiều. Trường này mô tả phạm vi chiều của số liệu đếm. `osm_oneway` mới là thuộc tính một chiều của đường theo bảng tham chiếu.

## Nối đường và chuẩn hóa thuộc tính

- Chuẩn hóa `oneway` không phân biệt hoa thường: `YES/true/1` thành `True`, `NO/false/0` thành `False`, `REVERSED/-1` thành `True`.
- Đảo hai đầu hình học cho `REVERSED/-1`.
- Với giá trị chưa biết, chỉ suy ra hai chiều nếu cả `lanes_forward` và `lanes_backward` đều lớn hơn 0; các trường hợp khác giữ thiếu.
- Nối `inner` theo `osm_id`: số liệu không có mã tương ứng trong bảng đường bị loại.
- Đổi tên thuộc tính tham chiếu thành `osm_name`, `osm_type`, `osm_lanes`, `osm_oneway`, `osm_maxspeed`, `osmid`.
- Gọi [validate_dataset](../../../assets/validate_dataset.py), kiểm tra hình học và giữ `2 <= AADT <= 200000` với `AADT` không thiếu.

Một dòng số liệu có thể nối với nhiều đoạn tham chiếu cùng mã OSM. Vì vậy **20.983 dòng đầu ra không phải 20.983 điểm đo độc lập**. Khi tính tổng trên mạng đường, cần tránh cộng lại cùng lưu lượng được gán cho nhiều đoạn của một mã đường.

## Đầu ra theo năm

| Năm | Bản ghi đoạn đường |
|---|---:|
| 2010 | 348 |
| 2011 | 333 |
| 2012 | 589 |
| 2013 | 707 |
| 2014 | 610 |
| 2015 | 740 |
| 2016 | 917 |
| 2017 | 1.061 |
| 2018 | 1.286 |
| 2019 | 1.209 |
| 2020 | 1.569 |
| 2021 | 1.475 |
| 2022 | 2.285 |
| 2023 | 2.648 |
| 2024 | 1.619 |
| 2025 | 1.477 |
| 2026 | 2.110 |
| **Tổng** | **20.983** |

Mỗi file là GeoJSON `LineString`, WGS 84, với các trường:

```text
AAWT, AADT, TR_AADT, s85, savg, geometry,
raw_oneway, raw_direction, raw_techno,
osm_name, osm_type, osm_lanes, osm_oneway, osm_maxspeed, osmid
```

Năm nằm trong tên file, không xuất thành cột riêng. Các trường tốc độ, xe hạng nặng và một số thuộc tính OSM có thể thiếu; bước kiểm tra chung không yêu cầu mọi trường phải đầy đủ.

## Chạy notebook

Mở notebook với thư mục làm việc là `datasets/France/Montpellier`, đặt đủ hai CSV trong `raw/` và chạy từ trên xuống. Cell xuất tự tạo `treated/` và duyệt các năm hiện có. Quy trình dùng bảng đường cục bộ nên không cần tải mạng đường OSM khi chạy.
