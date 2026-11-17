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
- (Bước 7) Lưới r của độ trễ không gian dừng ở 5 km và cả 5 fold đều chọn 5 km (mép lưới). Có thể thử r lớn hơn — chỉ sau Bước 10.
- (Bước 10) Barcelona: 80% máy đoán THIẾU, phần dư TB +0,22 log10 (≈ thật gấp 1,66 lần) → lệch cả thành phố (mức xe chung của TP). Ý tưởng: đặc trưng cấp TP không lấy từ nhãn (dân số FUA, mật độ đường, quy mô TP) hoặc hiệu chỉnh mức TP bằng vài máy đầu tiên (nhánh P1). Chỉ thử trên CV/LOCO, KHÔNG chạy lại trên Barcelona.
- (Bước 10) Đường lớn đoán thiếu nặng nhất (trunk −41%, primary −28% tổng xe sau Duan) → kiểm tra trên LOCO xem model có "nén" về giữa ở đường lớn của TP đông xe không (ví dụ thêm mật độ dân số quanh đường).
- (Bước 10) Duan chung 1,408 làm dư 17% trên CV nhưng thiếu 28% trên Barcelona → hệ số một con số không chuyển được giữa TP; có thể thử Duan theo loại đường (đánh giá trên LOCO).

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

## Bước 02 — Khóa đề thi (PREREG) — 2026-11-15 — commit: xem `git log --grep "Buoc 02"`
- Vì sao làm: viết ra cách chấm điểm TRƯỚC khi xây model, để không chọn cách chấm theo điểm đẹp.
- Đã làm (từng bước, file nào):
  - Đếm cơ cấu loại đường / một chiều / số năm của 25 thành phố có nhãn (chỉ đếm, không chạy model): `outputs/buoc_02/co_cau_theo_thanh_pho.csv`, `so_may_theo_nam.csv`. KHÔNG mở `tn6_8_loco_theo_tp.csv` khi chọn đề thi.
  - Người dùng chọn "mặc định hết" cho 7 mục, và đo correlogram nhiều thành phố trước khi khóa cỡ ô.
  - `src/team6/de_thi.py`: `ten_thanh_pho_de_thi`, `loai_thanh_pho_de_thi(df)`, `sql_loai_thanh_pho_de_thi()` (đọc tên từ `PREREG.md`, không ghi cứng). `tests/test_de_thi.py`: 9 test, 9 qua.
  - `PREREG.md` viết theo mẫu `PREREG_MAU.md`. **Người dùng tự commit.**
  - `src/buoc_02_correlogram.py`: lọc thành phố đề thi ngay khi đọc (SQL + hàm pandas), correlogram phần dư (log10 − median theo `osm_type` trong thành phố) cho 21 thành phố train ≥ 100 máy. Chạy 4 giây.
- Luật cỡ ô khóa TRƯỚC khi chạy (người dùng đồng ý "ok"): trung vị r qua thành phố; cỡ ô = mép dưới khoảng đầu tiên có trung vị ≤ 0,02; cỡ ô cuối = max(5 km, giá trị đó).
- Đoán trước: phần lớn thành phố ≈ 0 từ 2–5 km; trung vị 2–5 km cỡ 0,02–0,04; cỡ ô vẫn 5 km (25% khả năng phải 10 km).
- Kết quả thật (`outputs/buoc_02/correlogram_trung_vi.csv`, `correlogram_theo_tp.csv`, `ket_qua_o.json`, `fig/correlogram.png`):
  | Khoảng (km) | 0–0,3 | 0,3–1 | 1–2 | 2–5 | 5–10 | 10–20 |
  |---|---|---|---|---|---|---|
  | Trung vị r (21 TP) | 0,234 | 0,043 | 0,010 | 0,005 | −0,004 | −0,008 |
  → khoảng đầu tiên ≤ 0,02 là 1–2 km → max(5, 1) = **ô 5 km**. Tắt NHANH hơn đoán (trung vị 2–5 km = 0,005 < 0,02–0,04 đoán).
  - Kiểm tra lại Madrid: 0,211 / 0,092 / 0,061 / 0,022 / −0,029 (Bước 1: 0,208 / 0,087 / 0,058 / 0,021 / −0,030). Lệch nhỏ vì Bước 2 gom theo (city, location_id, direction), Bước 1 gom theo nhiều cột hơn.
- PREREG đã khóa: đề thi **Barcelona**; ô 5 km EPSG:3035, 5 fold, cùng `osmid` chung fold, seed 42, phụ LOCO; MAE log10 (phụ MAPE, MAE theo loại đường, độ phủ/độ rộng khoảng 80%); baseline median log10 theo `osm_type` × TP, fallback `osm_type` khi < 10 máy train; năm gốc 2023; bỏ AAWT; giữ máy một chiều + `flow_scope`; thắng nếu giảm MAE ≥ 5% so baseline, mỗi nấc ≥ 1 sd giữa fold, hòa → đơn giản hơn.
- So với sandbox: sandbox tắt ~5 km; thật trung vị tắt ~1–2 km, nhưng giữ 5 km theo luật tối thiểu.
- Tiêu chí xong: [x] Đủ 7 mục, mỗi mục một lựa chọn duy nhất, có lý do. [ ] Đã commit `PREREG.md` — **chờ người dùng tự commit**, rồi ghi hash vào nhật ký.
- Điều bất ngờ / lo ngại:
  - **Oslo** tắt rất chậm: r = 0,138 ở 2–5 km, 0,102 ở 5–10 km, 0,043 ở 10–20 km. Có thể do 36% máy trên cao tốc / trunk dài. Ô 5 km có thể vẫn hơi lỏng với Oslo.
  - Grenoble khoảng 10–20 km: ít máy, không đáng tin (thành phố nhỏ).
  - Bước 1 Madrid-only gợi ý "2 km", thật nhiều TP còn ngắn hơn → mức 5 km là bảo thủ, chấp nhận được.
- Quyết định cần người dùng chọn:
  1. Commit `PREREG.md` (lệnh gợi ý: `git add PREREG.md PREREG_MAU.md && git commit -m "Team6 Buoc 02: khoa PREREG"`), rồi báo hash.
  2. Với Oslo tắt chậm: giữ nguyên (theo luật đã khóa) — chỉ ghi chú khi báo kết quả theo thành phố?
  3. Câu 11 Bước 0 (SHA256SUMS lỗi thời) vẫn mở.

### Bước 02 — bổ sung: người dùng chọn — 2026-11-15
- Test: thêm `tests/` bằng `git add -f` (phương án 2a), không sửa `.gitignore`.
- Oslo tắt chậm (r = 0,102 ở 5–10 km): giữ nguyên ô 5 km theo luật đã khóa; ghi chú khi báo kết quả theo thành phố.
- `PREREG.md`: chưa commit lúc ghi mục này — chờ người dùng tự commit và báo hash.
- `PREREG.md` + `PREREG_MAU.md` đã commit: **cbfdf8a** ("Team6 Buoc 02: khoa PREREG", theo lệnh người dùng). Tiêu chí xong Bước 2: [x] Đủ 7 mục. [x] Đã commit, hash ghi ở đây. Từ đây mọi thay đổi PREREG chỉ được THÊM vào mục "Sửa đổi".

## Bước 03 — Làm sạch nhãn: mỗi máy một đáp án — 2026-11-15 — commit: xem `git log --grep "Buoc 03"`
- Vì sao làm: model chỉ tốt bằng nhãn; cần 1 dòng = 1 máy (city, location_id), nhãn AADT quy về năm gốc 2023.
- Đã làm (từng bước, file nào):
  - `src/team6/nhan.py` (đọc + loại đề thi ngay khi đọc, 6 bộ lọc, `chon_nam_theo_pham_vi`, `chi_so_nam(bang, may_train)`, `quy_ve_nam_goc`, `gop_theo_may`); `src/buoc_03_nhan.py`; `tests/test_nhan.py` (11 test). Toàn bộ `tests/`: 19 qua.
  - Người dùng duyệt trước: (A) chỉ số năm tính lại trong fold — `nhan.parquet` chỉ để mô tả/vẽ/test, CV dùng `nhan_theo_nam.parquet` + `chi_so_nam(..., may_train)`; (B) 10 TP không có AADT được mất 100% không cần dừng.
  - Phát hiện khi soi máy ví dụ: 144 máy (Montpellier 92, Rennes 52) trộn năm đếm một chiều với năm đếm cả đường; năm một chiều ≈ 0,56 × năm "both" (median, 82 máy Montpellier). Người dùng yêu cầu chạy thử cả 3 cách a/b/c, so bằng ĐẶC ĐIỂM NHÃN (không dùng điểm model) → **chốt (b)**: máy có năm cả đường (both / đã cộng) chỉ dùng các năm đó.
