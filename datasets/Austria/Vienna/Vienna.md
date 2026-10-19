# Dữ liệu giao thông — Vienna

## Phạm vi xử lý

- Notebook xử lý: [vienna.ipynb](vienna.ipynb).
- Thuộc tính đường được bổ sung bằng [map_matching_OSM.py](../../../assets/map_matching_OSM.py), sử dụng OpenStreetMap qua Overpass.

Notebook xử lý **2016–2025**, tạo hai chỉ số lưu lượng `AADT`, `AAWT` cùng các chỉ số tương ứng cho nhóm xe `LkwÄ`. Đơn vị lưu lượng là lượt xe/ngày. Mỗi năm được lưu thành một GeoJSON chứa vị trí điểm đếm và thuộc tính đường.

## Dữ liệu đầu vào

### Vị trí sensor

Notebook đọc [raw/DAUERZAEHLOGD/DAUERZAEHLOGDPoint.shp](raw/DAUERZAEHLOGD/DAUERZAEHLOGDPoint.shp). Các file `.shx`, `.dbf`, `.prj`, `.cst` trong cùng thư mục đi kèm shapefile.

Bảng hiện có **87 vị trí với 87 mã `ZST_ID` khác nhau**, hình học `Point`, hệ tọa độ WGS 84 (`EPSG:4326`).

| Trường | Ý nghĩa và cách dùng |
|---|---|
| `ZST_ID` | Mã điểm đếm; ghép với `ZNR` trong CSV |
| `ZST_NAME` | Tên điểm đếm; đổi thành `raw_name` |
| `STR_NR` | Số hiệu đường theo nguồn |
| `BETRIEBNAH` | Thông tin đưa trạm vào hoạt động |
| `RICHTUNG_1`, `RICHTUNG_2` | Thông tin hướng theo bảng vị trí |
| `LAGE` | Thông tin vị trí theo nguồn |
| `GERAETEART`, `GERAETEAR0` | Thông tin thiết bị theo nguồn |
| `geometry` | Tọa độ điểm đếm; giữ lại trong đầu ra |

### Số liệu lưu lượng

File: [raw/dauerzaehlstellen.csv](raw/dauerzaehlstellen.csv). Notebook đọc bằng `delimiter=';'`, `encoding='latin-1'`.

CSV hiện có **49.440 dòng**, **74 mã `ZNR` khác nhau**, bao phủ 2016–2025. Dữ liệu năm 2025 có 5.040 dòng và đủ 12 tháng. Một dòng chứa số liệu cho một năm, tháng, mã trạm, hướng và nhóm xe.

| Trường nguồn | Ý nghĩa | Cách dùng |
|---|---|---|
| `JAHR` | Năm đếm | Đổi thành `Year`, dùng để nhóm và tách file |
| `MONAT` | Tháng đếm | Đổi thành `Month` |
| `ZNR` | Mã điểm đếm | Khóa ghép với `ZST_ID` |
| `ZNAME` | Tên vị trí trong bảng lưu lượng | Dùng làm `Street_name` khi xử lý, sau đó bỏ |
| `STRTYP`, `STRNR` | Loại và số hiệu đường | Đổi thành `Street_type`, `Street_number`; không xuất cuối cùng |
| `RINAME` | Hướng lưu thông | Đổi thành `Direction`, dùng xác định hướng đo |
| `FZTYP` | Nhóm xe | `Kfz`: tất cả xe cơ giới; `LkwÄ`: nhóm xe tương tự xe tải theo nguồn |
| `DTVMS` | Lưu lượng trung bình ngày, thứ Hai đến Chủ nhật, gồm mọi ngày | Dùng tính `AADT` và `TR_AADT` |
| `DTVMF` | Lưu lượng trung bình ngày, thứ Hai đến thứ Sáu, không gồm ngày lễ | Dùng tính `AAWT` và `TR_AAWT` |
| `DTVMO`, `DTVDD`, `DTVFR`, `DTVSA`, `DTVSF` | Lưu lượng theo các nhóm ngày trong tuần | Không dùng trong đầu ra |
| `TVMAX`, `TVMAXT` | Lưu lượng ngày lớn nhất và ngày tương ứng | Không dùng trong đầu ra |

