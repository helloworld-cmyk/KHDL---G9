  # Nhật ký Team 6 — dữ liệu thật

> Chỉ THÊM mục mới ở cuối, không xóa/sửa mục cũ. Mỗi bước một mục theo mẫu dưới.

<!--
## Bước XX — <tên> — YYYY-MM-DD — commit <hash>
- Vì sao làm:
- Đã làm (từng bước, file nào):
- Đoán trước:
- Kết quả thật (số + đường dẫn file):
- So với sandbox:
- Tiêu chí xong: [x] ... [ ] ...
- Điều bất ngờ / lo ngại:
- Quyết định cần người dùng chọn:
-->

## Việc tương lai
<!-- Ý tưởng cải tiến nảy ra sau Bước 10 ghi ở đây, KHÔNG chạy lại trên đề thi cuối. -->

## Bước 00 — Khám phá (chỉ đọc) — 2026-11-15 — commit: xem `git log --grep "Buoc 00"`
- Vì sao làm: biết dữ liệu thật có gì, tên/nghĩa cột có khớp notebook sandbox không, trước khi chạy bất cứ thí nghiệm nào.
- Đã làm (từng bước, file nào):
  - Môi trường: Python 3.11.9 trong `.venv-311` (người dùng tự cài, Bước 0 cách A). pandas 2.2.3, pyarrow 23.0.1, duckdb 2.0.0, numpy 1.26.4, scikit-learn 1.7.0, lightgbm 4.7.0.
  - `src/team6/du_lieu.py`: kết nối DuckDB vào `traffic_clean.parquet` (view, không nạp hết) + điều kiện nhãn AADT theo README.
  - `src/buoc_00_kham_pha.py`: danh sách file + SHA256, đếm theo thành phố, phân bố cột, tỷ lệ thiếu. Chạy ~2,4 giây.
  - Sinh sandbox vào thư mục nháp (ngoài repo) để lấy danh sách cột; quét notebook tìm mọi cột được dùng.
  - Viết tay `outputs/buoc_00/bang_cot.csv` (26 dòng) và `outputs/buoc_00/tong_quan.md`.
- Đoán trước: ~344.193 dòng, 35 thành phố, 2015–2025; tên cột gần như giống, 2–4 cột khác nghĩa; máy sandbox gọi là `station_id`; same_value_copies là cờ chứ không phải cột; không có mạng đường đầy đủ.
- Kết quả thật (số + đường dẫn file):
  - 344.193 dòng, 35 thành phố, 48.565 máy (city, location_id), 58.868 máy–chiều, 35.769 (city, osmid), 2015–2025 (`tong_hop.json`). Khớp README.
  - Nhãn AADT: 61.882 dòng, 20.309 máy, 25 thành phố có nhãn; 22 thành phố ≥ 100 máy nhãn; Lisbon 3 máy (ít máy, không đáng tin) (`dem_theo_thanh_pho.csv`).
  - Bảng cột: 8 giống, 12 khác nghĩa, 4 thiếu, 2 khác tên; 10 dòng cần người dùng duyệt (`bang_cot.csv`).
  - Mạng đường đầy đủ: KHÔNG có sẵn (chỉ có code tải 3 thành phố của Team 4).
- So với sandbox: sandbox dùng `location_id` (đoán `station_id` là SAI). `osm_type` thật 22 loại vs 5. `months_covered` thiếu 58,6% dòng nhãn vs 10,8%. Thiếu `osm_lanes` 25,8% vs 27,9%. Chỉ 10 máy một chiều có ≥ 2 chiều để cộng.
- Tiêu chí xong: [x] Có con số đếm cho từng thành phố. [x] Mọi cột notebook cần đều có dòng trong bảng so cột. [x] Ghi rõ có/không có mạng đường đầy đủ (không có).
- Điều bất ngờ / lo ngại:
  - `location_id` KHÔNG duy nhất giữa thành phố: 4.123 mã ở ≥ 2 thành phố (2.060 trong tập nhãn). Phải luôn dùng (city, location_id) — liên quan luật 4.
  - SHA256 trong `SHA256SUMS` không khớp 2 file lớn. Nguyên nhân: commit `db0617e` (Frontend, 2026-11-09) lưu lại file bằng pandas 2.3.3; dữ liệu giống hệt bản `d0b9401`, chỉ khác 8 byte metadata parquet và đầu gzip. Không sửa gì.
  - Notebook sẽ lỗi ở ít nhất 3 chỗ khi `SANDBOX = False` (duplicate_key, cột `city` trong cities_metadata, `.astype(int)` trên ô rỗng) — xem `tong_quan.md` mục 7.
