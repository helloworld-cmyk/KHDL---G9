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