- Đoán trước: còn ~19.800 máy (~41%); 10 TP không AADT mất 100%; Montpellier mất nhiều nhất ở bộ lọc AAWT (10–20%); `months_covered` làm mỗi TP mất < 10%; log10 min 0,3–1, median ~3,7, max ~5,2; < 1 phút.
- Kết quả thật (`outputs/buoc_03/pheu_loc.csv`, `so_sanh_cach_abc.json`, `fig/phan_phoi_nhan.png`):
  | Bộ lọc | Máy trước → sau | Dòng sau |
  |---|---|---|
  | 1 loại đề thi | 48.053 → 48.053 | 339.163 |
  | 2 chép trùng | → 47.772 | 302.089 |
  | 3 modelled | → 32.348 | 196.926 |
  | 4 chỉ AADT | → 20.251 | 61.402 |
  | 4b ml_label_ok còn lại | → 20.251 | 61.402 |
  | 5 months_covered | → 19.800 | 59.764 |
  | 6 cộng hai chiều (26 máy) | → 19.800 | 59.730 |
  | 6b phạm vi đếm, cách b | → 19.800 | 59.426 |
  - **19.800 máy, 24 TP**, mỗi máy 1 dòng. log10: min 0,300; 1% 1,999; 5% 2,509; 25% 3,301; median 3,746 (5.566 xe/ngày); 75% 4,092; 95% 4,545; 99% 4,938; max 5,270. Không nhãn ≤ 0.
  - Mất > 50%: chỉ 10 TP miễn (Amsterdam, Marseille ở bộ lọc 3; 8 TP còn lại ở bộ lọc 4). Đúng đoán: 19.800 máy.
  - Sai đoán: Montpellier không mất máy nào ở bộ lọc 4 (máy có AAWT đều có AADT). Paris mất 17,5% ở `months_covered` (> 10% đoán). Các TP Anh mất 9–24% ở bộ lọc modelled (không đoán trước).
  - So sánh a/b/c (144 máy trộn): sd log10 giữa các năm trong máy 0,140 / 0,065 / 0,065; số máy 19.800 / 19.800 / 19.788; (b) đổi nhãn 123 máy > 0,01 log10, median +0,077 (≈ +19%). (c) làm Lisbon mất 3/3 máy (ít máy, không đáng tin).
  - Chỉ số năm (mô tả, mọi máy train, cách b): 2015 104,7; 2019 104,7; 2020 93,9; 2021 97,6; 2022 100,2; 2023 100; 2024 99,6; 2025 99,7.
  - Ví dụ Montpellier `134794491`: 77 dòng → chép trùng 11 → chỉ AADT 4 (2015 một chiều 2.712; 2022 both 3.302; 2023 hai hướng 2.745 + 2.487) → cộng 2023 = 5.232 → cách b bỏ năm 2015 một chiều → quy đổi 2022 = 3.296,7 → median **4.264**, log10 3,630 (cách a: 3.291).
  - `flow_scope` sau lọc: whole_road 13.030, one_direction 3.640, both_on_oneway_way 2.446, unknown 684.
- So với sandbox: sandbox lọc `months_covered` làm mất cả TP (Brenov); thật, nhờ giữ ô rỗng, không TP có nhãn nào mất > 17,5%.
- Tiêu chí xong: [x] Không TP nào mất > 50% mà không có giải thích (10 TP miễn, đã duyệt B). [x] Không còn máy TP đề thi (test). [x] Mỗi máy đúng 1 dòng (test). [x] Phân phối log10 in min/phân vị/max; không ≤ 0.
- Điều bất ngờ / lo ngại:
  - Phép cộng hai hướng không luôn ra "cả đường": 4 máy có cả năm both và năm đã cộng, tỉ lệ đã cộng/both median 0,73 (0,18–1,58) — ít máy, không đáng tin. Có thể "hai hướng" ở Montpellier là hai điểm đếm khác nhau trên cùng `osmid` (cờ `multi_geometry_id`).
  - Nhãn rất nhỏ: min ≈ 2 xe/ngày, 1% ≈ 100 xe/ngày — đúng luật README (2–200.000) nhưng có thể là lỗi máy; chưa lọc thêm (không có trong PREREG).
  - 8.976 máy (45%) chỉ có 1 năm → không đóng góp vào chỉ số năm.
- Quyết định cần người dùng chọn:
  1. (Đã chốt) cách b cho máy trộn kiểu đếm. File a/c giữ để tham khảo, KHÔNG dùng ở Bước 4.
  2. Có thêm vào PREREG mục "Sửa đổi" ghi quyết định (b) không (PREREG mục 5 chưa nói tới máy trộn kiểu đếm)? Chưa thấy điểm test nào.
  3. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 03 — bổ sung — 2026-11-15
- Người dùng đồng ý ghi cách (b) vào mục "Sửa đổi" của `PREREG.md` (đã thêm, chỉ thêm dòng, không sửa nội dung cũ). **Người dùng tự commit `PREREG.md`.** Chưa thấy điểm test nào.
- `PREREG.md` sửa đổi (cách b) đã commit: **8e20b49**.

## Bước 04 — Chia đề theo không gian — 2026-11-15 — commit: xem `git log --grep "Buoc 04"`
- Vì sao làm: máy test không được "nằm sát" máy train (luật 4), nếu không điểm CV đẹp giả.
- Đã làm (từng bước, file nào):
  - Prompt nói UTM theo vùng; PREREG khóa EPSG:3035 → người dùng đồng ý dùng EPSG:3035 (một lưới chung cho 24 TP).
  - `src/team6/chia_de.py` (`doi_toa_do`, `gan_o`, `gan_o_nha`, `gom_nhom` union-find, `gan_fold` cân bằng, `chia`); `src/buoc_04_chia_de.py`; `tests/test_chia_de.py` (9 test). Toàn bộ `tests/`: 28 qua. Chạy 0,6 s.
  - Đọc `outputs/buoc_03/nhan.parquet` → `loai_thanh_pho_de_thi()` ngay sau khi đọc.
  - Lần chạy đầu (gom "cùng ô hoặc cùng osmid"): 37 osmid vắt ô ở Madrid nối 13 ô → 1 nhóm 4.541 máy; fold 0 = 1 nhóm toàn Madrid (4.541 / 3.815 / 3.815 / 3.815 / 3.814). Người dùng chọn (b) "ô nhà cho mỗi osmid" và ghi vào PREREG "Sửa đổi". Chưa có điểm model nào.
- Đoán trước: ~550 ô; 520–550 nhóm; osmid vắt ô < 1%; mỗi fold ~3.960 máy lệch < 1%; ô đông nhất 300–500 máy (Madrid/Paris); mỗi fold đủ loại đường chính, lệch ±5 điểm %; LOCO Madrid 24%.
- Kết quả thật (`outputs/buoc_04/folds.csv`, `co_cau_fold.csv`, `loco.csv`, `tom_tat.json`, `fig/folds.png`):
  - 19.800 máy, 24 TP, 602 ô, 602 nhóm (ô nhà), 17.029 osmid, 88 vắt > 1 ô (0,5%), 97 máy đổi sang ô nhà, 226 máy thiếu osmid. **osmid ở > 1 fold = 0.**
  - Máy mỗi fold: **3.960 × 5 (20,0%)**; 119–121 nhóm mỗi fold.
  - Ô đông nhất: 1.026 máy (Madrid, 5,2% tổng) — gấp đôi đoán.
  - Cơ cấu (%, fold 0–4): residential 22,7 / 19,6 / **31,8** / 21,7 / 21,5; tertiary 22,6 / 19,1 / 18,9 / 20,5 / 21,0; primary 22,6 / 22,5 / 15,8 / 20,2 / 20,3; secondary 16,5 / 20,5 / 15,4 / 19,4 / 18,5; trunk 6,4 / 6,7 / 4,6 / 4,5 / 4,7; motorway 1,9 / 3,1 / 1,2 / 2,9 / 3,0. Không fold nào thiếu loại chính.
  - Fold 2 nghiêng về đường nhỏ vì chứa Montpellier 1.090 / 1.746 máy và Rouen 816 / 1.747 (TP Pháp nhiều residential). Lệch residential +10 điểm % > ±5 đoán.
  - TP theo số fold có mặt: 16 TP ở cả 5 fold, 4 TP ở 4 fold, 3 TP ở 3 fold, 1 TP ở 2 fold. Madrid: 1.146 / 1.366 / 112 / 1.355 / 808.
  - LOCO: 24 fold; nhỏ nhất Lisbon 3 (ít máy, không đáng tin), Milan 40, Vienna 71, Grenoble 113.