- Quyết định cần người dùng chọn:
  1. Đồng ý "máy" = (city, location_id)?
  2. `duplicate_key` → dùng cờ trong `quality_flags`?
  3. TN 1.3 có bỏ dòng TR_/2W_ không?
  4. Thành phố thật thay cho 7 tên giả trong notebook.
  5. Gộp `osm_type` hiếm? "Đường nhỏ" gồm loại nào?
  6. Xử lý 867 ô rỗng `osm_oneway_implied`.
  7. Xử lý osmid rỗng trong chia nhóm không gian.
  8. Tâm thành phố = lat/lon trong `assets/cities_metadata.csv`?
  9. TN 1.1 (cần dữ liệu giờ) → ghi "không áp dụng"?
  10. Bước 8: tải mạng đường OSM hay báo "không làm được"?
  11. Có báo nhóm về SHA256SUMS lỗi thời không?

### Bước 00 — bổ sung: người dùng duyệt — 2026-11-15
- Người dùng đồng ý cả 10 đề xuất ánh xạ (ghi ở cột `quyet_dinh_da_duyet` trong `outputs/buoc_00/bang_cot.csv`). Câu 10 (mạng đường cho Bước 8) để đến Bước 8 quyết. Câu 11 (SHA256SUMS) chưa trả lời.

## Bước 01 — Chạy lại 34 thí nghiệm trên dữ liệu thật — 2026-11-15 — commit: xem `git log --grep "Buoc 01"`
- Vì sao làm: biết bẫy nào của sandbox có thật trên dữ liệu thật và lớn cỡ nào, và lấy 6 con số bắt buộc cho Bước 2–8.
- Đã làm (từng bước, file nào):
  - Môi trường: Python 3.11.9 (`.venv-311`); pandas 2.2.3, numpy 1.26.4, scipy 1.15.3, scikit-learn 1.7.0, lightgbm 4.7.0, duckdb 2.0.0, pyarrow 23.0.1, nbclient 0.11.0.
  - `src/buoc_01_tao_notebook.py` tạo `notebooks/thi_nghiem_DU_LIEU_THAT.ipynb` từ notebook sandbox (bản sandbox không bị sửa). Mọi chỗ sửa đều theo bảng ánh xạ đã duyệt ở Bước 0. Có kiểm tra "chuỗi cần thay phải khớp đúng 1 lần".
  - `src/buoc_01_chay.py` chạy notebook và ghi thời gian + lỗi của từng ô. Chạy thử 10% số máy (seed 42, chọn theo máy): 214 s (`outputs/buoc_01/mau_10/`).
  - Sửa lỗi sau lần chạy thử (người dùng đồng ý 2026-11-15, chỉ sửa lỗi chạy, không đổi tham số): TN 2.4 bỏ `.astype(int)` khi in; TN 6.6 `n_neighbors=min(7, n)`; TN 6.8 thêm `n_may` + ghi chú "ít máy". TN 3.1 chọn phương án (a): thành phố thiếu năm gốc 2019 thì bỏ qua và ghi vào `tn3_1_loi.csv`.
  - Lần chạy toàn bộ đầu tiên bị ngắt lúc 12:08 (trùng lúc có `replay_pid1756.log`, Java/IDE sập). Đã chạy lại ở chế độ nền: **398 s**, 0 ô bị dừng (`outputs/buoc_01/toan_bo/`, `toan_bo_log.txt`).
  - `src/buoc_01_bay_that.py` lập `bay_that.csv` (36 dòng = 34 TN + 2 phần mở đầu 3.0, 6.0) và `so_bat_buoc.csv`. Cột `so_that` đọc tự động từ CSV/notebook đã chạy.
