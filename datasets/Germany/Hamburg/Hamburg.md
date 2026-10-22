# Dữ liệu giao thông Hamburg

**Nguồn dữ liệu gốc:**

- [Behörde für Verkehr und Mobilitätswende — Verkehrsstärken Hamburg](https://metaver.de/trefferanzeige?docuuid=6520CBEF-D2A6-11D5-88C8-000102DCCF41), theo [source.txt](source.txt).
- Phương pháp chuẩn hóa theo paper [Harmonized Annual Averaged Traffic Data at Street Segment Level for European Cities](https://doi.org/10.1038/s41597-025-05698-y), phần Methods và Table 2, Table 4. Paper dùng Hamburg 2015–2023; notebook hiện xử lý bản raw cập nhật cho **2015–2025**.

## 1. Trường đầu vào

Thư mục [raw/verkehrsstaerken_json](raw/verkehrsstaerken_json/) chứa bốn lớp dữ liệu, mỗi lớp có hai bản chiếu EPSG:25832 và EPSG:4326. Chỉ dùng bản **EPSG:4326** của lớp trung bình năm ô tô cho đầu ra chính, tránh đọc cả hai bản rồi nhân đôi dữ liệu.

| Lớp JSON, chưa gồm hậu tố hệ tọa độ | Nội dung / cách sử dụng |
|---|---|
| `de_hh_up_verkehrsstaerken_dtv_dtvw` | DTV/DTVw ô tô theo năm, kèm tọa độ; nguồn chính để xuất AADT/AAWT |
| `de_hh_up_kfz_temporaere_zaehlungen` | Số liệu đếm ô tô theo năm và hướng, có cả `Querschnitt` và các hướng riêng; chỉ kiểm kê, không cộng/nối vào lớp năm |
| `de_hh_up_radverkehr_dtv_dtvw` | DTV/DTVw xe đạp; không đưa vào lưu lượng ô tô |
| `de_hh_up_radverkehr_pegel` | Số đếm xe đạp lịch sử theo đợt; không dùng làm AADT/AAWT ô tô |

File chính: [de_hh_up_verkehrsstaerken_dtv_dtvw_EPSG_4326.json](raw/verkehrsstaerken_json/de_hh_up_verkehrsstaerken_dtv_dtvw_EPSG_4326.json), có **364 trạm**, các cột năm **2014–2025**.

| Trường | Ý nghĩa |
|---|---|
| `id` | Mã định danh bản ghi nguồn |
| `zaehlstelle` | Mã trạm; giữ dạng chuỗi để bảo toàn số 0 đầu, dùng làm khóa nối |
| `tensor` | Mã tham chiếu trạm trong nguồn; đổi thành `Ebene` ở bảng trung gian |
| `bezeichnung` | Tên đường/mô tả vị trí trạm |
| `dtv_YYYY` | Lưu lượng trung bình ngày năm, thứ Hai–Chủ nhật, xe cơ giới/24 giờ |
| `dtvw_YYYY` | Lưu lượng trung bình ngày làm việc của năm theo nguồn, thứ Hai–thứ Sáu, xe cơ giới/24 giờ |
| `sv_am_dtvw_YYYY` | Tỷ lệ xe nặng trên DTVw, %; nhóm xe có khối lượng toàn bộ cho phép trên 3,5 tấn |
| `erhebungsmethode_YYYY` | Phương pháp đo của năm tương ứng, nếu có: vòng cảm ứng, cảm biến hồng ngoại, đếm thủ công… |
| `anmerkung_YYYY` | Ghi chú theo năm, có thể gồm ảnh hưởng công trường |
| `geometry` | Vị trí điểm đo, WGS84 / EPSG:4326 |

DTV/DTVw đã là chỉ số trung bình năm do nguồn cung cấp. Notebook không tính lại từ số đếm giờ/ngày và không lấy trung bình giữa các năm.

## 2. Quy trình xử lý

Theo [hamburg.ipynb](hamburg.ipynb):

1. **Kiểm kê và đọc dữ liệu.** In số đối tượng, hệ tọa độ và khoảng năm của các file raw. Đọc lớp năm ô tô EPSG:4326; xác nhận mã trạm không thiếu, không trùng và hệ tọa độ đúng. In danh sách mã trạm, bảng ánh xạ chỉ số và bảng raw.

2. **Chọn khoảng năm tự động.** Đặt `START_YEAR = 2015`, tìm các cột `dtv_YYYY`, `dtvw_YYYY` và đếm giá trị số hiện có. Lấy năm mới nhất có ít nhất một trong hai chỉ số làm `END_YEAR`; bản raw hiện tại cho kết quả 2025. Không đưa 2014 vào đầu ra; báo các năm thiếu hoàn toàn và không xuất file rỗng.

3. **Chuyển bảng rộng sang bảng dài.** Tạo một dòng cho mỗi cặp trạm–năm. Đổi `zaehlstelle` → `Street_id`, `bezeichnung` → `raw_name`, `dtv_YYYY` → `AADT`, `dtvw_YYYY` → `AAWT`, `sv_am_dtvw_YYYY` → `TR_pct_AAWT`. Giữ phương pháp đo và ghi chú theo năm dưới tên `raw_techno`, `raw_note`. Chuyển các chỉ số sang dạng số, giá trị không chuyển được thành thiếu; bỏ dòng thiếu cả AADT và AAWT. Không cộng các hướng từ lớp đếm tạm thời.

4. **Nối vị trí.** Tách bảng trạm duy nhất từ chính lớp năm, nối `left` theo `Street_id` với kiểm tra `many_to_one`. Tạo GeoDataFrame EPSG:4326; không cần Excel hoặc lớp `app_kfz_pegel` của notebook cũ. Giữ số đo có ghi chú công trường; ghi chú không được coi là chỉ số lưu lượng.

5. **Kiểm tra chất lượng.** In số thiếu theo cột và thống kê lỗi theo năm. Xác nhận hình học là Point, loại hình học không hợp lệ; gọi `validate_dataset` dựa trên `AADT` để bỏ dòng thiếu AADT hoặc tọa độ và giữ `2 <= AADT <= 200000`. AAWT ngoài cùng khoảng được chuyển thành thiếu; `TR_pct_AAWT` ngoài [0, 100] cũng chuyển thành thiếu, không xóa một AADT hợp lệ. Không điền 0 cho dữ liệu thiếu.

6. **Ghép OSM cho từng trạm.** Chỉ gọi `points_matching` một lần trên bảng trạm có dữ liệu hợp lệ. Dùng bán kính đầu 3 m, tăng 3 m, giới hạn tham số 20 m; vòng lặp hiện tại xét đến 18 m. Ưu tiên đường theo mức quan trọng của `highway`, rồi theo khoảng cách. Cache tại `.osm_cache/points`, tối đa 3 lần thử tải với thời gian chờ đầu 5 giây. Lỗi tải làm dừng cell; không tìm được đường thì giữ trạm với thuộc tính OSM thiếu.

7. **Nối thuộc tính và thống kê.** Nối kết quả OSM về bảng trạm–năm bằng `Street_id`, kiểm tra `many_to_one` và bảo toàn số dòng. In bảng tên nguồn/OSM, trạm chưa ghép được, kích thước bảng, các cột và số thiếu. Tạo thống kê theo năm, phân phối AADT/AAWT, biểu đồ số quan sát và bản đồ AADT năm cuối.

8. **Xuất và đọc lại kiểm tra.** Ghi `treated/Hamburg_AADT_AAWT_YYYY.geojson` cho từng năm có dữ liệu hợp lệ, `index=False`; vẫn xuất `Street_id`, `year` vì hai trường này là cột dữ liệu. Đọc lại từng file để kiểm tra số dòng, EPSG:4326, năm, mã trạm và ba chỉ số lưu lượng/tỷ lệ. File cùng tên được cập nhật khi chạy lại; không xóa các file khác.

Kết quả hiện có: **11 file, 3.429 bản ghi trạm–năm**. Không có AADT bị loại do thiếu, vượt ngưỡng hoặc lỗi tọa độ. Ghép được OSM cho **361/364 trạm**; ba trạm còn lại vẫn nằm trong dữ liệu đầu ra.

| Năm | Số bản ghi xuất |
|---|---:|
| 2015 | 340 |
| 2016 | 360 |
| 2017 | 361 |
| 2018 | 362 |
| 2019 | 361 |
| 2020 | 307 |
| 2021 | 263 |
| 2022 | 271 |
| 2023 | 214 |
| 2024 | 300 |
| 2025 | 290 |

Các năm dùng chung kết quả ghép OSM tại thời điểm tải/cache, không phải mạng đường lịch sử của từng năm. Tập trạm thay đổi theo năm nên trung bình trên toàn bộ trạm của mỗi năm không trực tiếp biểu diễn xu hướng trên một tập trạm cố định.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `Street_id` | Mã trạm nguồn, dạng chuỗi có giữ số 0 đầu |
| `year` | Năm của số liệu |
| `AADT` | Lưu lượng tất cả xe cơ giới trung bình ngày năm, lượt xe/ngày |
| `AAWT` | Lưu lượng tất cả xe cơ giới trung bình ngày làm việc của năm theo nguồn, lượt xe/ngày |
| `TR_pct_AAWT` | Tỷ lệ xe nặng trên AAWT, %; không phải số xe tải/ngày |
| `raw_name` | Tên đường/mô tả vị trí từ nguồn |
| `raw_techno` | Phương pháp đo của trạm trong năm tương ứng |
| `raw_note` | Ghi chú nguồn của năm tương ứng |
| `osm_name` | Tên đường OSM được ghép |
| `osm_type` | Loại đường theo thẻ `highway` |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính một chiều của đường OSM; file hiện có có thể biểu diễn bằng chuỗi `"True"`/`"False"` |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học Point EPSG:4326, nằm ngoài `properties`; tọa độ theo thứ tự kinh độ, vĩ độ |

Các giá trị thiếu được ghi là `null`. Không xuất `id`, `Ebene`, `bezeichnung` trung gian; không tạo `raw_oneway` hoặc `raw_direction` khi lớp năm không cung cấp các trường này. `osm_oneway` không xác định hướng đếm của cảm biến.

## 4. Một bản ghi mẫu

Lấy từ file hiện có [Hamburg_AADT_AAWT_2025.geojson](treated/Hamburg_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "Street_id": "0101930",
    "year": 2025,
    "AADT": 50000.0,
    "AAWT": 53700.0,
    "TR_pct_AAWT": 4.0,
    "raw_name": "Krohnstieg NO Garstedter Weg",
    "raw_techno": "Induktivschleife",
    "raw_note": null,
    "osm_name": "Krohnstieg",
    "osm_type": "trunk",
    "osm_lanes": 3.0,
    "osm_oneway": "True",
    "osm_distance": 3.8485406193767755,
    "osm_maxspeed": 60.0,
    "osmid": 911730207.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      9.975571801620166,
      53.64578602432645
    ]
  }
}
```