Giá trị âm, ví dụ `-29`, biểu thị số liệu không khả dụng. Cột rỗng `Unnamed: 17` phát sinh từ dấu `;` cuối tiêu đề được loại khi chọn các trường xử lý; các trường còn lại được đổi tên bằng ánh xạ tên cột.

## Làm sạch, xử lý hướng và tổng hợp theo năm

1. Bỏ các dòng có `DTVMS < 0`; bộ CSV hiện tại có 4.492 dòng như vậy.
2. Đổi tên các trường bằng ánh xạ `column_names` → `new_column_names`, giữ các cột cần cho xử lý lưu lượng và hướng.
3. Với mỗi cặp `ZNR`, `Year`, nếu có hướng `Gesamt` thì dùng các dòng `Gesamt` để biểu diễn tổng hai hướng. Nếu không có `Gesamt`, giữ các dòng theo hướng riêng.
4. Gán `raw_oneway = False` và `raw_direction` là giá trị thiếu cho `Gesamt`. Các hướng khác được gán `raw_oneway = True`, giữ tên hướng trong `raw_direction`.
5. Nhóm theo `Year`, `ZNR`, `Vehicle_type`, tính trung bình `AADT` và `AAWT` bằng `mean()`. Tên đường và thông tin hướng lấy từ dòng đầu tiên của nhóm.
6. Chuyển nhóm xe thành cột: `Kfz` tạo `AADT`, `AAWT`; `LkwÄ` tạo `TR_AADT`, `TR_AAWT`.
7. Ghép với bảng vị trí đã bổ sung OSM bằng `ZNR` ↔ `ZST_ID`, sử dụng `how='inner'`. Chỉ giữ mã có trong cả hai bảng.
8. Bỏ `Street_name`, kiểm tra dữ liệu và xuất riêng từng năm.

**Quy tắc tổng hợp:** các giá trị năm là trung bình cộng của các dòng tháng được giữ lại, không được tính trọng số theo số ngày trong tháng. Khi không có `Gesamt` và còn nhiều hướng, notebook lấy trung bình các dòng hướng trong cùng nhóm, không cộng lưu lượng các hướng. Vì vậy, kết quả cần được diễn giải theo quy tắc tổng hợp này; `raw_oneway` phản ánh cách gán từ hướng đo, không xác nhận đường thực tế là đường một chiều.

## Ghép đường OpenStreetMap

Notebook ghép OSM trên bảng vị trí trước khi nối với lưu lượng nhiều năm. Cấu hình hiện tại:

```python
osm_cache = Path("osm_cache")
gdf = points_matching(
    gdf,
    retries=5,
    cache_dir=osm_cache,
)
```

- Không truyền `tile_size`, nên dùng mặc định `None`: tải đường cho một bounding box chứa toàn bộ sensor, hiển thị `Loading OSM area 1/1...`.
- `retries=5`: tối đa **5 lần gọi tổng cộng** giữa hai máy chủ Overpass được cấu hình. Dừng ngay khi nhận được phản hồi đầy đủ, hợp lệ; nếu tiếp tục lỗi, thời gian chờ lần lượt là 15, 30, 60 và 120 giây.
- `osm_cache` lưu phản hồi thành công theo mã băm của truy vấn. Nếu có cache hợp lệ cho cùng truy vấn, hàm đọc cache và không cần tải lại.
- Khi mọi lần tải đều lỗi và không có cache dùng được, hàm báo `RuntimeError`. Lỗi HTTP 500/502 xảy ra trong bước tải đường, trước khi ghép điểm.

Hàm tìm đường quanh từng điểm với bán kính ban đầu 3 m, tăng mỗi lần 3 m. Với cấu hình mặc định, bán kính cuối được tìm là 18 m trước khi vượt ngưỡng 20 m. Trong tập ứng viên đầu tiên có kết quả, hàm ưu tiên thứ hạng loại đường rồi đến khoảng cách.