- So với sandbox: sandbox không có osmid vắt ô kiểu chuỗi; thật, osmid nối ô làm hỏng cân bằng fold nếu gom ngây thơ.
- Tiêu chí xong: [x] Số osmid ở > 1 fold = 0 (test). [x] Mỗi fold ≥ 10% số máy (20,0%, test). [x] Bảng cơ cấu loại đường theo fold, không fold nào thiếu hẳn loại chính.
- Điều bất ngờ / lo ngại:
  - Ô nhà dời 97 máy sang ô kề: một máy bị dời có thể cách máy fold khác < 5 km (như mọi máy sát ranh giới ô) — chấp nhận được.
  - Fold 2 nhiều đường nhỏ → MAE fold 2 có thể khác hẳn; khi báo kết quả nên báo cả theo fold.
  - Ô 1.026 máy Madrid trung tâm: 26% số máy fold chứa nó đến từ 1 ô.
- Quyết định cần người dùng chọn:
  1. **Người dùng tự commit `PREREG.md`** (Sửa đổi Bước 4).
  2. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.
- `PREREG.md` sửa đổi Bước 4 (ô nhà) đã commit: **1db98dd**.

## Bước 05 — Baseline — 2026-11-15 — commit: xem `git log --grep "Buoc 05"`
- Vì sao làm: có con số "cách ngốc nhất" mà model phải vượt (PREREG mục 4, 6).
- Đã làm (từng bước, file nào):
  - `src/team6/cham_diem.py`: `nhan_trong_fold` (chỉ số năm chỉ từ máy train, luật 5), `BaselineMedian` (A / B), `thuoc_do` (MAE log10, MAPE, MdAPE, R² log10, độ phủ + độ rộng khoảng 80%, cờ < 10 máy), `theo_nhom`, `chay_cv`, `tong_hop`. Dùng lại từ Bước 6.
  - `src/buoc_05_baseline.py`: đọc `nhan_theo_nam.parquet` (cách b) + `folds.csv` → `loai_thanh_pho_de_thi()` ngay khi đọc. Chạy 23 s.
  - `tests/test_cham_diem.py` (4 test). Toàn bộ `tests/`: 32 qua.
  - Luật fallback A chốt TRƯỚC khi chạy (người dùng đồng ý): loại đường < 10 máy train hoặc thiếu `osm_type` → median chung của train. Khoảng 80% = phân vị 10–90% của nhóm train được dùng.
  - Lần chạy đầu lỗi khi ghi parquet (`ArrowInvalid: Could not convert 'Berlin' ... column fold`): cột fold lẫn số và tên TP → ép kiểu chuỗi, chạy lại. Không đổi gì về tính toán.
- Đoán trước → kết quả thật (`outputs/buoc_05/diem.csv`, `diem_theo_loai_duong.csv`, `nguon_du_doan.csv`, `tom_tat.json`):
  | | Đoán | Thật |
  |---|---|---|
  | A spatial MAE log10 | 0,31 (0,29–0,33) | **0,329** (sd fold 0,015) |
  | B spatial MAE log10 | 0,28 (A − 8–10%) | **0,286** (sd fold 0,024), A − 13,1% |
  | A LOCO (gộp) | 0,33 | **0,343** (TB 24 TP 0,342, sd 0,072) |
  | B LOCO | = A | = A (đúng, 0 máy dùng nhóm TP) |
  | MdAPE spatial A / B | ~45% | 51,8% / 44,6% |
  | MAPE spatial A / B | 80–150% | 252,8% / 260,3% (bỏ 198 máy < 100 xe: A còn 132,2%) |
  | Độ phủ 80% spatial A / B | ~78% | 79,3% / 77,4% |
  | Độ phủ 80% LOCO | ~70% | 78,0% gộp; TB theo TP 74,9% |
  - MAE theo fold (B): 0,287 / 0,264 / **0,324** / 0,267 / 0,288 → fold 2 (nhiều đường nhỏ) khó nhất, đúng đoán.
  - MAE theo loại đường (spatial, A → B): primary 0,239 → 0,213; motorway 0,246 → 0,230; secondary 0,286 → 0,237; trunk 0,286 → 0,220; tertiary 0,298 → 0,257; residential 0,413 → 0,354; unclassified 0,502 → 0,468; service 0,639 → 0,565 (203 máy); thiếu `osm_type` 0,713 (224 máy); pedestrian 1,198 (42 máy).
  - Nguồn dự đoán B spatial: 94,0% nhóm osm_type×TP, 4,5% lùi về A, 1,5% median chung.
  - LOCO theo TP (A): tốt nhất Berlin 0,179, Zurich 0,217; kém nhất Dublin 0,501 (phủ 36,9%), Rennes 0,415, Oslo 0,413. Lisbon 3 máy (ít máy, không đáng tin).
- So với sandbox / Bước 1: Bước 1 baseline osm_type (ô 2 km, ln) 0,722 ln ≈ 0,314 log10; nay ô 5 km + nhãn sạch hơn 0,329 → khó hơn một chút, đúng chiều.
- Tiêu chí xong: [x] Có MAE cho cả spatial CV và LOCO. [x] Có MAE theo từng loại đường.
- Điều bất ngờ / lo ngại:
  - Thành phố quan trọng: B tốt hơn A 13,1% trên spatial — nhưng với LOCO và đề thi cuối (TP không có máy train) B = A. Đề thi cuối sẽ so với baseline ≈ A.
  - MAPE rất lớn do nhãn nhỏ (2–100 xe/ngày) → MAPE không ổn định giữa fold (sd 97–202 điểm %). Nên đọc MAE log10 và MdAPE.
  - Luật PREREG mục 6 "giảm ≥ 1 sd giữa các fold": sd MAE fold của B = 0,024 (8,4% của 0,286) — chặt hơn ngưỡng 5%. sd này lẫn cả độ khó khác nhau của fold. Cách hiểu khác: sd của hiệu số MAE theo từng fold (cặp, cùng fold) — thường nhỏ hơn nhiều.
- Quyết định cần người dùng chọn (TRƯỚC Bước 6, chưa có điểm model nào):
  1. "1 sd giữa các fold" ở PREREG mục 6 = (a) sd của MAE fold (0,024 với B), hay (b) sd của hiệu số MAE theo cặp fold (nấc mới − nấc cũ)? Ghi vào PREREG "Sửa đổi".
  2. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 05 — bổ sung — 2026-11-15
- Người dùng chọn (b): "1 sd" = sd của hiệu số MAE theo cặp fold. Đã thêm vào PREREG "Sửa đổi" (**người dùng tự commit `PREREG.md`**) và hàm `cham_diem.giu_nac` + test. Chưa có điểm model nào.
- `PREREG.md` sửa đổi Bước 5 (1 sd theo cặp) đã commit: **787d59c**.