- Đoán trước → kết quả thật (6 số bắt buộc, `outputs/buoc_01/so_bat_buoc.csv`):
  | Số | Đoán | Thật |
  |---|---|---|
  | Tương quan phần dư tắt (5.2, chỉ Madrid) | 2–3 km | 0,208 (0–0,3 km) → 0,087 (0,3–1) → 0,058 (1–2) → 0,021 (2–5) → −0,030 (5–10). Gần 0 từ khoảng 2 km. |
  | Thiếu `osm_lanes` (6.0) | nhỏ 40–55%, lớn 10–15% | residential 64%, unclassified 75%, service 89%, living_street 78%, tertiary 28%; primary 14%, secondary 17%, trunk 7%, motorway 1%. Đường nhỏ thiếu nhiều hơn đoán. |
  | Tỷ lệ đường nhỏ theo TP (2.3, 5 TP) | 10–60% | Oslo 1%, Hamburg 18%, London 35%, Madrid 45%, Brno 65% |
  | Một chiều / cả đường (2.4) | ~0,5 | chỉ Oslo có đủ: primary 0,41, secondary 0,36, trunk 0,77; service 855,81 (vô lý). Chỉ 7 máy–năm có đủ 2 chiều. **Ít máy, không đáng tin.** |
  | Chỉ số năm FE (3.1) | 2020: −15 đến −25%, các năm khác ±5% | 2020: 86,8; 2021: 89,1; 2022–2025: 92,9–93,5. 2020 khớp đoán; các năm sau KHÔNG hồi về 100 (sai so với đoán). |
  | R² log theo cách chia (6.1) | 0,95 → 0,75 → 0,60 → 0,55 → 0,40 | 0,975 → 0,704 → 0,633 → 0,617 → 0,458 |
- So với sandbox (`outputs/buoc_01/bay_that.csv`):
  - Lớn hơn sandbox: lọc `months_covered` sai làm mất 25/35 TP (sandbox 1/7). Chỉ số năm thô 2024 = 52,5 so với FE 93,5 (Madrid vào từ 2022 với khoảng 4.000 máy). Rò rỉ "cụm tính từ value": MAE log 0,645 → 0,527. Từ log đổi về xe/ngày: thật/expm1 = 1,237 (sandbox 1,112).
  - Ngược sandbox: gbm thắng ridge (giảm MAE 10,8% vs 3,5%; sandbox ridge 17,5% > gbm 14,5%). Hệ số Duan làm dự đoán THỪA (thật/smear = 0,841).
  - Nhỏ hơn sandbox: kiểm định theo dòng báo nhầm 31,7% (sandbox 49,3%). Khoảng 80% thô phủ 75,2% (sandbox 65%). Điểm trùng tọa độ 4% (sandbox 43%).
  - Không áp dụng: TN 1.1 (không có dữ liệu giờ thật), TN 4.1–4.4 (đồ thị lưới mô phỏng, số trùng sandbox), TN 7.1–7.5 (dữ liệu giờ mô phỏng).
- Tiêu chí xong: [x] Mọi TN có dòng trong `bay_that.csv` (kể cả "không áp dụng"). [x] Có 6 số trong bảng trên. [x] Nhật ký ghi phiên bản Python, pandas, scikit-learn, lightgbm, duckdb.
- Điều bất ngờ / lo ngại:
  - Luật 10: TN 6.1 bậc (1) R² = 0,975 > 0,95. Đây là bậc CỐ Ý rò rỉ (dùng giá trị năm trước của chính máy đó), đúng kỳ vọng, không phải điểm báo cáo. Các bậc chia theo máy/ô/LOCO đều ≤ 0,633, không có dấu hiệu rò rỉ.
  - Correlogram (5.2), Moran (5.1, 6.9), giả lặp (2.2) chỉ tính trên Madrid. Cơ cấu (2.3) chỉ tính trên 5 TP. Chỉ số năm chỉ có 4 TP.
  - Madrid chỉ có dữ liệu 2022–2025 → không có chỉ số riêng theo gốc 2019.
  - `flow_scope` quan trọng thứ 2 (0,084), chỉ sau `osm_type` (0,322) → phạm vi đếm (một chiều / cả đường) là nguồn lệch lớn.
  - DI (AOA) không báo được lỗi: MAE LOCO theo nhóm DI là 0,758 / 0,718 / 0,673 / 0,778, không tăng đều.
  - Lisbon 6 máy-chiều (ít máy, không đáng tin).
- Quyết định cần người dùng chọn:
  1. Bước 2: lấy ngưỡng "tắt" nào cho correlogram (ví dụ < 0,05 → ô ≥ 2 km; hay ≈ 0 → ô 5 km)? Cần chọn ngưỡng TRƯỚC khi xem thêm điểm.
  2. Có chạy thêm correlogram + cơ cấu loại đường cho mọi thành phố không (Bước 1 vẫn được nhìn mọi TP), để Bước 2 không chỉ dựa vào Madrid / 5 TP?
  3. Câu 11 Bước 0 (báo nhóm SHA256SUMS lỗi thời) vẫn còn mở.
