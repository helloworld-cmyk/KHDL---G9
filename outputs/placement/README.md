# F2 · Phân bổ máy đếm theo loại đường (MI-2.3)

[`allocation.csv`](allocation.csv) có 24 dòng cho Vienna, Zurich, Hamburg và Oslo. Mỗi thành phố có sáu tầng và được cấp thêm 25 máy trong bảng này. Giá trị 25 là ngân sách mặc định dùng khi bàn giao MI-2.3. Có thể thay bằng ngân sách khác qua `--budget`.

## Tạo lại bảng

Chạy từ gốc repo với môi trường Python đã cài theo `requirements.txt`.

```powershell
python -m assets.placement --input harmonized_traffic_data/traffic_clean.parquet --road-lengths outputs/buoc_08/km_theo_tp_loai.csv --station-review data/mi23_inputs/station_review.parquet --output outputs/placement --budget 25
```

Bản này dùng `traffic_clean.parquet` phiên bản `6c4f0875dc6d` và [bảng chiều dài theo loại đường của Bước 8](../buoc_08/km_theo_tp_loai.csv). Bảng F5 được sinh bằng `assets.station_review` của Huy ở commit `3adb9bd` từ cùng bản lưu lượng, với tham số mặc định. Khi đã có module F5 trong checkout, có thể tạo lại đầu vào đó bằng lệnh dưới.

```powershell
python -m assets.station_review --input harmonized_traffic_data/traffic_clean.parquet --output data/mi23_inputs
```

Nếu bỏ `--station-review`, chương trình tìm `station_review.parquet` trong thư mục `quality/` cạnh thư mục kết quả. Thành phố và năm chưa có nhãn F5 cho AADT dùng toàn bộ máy có AADT hợp lệ. Bảng F5 đã truyền vào phải có `data_version` trùng với bảng lưu lượng.

## Cách tính

- Dùng AADT hợp lệ năm mới nhất của từng thành phố. Giữ máy `tin_cay` và `dung_duoc_co_ghi_chu` khi có F5 cùng năm. Mỗi `(city, location_id)` được đếm một lần. Nếu một máy có nhiều số đo theo hướng khác nhau cùng tầng, cộng các hướng hợp lệ. Bỏ nhóm có hướng trùng, lẫn số tổng với số theo hướng hoặc không xác định được tầng.
- `motorway_trunk` gồm `motorway`, `trunk` và hai loại `_link` tương ứng. Các tầng còn lại là `primary`, `secondary`, `tertiary`, `residential` và `unclassified_living_street`, gồm `unclassified` và `living_street`. `km` và `ty_le_km` dùng chiều dài trong sáu tầng này.
- `n_may_hien_co` là số máy thuộc tầng trước khi cấp thêm. `sd_aadt` là độ lệch chuẩn mẫu, tính bằng xe/ngày. `nguon_sd` là `thanh_pho` khi tầng có từ 10 máy và `gop` khi dưới 10. Mẫu tham chiếu gộp dùng AADT hợp lệ thuộc sáu tầng ở năm mới nhất có nhãn AADT của mỗi thành phố trong nhóm 24 thành phố Bước 8. Bộ lọc F5 áp dụng cho số máy và độ lệch chuẩn tại từng thành phố được phân bổ.
- `n_nen_them` là số máy được cấp theo Neyman tăng dần. Tầng thiếu máy được ưu tiên đến hai máy trước, sau đó mỗi lượt chọn tầng làm giảm phương sai nhiều nhất. `phuong_sai_giam` là mức giảm phần phương sai của tầng sau khi cấp máy, để trống khi tầng chưa có máy ban đầu. `data_version` là 12 ký tự đầu SHA-256 của bảng lưu lượng, tính lúc chạy.

## Số máy cấp thêm với N = 25

| Thành phố | Máy hiện có trong 6 tầng | Cao tốc/trục chính | Primary | Secondary | Tertiary | Khu dân cư | Unclassified/Living street | Tổng thêm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vienna | 66 | 13 | 0 | 0 | 0 | 10 | 2 | 25 |
| Zurich | 191 | 13 | 0 | 0 | 0 | 8 | 4 | 25 |
| Hamburg | 282 | 3 | 0 | 0 | 0 | 16 | 6 | 25 |
| Oslo | 505 | 0 | 0 | 0 | 0 | 13 | 12 | 25 |

Cả bốn thành phố dùng AADT năm 2025. Có thể kiểm lại cấu trúc bảng, việc lọc F5 và các trường hợp thiếu dữ liệu bằng `python -m unittest assets.tests.test_placement -v`.

## MI-3.1 · Chọn đoạn đặt máy và danh sách máy nên dời