## Bước 06 — Đặc trưng không rò rỉ — 2026-11-15 — commit: xem `git log --grep "Buoc 06"`
- Vì sao làm: cần bảng đặc trưng cho mọi máy (và về sau cho mọi đoạn đường); đặc trưng dùng nhãn phải tính trong fold (luật 5).
- Đã làm (từng bước, file nào):
  - `src/team6/dac_trung.py`: `dac_trung_co_ban` (osm_type, nhóm đường, số làn, tốc độ, một chiều, flow_scope, cờ thiếu, khoảng cách tới tâm TP theo `assets/cities_metadata.csv`), `ghep_mang_duong`, `tinh_do_tre_khong_gian(train, test, r)` (KHÔNG lưu giá trị). Cố ý không dùng s85/savg/tr_* và osm_distance/osm_n_candidates/osm_match_status (đường chưa có máy không có).
  - `src/team6/mang_duong.py` + `src/buoc_06_mang_duong.py`: tải đồ thị OSM `drive` (osmnx 2.1.0, networkx 3.1), betweenness cạnh xấp xỉ **k = 50 nguồn, seed 42, trọng số travel_time** (không dùng lưu lượng), DiGraph gộp cạnh song song; hạng phần trăm trong TP (`betweenness_pct`); mật độ đường 1 km (km/km²). Gán máy theo `osmid`, không khớp → cạnh gần nhất; > 50 m → NaN + cờ `thieu_mang_duong`.
  - **Vùng / vùng đệm chống mép (người dùng chốt phương án a, 2026-11-15):** (FUA GHSL 2015 + đệm 2 km) ∩ (bao lồi các máy của TP + đệm 5 km), EPSG:3035. Chỉ dùng tọa độ, không dùng nhãn. Lý do: cả FUA quá lớn (Paris 7.715 km² nhưng máy chỉ trong 352 km²; Milan hết bộ nhớ khi tải FUA). Rennes, Lisbon cắt lại từ đồ thị FUA đã tải (kết quả Lisbon kiểu FUA cũ để ở `outputs/buoc_06/_cu/`).
  - Sửa lỗi khóa máy trong `tinh_do_tre_khong_gian`: ghép (city, location_id) không có dấu ngăn → ("X","11") trùng ("X1","1"). Thêm dấu ngăn `\x1f` + test `test_khoa_co_dau_ngan` (code cũ: FAILED, code mới: qua).
  - `src/buoc_06_dac_trung.py`: ghép → `outputs/buoc_06/dac_trung.parquet` (19.800 × 21, không có cột nhãn — test), `thieu_theo_loai.csv`, `phu_hang_xom.csv` (chỉ dùng tọa độ, nhãn giả = 0), `mang_duong_theo_tp.csv`. Chạy 33 s.
  - Thời gian mạng đường: 24 TP, chạy nền ~2 giờ 50 phút (lâu nhất London 1.102 s, Madrid 981 s, Oslo 899 s). Overpass 502 vài lần, tự thử lại được hết. `outputs/buoc_06/cache/` (~0,5 GB) thêm vào `.gitignore`.
  - `tests/test_dac_trung.py`: 6 test. Toàn bộ `tests/`: 39 qua.
- Đoán trước → kết quả thật:
  | | Đoán | Thật |
  |---|---|---|
  | Thiếu `osm_lanes` residential / primary | 64% / 14% | 66,6% / 15,4% (đúng) |
  | Thiếu `osm_maxspeed` đường nhỏ / lớn | 40–60% / 10–25% | residential 26,5%, tertiary 20,6%, unclassified 37,6%, service 71,4%; primary 8,1%, secondary 9,8%, trunk 0,6% (thấp hơn đoán) |
  | Khớp `osmid` | ~95% | 90,8% (Luxembourg) – 100%; tổng 19.193 osmid / 462 cạnh gần nhất / 145 không khớp |
  | Cờ thiếu mạng đường | < 2% | 0,7% (145 máy; Rouen 50, Rennes 30, Montpellier 28) |
  | Máy test có hàng xóm train trong 1 km (spatial) | 60–75% | **37,3%** (sai, thấp hơn); 0,5 km 15,3%; 2 km 76,5%; 5 km 99,6% |
  | Như trên, LOCO | 0% | 0% ở mọi r (đúng) |
  - Thiếu theo loại: `osm_type` thiếu 224 máy (1,1%) → mọi đặc trưng đường thiếu, betweenness thiếu 13,4%. pedestrian 57,1% thiếu mạng đường (đồ thị `drive` không có đường đi bộ). Loại < 10 máy (cycleway, busway, tertiary_link, track, path, construction): ít máy, không đáng tin.
  - Kiểm tra hợp lý (không dùng nhãn): median `betweenness_pct` đường lớn 0,916, đường nhỏ 0,574. Mật độ đường 1 km median 13,6 km/km² (1% 2,0; 99% 25,6). Khoảng cách tới tâm median 4,9 km, max 47,3 km (Oslo).
- So với sandbox: TN 4.x sandbox gợi ý k = 25 (Spearman 0,93); thật dùng k = 50, betweenness 4–146 s mỗi TP.
- Tiêu chí xong: [x] Test pytest: đặc trưng hàng xóm của máy test không đổi khi thay nhãn của chính nó hoặc máy test khác (`test_doi_nhan_may_test_khong_doi_dac_trung`, `test_vi_du_3_may_khong_lot_dap_an`). [x] Bảng tỷ lệ thiếu từng đặc trưng theo loại đường (`thieu_theo_loai.csv`).
- Điều bất ngờ / lo ngại:
  - Spatial CV ô 5 km: chỉ 37% máy test có hàng xóm train trong 1 km → độ trễ không gian r nhỏ sẽ thiếu nhiều; r = 2–5 km mới phủ rộng. Đề thi cuối (TP mới) giống LOCO: **0% có hàng xóm** → đặc trưng hàng xóm vô dụng cho đề thi cuối, chỉ giúp điểm spatial.
  - `betweenness_pct` là hạng trong vùng của TP; vùng mỗi TP to nhỏ khác nhau (137 – 5.024 km²) nên ý nghĩa không hoàn toàn giống nhau giữa TP.
  - Nhiều cạnh có betweenness = 0 với k = 50 (phân vị 1% của hạng = 0,117).
- Quyết định cần người dùng chọn (TRƯỚC Bước 7, chưa có điểm model nào):
  1. Bán kính r cho độ trễ không gian (ví dụ 2 km) — chọn bằng CV lồng nhau (luật 6) hay khóa trước?
  2. Có đưa đặc trưng hàng xóm vào model chính không, khi đề thi cuối luôn có 0 hàng xóm (có thể chỉ giữ cho phiên bản "TP đã có máy")?
  3. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 06 — bổ sung: người dùng chọn — 2026-11-15
- Bán kính r của độ trễ không gian: chọn bằng **CV lồng nhau** (vòng trong chọn r, vòng ngoài chấm; luật 6). Không khóa trước một giá trị.
- **Model chính KHÔNG có đặc trưng hàng xóm** (vì đề thi cuối là TP mới, 0% máy có hàng xóm train). Bản có hàng xóm chỉ là bản phụ cho "TP đã có máy".
- Chọn TRƯỚC khi có bất kỳ điểm model nào.
- `PREREG.md` sửa đổi Bước 6 (model chính không có hàng xóm) đã commit: **4a4d750** (thông điệp commit ghi nhầm "Buoc 05 ... 1 sd theo cap"; nội dung đúng là sửa đổi Bước 6).

## Bước 07 — Leo thang model (phần chính) — 2026-11-15 (ghi nhật ký 2026-11-16) — commit: xem `git log --grep "Buoc 07"`
- Vì sao làm: tìm model tốt nhất cho đường chưa có máy. Mỗi nấc chỉ thêm một thứ, giữ nấc theo luật PREREG mục 6.
- Đã làm (từng bước, file nào):
  - `src/team6/leo_thang.py`: mã hóa đặc trưng chỉ học từ train, lưới Ridge (alpha 0,1 / 1 / 10 / 100) và LightGBM (num_leaves 15/31/63 × min_child_samples 20/50 × n_estimators 200/500, learning_rate 0,05), `chay_long_nhau` (vòng trong chia theo không gian để chọn tham số, vòng ngoài chấm), `moran_phan_du` (k = 8), `kriging_phan_du` (cho nhánh phụ).
  - `src/buoc_07_leo_thang.py` (nấc 0–3, P1, P2, `tong`, `cuoi`). Đọc nhãn/fold/đặc trưng → `loai_thanh_pho_de_thi()` ngay khi đọc. Dùng `cham_diem` của Bước 5 (nhãn + chỉ số năm tính trong fold).
  - `tests/test_leo_thang.py` (4 test: chia vòng trong LOCO / spatial, mã hóa chỉ học từ train, Moran). Toàn bộ `tests/`: **43 qua** (chạy lại 2026-11-16).
  - **Thang nấc khác bảng kế hoạch** vì sửa đổi PREREG Bước 6 (model chính không có hàng xóm): nấc 0 Baseline B; 1 Ridge đường + cờ thiếu; 2 Ridge + vị trí, mạng đường; 3 LightGBM cùng đặc trưng nấc 2. Độ trễ không gian và kriging phần dư dời sang nhánh phụ P1/P2.
  - Thời gian: nấc 1–3 spatial (+ nấc 1–2 LOCO) chạy trong `chay_nac_1_3.txt`; nấc 3 spatial 96 s; nấc 3 LOCO 638 s (`chay_nac_3_loco.txt`). Nấc 3 LOCO vượt 10 phút mà không chạy thử mẫu 10% trước (lệch quy trình CLAUDE.md mục 6, không ảnh hưởng số).