Tọa độ điểm đếm được giữ nguyên. Nếu không ghép được đường, các thuộc tính OSM nhận giá trị thiếu; điểm vẫn có thể xuất hiện trong đầu ra. Dữ liệu OSM dùng chung cho các năm, phản ánh thời điểm tải cache thay vì mạng đường lịch sử của từng năm.

## Kiểm tra và xuất kết quả

[validate_dataset.py](../../../assets/validate_dataset.py) chọn kiểm tra `AADT`: bỏ dòng thiếu `AADT` hoặc hình học, rồi chỉ giữ `2 <= AADT <= 200000`. Hàm không kiểm tra riêng ngưỡng của `AAWT`, `TR_AADT`, `TR_AAWT` hoặc yêu cầu ghép được OSM. Bộ lọc ban đầu dựa trên `DTVMS`; notebook không có bước riêng loại giá trị âm của `DTVMF` trước khi tính trung bình.

Cell lưu dùng `range(2016, 2026)`, tạo các file `treated/Vienna_AADT_AAWT_YYYY.geojson` cho **2016–2025**. Hình học đầu ra là `Point`, WGS 84, tọa độ theo thứ tự kinh độ, vĩ độ. `Year` và `ZNR` nằm trong index khi xử lý và không được ghi vào thuộc tính vì xuất bằng `index=False`; năm được thể hiện trong tên file.

| Trường đầu ra | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Trung bình của `DTVMS` cho nhóm `Kfz`, lượt xe/ngày |
| `AAWT` | Trung bình của `DTVMF` cho nhóm `Kfz`, lượt xe/ngày làm việc |
| `TR_AADT`, `TR_AAWT` | Chỉ số tương ứng cho nhóm `LkwÄ`, cùng đơn vị lưu lượng |
| `raw_name` | Tên điểm đếm từ bảng vị trí |
| `raw_oneway`, `raw_direction` | Thông tin hướng được gán từ `RINAME` theo quy tắc ở trên |
| `osm_name`, `osm_type` | Tên và phân loại đường OSM được chọn |
| `osm_lanes` | Số làn theo kết quả xử lý thẻ OSM |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM; file hiện có có thể lưu dạng chuỗi như `"True"` |
| `osm_distance` | Khoảng cách tới phần đường ứng viên, tính sau phép chiếu EPSG:6933, đơn vị mét, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM sau xử lý, km/h; có thể thiếu |
| `osmid` | Mã đường OSM được chọn; có thể thiếu |
| `geometry` | Điểm đếm gốc, nằm ngoài `properties` trong GeoJSON |

### Thống kê các file hiện có

| Năm | Số dòng CSV ban đầu | Số điểm trong `treated` | Số điểm thiếu `osmid` |
|---|---:|---:|---:|
| 2016 | 4.536 | 60 | 2 |
| 2017 | 4.512 | 62 | 2 |
| 2018 | 4.788 | 67 | 2 |
| 2019 | 5.004 | 71 | 2 |
| 2020 | 5.112 | 71 | 2 |
| 2021 | 5.112 | 71 | 2 |
| 2022 | 5.112 | 71 | 2 |
| 2023 | 5.112 | 71 | 2 |
| 2024 | 5.112 | 70 | 2 |
| 2025 | 5.040 | 70 | 2 |
| **Tổng** | **49.440** | **684** | **20** |

684 là tổng số bản ghi qua 10 file năm; cùng một điểm có thể xuất hiện nhiều năm. Số dòng CSV bao gồm các tháng, nhóm xe và hướng, nên không tương đương số điểm đầu ra.

## Chạy lại notebook

Mở notebook và chạy với thư mục làm việc là `datasets/Austria/Vienna`, bảo đảm có shapefile cùng các file đi kèm và CSV trong `raw`. Chạy lần lượt từ đọc dữ liệu, ghép OSM, tổng hợp đến cell lưu cuối cùng; thư mục `treated` cần tồn tại.

Cache tại `osm_cache` được tái sử dụng cho cùng truy vấn. Xóa file cache tương ứng khi cần cập nhật mạng đường OSM.
