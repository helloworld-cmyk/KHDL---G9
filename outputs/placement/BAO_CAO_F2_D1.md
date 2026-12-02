# F2 và D1 — Phương pháp, kết quả và quyết định tích hợp

Số liệu sử dụng bộ lưu lượng phiên bản `6c4f0875dc6d`. Phần F2 giữ kết quả theo thiết kế đã đăng ký và ghi riêng kết quả phân tích bổ sung ngày 28/11/2026.

## F2 — Phân bổ máy đếm và đánh giá cách chọn vị trí

### Phương pháp

Phân bổ thêm 25 máy cho mỗi thành phố theo sáu tầng đường, dựa trên tỷ trọng chiều dài đường, số máy đang có và độ biến động AADT của từng tầng. Dùng số đo AADT năm 2025 ở bốn thành phố đợt 1 và nhãn F5 để lọc máy hiện có. Ưu tiên nâng các tầng thiếu máy lên hai máy rồi lần lượt cấp máy cho tầng giúp giảm phương sai nhiều nhất. Tầng có dưới 10 máy dùng độ lệch chuẩn gộp. [Cách phân bổ và nguồn vào](README.md)

Trong thử nghiệm chọn vị trí trên mạng N0 của bốn thành phố đợt 1, ứng viên là cạnh dài từ 100 m, cách máy hiện có ít nhất 200 m và thuộc tầng đường hợp lệ. Xếp hạng theo khoảng trống về đặc trưng, khoảng trống địa lý và độ rộng khoảng dự báo F1 (`q90 − q10`) khi có cận hợp lệ. Chọn theo hạn mức từng tầng và giữ khoảng cách tối thiểu 2 km giữa các vị trí mới. Lần chạy offline chọn đủ 100 vị trí, trong đó 59 vị trí có khoảng dự báo F1 hợp lệ. [Kết quả chọn vị trí](README.md#kết-quả-đợt-1)

Bảng rà soát đánh dấu 325 máy hiện có theo cờ F5 hoặc mật độ máy cùng tầng. Sáu máy có đoạn thay thế trong 2 km, mỗi đoạn gợi ý cho một máy. Khoảng cách gợi ý lớn nhất là 1,96 km. Kết quả này dùng để lập danh sách khảo sát. [Bảng rà soát](relocate.csv)

### Đánh giá trên trạm đã có số đo

Dùng Madrid, London và Rennes với 10 seed (42–51). Mỗi lượt dùng cùng cách chia theo ô không gian 5 km và cùng tập giữ riêng cho bốn cách chọn. F2 dùng hai điểm khoảng trống. Ba đối chứng là chọn ngẫu nhiên, ưu tiên đường lớn và trải đều địa lý. Huấn luyện lại HistGradientBoosting của pipeline và đo MAE có trọng số theo tầng đường trên `log10(AADT)` (AADT tính theo xe/ngày).

| Thành phố | Số máy F2 chọn mỗi lượt | Lượt F2 đủ 25 máy | Giảm MAE trung bình khi so cùng số máy |
|---|---:|---:|---:|
| Madrid | 7–12 | 0/10 | −0,004906 |
| London | 19–25 | 3/10 | +0,014823 |
| Rennes | 13–21 | 0/10 | +0,000894 |

- **Theo bản khóa, mục tiêu 25 máy mỗi lượt.** Ba đối chứng chọn đủ ở cả 90 lượt. F2 chỉ đủ ở 3 lượt tại London do giới hạn giãn cách 2 km cùng hạn mức từng tầng. Có 0/10 seed đủ cặp F2–ngẫu nhiên ở cả ba thành phố. Kết luận `chua_du_du_lieu`.
- **Phân tích bổ sung, cùng số máy.** Sau khi đã xem kết quả bản khóa, sửa đổi được ghi vào PREREG trước khi chạy bổ sung. Mỗi đối chứng chọn đúng số máy F2 chọn được ở cùng thành phố và seed. Có đủ 10/10 seed ghép cặp. Trung bình `MAE ngẫu nhiên − MAE F2` là +0,003604, SD mẫu là 0,018363 và khoảng bootstrap 95% là [−0,006170, +0,015189]. Mức giảm trung bình thấp hơn ngưỡng một SD. Kết luận `khong_dat`.

Phép thử dùng các trạm có số đo sẵn ở ba thành phố, với số máy tăng thêm thay đổi theo từng lượt bổ sung. Kết quả đánh giá chiến lược trong phạm vi đó. Đề xuất trên mạng N0 vẫn cần khảo sát vị trí thực địa. MI-4.1 chỉ đưa bảng phân bổ `allocation.csv` lên màn hình vì phần xếp hạng vị trí chưa đạt luật «hơn ngẫu nhiên».

[PREREG F2](https://github.com/helloworld-cmyk/KHDL---G9/blob/a146f1ab2120549e11aad3dcee85c1815779ed78/outputs/placement/PREREG_F2.md) · [Kết quả theo bản khóa và phân tích cùng số máy](https://github.com/helloworld-cmyk/KHDL---G9/blob/c6b8b8b5eea6691ded0e6998d727905ea24451a2/outputs/placement/danh_gia.csv) · [Biểu đồ cùng số máy](https://github.com/helloworld-cmyk/KHDL---G9/blob/c6b8b8b5eea6691ded0e6998d727905ea24451a2/outputs/placement/fig/mae_f2_cung_so_may.png)

## D1 — Dân số và điểm dịch vụ quanh trạm

### Phương pháp và độ phủ

Dùng một tọa độ cho mỗi cặp `(city, location_id)`, lấy từ năm mới nhất có tọa độ hợp lệ. Dữ liệu nguồn được cắt theo bao lồi của các trạm cộng 2 km. Tính bán kính trên EPSG:3035. Cộng dân số ước tính của các ô GHSL 2020 có tâm nằm trong vòng 500 m hoặc 1 km, rồi chia dân số vòng 1 km cho diện tích để có mật độ người/km². Đếm đối tượng OSM có thẻ `amenity`, `shop` hoặc `office` trong 500 m, theo các bản trích xuất SliceOSM ngày 23/11/2026.

Bảng quanh trạm có 48.565 dòng cho 35 thành phố. Có 14 trạm thiếu dân số trong 1 km, gồm cả 3 trạm thiếu trong 500 m. Cả 48.565 trạm có kết quả POI. Ô GHSL `NoData` được giữ trống. Bảng đặc trưng cho F2 tại trung điểm cạnh có đủ 256.680 cạnh N0 của Vienna, Zurich, Hamburg và Oslo. [Nguồn và báo cáo độ phủ](../context/README.md)

### Đánh giá thêm đặc trưng vào model

So sánh model có và chưa có từng gói trên cùng các dòng hợp lệ. Thước đo là MAE trên `log10(AADT)`. Kiểm định gồm 5 fold không gian theo ô 5 km và kiểm định lần lượt giữ lại từng thành phố (LOCO). Báo riêng gói dân số và gói POI để xem đóng góp. Gói quanh trạm gồm cả hai. Gói cấp thành phố gồm dân số, số xe trên 1.000 dân và GDP thực đầu người, ghép với bảng thật theo thành phố và năm. Có 25 thành phố đủ dữ liệu cho các lượt LOCO của gói cấp thành phố.

| Model | Gói quanh trạm giảm MAE không gian trung bình | SD không gian | Số thành phố LOCO có MAE cao hơn | Kết luận gói quanh trạm | Kết luận gói cấp thành phố |
|---|---:|---:|---:|---|---|
| HistGradientBoosting | 0,004319 | 0,003503 | 12/25 | Đạt | Không đạt |
| LightGBM | 0,003337 | 0,002147 | 13/25 | Không đạt | Không đạt |

GHSL là dân số năm 2020 và POI là bản chụp tại thời điểm tải, nên hai nguồn cho biết bối cảnh tĩnh. LightGBM dùng siêu tham số Team 6 trên bộ đặc trưng của pipeline. Bảng hiện có chưa báo phân tích độ nhạy với bán kính 250 m và 2 km, MAE theo xe/ngày hay tầm quan trọng hoán vị.

**Quyết định triển khai.** Gói quanh trạm qua G2 với HistGradientBoosting. Nhóm hoãn đưa vào model pipeline trước 30/11/2026. Nếu model dùng đặc trưng dân số và POI, bước F1 cần chúng cho mọi cạnh N0 mà model dự báo. Pipeline hiện chưa có bước chuẩn bị `edge_context` từ GHSL và SliceOSM khi chạy F1. Bảng tính offline đã phục vụ F2 cho bốn thành phố. [PREREG D1](../context/PREREG_D1.md) · [Kết quả đánh giá và quyết định tích hợp](../context/danh_gia.csv)

## Bàn giao bảng phân bổ F2 cho Hùng, Thi và Lâm

Màn hình hiển thị [`allocation.csv`](allocation.csv) theo thành phố, với sáu tầng đường, số máy hiện có và số máy cấp thêm. Ngân sách mặc định là 25 máy mỗi thành phố. Frontend nhúng bản chụp CSV lúc build. Bảng này độc lập với release và không gọi API F2. Căn cứ quyết định là kết quả `khong_dat` của phép thử cùng số máy.