- Đoán trước: **không tìm thấy bản đoán trước được ghi lại** trước khi chạy (không có trong nhật ký hay file nào). Không viết bù để tránh "đoán sau khi biết".
- Kết quả thật (`outputs/buoc_07/bang_leo_thang.csv`, `chon_model_cuoi.json`, `nac_*/`):
  | Nấc | Spatial MAE log10 (sd fold) | So baseline | Moran I phần dư | LOCO MAE gộp | LOCO so baseline |
  |---|---|---|---|---|---|
  | 0 Baseline B | 0,286 (0,024) | — | 0,195 | 0,343 | — |
  | 1 Ridge đường + cờ thiếu | 0,304 (0,013) | +6,5% | 0,233 | 0,333 | −5,1% |
  | 2 Ridge + vị trí, mạng | 0,291 (0,010) | +1,7% | 0,224 | 0,317 | −10,3% |
  | 3 LightGBM | **0,259** (0,016) | **−9,4%** | 0,182 | **0,300** | −15,9% |
  - MAE theo fold, nấc 3: 0,255 / 0,243 / 0,286 / 0,250 / 0,259; nấc 0: 0,287 / 0,264 / 0,324 / 0,267 / 0,288. Nấc 3 tốt hơn baseline ở cả 5 fold; fold 2 vẫn khó nhất.
  - Luật giữ nấc (so với nấc ĐANG GIỮ, hiệu số theo cặp fold): nấc 1 vs 0: giảm TB −0,0186, sd hiệu 0,0109 → **không đáng thêm**. Nấc 2 vs 0: −0,0048, sd 0,0148 → **không đáng thêm**. Nấc 3 vs 0: +0,0270, sd 0,0086 → **GIỮ**. (Nấc 2 vs nấc 1 vượt 1 sd, nhưng nấc 1 không được giữ nên so với nấc 0.)
  - **Model cuối = nấc 3 (LightGBM)**, giảm 9,4% ≥ 5% so baseline → "có ích" theo PREREG mục 6.
  - R² log10 spatial: 0,584 → 0,552 → 0,592 → 0,650. Không nấc nào có R² > 0,95 hoặc giảm > 50% → không nghi rò rỉ theo luật 10.
  - Tham số vòng trong, nấc 3: n_estimators luôn = 200 (mép dưới lưới), num_leaves 15–31, min_child_samples 20–50.
  - MAE theo loại đường, nấc 3 spatial: primary 0,192; motorway 0,203; residential 0,339; living_street 0,420; thiếu `osm_type` 0,549 (224 máy). Loại < 10 máy: ít máy, không đáng tin.
  - Độ phủ khoảng 80%, nấc 3: spatial 80,3%, LOCO 79,9%.
- So với sandbox / Bước 1: sandbox Ridge thắng LightGBM; thật thì ngược, giống Bước 1 (gbm thắng). Ridge spatial còn thua baseline B, vì B dùng median theo `osm_type` × TP (biết mức của từng TP), còn Ridge không có biến TP. Ở LOCO (B = A, không biết TP) thì Ridge đã thắng.
- Tiêu chí xong (kế hoạch): [x] Mỗi nấc có số; nấc không vượt 1 sd ghi "không đáng thêm". [x] Chọn model cuối theo PREREG, có lý do (`chon_model_cuoi.json`).
  - Theo prompt Bước 7, **CHƯA làm**: [ ] nhánh phụ P1 (độ trễ không gian, r chọn bằng CV lồng nhau) và P2 (kriging phần dư); [ ] `model_cuoi.pkl`, `tham_so_chon.json`, SHAP `fig/shap.png` (lệnh `python src/buoc_07_leo_thang.py cuoi` chưa chạy).
- Điều bất ngờ / lo ngại:
  - Moran I phần dư nấc 3 vẫn 0,182 (spatial) → phần dư còn cụm theo không gian; kriging (P2) có thể giúp TP đã có máy, nhưng không giúp đề thi cuối.
  - n_estimators chọn 200 ở mọi fold (mép dưới lưới). Không mở rộng lưới vì đã thấy điểm vòng ngoài (luật 2).
  - Sd LOCO giữa TP lớn (0,057); TP 11 trong LOCO chỉ 3 máy (Lisbon, ít máy, không đáng tin), TP 16 có 40 máy.
- Quyết định cần người dùng chọn:
  1. Chạy tiếp `cuoi` (model_cuoi.pkl + SHAP) và nhánh phụ P1/P2 trước khi sang Bước 8?
  2. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 07 — bổ sung: model cuối + SHAP — 2026-11-16
- Lệnh: `python src/buoc_07_leo_thang.py cuoi` (log `outputs/buoc_07/chay_cuoi.txt`). Lần chạy đầu lỗi ở dòng `print` cuối (`UnicodeEncodeError: 'charmap' codec can't encode character '\u1ed1'` do `| tee` trên Windows dùng cp1252); chạy lại với `PYTHONIOENCODING=utf-8`, không đổi code/seed. Chạy 49 s.
- Đoán trước (ghi trước khi chạy): 2–3 phút; tham số n_estimators 200, num_leaves 15/31; SHAP lớn nhất `osm_type`, rồi `betweenness_pct`, `osm_lanes`/`flow_scope`; model < 5 MB.
- Kết quả thật:
  - Tham số chọn (CV 5 fold spatial trên toàn bộ máy train, chỉ để chọn, KHÔNG phải điểm báo cáo): `min_child_samples=50; n_estimators=200; num_leaves=31` (MAE chọn 0,2586; bộ thứ 2 là 0,2587 → gần như hòa). `outputs/buoc_07/tham_so_chon.json`.
  - `model_cuoi.pkl` 0,6 MB (huấn luyện trên 19.800 máy, nhãn chỉ số năm từ mọi máy train, không có Barcelona). Không commit vì `.gitignore` chặn `outputs/**/*.pkl`; tạo lại bằng lệnh `cuoi` (49 s).
  - Trung bình |SHAP| (log10, `shap_trung_binh.csv`, `fig/shap.png`): osm_type 0,262; betweenness_pct 0,112; osm_lanes 0,068; mat_do_duong_1km 0,055; flow_scope 0,051; log_kc_trung_tam 0,025; osm_maxspeed 0,024; osm_oneway_implied 0,021; thieu_lan 0,019; các cờ thiếu khác ≤ 0,001.
  - Đúng đoán: thứ tự 3 đặc trưng đầu, tham số, kích thước. Sai đoán: nhanh hơn (49 s), mật độ đường 1 km đứng trên `flow_scope`.
  - **Quan trọng ≠ nhân quả**: SHAP chỉ nói model dựa vào đặc trưng nào, không nói đổi đặc trưng đó thì lưu lượng đổi.
- Lo ngại: SHAP tính trên chính dữ liệu train (in-sample). `tham_so_chon.json` có giá trị `NaN` (cột r_km) — Python đọc được nhưng không phải JSON chuẩn.
- Tiêu chí prompt Bước 7: [x] `model_cuoi.pkl`, `tham_so_chon.json`, `fig/shap.png`. [ ] Nhánh phụ P1/P2 vẫn chưa chạy.
- Quyết định cần người dùng chọn: chạy P1/P2 (bản phụ "TP đã có máy") hay bỏ qua, sang Bước 8?

### Bước 07 — bổ sung: nhánh phụ P1/P2 ("TP đã có máy") — 2026-11-16
- Vì sao làm: prompt Bước 7 + sửa đổi PREREG Bước 6 — bản có hàng xóm chỉ là bản phụ; r chọn bằng CV lồng nhau.
- Đã làm:
  - Đọc lại code trước khi chạy (luật 5): độ trễ của máy train bỏ chính nó + cùng ô (`cot_nhom="nhom"`); máy test chỉ lấy nhãn train; kriging (GP Matern ν=0,5 + nhiễu trắng, theo fold × TP, ≤ 2.000 điểm, seed 42) chỉ học từ phần dư VÒNG TRONG của máy train ngoài.
  - **Chỉ chạy spatial, không LOCO**: LOCO 0% máy có hàng xóm (Bước 6) và kriging không có phần dư cùng TP → P1/P2 LOCO ≈ nấc 3, tốn ~40 phút vô ích.
  - Ước tính > 10 phút (1 lần fit GP 2.000 điểm đo được 45,5 s trên dữ liệu giả) → thêm tùy chọn `mau10` vào `src/buoc_07_leo_thang.py` (10% máy, chọn theo máy, seed 42, ghi ra `nac_P1_mau10/`, `nac_P2_mau10/`). Mẫu chạy 4 phút 12 s, không lỗi (`chay_P_mau10.txt`). Không dùng điểm mẫu để chọn gì.
  - Chạy toàn bộ: **17 phút 3 s** (P1 626 s, kriging 393 s) (`chay_P_spatial.txt`); `tong` cập nhật `bang_leo_thang.csv`. `chon_model_cuoi.json` không đổi (P1/P2 không tham gia chọn model chính).
