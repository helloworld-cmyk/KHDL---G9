# MI-2.2 — Đăng ký trước cách đánh giá F2

- Người phụ trách **Minh**
- Ngày soạn **2026-11-24**. Mốc khóa là commit đầu tiên chứa tài liệu này.
- Mốc code và dữ liệu khi soạn **`63200b6dfc01bdba6ade2dfc1fe7d67cc617aed9`**.

## 1. Câu hỏi và phạm vi

Khi thêm 25 máy đếm, F2 có giúp dự đoán lưu lượng ở các vị trí chưa được đo tốt hơn chọn ngẫu nhiên không? Phép thử cũng đo mức cải thiện của ước lượng lưu lượng trung bình trên mỗi km đường. Thử ở **Madrid, London và Rennes**, với **K = 25** ở từng thành phố. Mỗi thành phố chạy **10 lần lặp** với các seed `42, 43, 44, 45, 46, 47, 48, 49, 50, 51`. Bốn cách chọn dự kiến cho 120 lượt chấm, mỗi lượt có hai thước đo.

## 2. Dữ liệu và nhãn

- Dùng bản `harmonized_traffic_data/traffic_clean.parquet` đã chốt. Trong mỗi thành phố, lấy năm gần nhất có nhãn hợp lệ. Giữ `metric_type = AADT`, `ml_label_ok = True`, `value > 0`, tọa độ hợp lệ và `months_covered` trống hoặc từ 9 tháng trở lên. Mỗi cặp `(city, location_id)` là một máy. Dùng luật gộp chiều theo máy và năm ở [Bước 3 của Thái](../../src/team6/nhan.py). Giữ phạm vi đo `flow_scope`. Loại nhóm trùng hoặc lẫn phạm vi mà luật gộp không xử lý được và báo số nhóm bị loại.
- Dùng bảng [chiều dài đường của Bước 8](../buoc_08/km_theo_tp_loai.csv) và bảng cạnh N0 `data/network/<city>_edges.parquet` do Khanh bàn giao theo §3B.9. Phân tầng theo §7.2. Sáu tầng theo thứ tự từ đường lớn đến đường nhỏ là `motorway`/`trunk` và các `_link` tương ứng, `primary`, `secondary`, `tertiary`, `residential`, `unclassified`/`living_street`. Dùng tầng hợp lệ của máy cho cả bốn cách.
- Ghép `outputs/context/station_context.parquet` từ bản bàn giao D1 theo `(city, location_id)` để lấy `pop_density_1km`, `poi_500m` và khoảng cách đến trung tâm. Trong phép thử, vị trí ứng viên là trạm đã có số đo nên dùng đặc trưng D1 ở tọa độ trạm. Khi có nhãn F5, nhóm máy đang có chỉ giữ `tin_cay` và `dung_duoc_co_ghi_chu`. Khi chưa có F5, dùng toàn bộ máy hợp lệ trong nhóm đó và ghi rõ chế độ đã dùng.
- Khi chạy, tính `data_version` từ SHA-256 của Parquet lưu lượng theo quy ước của nhóm. Ghi năm, fingerprint, bản N0, nguồn D1 và chế độ F5, CQR đã dùng để có thể lặp lại phép thử.

## 3. Cách chia và giữ kín số đo

1. Chiếu tọa độ sang **EPSG:3035**. Gán ô vuông **5 km**, ô nhà của `osmid` và nhóm không gian theo [Bước 4 của Thái](../../src/team6/chia_de.py). Giữ mọi máy cùng nhóm trong cùng phần. Chia trong từng thành phố, sắp máy theo `location_id` trước khi tạo nhóm.
2. Mỗi seed gán nhóm vào 5 fold cân bằng theo số máy bằng `gan_fold` của Bước 4. Xáo thứ tự 5 fold bằng `numpy.random.default_rng(seed)`. Lấy 2 fold đầu làm **máy đang có**, 2 fold tiếp theo làm **vị trí ứng viên** và fold cuối làm **tập đánh giá**. Tỷ lệ mục tiêu là **40% / 40% / 20%** theo số fold, số máy thực tế phụ thuộc nhóm không gian. Dùng cùng phép chia cho cả bốn cách trong cặp `(city, seed)`.
3. Ghép trạm với cạnh N0 gần nhất cùng tầng, tính khoảng cách trên EPSG:3035. Khi hòa dùng `edge_id` tăng dần. Trong nhóm ứng viên, giữ các vị trí có cạnh dài từ **100 m**, bỏ cạnh `_link` và vị trí cách máy đang có dưới **200 m**. Cả bốn cách dùng chung tập ứng viên sau lọc. Khoảng cách giữa các vị trí trong phép thử tính theo tọa độ trạm.
4. Khi chọn vị trí, chỉ đọc nhãn lưu lượng từ nhóm máy đang có. Lưu lượng ở các vị trí được chọn chỉ đưa vào huấn luyện sau khi chốt đủ danh sách. Tập đánh giá giữ riêng đến lúc chấm. Các bước dùng nhãn, gồm huấn luyện, hiệu chỉnh CQR và tính độ lệch chuẩn cho F2, chỉ dùng phần dữ liệu được phép ở thời điểm đó.

