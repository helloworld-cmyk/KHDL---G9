# D6 Chất lượng không khí & Kết quả F11 (`LO-2.3, LO-2.4, LO-3.1, LO-3.2, LO-3.3`)

Thư mục này lưu dữ liệu chất lượng không khí cấp trạm (`NO2`, `PM2.5`, giai đoạn 2015–2025), bản đăng ký trước (`PREREG_F11.md`) và toàn bộ kết quả ghép cặp, ước lượng F11 (liên hệ giữa lưu lượng giao thông và NO2 ven đường).

---

## 1. Lệnh tái tạo toàn bộ đầu ra

```bash
# 1) Tạo bảng chất lượng không khí cấp trạm từ bản chụp ngoại tuyến (LO-2.3)
python -m context_crawl.air_stations \
  --external data/external \
  --output outputs/air_quality/air_quality_stations.parquet

# 2) Ghép cặp trạm đo khí – máy đếm và ước lượng F11 (LO-3.1, LO-3.2, LO-3.3)
python -m assets.air_quality_f11 \
  --input harmonized_traffic_data/traffic_clean.parquet \
  --air-stations outputs/air_quality/air_quality_stations.parquet \
  --station-review outputs/quality/station_review.parquet \
  --output outputs/air_quality
```

- **`data_version` của dữ liệu giao thông (`--input`)**: `6c4f0875dc6d` (`harmonized_traffic_data/traffic_clean.parquet`)
- **`data_version` của bản chụp không khí (`D6`)**: `96c74e3033e4` (snapshot `2026-11-25`)
- **Seed cố định**: `SEED = 42`

---

## 2. Danh mục file và cột chính

| File | Mô tả | Cột chính |
|---|---|---|
| `PREREG_F11.md` | Bản đăng ký trước (khóa ngày 25/11 tại `63200b6`, trước khi tải D6 và chạy F11). | Quy tắc bán kính $\le 200\text{ m}$, bỏ 2020–2021, mô hình FE hai chiều, ngưỡng $\ge 30$ cặp. |
| `air_quality_stations.parquet` | 2.588 dòng `(station_id, city, year)` ở 34/35 TP (`280` trạm: `148` `traffic`, `132` `urban_background`). Không commit lên git (lưu ngoài nhánh / Drive theo `.gitignore`). | `station_id, city, year, no2_mean_ugm3, pm25_mean_ugm3, station_type, lon, lat, source, data_version` |
| `cap_tram.csv` | **62 cặp trạm đo khí `traffic` – máy đếm** trong bán kính $\le 200\text{ m}$ (EPSG:3035) thuộc **21 thành phố**; mỗi trạm đo khí ghép tối đa 1 chuỗi máy đếm duy nhất. | `pair_id, city, station_id, station_type, location_id, direction, metric_type, flow_scope, distance_m, n_years_overlap, n_years_excl_covid, eligible_main_fe, mean_no2_ugm3, mean_aadt, source, data_version` |
| `ket_qua_f11.csv` | Kết quả mô hình chính (`chinh_bo_2020_2021`), các phép kiểm tra độ nhạy và phân tích phụ PM2.5. | `mo_hinh, vai_tro, bien_phu_thuoc, loai_tram_khi, bo_2020_2021, hieu_ung_co_dinh, so_thanh_pho, so_cap, so_cap_hieu_luc, so_quan_sat, beta, se_cluster, ci95_low, ci95_high, p_value, r2_within, xu_huong_nam_pct, ket_luan, ghi_chu, data_version` |
| `hieu_ung_nam_f11.csv` | Chuỗi hiệu ứng năm chung $\hat{\lambda}_t$ khi giữ nguyên AADT (gốc `2019 = 0`, bỏ 2020–2021). | `year, nam_goc, lambda_hat, se_cluster, ci95_low, ci95_high, pct_change_vs_base, n_pairs, n_obs, data_version` |
| `danh_gia.csv` | Bảng tổng hợp kết quả theo quy chuẩn đánh giá chung của nhóm (`chuc_nang = F11`). | `chuc_nang, thanh_pho, phuong_phap, thuoc_do, gia_tri, ci95_low, ci95_high, p_value, so_cap, so_quan_sat, ket_luan, ghi_chu, data_version` |
| `fig/01_cap_tram_khoang_cach_va_thanh_pho.png` | Biểu đồ số cặp trạm theo thành phố và phân phối khoảng cách ghép ($\le 200\text{ m}$, trung vị `83,0 m`). | — |
| `fig/02_tuong_quan_no2_aadt_trong_cap.png` | Biểu đồ mô tả `ln(NO2)` vs `ln(AADT)` và so sánh độ co giãn $\hat{\beta}$ kèm CI 95% qua các mô hình. | — |
| `fig/03_hieu_ung_nam_no2_co_dinh_luu_luong.png` | Quỹ đạo giảm NO2 ven đường theo năm (`-32,5%` từ 2019 tới 2025) khi giữ nguyên lưu lượng. | — |

---

## 3. Tóm tắt kết quả F11 và đối chiếu luật `PREREG_F11.md`