- Đoán trước (ghi trước khi chạy): P1 ~0,245 (−5% so nấc 3), r chủ yếu 2 km, Moran 0,18 → ~0,10; P2 ~0,242, Moran ~0,05; P1 có thể giữ, P2 chưa chắc.
- Kết quả thật (spatial, MAE log10):
  | Nấc | MAE (sd fold) | So baseline | So nấc trước | Giảm TB / sd hiệu cặp | Vượt 1 sd? | Moran I |
  |---|---|---|---|---|---|---|
  | 3 LightGBM (model chính) | 0,259 (0,016) | −9,4% | — | — | — | 0,182 |
  | P1 = nấc 3 + độ trễ | **0,249** (0,015) | −12,9% | −3,8% | 0,0098 / 0,0038 | **Có → giữ cho bản phụ** | 0,154 |
  | P2 = P1 + kriging | 0,250 (0,014) | −12,4% | +0,5% (tệ hơn) | −0,0013 / 0,0021 | **Không → không đáng thêm** | 0,147 |
  - MAE theo fold P1: 0,248 / 0,237 / 0,272 / 0,236 / 0,252 (nấc 3: 0,255 / 0,243 / 0,286 / 0,250 / 0,259) → P1 tốt hơn ở cả 5 fold.
  - R² log10 P1 0,675, P2 0,672; độ phủ 80%: P1 80,8%, P2 80,5%. Không nghi rò rỉ (luật 10).
  - r chọn: **5 km ở cả 5 fold** (mép trên lưới 0,5/1/2/5 km). Tham số LightGBM: num_leaves 31, n_estimators 200, min_child_samples 20–50.
  - Đúng đoán: P1 giữ, P2 không chắc. Sai đoán: P1 giảm ít hơn (−3,8% vs −5%), r = 5 km chứ không phải 2 km, Moran chỉ giảm 0,182 → 0,154 (đoán ~0,10), kriging KHÔNG giúp (Moran 0,147, MAE tệ hơn).
- Bài học: hàng xóm giúp ít vì ô 5 km đẩy máy train ra xa (chỉ 37% máy test có hàng xóm trong 1 km) → r lớn mới có hàng xóm, nhưng ở 5 km tương quan đã gần 0 (correlogram Bước 2). Kriging cũng thiếu điểm gần.
- Lo ngại:
  - r = 5 km nằm ở mép lưới (cả trong mẫu 10%). Không mở rộng lưới vì đã thấy điểm vòng ngoài (luật 2). Ghi vào "Việc tương lai" nếu cần.
  - Cảnh báo hội tụ GP (`noise_level` chạm cận dưới 1e-4) — đã lọc khỏi log; kriging không giúp nên không ảnh hưởng kết luận.
  - P1/P2 chỉ áp dụng cho TP đã có máy; đề thi cuối (Barcelona, TP mới) dùng nấc 3.
- Tiêu chí prompt Bước 7: [x] mỗi nấc có số; [x] model cuối theo PREREG (nấc 3); [x] model_cuoi.pkl + SHAP; [x] nhánh phụ P1/P2. **Bước 7 xong.**
- Quyết định cần người dùng chọn: sang Bước 8 (sửa lệch cơ cấu mẫu)? Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

## Bước 08 — Sửa lệch cơ cấu mẫu — 2026-11-16 — commit: xem `git log --grep "Buoc 08"`
- Vì sao làm: CV chấm trên đường CÓ máy (nhiều đường lớn), nhưng đường cần đoán phần lớn là đường nhỏ. Ví dụ: 50 lớn / 50 nhỏ, sai 10% / 30% → CV báo 20%; mạng thật 10/90 → sai thật 0,1×10 + 0,9×30 = 28%; trọng số nhỏ 0,9/0,5 = 1,8, lớn 0,1/0,5 = 0,2 (đúng ví dụ này có trong `tests/test_co_cau.py`).
- Mạng đường: Bước 0 ghi "không có sẵn", nhưng Bước 6 đã tải mạng OSM `drive` cho 24 TP train (`outputs/buoc_06/cache/vung_*.graphml`, vùng = FUA+2 km ∩ bao lồi máy+5 km). Dùng lại → giải quyết câu 10 Bước 0. Không có Barcelona (assert trong code).
- Luật chốt TRƯỚC khi chạy (người dùng đồng ý a–e, 2026-11-16): (a) tỷ lệ theo km (đường hai chiều 2 cạnh × 0,5); (b) gộp 24 TP; (c) loại không có trong mạng `drive` + thiếu `osm_type` → trọng số 0; (d) chặn trọng số ở 10; (e) thắng theo MAE có trọng số, luật 1 sd theo cặp fold.
- Đã làm (từng bước, file nào):
  - `src/team6/co_cau.py`: đọc cạnh graphml kiểu từng phần tử (không nạp cả đồ thị), `trong_so_theo_loai`, `gan_trong_so`, `mae_co_trong_so`, cỡ mẫu hiệu dụng Kish. `tests/test_co_cau.py` (5 test). Toàn bộ `tests/`: **48 qua**.
  - `src/team6/leo_thang.py`: thêm tùy chọn `w` / `w_train` / `w_cham` (mặc định None → giống hệt Bước 7). Trọng số train tính lại từ máy train của đúng vòng (trong + ngoài); vòng trong chọn tham số theo MAE có trọng số.
  - `src/buoc_08_co_cau.py` (co_cau 101 s; diem; train 107 s; tong). Đọc → `loai_thanh_pho_de_thi()` ngay khi đọc.
- Đoán trước → kết quả thật:
  | | Đoán | Thật |
  |---|---|---|
  | Đường nhỏ (residential + unclassified + living_street): % km / % máy | 55–65% / ~30% | **64,0% / 27,7%** |
  | Đường lớn (primary + secondary + trunk + motorway): % km / % máy | ~20% / ~45% | **21,7% / 46,2%** |
  | MAE có trọng số > MAE thường? | Có | **Có** |
  | Baseline B: thường → có trọng số | 0,286 → 0,33–0,35 | 0,286 → **0,328** |
  | Nấc 3: thường → có trọng số | 0,259 → 0,30–0,32 | 0,259 → **0,304** |
  | Nấc 3 so baseline | −9,4% → −5 đến −7% | −9,4% → **−7,3%** |
  | Train có trọng số (3w) | MAE có trọng số giảm 1–3%; 50/50 giữ | **tệ hơn**: 0,3054 vs 0,3041 (+0,4%); thường 0,2654 vs 0,2589 (+2,5%) → **không giữ** |
  - `co_cau.csv`: residential 51,4% km / 23,4% máy; tertiary 11,6% / 20,4%; unclassified 11,1% / 3,2%; secondary 8,5% / 18,1%; primary 6,7% / 20,3%; motorway 3,4% / 2,4%; trunk 3,1% / 5,4%. Tổng 115.226 km.
  - `trong_so.csv`: unclassified 3,41; residential 2,14; living_street 1,42; motorway 1,35; tertiary 0,55; secondary 0,46; primary 0,32. tertiary_link 3,07 (6 máy) và busway 2,54 (7 máy): ít máy, không đáng tin. **Không loại nào bị chặn ở 10.**
  - Trọng số 0: 494 máy (thiếu `osm_type` 224, service 203, pedestrian 42, khác 25). Cỡ mẫu hiệu dụng Kish 11.288 / 19.800.
  - `diem_co_trong_so.csv` (MAE có trọng số, spatial): baseline B 0,328; nấc 3 **0,304 (−7,3%)**; P1 0,291 (−11,4%); 3w 0,305 (−6,9%). Nấc 3 vẫn ≥ 5% so baseline cả khi có trọng số.
  - `ket_luan.json`: 3w vs 3 theo MAE có trọng số: giảm TB −0,0013 (tức tệ hơn), sd hiệu 0,0018 → **không giữ**; model chính vẫn là **nấc 3**.