## 4. Bốn cách chọn

| Cách chọn | Quy tắc mỗi lần lặp |
|---|---|
| **F2** | Phân bổ 25 máy theo Neyman tăng dần, giảm `Σ W_h² S_h² / n_h` nhiều nhất. `W_h` là tỷ lệ km của tầng và `S_h` là độ lệch chuẩn AADT của máy đang có. Ưu tiên tầng dưới 2 máy. Với tầng dưới 10 máy, dùng `S_h` gộp theo kế hoạch trên 24 thành phố của Bước 8, loại nhãn ứng viên và đánh giá của ba thành phố đang thử trong cùng lần lặp. Chỉ cấp suất cho tầng còn ứng viên. Trong phạm vi suất của từng tầng, chọn tham lam theo điểm tổng và giữ các vị trí F2 đã chọn cách nhau ít nhất **2 km**. |
| **Ngẫu nhiên** | Bốc đều 25 máy khác nhau từ tập ứng viên, không hoàn lại. Dùng bộ sinh NumPy khởi tạo từ `SeedSequence([seed, 1])` để tách lượt bốc khỏi lượt chia nhóm. Đây là mốc chính cho luật kết luận. |
| **Đường lớn trước** | Lấy theo thứ tự sáu tầng ở mục 2, từ đường lớn xuống đường nhỏ, đến khi đủ 25. Cùng tầng thì xếp theo `location_id` tăng dần. |
| **Trải đều địa lý** | Ở mỗi bước, chọn ứng viên có khoảng cách đến điểm gần nhất trong nhóm máy đang có và các vị trí vừa chọn là lớn nhất. Dùng khoảng cách Euclid trên EPSG:3035. Khi hòa dùng `location_id` tăng dần. |

Khi phân bổ F2, nếu nhiều tầng còn dưới 2 máy, ưu tiên tầng có ít máy hơn, kể cả các suất đã cấp. Nếu vẫn hòa thì ưu tiên `W_h × S_h` lớn hơn. Khi mọi tầng khả dụng đã có đủ 2 máy, chọn theo mức giảm phương sai. Phá hòa cuối cùng theo thứ tự tầng ở mục 2.

Điểm F2 là trung bình trọng số bằng nhau của các hạng phần trăm trong thành phố. Dùng hạng trung bình khi giá trị một thành phần bằng nhau. Khi bằng điểm tổng, ưu tiên `location_id` tăng dần.

- **Khoảng trống đặc trưng** là khoảng cách Euclid tới máy đang có gần nhất cùng tầng sau chuẩn hóa. Dùng `betweenness_pct`, số làn, tốc độ, mật độ đường 1 km, khoảng cách tới trung tâm, `pop_density_1km` và `poi_500m`. Tính trung vị điền ô trống, trung bình và độ lệch chuẩn từ nhóm máy đang có. Bỏ đặc trưng trống hoàn toàn hoặc có độ lệch chuẩn bằng 0 trong nhóm này.
- **Khoảng trống địa lý** là khoảng cách đến máy đang có gần nhất cùng tầng. Nếu tầng chưa có máy, dùng nhóm máy đang có của cả thành phố làm mốc cho hai điểm khoảng trống.
- **Bất định** là độ rộng khoảng dự đoán CQR 80%. Chỉ dùng khi có thể huấn luyện và hiệu chỉnh CQR từ nhóm máy đang có của mỗi lượt. Chọn chế độ CQR cho toàn bộ phép thử trước khi chấm. Nếu chưa có quy trình CQR theo phép chia này, dùng hai điểm khoảng trống với trọng số bằng nhau cho tất cả lượt và ghi rõ chế độ.

Nếu ứng viên hợp lệ hoặc ràng buộc phân bổ, giãn cách khiến một cách chọn thiếu 25 máy, ghi số máy chọn được và lý do. Các lượt thiếu không dùng để tuyên bố F2 đạt luật. Giữ nguyên K, seed và ràng buộc giãn cách đã chốt.

## 5. Hai thước đo