Đặt bốn bảng F1 của Mai trong `data/mi31_inputs/f1/`. Dùng cùng bảng lưu lượng,
N0, D1 và F5 của MI-2.3 và MI-2.4. Thư mục `edge_context` cần kèm
`sources.json` để kiểm checksum của N0. Chạy từ gốc repo khi đã có dữ liệu.
[Bộ F1 của Mai trên Drive](https://drive.google.com/drive/folders/1WUpwMv_7C-MonkIwIj9t-r2ITdPZHVsS)

```powershell
python -m assets.placement_candidates --input harmonized_traffic_data/traffic_clean.parquet --network data/network --allocation outputs/placement/allocation.csv --station-context data/d1_handoff/station_context.parquet --edge-context outputs/context/edge_context --station-review data/mi23_inputs/station_review.parquet --f1 data/mi31_inputs/f1 --output outputs/placement
```

- Giữ các cạnh N0 thuộc sáu tầng, dài từ 100 m, có trung điểm cách mọi máy hiện có ít nhất 200 m và loại đường khác nhóm `_link`. Tính khoảng cách bằng tọa độ EPSG:3035.
- Chuẩn hóa đặc trưng theo các máy đáng tin trong thành phố. Điền giá trị thiếu bằng trung vị của nhóm máy đó. Đặc trưng gồm `betweenness_pct`, số làn, giới hạn tốc độ, mật độ đường, khoảng cách trung tâm, mật độ dân số và số POI. Tính mật độ đường bằng tổng chiều dài cạnh N0 vô hướng nằm trong vòng 1 km chia cho diện tích vòng. Gán `betweenness_pct` cho máy theo cạnh gần nhất cùng tầng trong 50 m. Hai điểm khoảng trống lấy khoảng cách tới máy đáng tin gần nhất cùng tầng. Tầng trống dùng các máy đáng tin của cả thành phố làm mốc.
- Tính `q90 − q10` khi F1 cùng `data_version`, cạnh khớp mã và loại đường, nằm trong phạm vi F1 và cả hai cận hợp lệ. Đổi từng điểm thành hạng phần trăm trong thành phố trên thang 0–1. `diem` là trung bình đều của các điểm có dữ liệu. Bỏ `--f1` để chạy với hai điểm khoảng trống cho tất cả ứng viên.
- Chọn tham lam theo `diem`, phá hòa bằng `edge_id` tăng dần. Mỗi tầng dùng số máy được cấp trong `allocation.csv`. Trung điểm của mọi cặp cạnh đã chọn trong thành phố cách nhau ít nhất 2 km. Báo cáo tổng hợp ghi suất còn thiếu theo từng tầng.
- `relocate.csv` giữ đủ các máy F5 gắn `can_kiem_tra` hoặc có ít nhất ba máy đáng tin **khác** cùng tầng trong vòng 1 km. Đề xuất dời đến trung điểm đoạn đã chọn gần nhất trong thành phố khi khoảng cách không quá **2 km**. Nếu nhiều máy nhắm cùng đoạn, ưu tiên máy gần nhất, hòa thì theo `location_id` tăng dần. Các máy chỉ cần rà soát có `edge_id_goi_y` và `dist_goi_y_km` để trống, kèm lý do trong `ly_do`. Ngưỡng dời 2 km được bổ sung sau góp ý MI-3.1, áp dụng riêng cho việc gợi ý dời máy.

`candidates.parquet` là GeoParquet EPSG:4326. Trong mỗi thành phố, `hang` bắt
đầu từ 1 cho các đoạn đã chọn theo ngân sách mặc định, tiếp theo là tối đa
100 ứng viên dự phòng mỗi tầng để xếp lại theo trọng số. Lấy `sites_selected`
của từng thành phố trong `candidates_summary.json` để xác định số dòng đầu
đã chọn. File tổng hợp cũng ghi số suất thiếu, độ phủ CQR và checksum của N0
và F1.

### Kết quả đợt 1

Lần chạy offline với `data_version=6c4f0875dc6d` chấm 114.723 cạnh đủ điều kiện
và lưu 2.500 cạnh. Cả bốn thành phố đều dùng đủ ngân sách từng tầng theo MI-2.3.

| Thành phố | Vị trí chọn / ngân sách | Vị trí chọn có CQR | Khoảng cách gần nhất giữa hai vị trí đã chọn (m) | Máy cần rà soát | Máy có đoạn gợi ý dời |
|---|---:|---:|---:|---:|---:|
| Vienna | 25/25 | 21 | 2.026,33 | 0 | 0 |
| Zurich | 25/25 | 24 | 2.012,04 | 132 | 3 |
| Hamburg | 25/25 | 7 | 2.030,63 | 36 | 0 |
| Oslo | 25/25 | 7 | 2.211,18 | 157 | 3 |
| **Tổng** | **100/100** | **59** | | **325** | **6** |

113.048 cạnh đủ điều kiện có CQR hợp lệ (98,5%). Trong 100 đoạn được chọn,
41 đoạn dùng hai điểm khoảng trống vì thiếu CQR hợp lệ. Trong 325 máy cần rà
soát, 294 máy có đoạn gần nhất xa hơn 2 km, 25 máy trùng điểm đến với máy gần
hơn. Sáu gợi ý còn lại có khoảng cách dài nhất 1,96 km. Tầng đường của điểm
đến xem trong `candidates.parquet` theo `city` và `edge_id_goi_y`.