- So với sandbox: sandbox không có thí nghiệm riêng (suy từ TN 2.3). Thật: lệch cơ cấu làm sai số thật tăng ~17% (0,259 → 0,304), nhưng thứ hạng model không đổi.
- Tiêu chí xong (prompt Bước 8): [x] `co_cau.csv`. [x] `trong_so.csv`. [x] `diem_co_trong_so.csv` cho baseline và model cuối. [x] Thử train có trọng số, quyết định theo luật PREREG (không giữ).
- Điều bất ngờ / lo ngại:
  - Mạng `drive` của osmnx có **0 km service** nhưng có 203 máy service → các máy này bị trọng số 0. "Đường cần đoán" ở đây = mạng `drive`, không gồm đường service/đi bộ.
  - Train có trọng số làm tệ hơn cả hai thước đo: có thể vì bỏ 494 máy (trọng số 0) và hạ trọng số đường lớn làm model học kém phần chung. Không thử biến thể khác (luật 2).
  - Gộp 24 TP → London chiếm 18% số km; cơ cấu của TP đề thi có thể khác.
  - Chỉ chạy spatial (PREREG mục 6 dùng spatial); không tính LOCO có trọng số.
- Quyết định cần người dùng chọn:
  1. Báo cáo cuối có dùng MAE có trọng số làm số "thật" cho đường chưa có máy không (0,304 thay vì 0,259)? Đề xuất: báo cả hai.
  2. Sang Bước 9 (đổi về số xe + khoảng tin cậy)?
  3. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 08 — bổ sung: người dùng chọn — 2026-11-16
- Báo cáo cuối báo **cả hai**: MAE log10 thường (thước đo chính, PREREG mục 3) và MAE log10 có trọng số theo cơ cấu mạng đường (`outputs/buoc_08/trong_so.csv`). Đề thi cuối dùng cùng bảng trọng số 24 TP train, không tính lại từ Barcelona.
- Đã thêm vào `PREREG.md` mục "Sửa đổi" (chỉ thêm dòng). **Người dùng tự commit `PREREG.md`.**
- Bước tiếp: Bước 9.

## Bước 09 — Đổi về xe/ngày và khoảng 80% — 2026-11-16 — commit: xem `git log --grep "Buoc 09"`
- Vì sao làm: model đoán log10; 10^x cho TRUNG VỊ chứ không phải trung bình → tổng thiếu. Ví dụ: phần dư −0,3 / 0 / +0,3 → 10^x = 0,50 / 1 / 2,00 → trung bình 1,17 (test `test_duan_vi_du_ke_hoach`). Cần thêm khoảng 80% đáng tin.
- Luật chốt TRƯỚC khi chạy (người dùng đồng ý a–c): (a) Duan một hệ số chung từ OOF spatial nấc 3; (b) model phân vị dùng tham số cố định của model cuối (`num_leaves=31, min_child_samples=50, n_estimators=200`), không dò; (c) tiêu chí 75–85% chấm trên spatial, LOCO báo thêm. Chốt thêm trước khi chạy (Claude, ghi ở đây): q̂ của model chốt lấy từ LOCO (đề thi = TP mới), bản spatial lưu kèm.
- Đã làm (từng bước, file nào):
  - `src/team6/khoang.py`: `duan`, `q_hat` (bậc hữu hạn ceil((n+1)(1−α))/n), `diem_lech`, `fit_phan_vi` (LightGBM quantile 0,1 / 0,9), `cqr_long_nhau` (vòng trong tạo điểm lệch OOF trên máy train ngoài → q̂; vòng ngoài chấm; nhãn trong fold), `do_phu`. `tests/test_khoang.py` (4 test). Toàn bộ `tests/`: **52 qua**.
  - `src/buoc_09_khoang.py` (duan; cqr spatial 30 s; cqr loco 151 s; tong; chot 5 s). Đọc → `loai_thanh_pho_de_thi()` ngay khi đọc. LOCO ước tính < 10 phút → không cần mẫu 10%.
- Đoán trước → kết quả thật (`duan.csv`, `duan_tom_tat.json`, `do_phu.csv`, `cqr_q_hat_*.csv`):
  | | Đoán | Thật |
  |---|---|---|
  | Hệ số Duan | ≈ 1,25 (1,15–1,35) | **1,408** (cao hơn đoán); LOCO tham khảo 1,628 |
  | Tổng xe 10^x thô (spatial) | thiếu 15–20% | **thiếu 16,9%** (fold: −9,8 đến −21,0%) |
  | Tổng xe có Duan | ≈ đúng hoặc dư 5–15% | **dư 17,1%** (fold: +11,2 đến +27,0%); LOCO: thô −22,4%, Duan +9,2% |
  | Phủ 80% thô spatial / LOCO | 72–76% / 68–73% | **74,5% / 69,2%** (đúng) |
  | Phủ CQR spatial / LOCO | 79–81% / 76–80% | **80,8% / 81,1%** |
  | Đường lớn phủ dư 85–90% | | **sai**: primary 81,6, secondary 82,4, trunk 79,5, motorway 82,3 |
  | Residential / unclassified phủ thiếu 70–75% | | **sai**: 80,1 / 77,8 (CQR tự nới theo loại) |
  | Thiếu `osm_type`, pedestrian phủ thấp | | **đúng**: 71,9% (224 máy), 66,7% (42 máy) |
  - Phần dư OOF spatial (log10): TB −0,006, sd 0,366, trung vị +0,026, 1% −1,10, 99% +0,87 (đuôi trái dày).
  - Duan riêng theo loại (chỉ tham khảo, không dùng): primary 1,16; trunk 1,15; motorway 1,17; residential 1,78; unclassified 2,12; thiếu osm_type 3,13. → Duan chung 1,41 bị kéo lên bởi đường nhỏ, làm DƯ tổng xe (do đường lớn chiếm phần lớn tổng xe). Tỉ lệ TB xe thật / TB 10^pred = 1,203.
  - q̂ CQR: spatial 0,047–0,052 theo fold; LOCO ~0,10 theo fold. Độ rộng khoảng CQR spatial: TB 0,827 log10, trung vị hi/lo = 5,8 lần, trung vị 9.608 xe/ngày; khoảng Bước 7 (phân vị phần dư) phủ 80,3% nhưng rộng hơn (6,5 lần).
  - Theo loại (CQR spatial) lệch > 5 điểm %: thiếu osm_type 71,9; pedestrian 66,7; footway 70,0 (10 máy); living_street 74,4; trunk_link 73,8; secondary_link 74,1 (27 máy). Loại < 10 máy (track, path, construction, busway, cycleway, tertiary_link): ít máy, không đáng tin.
  - LOCO theo TP (CQR): **59,8% (Dublin) → 95,3% (Zurich)**; Dublin 35% máy trên cận trên; Grenoble/Oslo 22–24% dưới cận dưới. Lisbon 3 máy: ít máy, không đáng tin. → Phủ của MỘT TP mới (như đề thi) có thể lệch ±15 điểm %.
- Model chốt (`outputs/buoc_09/model_chot.json`): điểm = LightGBM nấc 3 (`outputs/buoc_07/model_cuoi.pkl`, sha256 trong json); xe/ngày = 10^pred × 1,408; khoảng 80% = [q10 − 0,0875; q90 + 0,0875] (q̂ LOCO; bản spatial 0,0427); 19.800 máy, 24 TP; gói `model_chot.pkl` (không commit, .gitignore; sha256 8ef47b94…). Commit code trước khi chốt: d240e19.
- So với sandbox / Bước 1: sandbox thô thiếu 11%, Duan còn 2%. Thật: thô thiếu 17%, Duan DƯ 17% — giống Bước 1 (thật/Duan = 0,84). Sandbox thô phủ 65%, CQR 83%; thật 74,5% → 80,8%.
- Tiêu chí xong: [x] Độ phủ tổng (CQR spatial) 80,8% ∈ 75–85%; loại lệch nhiều đã ghi ở trên.
- Điều bất ngờ / lo ngại:
  - **Duan làm dư tổng xe 17%** (cũng lệch như không sửa, chỉ ngược chiều). Theo luật (a) đã khóa, KHÔNG đổi. MAE log10 (thước đo chính) không bị ảnh hưởng; chỉ ảnh hưởng con số xe/ngày và tổng xe.
  - Đề thi chỉ 1 TP → độ phủ của nó có thể nằm bất kỳ đâu trong khoảng 60–95% như LOCO.
- Quyết định cần người dùng chọn:
  1. Duan dư 17% tổng xe: giữ nguyên luật (a) (đề xuất — đã khóa, đổi bây giờ là chọn sau khi thấy kết quả), hay ghi PREREG "Sửa đổi" để báo THÊM con số "tổng xe thô" và "tổng xe Duan" cạnh nhau ở Bước 10 (không đổi model)?
  2. Mở đề thi cuối: gõ đúng câu "Mở đề thi cuối – Bước 10".
  3. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