1. **Chính — MAE có trọng số trên `log10(AADT)`.** Với mỗi cách và mỗi cặp thành phố–seed, khởi tạo model pipeline của Mai bằng `make_pipeline(seed=42)` trong [`assets/train_traffic_model.py`](../../assets/train_traffic_model.py). Dùng danh sách `FEATURES`, bộ tiền xử lý và cấu hình `HistGradientBoostingRegressor` của hàm này cho cả bốn cách. Fit bộ tiền xử lý và model trên máy đang có cộng 25 máy vừa chọn, với mục tiêu `log10(AADT)`. Dự đoán trực tiếp trên thang log cho cùng tập đánh giá đã tách ở mục 3. Áp dụng [trọng số của Bước 8](../../src/team6/co_cau.py) theo loại đường của từng máy. Tỷ lệ km lấy trong thành phố và tỷ lệ máy lấy trên tập đánh giá, chỉ tính trên các loại có mặt ở cả hai, chặn trọng số ở 10. Dùng cùng trọng số cho cả bốn cách của lượt đó. MAE là tổng sai số tuyệt đối nhân trọng số chia tổng trọng số.
2. **Phụ — sai số tuyệt đối của lưu lượng trung bình trên mỗi km đường**, báo theo xe/ngày. Ước lượng theo `Σ W_h × AADT trung bình của tầng h`. Tính một giá trị từ máy đang có cộng 25 máy đã chọn và giá trị tham chiếu từ toàn bộ máy có nhãn hợp lệ của thành phố trong năm đánh giá. Hai vế dùng cùng tỷ lệ km, chuẩn hóa trên những tầng có máy trong tập tham chiếu. Báo tỷ lệ km được đại diện. Nếu tập huấn luyện thiếu máy ở tầng cần tính, ghi thước đo phụ là thiếu kèm tên tầng.

## 6. Luật kết luận và báo cáo

- Với mỗi thành phố và seed, tính `d = MAE ngẫu nhiên − MAE F2` trên cùng tập đánh giá. Báo kết quả từng thành phố. Để kết luận chung ở **K = 25**, lấy trung bình đều ba thành phố trong từng seed, tạo 10 chênh lệch theo cặp.
- F2 đạt khi **trung bình 10 chênh lệch lớn hơn 0 và ít nhất bằng một độ lệch chuẩn mẫu của 10 chênh lệch** (`ddof = 1`). Nếu thiếu lượt hợp lệ trong phép so chính, kết luận chưa đủ dữ liệu đánh giá. Thước đo phụ dùng để giải thích kết quả.
- Xuất `outputs/placement/danh_gia.csv` cho cả bốn cách, hai thước đo và từng thành phố, seed. Báo chênh lệch từng cặp, trung bình, độ lệch chuẩn và kết luận. Báo khoảng bootstrap 95% cho trung bình chênh lệch bằng 10.000 lần lấy mẫu lại theo cặp seed với seed 42. Nếu không đạt ngưỡng, báo kết quả và giữ phần 1 của F2 là phân bổ theo loại đường theo §7.2 M3.
- Phép thử chỉ chọn các vị trí từng có máy đo. Giá trị tham chiếu của thước đo phụ vẫn phụ thuộc độ phủ của mạng máy hiện có. Vị trí đề xuất khi triển khai còn cần được xét về điều kiện lắp đặt thực tế.

## Sửa đổi

Sau khi khóa, ghi bổ sung ngày, nội dung đổi, lý do và các kết quả đã xem trước khi đổi. Báo lead nhóm khi cần sửa luật.

- **26/11/2026** · Theo góp ý của Khanh, đổi model chấm thước đo chính từ LightGBM nấc 3 của Thái sang HistGradientBoosting của pipeline Mai để kết quả phản ánh model nhóm dùng trong hệ thống. Thước đo vẫn là MAE có trọng số trên `log10(AADT)`. Cách chia dữ liệu, bốn cách chọn vị trí, thước đo phụ và luật kết luận áp dụng như bản đăng ký ban đầu. Ghi sửa đổi và commit trước khi chạy MI-3.2. Tại thời điểm sửa, chưa chạy và chưa xem kết quả đánh giá MI-3.2.

- 2026-11-28 (Khanh quyết, đã thấy kết quả MI-3.2 ngày 26/11: chua_du_du_lieu): giãn cách 2 km cùng hạn mức theo tầng làm F2 chỉ chọn được 7–12 máy ở Madrid, 13–21 ở Rennes, 19–25 ở London, trong khi ba cách còn lại chọn đủ 25, nên không lượt nào so được. Phân tích bổ sung: ở mỗi lượt (thành phố × seed), ba cách ngẫu nhiên, đường lớn trước, trải đều địa lý chọn đúng số máy F2 chọn được (k_f2), trên cùng tập đánh giá; F2 giữ nguyên luật chọn và giãn cách 2 km. Thước đo, trọng số, seed và luật "hơn ngẫu nhiên" (mức giảm trung bình ≥ 1 SD qua 10 seed) giữ nguyên. Báo thêm k_f2 của từng lượt. Kết quả theo bản khóa (chua_du_du_lieu) vẫn giữ trong danh_gia.csv; kết quả mới ghi phuong_phap = "cung_so_may" và gọi là phân tích bổ sung.
