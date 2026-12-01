# TA-3.4: duyệt F10, F11 (Thái, 30/11)

- Master lúc duyệt: `df4e4f2`. `traffic_clean.parquet`: `data_version = 6c4f0875dc6d` (đã tính lại SHA-256).
- Môi trường: Python 3.11, venv mới theo `requirements-lock.txt` (pandas 2.2.3, numpy 1.26.4, scipy 1.15.3, matplotlib 3.10.3, pyarrow 23.0.1, geopandas 1.1.3).
- Test: `pytest assets/tests/test_drivers.py test_city_traffic_index.py test_air_quality_f11.py`: 14 qua.

## F10 (Khanh): **duyệt, đạt**

### Chạy lại
Lệnh trong `outputs/drivers/README.md`, ra thư mục tạm:

| File | So với master |
|---|---|
| `chi_so_thanh_pho_nam.csv` (`assets.city_traffic_index` có `--station-review`) | khớp từng byte |
| `ket_qua_f10.csv` | khớp từng byte |
| `phan_ra_phuong_sai.csv` | khớp từng byte |
| `hinh_f10_khoi.png` | lệch byte, nhưng 0/990.000 điểm ảnh lệch (chỉ khác nén PNG); cùng matplotlib 3.10.3 |

`assets.drivers` chạy hết 53 giây.

### Đối chiếu luật `PREREG_F10.md`
- Mục 6 (mức tăng R² hiệu chỉnh ≥ 0,05 **và** lớn hơn q95 hoán vị; ≥ 50 dòng, ≥ 10 thành phố): tính lại cột `ket_luan` cho 8 dòng `phep_thu`, **khớp cả 8**.
- `p_hoan_vi = 0,000999 = 1/1001` đúng công thức mục 6.
- Bỏ 2020–2021, lọc `khong_nen_dung` của F5, cụm theo nước (11 nước), wild bootstrap Webb 9.999 lần: đúng mục 4, 7.
- README đã ghi đủ phần mục 6 bắt buộc khi M-năm khác M-chính, và đã ghi "không hiệu chỉnh nhiều phép thử".

### Ghi chú (không chặn)
1. Hai khối "giải thích được" ở M-chính (giá nhiên liệu, dân số) đều rơi xuống "không đủ chắc" khi thêm hiệu ứng năm. Riêng hiệu ứng năm đã giải thích 37% (R² nền M-năm 0,375). Nên đọc là: phần lớn biến động hằng năm là cú sốc chung, hai khối này chủ yếu bắt xu hướng thời gian. README đã nói ý này với dân số; nên nói rõ tương tự cho giá nhiên liệu ở màn hình/báo cáo.
2. Kinh tế ở M-năm: mức tăng 0,0474, sát ngưỡng 0,05, p = 0,001. Kết luận "không đủ chắc" đúng luật; không được đổi ngưỡng sau khi thấy số.
3. Phân rã: phần thành phố × năm chỉ 0,08% tổng bình phương (bỏ 2020–2021). Nên để con số này cạnh mọi kết luận của F10.

## F11 (Long): **duyệt có điều kiện**

### Chạy lại: **khớp**
Hai lệnh trong `outputs/air_quality/README.md`, `data/external` tải từ Drive của nhóm, `station_review.parquet` dựng lại bằng `assets.station_review` (như F10), ra thư mục tạm:

| File | So với master |
|---|---|
| `air_quality_stations.parquet` (không commit) | `data_version = 96c74e3033e4` như README; 2.588 dòng, 34 thành phố, 280 trạm |
| `cap_tram.csv`, `ket_qua_f11.csv`, `hieu_ung_nam_f11.csv`, `danh_gia.csv` | khớp từng byte |
| 3 hình trong `fig/` | lệch byte, 0 điểm ảnh lệch (chỉ khác nén PNG) |

Bước ước lượng chạy hết 32 giây. `context_crawl.air_stations` cần thêm `requests`, `openpyxl` (có trong `requirements-lock.txt`).

Kiểm thêm:
- 3 hình trong `fig/` ghi `Matplotlib version3.10.3` (bản khóa), tức lỗi ở Today.md đã sửa (`5af1802`).
- Số khớp giữa các file: `cap_tram.csv` 62 cặp / 21 thành phố, trung vị 83,0 m, xa nhất 192,6 m (≤ 200 m); 33 cặp `eligible_main_fe` / 13 thành phố; 5 thành phố chỉ 1 cặp (Barcelona, Birmingham, Helsinki, Oslo, Rennes) → 28, bỏ thêm ô năm đơn lẻ ở Malmo → 27 cặp hiệu lực, đúng như `ket_qua_f11.csv`. Không trạm khí nào ghép hai lần.
- `hieu_ung_nam_f11.csv`: 2025 so với 2019 −32,48%, khớp README.

### Điểm cần Long sửa (giấy tờ, không cần chạy lại)
1. **Ngưỡng 30 cặp đang đếm khác chữ trong PREREG.** Mục 4 định nghĩa cặp đủ điều kiện là "có ít nhất 2 năm quan sát hợp lệ ngoài 2020–2021". Theo định nghĩa đó có **33 cặp** (≥ 30). Code (`decide_prereg_conclusion`) lại đếm **cặp hiệu lực sau khi bỏ singleton của hiệu ứng thành phố × năm** (27). Chọn cách nào thì kết luận ngược nhau:
   - 33 cặp → β = 0,140 > 0, CI thấp 0,00046 > 0 → `co_quan_he`;
   - 27 cặp → `chi_mo_ta` (đang ghi).

   Cách của code chặt hơn và có lý (cặp singleton không góp gì vào β). Nhưng PREREG không ghi cách này, và mục "Sửa đổi" còn trống. Cần thêm một dòng Sửa đổi: ghi rõ cách đếm, và ghi thật là **đã thấy kết quả**. Không đổi kết luận `chi_mo_ta`.
2. **Dòng phụ đang mang nhãn của luật chính.** `do_nhay_giu_2020_2021` và `hieu_ung_nam_chung_bo_2020_2021` ghi `ket_luan = co_quan_he` trong `danh_gia.csv`. Mục 4, 6 nói luật chỉ áp cho ước lượng chính; kiểm tra độ nhạy "không thay kết luận chính". Ai đọc `danh_gia.csv` theo cột `ket_luan` (dashboard) sẽ thấy F11 "có quan hệ". Đề nghị dòng phụ ghi mã khác (ví dụ `do_nhay_cung_chieu`), hoặc để trống `ket_luan`.
3. **Mô hình `pair_id + year` không phải mô hình trong luật mục 5.** β = 0,293 ở đó là tham khảo; README đang trình bày như kết quả. Ghi rõ là bổ sung.
4. **Câu "khẳng định tín hiệu chỉ xuất hiện ở trạm traffic"** (README mục 3) mạnh quá: phép gộp `urban_background` là kiểm tra độ nhạy trên mẫu khác. Nên viết "gợi ý".
5. CI thấp của mô hình chính là 0,00046, p = 0,049: sát 0. Kể cả theo cách đếm 33 cặp, kết luận cũng rất mong manh. Nên ghi cạnh con số.

Điều kiện để chuyển "duyệt, đạt": Long sửa điểm 1–2. Phần chạy lại đã đạt.
