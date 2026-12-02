# F2 · Phân bổ máy đếm theo loại đường (MI-2.3)

[`allocation.csv`](allocation.csv) có 24 dòng cho Vienna, Zurich, Hamburg và Oslo. Mỗi thành phố có sáu tầng và được cấp thêm 25 máy trong bảng này. Giá trị 25 là ngân sách mặc định dùng khi bàn giao MI-2.3. Có thể thay bằng ngân sách khác qua `--budget`.

## MI-5.2 · Bộ kết quả F2 bàn giao cho báo cáo và slide

[Phương pháp, kết quả và quyết định tích hợp F2 và D1](BAO_CAO_F2_D1.md) là phần bàn giao cho người tổng hợp báo cáo.

Bộ kết quả dùng AADT năm 2025, `data_version=6c4f0875dc6d`. Bảng phân bổ và vị trí đề xuất áp dụng cho Vienna, Zurich, Hamburg và Oslo. Phép thử hiệu quả chọn vị trí dùng Madrid, London và Rennes.

| Thành phần | Tệp bàn giao | Cách dùng |
|---|---|---|
| Phương án đánh giá | [`PREREG_F2.md`](PREREG_F2.md) | Đọc thiết kế bản khóa, luật hơn ngẫu nhiên và sửa đổi về phép thử cùng số máy. |
| Kết quả từng lượt và tổng hợp | [`danh_gia.csv`](danh_gia.csv) | Dùng dòng `tong_hop` với `city = chung` để trích kết luận. `phuong_phap = f2_so_voi_ngau_nhien` là bản khóa. `phuong_phap = cung_so_may` là phân tích bổ sung. |
| Hình cho báo cáo và slide | [Bản khóa K = 25](fig/mae_f2.png) và [Phân tích cùng số máy](fig/mae_f2_cung_so_may.png) | Hình bản khóa cho biết số lượt chọn đủ 25 máy. Hình bổ sung cho biết số máy thực sự được chọn theo seed. Trên cả hai hình, chênh MAE `ngẫu nhiên − F2` dương nghĩa là F2 có sai số thấp hơn trong lượt đó. |
| Bảng phân bổ | [`allocation.csv`](allocation.csv) | Dùng `n_may_hien_co` và `n_nen_them` để trình bày số máy hiện có và số máy cấp thêm cho từng tầng. Mỗi thành phố có sáu tầng và tổng 25 máy thêm, tức 100 máy cho cả bốn thành phố. |
| Bảng ứng viên và rà soát máy hiện có | [`f2_mi31_6c4f0875dc6d_relocation_fix.zip` trên Drive](https://drive.google.com/file/d/1hcj9ALJbvJhkaRxf3Iz9kmF_HXpHbCyc/view) | Gói bản sửa chứa `candidates.parquet`, `candidates_summary.json` và [`relocate.csv`](relocate.csv). Bảng có 2.500 ứng viên. Dùng `sites_selected` và `hang` để lấy đúng 25 vị trí đã chọn của mỗi thành phố. Trong 325 máy cần rà soát, 6 máy có điểm đến gợi ý, xa nhất 1,96 km. |

100 vị trí được chọn đúng hạn mức từng tầng và cách nhau tối thiểu 2 km trong từng thành phố. SHA-256 của gói ZIP trên Drive là `8bc017e3177dcd1df957033801ce1fdc161dad6b49ff328894c145c9bf42a93c`.

**Kết luận dùng trong báo cáo.** Bản khóa K = 25 có **0/10 seed** đủ cặp F2–ngẫu nhiên ở cả ba thành phố, nên kết luận `chua_du_du_lieu`. Phép thử cùng số máy có **10/10 seed** đủ cặp. Mức giảm MAE trung bình là **0,003604** trên thang `log10(AADT)`, dưới ngưỡng một SD (**0,018363**). Khoảng bootstrap 95% là **[−0,006170, +0,015189]**. Kết luận theo luật đã chốt là `khong_dat`.

Phạm vi MI-4.1 là hiển thị bảng phân bổ theo tầng đường. Các đoạn đề xuất và gợi ý dời máy là đầu ra cho khảo sát. Phép đánh giá hiệu quả dùng những vị trí đã có số đo ở ba thành phố, nên khả năng áp dụng cho đoạn đường mới cần được kiểm tra thực địa.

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

## MI-3.2 · Đánh giá F2 trên trạm có số đo

Dùng ba bảng N0 `madrid_edges.parquet`, `london_edges.parquet`,
`rennes_edges.parquet` trong `data/network/`. Các bảng có ngày mạng đường
23/11/2026. Chạy offline từ gốc repo. [Bộ N0 của nhóm trên Drive](https://drive.google.com/drive/folders/14PX9yRZJiYguxBguNuKtpHXSVzf4yZHl)

```powershell
python -m assets.placement_evaluation --input harmonized_traffic_data/traffic_clean.parquet --network data/network --road-lengths outputs/buoc_08/km_theo_tp_loai.csv --station-context data/d1_handoff/station_context.parquet --station-review data/mi23_inputs/station_review.parquet --output outputs/placement
```

- Chia theo ô 5 km và nhóm `osmid` của Bước 4. Mỗi thành phố và seed dùng chung nhóm máy có sẵn, vị trí ứng viên và tập đánh giá cho cả bốn cách. Nhãn F5 lọc nhóm máy có sẵn.
- F2 dùng hai điểm khoảng trống với trọng số đều theo phương án đã đăng ký. SD gộp dùng các thành phố tham chiếu của Bước 8 và phần máy có sẵn của ba thành phố thử. Giữ ngân sách từng tầng và khoảng cách ít nhất 2 km giữa các điểm F2.
- Mỗi lượt chọn đủ 25 máy huấn luyện mới HistGradientBoosting bằng `make_pipeline(seed=42)`. Thước đo chính chấm trực tiếp sai số `log10(AADT)` có trọng số theo loại đường. Thước đo phụ là sai số tuyệt đối của AADT bình quân theo chiều dài đường.
- `danh_gia.csv` có 240 dòng `luot` cho 120 tổ hợp, mỗi tổ hợp có hai thước đo. Các dòng `chenh_lech` dùng cùng seed và tập đánh giá. Các dòng `tong_hop` ghi số cặp hợp lệ, trung bình, SD mẫu, khoảng bootstrap 95% và kết luận. Điểm thiếu để trống, `ly_do` ghi nguyên nhân. Các dòng lượt lưu ngày N0 và checksum của nguồn vào.
- [Hình so sánh MAE và số lượt chọn đủ 25](fig/mae_f2.png).

### Kết quả theo PREREG_F2

Chạy trên AADT năm 2025 với `data_version=6c4f0875dc6d` và seed 42–51.
Sau khi lọc nhãn và tầng đường, tập trạm có 4.494 máy ở Madrid, 643 ở
London và 340 ở Rennes. Ba phương pháp đối chứng chọn đủ 25 trong 90/90 lượt.

| Thành phố | Số ứng viên sau lọc mỗi lượt | Số vị trí F2 chọn được mỗi lượt | Lượt F2 chọn đủ 25 |
|---|---:|---:|---:|
| Madrid | 1.014–1.121 | 7–12 | 0/10 |
| London | 163–183 | 19–25 | 3/10 |
| Rennes | 89–106 | 13–21 | 0/10 |

Kiểm tra lại cho thấy cả 30 lượt F2 đều được phân bổ đủ 25 suất. Các lượt
chọn thiếu xảy ra khi áp dụng giãn cách 2 km trong hạn mức đã cấp cho từng
tầng đường. London chọn đủ ở các seed 43, 44 và 46. Cả 120 tổ hợp đã được
ghi nhận, với 93 giá trị MAE hợp lệ và 89 giá trị ở thước đo phụ. Ba cặp
hợp lệ ở London có chênh lệch MAE
trung bình `ngẫu nhiên − F2` là 0,0167 trên thang log10. Khoảng bootstrap 95%
là [−0,0061, 0,0327]. Số liệu này dùng để mô tả ba lượt London.

**Kết luận chung là `chua_du_du_lieu`.** Có 0/10 seed có cặp F2–ngẫu nhiên
hợp lệ ở cả ba thành phố. Theo PREREG, giữ phần phân bổ theo tầng làm kết quả
có cơ sở và báo tình trạng thiếu lượt hợp lệ khi xét tích hợp phần gợi ý vị trí.

## MI-3.2b · Phân tích bổ sung với cùng số máy

Chạy trên cùng dữ liệu, cách chia không gian, seed, model và thước đo của
MI-3.2. F2 vẫn phân bổ tối đa 25 suất theo tầng và chọn với giãn cách 2 km.
Trong mỗi cặp thành phố–seed, `k_f2` là số máy F2 thực sự chọn được. Ngẫu
nhiên, đường lớn trước và trải đều địa lý đều chọn đúng `k_f2` từ cùng tập
ứng viên. Sau đó cả bốn cách được chấm trên cùng tập giữ riêng. Dòng sửa
đổi ngày 28/11 được ghi trong [PREREG_F2.md](PREREG_F2.md) trước khi chạy.

Lệnh dưới đây dùng `danh_gia.csv` của bản khóa trong thư mục đầu ra.

```powershell
python -m assets.placement_evaluation --input harmonized_traffic_data/traffic_clean.parquet --network data/network --road-lengths outputs/buoc_08/km_theo_tp_loai.csv --station-context data/d1_handoff/station_context.parquet --station-review data/mi23_inputs/station_review.parquet --output outputs/placement --same-count
```

- Các dòng bổ sung có `phuong_phap = cung_so_may`. Cột `loai_dong` ghi `luot_f2`, `luot_ngau_nhien`, `luot_duong_lon_truoc` hoặc `luot_trai_deu_dia_ly` cho từng cách chọn. Cột `k` ghi `k_f2` cho từng lượt và từng cặp chênh lệch theo thành phố. Cột này để trống ở dòng gộp nhiều lượt hoặc thành phố có số máy khác nhau.
- Chạy lại `--same-count` cập nhật các dòng bổ sung. Để tái chạy riêng bản khóa, dùng một thư mục đầu ra khác. [Biểu đồ phân tích bổ sung](fig/mae_f2_cung_so_may.png)

### Kết quả phân tích bổ sung

Cả 120 lượt có MAE hợp lệ. Thước đo phụ có 115/120 giá trị. Năm lượt Madrid
thiếu máy ở tầng `unclassified_living_street` trong tập huấn luyện.

| Thành phố | Số máy thêm mỗi lượt | Cặp F2–ngẫu nhiên | MAE ngẫu nhiên trừ MAE F2 (trung bình) |
|---|---:|---:|---:|
| Madrid | 7–12 | 10/10 | −0,004906 |
| London | 19–25 | 10/10 | +0,014823 |
| Rennes | 13–21 | 10/10 | +0,000894 |

Gộp đều ba thành phố trong từng seed cho đủ **10/10 seed hợp lệ**. Trung bình
`MAE ngẫu nhiên − MAE F2` là **+0,003604**, SD mẫu là **0,018363**, khoảng
bootstrap 95% là **[−0,006170, +0,015189]** trên thang log10.

**Kết luận `khong_dat`.** Mức giảm MAE trung bình nhỏ hơn một SD theo luật
đã chốt. Với kết quả này, MI-4.1 đưa phần phân bổ theo tầng
(`allocation.csv`) lên màn hình. Kết luận `chua_du_du_lieu` của bản khóa
vẫn nằm trong `danh_gia.csv` và áp dụng riêng cho phép thử K = 25.