1. **Kết quả ghép cặp (`cap_tram.csv`):**
   - Tìm được **62 cặp** trạm đo khí loại `traffic` – máy đếm lưu lượng trong bán kính $\le 200\text{ m}$ (EPSG:3035) thuộc **21 thành phố** (khoảng cách trung vị `83,0 m`).
   - Sau khi loại các dòng `khong_nen_dung` của F5 và bỏ giai đoạn COVID-19 (`2020–2021`), có **33 cặp** thuộc **13 thành phố** có $\ge 2$ năm quan sát (`eligible_main_fe == True`).
   - Khi áp dụng đầy đủ **hiệu ứng cố định thành phố × năm ($\lambda_{c(p), t}$)** trong mô hình chính, 5 thành phố chỉ có 1 cặp trạm đơn lẻ (`Barcelona`, `Birmingham`, `Helsinki`, `Oslo`, `Rennes`) và 1 ô năm đơn lẻ tại `Malmo` bị hấp thụ hoàn toàn bởi hiệu ứng cố định thành phố × năm, còn lại **27 cặp hiệu lực** (`98` quan sát thuộc **8 thành phố**).

2. **Ước lượng độ co giãn và hiệu ứng năm (`ket_qua_f11.csv` & `hieu_ung_nam_f11.csv`):**
   - **Mô hình chính (`chinh_bo_2020_2021`, `pair_id + city_year` FE):** Áp dụng cách đếm theo cặp hiệu lực sau khử singleton (**Sửa đổi 2026-12-01** trong `PREREG_F11.md`): số cặp hiệu lực còn **27 cặp (< ngưỡng tối thiểu 30 cặp)** nên kết luận chính là **`chi_mo_ta`** (không dùng mô hình chính để khẳng định quan hệ). Ước lượng tham khảo cho $\hat{\beta} = +0,1398$ (`SE_cluster = 0,0678`, `CI 95% = [0,00046; 0,2792]`, `p = 0,0493`); lưu ý cận dưới CI 95% (`0,00046`) và `p = 0,049` sát ngưỡng 0 nên kết luận vẫn rất mong manh kể cả theo cách đếm 33 cặp.
   - **Mô hình bổ sung (`hieu_ung_nam_chung_bo_2020_2021`, `pair_id + year` FE, không phải mô hình kiểm định của luật mục 5):** Trên 33 cặp ở 13 thành phố (139 quan sát), độ co giãn tham khảo đạt $\hat{\beta} = +0,2928$ (`CI 95% = [0,1247; 0,4609]`, `p = 0,0012`, nhãn `bo_sung_cung_chieu`), đồng thời nồng độ NO2 ven đường giảm liên tục khoảng **`-5,90%/năm`** khi giữ nguyên lưu lượng (từ `+23,2%` năm 2015 so với gốc 2019 xuống `-13,3%` năm 2022 và **`-32,5%` năm 2025**).
   - **Kiểm tra độ nhạy (không thay kết luận chính):** Giữ `2020–2021` (`30` cặp hiệu lực, 124 quan sát) cho $\hat{\beta} = +0,1779$ (`CI 95% = [0,0236; 0,3322]`, nhãn `do_nhay_cung_chieu`). Khi gộp thêm trạm nền đô thị `urban_background` (`38` cặp hiệu lực, 152 quan sát), hệ số về gần `0` ($\hat{\beta} = -0,0121$, `p = 0,824`, `do_nhay_khong_du_chac`), gợi ý tín hiệu dương chủ yếu tập trung ở trạm đặt sát đường (`traffic`) trên các mẫu hiện có (lưu ý phép gộp `urban_background` là kiểm tra độ nhạy trên tập mẫu khác).

---

## 4. Nguồn dữ liệu và quy tắc xử lý (D6)

- **EEA Air Quality (`eea_airquality`, 29 thành phố ngoài UK, 2.374 dòng):**
  - Tải qua API Azure chính thức của EEA (`eeadmz1-downloads-api-appservice.azurewebsites.net`) với bộ `E1a` (verified, ưu tiên) và `E2a` (UTD), fallback metadata tọa độ từ gói CRAN `EEAaq` (`stations.zip`). Chỉ giữ quan sát `Validity in {1, 2, 3}`, `Value >= 0`, tỷ lệ thu thập năm $\ge 75\%$. (`Milan` không có trạm khớp nên D6 phủ `34/35` thành phố).
- **DEFRA UK-AIR (`defra_airquality`, 6 thành phố UK, 214 dòng trong Parquet):**
  - Tải bảng thống kê năm ENV02 (`NO2_Tables_2025.ods`, `PM25_Tables_2025.ods`) và tọa độ từ UK-AIR SOS (đảo `[lat, lon]` $\to$ `(lon, lat)`). Ánh xạ toàn vùng Greater London (`<= 40 km`) nhất quán với `LO-2.2`.
- Bản chụp thô `data/external/airquality/` không commit lên git (chia sẻ trên Google Drive cùng `eurostat/` và `uk/`).

---

## 5. Giới hạn bắt buộc của kết quả F11

1. **Cỡ mẫu hiệu lực sau khử singleton của FE thành phố × năm:** Sau khi bỏ 2020–2021 và loại các ô `(city, year)` chỉ có 1 cặp trạm, mô hình chính chỉ còn `27` cặp hiệu lực (< ngưỡng 30 cặp trong PREREG), nên kết luận chính dừng ở mức mô tả (`chi_mo_ta`).
2. **Không trùng khít điểm đo:** Trạm đo khí và máy đếm lưu lượng được ghép trong bán kính $\le 200\text{ m}$ nên có thể nằm trên hai nhánh đường khác nhau hoặc khác phía vỉa hè.
3. **Yếu tố nhiễu chưa quan sát cấp trạm:** Nồng độ NO2 ven đường còn phụ thuộc mạnh vào hướng gió/hình học hẻm phố, nền ô nhiễm khu vực và cơ cấu đội xe diesel/xe buýt địa phương.
4. **Chỉ là liên hệ thống kê:** Không kết luận quan hệ nhân quả trực tiếp từ mô hình F11.