### Bước 09 — bổ sung: người dùng chọn — 2026-11-16
- Giữ luật (a): Duan chung 1,408, không đổi model chốt.
- Bước 10 báo cả hai tổng xe (thô và có Duan) cạnh tổng thật. Đã thêm vào `PREREG.md` mục "Sửa đổi" (chỉ thêm dòng). **Người dùng tự commit `PREREG.md`** (gồm cả sửa đổi Bước 8 và Bước 9) trước khi mở đề thi.
- `PREREG.md` sửa đổi Bước 8 (MAE có trọng số) + Bước 9 (hai tổng xe) đã commit: **8a592c6**. Model chốt cho đề thi: commit **8e664df** (`outputs/buoc_09/model_chot.json`). Sẵn sàng Bước 10 khi người dùng gõ đúng câu mở đề.

## Bước 10 — Mở đề thi cuối (Barcelona, chạy đúng một lần) — 2026-11-16 — commit: xem `git log --grep "Buoc 10"`
- Vì sao làm: chấm model đã chốt trên thành phố chưa từng nhìn — con số "thật" duy nhất để báo.
- Đã làm (từng bước, file nào):
  - Người dùng gõ "Mở đề thi cuối – Bước 10" và đồng ý kế hoạch. Code `src/buoc_10_de_thi.py` commit trước khi chạy (**d1ccd1c**); chạy thử khô trên Zurich (không xem điểm): đặc trưng trùng Bước 6, nhãn lệch ≤ 0,0006.
  - Model chốt: commit **8e664df**, gói sha256 `8ef47b94…` (`outputs/buoc_09/model_chot.json`). Train lại trên 19.800 máy / 24 TP (không Barcelona); **lệch max so với gói chốt = 0,0** cho cả pred và q10 (`tom_tat.json`).
  - `python src/buoc_10_de_thi.py that` chạy 1 lần, 172 phút (gần hết là chờ Overpass: 2 máy chủ quá thời gian, kumi lỗi 502, rồi tải được). Không có lần chạy nào khác trên Barcelona.
  - Phễu lọc (`pheu_loc.csv`): 512 máy → 509 (mất 3 máy do months_covered < 9).
  - `src/buoc_10_ban_do.py` vẽ `fig/phan_du_ban_do.png` (chỉ đọc `du_doan_may.csv`).
- Đoán trước → kết quả thật (`ket_qua_cuoi.csv`, `theo_loai_duong.csv`):
  | | Đoán | Thật |
  |---|---|---|
  | Số máy | ~500 | **509** |
  | MAE log10 model | ≈ 0,29 (0,24–0,35) | **0,291** |
  | MAE log10 baseline B (→ A) | ≈ 0,34 | **0,345** |
  | Hơn baseline | ≈ −13% | **−15,6%** (≥ 5% → model "có ích") |
  | R² log10 | ≈ 0,5 | **0,12** (baseline −0,11) — SAI |
  | MdAPE / MAPE | ≈ 45% | **46,4% / 50,0%** |
  | Phủ 80% CQR | ≈ 78% (65–90) | **78,6%** (thô chưa CQR 58,9%; baseline 69,9%) |
  | Tổng xe thô | ≈ −20% | **−48,6%** — SAI |
  | Tổng xe Duan | ≈ +10% | **−27,6%** — SAI |
  | MAE có trọng số cao hơn MAE thường | +10–15% | **0,338 (+16%)**; baseline 0,424 |
  - So điểm CV: spatial 0,259; LOCO gộp 0,300; LOCO từng TP 0,164–0,400 → Barcelona 0,291 nằm trong khoảng LOCO.
  - Phần dư: TB **+0,22**, trung vị +0,23, **80% máy đoán thiếu**. 10% máy đông xe nhất chiếm 33% tổng xe, phần dư TB +0,50. Bản đồ: đỏ phủ khắp TP (không phải một khu) → lệch MỨC của cả TP.
  - Theo loại (MAE model / baseline; phủ CQR): tertiary 154 máy 0,209/0,266, 88,3%; secondary 146: 0,208/0,299, 82,2%; primary 79: 0,298/0,346, 68,4%; **trunk 57: 0,404/0,326 (thua baseline)**, 82,5%; residential 38: 0,423/0,612, 71,1%; trunk_link 12: 0,610/0,623, 33,3%. Thiếu osm_type (9), living_street (5), primary_link (5), service (3), unclassified (1): ít máy, không đáng tin.
  - Tổng xe theo loại (Duan vs thật): trunk −41%, primary −28%, secondary −3%, tertiary −7%.
- Luật 10: R² 0,12 và hơn baseline 15,6% → KHÔNG đẹp bất thường, không nghi rò rỉ.
- So với sandbox: sandbox LOCO R² 0,750; thật R² 0,12 vì (1) độ lệch mức TP +0,22 và (2) trong một TP, AADT ít biến động hơn trộn nhiều TP. MAE vẫn đúng như dự kiến LOCO.
- Tiêu chí xong: [x] Ghi hash model chốt (8e664df). [x] Train trên toàn bộ dữ liệu không phải đề thi, dự đoán Barcelona. [x] Báo MAE, MAPE, theo loại đường, phủ 80%, so baseline, so điểm CV. [x] `ket_qua_cuoi.csv`, `fig/phan_du_ban_do.png`. [x] Không sửa gì sau khi thấy kết quả; ý tưởng ghi ở "Việc tương lai".
- Điều bất ngờ / lo ngại:
  - MAE khớp đoán gần như tuyệt đối, nhưng **tổng xe thiếu 28% kể cả có Duan** — con số xe/ngày cho Barcelona bị đoán thấp có hệ thống. Không dùng tổng xe của model cho TP mới mà không hiệu chỉnh.
  - Trunk thua baseline (57 máy).
  - Đề thi chỉ 1 TP → một mẫu; con số chung đáng tin hơn là LOCO 0,300.
- Quyết định cần người dùng chọn:
  1. Bước 11 (tổng hợp) và Bước 12 (phản biện ở phiên Claude MỚI).
  2. Câu 11 Bước 0 (SHA256SUMS) vẫn mở.

## Bước 11 — Tổng hợp để người dùng đọc — 2026-11-16 — commit: xem `git log --grep "Buoc 11"`
- Vì sao làm: gom kết quả 10 bước thành một báo cáo dễ đọc, mỗi con số có nguồn.
- Đã làm: viết `outputs/BAO_CAO_TONG_HOP.md` đủ 8 mục theo `prompts/buoc_11.md` (kết luận; bảng bước; bảng bẫy; leo thang; Duan + độ phủ theo loại đường; chỗ yếu; đổi kế hoạch; quyết định còn mở + việc tương lai). Không chạy model, không đọc dữ liệu gốc. Soát 21 nhóm số chính bằng script đối chiếu với `ket_qua_cuoi.csv`, `theo_loai_duong.csv`, `du_doan_may.csv`, `bang_leo_thang.csv`, `duan.csv`, `do_phu.csv`, `diem_co_trong_so.csv` → khớp hết; sửa 1 chỗ chữ (MAPE 252,8% là baseline A, không phải B).
- Đoán trước → thật: dài 250–350 dòng → **208 dòng** (ngắn hơn đoán, dùng nhiều bảng). Bảng bẫy 8–10 dòng → **15 dòng** (gộp nhóm "không áp dụng"); ~2/3 có thật → 11/14 TN áp dụng là "có" (gồm 1 "ngược sandbox", 1 "có nhưng Duan không sửa đúng"), 3 "không". Kết luận CV −9%, LOCO −12–13%, Barcelona −15,6% → CV −9,4%, **LOCO −15,9%** (đoán thấp), Barcelona −15,6%. "Chưa có" 1–3 chỗ → 1 chỗ (pedestrian ở Barcelona: 0 máy).
- Quy ước số: 3 chữ số thập phân / 1 chữ số % như nhật ký; file gốc giữ đủ chữ số. Số tính thêm (phần dư TB +0,22, 80% máy đoán thiếu, tổng xe theo loại) ghi rõ "tính từ `du_doan_may.csv`".
- Tiêu chí xong (prompt Bước 11): [x] đủ 8 mục; [x] mọi con số có file nguồn; [x] không có trong file → "chưa có".
- Điều bất ngờ / lo ngại: phần tổng xe là điểm yếu lớn nhất, đã ghi thẳng ở mục 1, 5a, 6.
- Quyết định cần người dùng chọn: (1) Bước 12 phản biện ở phiên Claude MỚI; (2) câu 11 Bước 0 (SHA256SUMS); (3) tự `git push`; (4) có ghi cảnh báo "không dùng tổng xe cho TP mới" khi giao model cho nhóm khác không.
