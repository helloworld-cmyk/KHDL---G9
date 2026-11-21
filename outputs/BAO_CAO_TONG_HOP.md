# Báo cáo tổng hợp — Team 6: đoán số xe mỗi ngày (AADT) cho đường CHƯA có máy đếm

> Ngày viết: 2026-11-16 (Bước 11). Nhánh `team6-thi-nghiem`.
> Mọi con số kèm file nguồn trong ngoặc. Số lấy 3 chữ số thập phân như trong nhật ký (`outputs/nhat_ky.md`); file gốc giữ đủ chữ số.
> Số nào không có file nguồn thì ghi "chưa có".
>
> **Cách đọc "sai số log10"**: model đoán trên thang log10. Sai 0,3 log10 nghĩa là đoán lệch **gấp 2 lần** (10^0,3 ≈ 2).
> Sai 0,1 nghĩa là lệch khoảng 26%. Ví dụ: đường thật 10.000 xe/ngày, sai 0,291 → đoán khoảng 5.100 hoặc 19.500 xe.

---

## 1. Kết luận một đoạn

Hình dung model như một người đoán số xe qua một con đường chỉ bằng cách nhìn bản đồ: đường to hay nhỏ, nằm giữa mạng đường hay ở rìa, gần trung tâm hay xa.

**Trên đề thi cuối Barcelona** (509 máy đếm, thành phố model chưa từng thấy):
- Model sai trung bình **0,291 log10** (≈ lệch 1,95 lần).
- Cách đoán ngây thơ (baseline: lấy trung vị theo loại đường) sai **0,345**.
- Vậy model **tốt hơn baseline 15,6%** (`outputs/buoc_10/ket_qua_cuoi.csv`).

**Trên kiểm tra chéo** (các thành phố train):
- Chia theo ô 5 km: model 0,259, baseline 0,286 → **tốt hơn 9,4%** (`outputs/buoc_07/bang_leo_thang.csv`).
- Bỏ hẳn từng thành phố (LOCO): 0,300 so với 0,343 → **tốt hơn 15,9%** (cùng file).

Model **có ích** theo luật đã khóa trước (giảm ≥ 5%). Kết quả Barcelona rơi đúng vào khoảng LOCO dự báo (0,164–0,400 theo từng thành phố).

**Nhưng** model đoán **thiếu có hệ thống ở Barcelona**:
- 80% số máy bị đoán thấp (tính từ `outputs/buoc_10/du_doan_may.csv`).
- Tổng xe cả thành phố thiếu **48,6%** khi chưa sửa, và vẫn thiếu **27,6%** sau khi nhân hệ số Duan (`outputs/buoc_10/ket_qua_cuoi.csv`).

Tóm lại: **model tốt để xếp hạng và đoán cỡ của từng con đường, nhưng chưa nên dùng để cộng tổng số xe cho một thành phố mới** nếu chưa hiệu chỉnh.

---

## 2. Bảng các bước

| Bước | Làm gì (nói đơn giản) | Con số chính | File nguồn |
|---|---|---|---|
| 0 | Mở dữ liệu ra xem có gì | 344.193 dòng, 35 TP, 48.565 máy; nhãn AADT 20.309 máy / 25 TP | `outputs/buoc_00/tong_hop.json`, `dem_theo_thanh_pho.csv` |
| 1 | Chạy lại 34 thí nghiệm sandbox trên dữ liệu thật để xem bẫy nào có thật | R² theo cách chia 0,975 → 0,704 → 0,633 → 0,617 → 0,458; gbm giảm MAE 10,8% so với ridge 3,5% | `outputs/buoc_01/so_bat_buoc.csv`, `bay_that.csv` |
| 2 | Khóa đề thi + luật chấm điểm trước khi làm model | Đề thi = Barcelona; ô 5 km (trung vị tương quan 1–2 km = 0,010) | `PREREG.md`, `outputs/buoc_02/correlogram_trung_vi.csv`, `ket_qua_o.json` |
| 3 | Làm sạch nhãn: mỗi máy một đáp án, quy về năm 2023 | **19.800 máy, 24 TP**; median 3,746 log10 (5.566 xe/ngày) | `outputs/buoc_03/pheu_loc.csv` |
| 4 | Chia đề theo ô 5 km để máy test không "ngồi cạnh" máy train | 602 ô, 5 fold × 3.960 máy; osmid ở > 1 fold = 0 | `outputs/buoc_04/tom_tat.json`, `folds.csv` |
| 5 | Baseline "cách ngốc nhất" | B spatial 0,286; A spatial 0,329; LOCO 0,343 | `outputs/buoc_05/diem.csv` |
| 6 | Tạo đặc trưng không lộ đáp án (loại đường, mạng đường OSM, betweenness…) | 19.800 × 21 đặc trưng; khớp osmid 90,8–100%; LOCO 0% máy có hàng xóm | `outputs/buoc_06/dac_trung.parquet`, `phu_hang_xom.csv`, `thieu_theo_loai.csv` |
| 7 | Leo thang model từng nấc, chỉ giữ nấc nào thắng rõ | Nấc 3 LightGBM 0,259 (−9,4%); LOCO 0,300 | `outputs/buoc_07/bang_leo_thang.csv`, `chon_model_cuoi.json` |
| 8 | Sửa lệch: máy đếm nằm nhiều ở đường lớn, còn đường cần đoán phần lớn là đường nhỏ | Đường nhỏ 64,0% km nhưng chỉ 27,7% máy; MAE có trọng số: model 0,304, baseline 0,328 (−7,3%) | `outputs/buoc_08/co_cau.csv`, `diem_co_trong_so.csv`, `ket_luan.json` |
| 9 | Đổi log10 về xe/ngày (Duan) + khoảng 80% (CQR), rồi khóa model | Duan 1,408; CQR phủ 80,8% (spatial) / 81,1% (LOCO); q̂ = 0,0875 | `outputs/buoc_09/duan_tom_tat.json`, `do_phu.csv`, `model_chot.json` |
| 10 | Mở đề thi Barcelona, chạy đúng một lần | MAE 0,291 so với baseline 0,345 (−15,6%); phủ 78,6%; tổng xe có Duan −27,6% | `outputs/buoc_10/ket_qua_cuoi.csv`, `theo_loai_duong.csv`, `fig/phan_du_ban_do.png` |

---

## 3. Bảng bẫy: sandbox nói gì, dữ liệu thật ra sao

Sandbox là dữ liệu giả do Claude tự đặt tham số. Vì vậy chỉ tin **cơ chế** của nó, không tin **con số**. Nguồn: `outputs/buoc_01/bay_that.csv`, trừ chỗ ghi khác.

| Bẫy | Sandbox | Dữ liệu thật | Có thật không? |
|---|---|---|---|
| Chia ngẫu nhiên làm điểm đẹp giả (TN 6.1) | R² 0,992 → 0,750 | R² 0,975 → 0,458 | **Có, rất lớn** |
| Đặc trưng tính từ đáp án làm lộ đề (TN 6.6) | MAE 0,376 → 0,370 / 0,359 | MAE 0,645 → **0,527** khi thêm cụm tính từ value | **Có, rất lớn** |
| Chỉ số năm thô bị cơ cấu làm sai (TN 3.1) | thô 2024 = 88, thật 99 | thô 2024 = **52,5**, FE 93,5 | **Có, rất lớn** |
| Lọc độ phủ tháng làm mất cả thành phố (TN 1.2) | mất 1/7 TP | lọc sai → mất **25/35 TP** | **Có, lớn** |
| Kiểm định theo dòng báo nhầm (TN 2.2) | 49,3% so với 5,7% | 31,7% so với 6,3% (Madrid) | **Có, lớn** |
| Thiếu `osm_lanes` không ngẫu nhiên (TN 6.0) | nhỏ ~60%, lớn 11–21% | residential 64%, unclassified 75%; motorway 1%, primary 14% | **Có, lớn** |
| Cơ cấu loại đường khác nhau giữa TP (TN 2.3) | đường nhỏ 14–56% | Oslo 1% → Brno 65% | **Có, lớn** |
| Ridge thắng LightGBM (TN 6.3) | ridge −17,5% > gbm −14,5% | ridge 3,5% < gbm **10,8%**; Bước 7 cũng vậy | **Ngược sandbox** |
| Đổi log → xe/ngày bị thiếu tổng; Duan sửa được (TN 6.5) | thiếu 11%, Duan còn 2% | thật/expm1 1,237; Duan làm **dư** (thật/smear 0,841). Bước 9: thô −16,9%, Duan +17,1% (`outputs/buoc_09/duan.csv`). Barcelona: thô −48,6%, Duan −27,6% (`outputs/buoc_10/ket_qua_cuoi.csv`) | **Có, nhưng Duan không sửa đúng** |
| Khoảng 80% thô phủ thiếu, CQR sửa được (TN 6.7) | 65% → 83% | 75,2% → 80,5%. Bước 9: 74,5% → 80,8%. Barcelona: 58,9% → 78,6% | **Có, nhỏ hơn sandbox ở CV, lớn ở Barcelona** |
| Tương quan phần dư tắt ở ~5 km (TN 5.2) | ~0 ở 5–10 km | Madrid 0,021 ở 2–5 km; trung vị 21 TP 0,010 ở 1–2 km (`outputs/buoc_02/correlogram_trung_vi.csv`) | **Có, tắt nhanh hơn** |
| Điểm trùng tọa độ thổi phồng Moran (TN 5.3) | 43% điểm trùng | 4%, I không đổi | **Không** |
| Nhiều năm/máy so với 1 nhãn/máy (TN 6.4) | 0,379 / 0,380 / 0,376 | 0,650 / 0,645 / 0,645 | **Không** (chênh < 0,01) |
| DI (AOA) báo khi nào đừng tin (TN 6.8) | lỗi không tăng theo DI | không báo được | **Không** |
| TN 1.1, 4.1–4.4, 7.1–7.5 | — | dữ liệu giờ / đồ thị mô phỏng | **Không áp dụng** |

---

## 4. Bảng leo thang model (Bước 7)

Luật giữ một nấc (PREREG mục 6 + Sửa đổi Bước 5): so từng fold một với nấc đang giữ, mức giảm trung bình phải ≥ 1 độ lệch chuẩn của hiệu số.
Ví dụ: hiệu số 5 fold là 0,03 / 0,02 / 0,04 / 0,03 / 0,02 → trung bình 0,028, độ lệch chuẩn 0,008 → giữ.

| Nấc | Thêm gì | Spatial MAE (sd fold) | So baseline | Giảm TB / sd hiệu so nấc đang giữ | Giữ? | LOCO MAE | LOCO so baseline |
|---|---|---|---|---|---|---|---|
| 0 | Baseline B (median `osm_type` × TP) | 0,286 (0,024) | — | — | gốc | 0,343 | — |
| 1 | Ridge: đường + cờ thiếu | 0,304 (0,013) | +6,5% | −0,0186 / 0,0109 | không | 0,333 | −5,1% |
| 2 | Ridge + vị trí, mạng đường | 0,291 (0,010) | +1,7% | −0,0048 / 0,0148 | không | 0,317 | −10,3% |
| **3** | **LightGBM, cùng đặc trưng nấc 2** | **0,259 (0,016)** | **−9,4%** | **0,0270 / 0,0086** | **GIỮ = model cuối** | **0,300** | **−15,9%** |
| P1 (phụ) | nấc 3 + độ trễ không gian (r = 5 km) | 0,249 (0,015) | −12,9% | 0,0098 / 0,0038 so nấc 3 | giữ cho "TP đã có máy" | không chạy | — |
| P2 (phụ) | P1 + kriging phần dư | 0,250 (0,014) | −12,4% | −0,0013 / 0,0021 so P1 | không | không chạy | — |

Nguồn: `outputs/buoc_07/bang_leo_thang.csv`; "giảm TB / sd" của nấc 1–3 so với nấc 0 lấy từ `outputs/buoc_07/chon_model_cuoi.json`.

Thêm vài số liên quan:
- R² log10 spatial: 0,584 / 0,552 / 0,592 / 0,650 cho nấc 0 / 1 / 2 / 3 (`bang_leo_thang.csv`).
- Đặc trưng model dựa vào nhiều nhất, đo bằng trung bình |SHAP| (`outputs/buoc_07/shap_trung_binh.csv`): `osm_type` 0,262, `betweenness_pct` 0,112, `osm_lanes` 0,068.
- **SHAP cho biết model nhìn vào đâu, không phải nguyên nhân gây ra lưu lượng.**
- Train có trọng số (3w, Bước 8): 0,305 so với 0,304 có trọng số → **không giữ** (`outputs/buoc_08/ket_luan.json`).

---

## 5. Độ chắc chắn

### 5a. Đổi về xe/ngày (Duan)

10^(dự đoán log10) cho ra **trung vị**, không phải trung bình. Cộng trung vị lại thì tổng bị thiếu.
Ví dụ: phần dư −0,3 / 0 / +0,3 → 10^x = 0,50 / 1 / 2,00 → trung bình 1,17. Vậy phải nhân thêm 1,17 cho đúng tổng.

| | Hệ số | Tổng thô (10^pred) | Tổng có Duan | Nguồn |
|---|---|---|---|---|
| Spatial CV | 1,408 | −16,9% | **+17,1%** (dư) | `outputs/buoc_09/duan.csv`, `duan_tom_tat.json` |
| LOCO | (1,628 chỉ tham khảo) | −22,4% | +9,2% | `outputs/buoc_09/duan.csv` |
| Barcelona | 1,408 | −48,6% | **−27,6%** (thiếu) | `outputs/buoc_10/ket_qua_cuoi.csv` |

→ **Một hệ số Duan chung không chuyển được giữa các thành phố.** Trên CV nó làm dư 17%, ở Barcelona vẫn thiếu 28%.

### 5b. Khoảng 80% (CQR) theo loại đường

Ý nghĩa: với 100 con đường, khoảng phải chứa số xe thật của khoảng 80 đường.

| Loại đường | Spatial (n máy) | LOCO | Barcelona (n máy) |
|---|---|---|---|
| **Tất cả** | **80,8%** (19.800) | **81,1%** | **78,6%** (509) |
| primary | 81,6% (4.012) | 80,0% | 68,4% (79) |
| secondary | 82,4% (3.577) | 82,8% | 82,2% (146) |
| tertiary | 82,0% (4.045) | 81,8% | 88,3% (154) |
| trunk | 79,5% (1.068) | 71,1% | 82,5% (57) |
| residential | 80,1% (4.640) | 83,0% | 71,1% (38) |
| unclassified | 77,8% (627) | 79,4% | 0% (1) — ít máy, không đáng tin |
| living_street | 74,4% (207) | 79,7% | 20,0% (5) — ít máy, không đáng tin |
| trunk_link | 73,8% (130) | 76,9% | 33,3% (12) |
| thiếu `osm_type` | 71,9% (224) | 73,2% | 44,4% (9) — ít máy, không đáng tin |
| pedestrian | 66,7% (42) | 66,7% | chưa có (0 máy) |

Nguồn: `outputs/buoc_09/do_phu.csv` (CQR) và `outputs/buoc_10/theo_loai_duong.csv`.

Thêm vài điểm:
- Khoảng thô, chưa sửa: spatial 74,5%, LOCO 69,2% (`do_phu.csv`), Barcelona 58,9% (`ket_qua_cuoi.csv`).
- LOCO theo từng thành phố dao động từ **59,8% (Dublin) đến 95,3% (Zurich)** (`outputs/buoc_09/do_phu.csv`). Vì vậy với một thành phố mới, độ phủ có thể lệch ±15 điểm %.
- Khoảng khá rộng. Ở Barcelona, độ rộng trung vị là 15.378 xe/ngày, và độ rộng log10 trung bình 0,874 ≈ hi/lo gấp 7,5 lần (`ket_qua_cuoi.csv`).

---

## 6. Chỗ yếu và chưa chắc chắn (thẳng thắn)

1. **Barcelona bị đoán thiếu cả thành phố.**
   - Phần dư trung bình +0,22 log10 (≈ thật gấp 1,66 lần); 80% máy bị đoán thấp (tính từ `outputs/buoc_10/du_doan_may.csv`). Bản đồ `outputs/buoc_10/fig/phan_du_ban_do.png` cho thấy màu đỏ trải khắp thành phố.
   - Model không có cách nào biết "mức xe chung" của một thành phố mới.
2. **R² ở Barcelona chỉ 0,123** (`ket_qua_cuoi.csv`), so với 0,650 trên spatial CV. Nghĩa là trong Barcelona, model giải thích được rất ít khác biệt giữa các con đường. Phần lớn là do lệch mức cả thành phố.
3. **Trunk (đường trục lớn) ở Barcelona: model thua baseline** — 0,404 so với 0,326, trên 57 máy (`theo_loai_duong.csv`).
   - Tổng xe trunk thiếu 41%, primary thiếu 28% (tính từ `du_doan_may.csv`).
   - Đường lớn chiếm phần lớn tổng xe, nên tổng thiếu nặng.
4. **Tổng xe chưa dùng được cho thành phố mới** (mục 5a).
5. **Đề thi chỉ có 1 thành phố** = một mẫu. Con số LOCO (24 thành phố, 0,300) đáng tin hơn. Các thành phố khác nhau nhiều: LOCO từ 0,164 đến 0,400 (`ket_qua_cuoi.csv`).
6. **Sai số trên đường cần đoán lớn hơn số CV thường**: MAE có trọng số theo cơ cấu mạng đường là 0,304 trên spatial (`outputs/buoc_08/diem_co_trong_so.csv`) và 0,338 ở Barcelona (`ket_qua_cuoi.csv`). Lý do: đường nhỏ khó đoán hơn và chiếm phần lớn số km.
7. **Có những đường model không đoán được**:
   - Mạng `drive` của OSM không có đường service hay đường đi bộ. 494 máy có trọng số 0 (`outputs/buoc_08/trong_so.csv`).
   - Thiếu `osm_type` (224 máy) cho sai số 0,549 (Bước 7, nhật ký).
   - Pedestrian thiếu mạng đường 57,1% (`outputs/buoc_06/thieu_theo_loai.csv`).
8. **Tham số nằm ở mép lưới**:
   - LightGBM chọn `n_estimators` = 200, đúng mép dưới, ở mọi fold.
   - P1 chọn r = 5 km, đúng mép trên.
   - Không mở rộng lưới vì đã thấy điểm (luật 2). Có thể đã bỏ lỡ một tham số tốt hơn.
9. **Không có bản đoán trước cho Bước 7 phần chính** (quên ghi trước khi chạy). Không viết bù.
10. **SHAP tính trên dữ liệu train** (in-sample), chỉ dùng để mô tả.
11. **MAPE không ổn định**: spatial baseline A 252,8%, B 260,3%; Barcelona model 50,0%, vì có nhãn rất nhỏ (min ≈ 2 xe/ngày). Chưa lọc thêm vì PREREG không có luật này (`outputs/buoc_05/diem.csv`, `outputs/buoc_03/pheu_loc.csv`).
12. **Những thứ không làm được**:
    - Không có dữ liệu giờ thật, nên không kiểm tra được chính AADT của nhà cung cấp (TN 1.1).
    - "Một chiều ≈ nửa cả đường" không kiểm được: chỉ 7 máy–năm (`outputs/buoc_01/bay_that.csv`).
    - Không tính MAE có trọng số trên LOCO.
13. **Betweenness là xấp xỉ** (k = 50 nguồn), tính trong vùng tự cắt cho từng thành phố. Vùng to nhỏ khác nhau (137–5.024 km²) nên ý nghĩa hạng không hoàn toàn giống nhau giữa các thành phố (nhật ký Bước 6).
14. **Phụ thuộc máy chủ Overpass**: Bước 10 mất 172 phút, phần lớn là chờ máy chủ lỗi (`outputs/buoc_10/chay_that.txt`).
15. **Lệch quy trình nhỏ**: nấc 3 LOCO chạy > 10 phút mà không thử trước trên mẫu 10% (nhật ký Bước 7). Không ảnh hưởng con số.

---

## 7. Những lần đã đổi kế hoạch và lý do

| Khi nào | Đổi gì | Vì sao | Đã thấy điểm test chưa? | Nguồn |
|---|---|---|---|---|
| Bước 3 (PREREG Sửa đổi, commit 8e20b49) | Máy có năm đếm cả đường chỉ dùng các năm đó (cách b) | 144 máy trộn một chiều/cả đường; sd giữa các năm 0,140 → 0,065 | Chưa | `PREREG.md`, `outputs/buoc_03/so_sanh_cach_abc.json` |
| Bước 4 (PREREG, 1db98dd) | Mỗi `osmid` gán về một "ô nhà" | Gom ngây thơ làm 1 fold = toàn Madrid (4.541 máy) | Chưa | `PREREG.md`, `outputs/buoc_04/tom_tat.json` |
| Bước 4 | Dùng EPSG:3035 thay cho UTM theo vùng (prompt) | PREREG đã khóa EPSG:3035, một lưới chung | Chưa | nhật ký Bước 4 |
| Bước 5 (PREREG, 787d59c) | "1 sd" = sd của hiệu số theo cặp fold | sd MAE fold lẫn cả độ khó của từng fold | Chỉ thấy baseline | `PREREG.md` |
| Bước 6 (PREREG, 4a4d750) | Model chính **không** dùng đặc trưng hàng xóm | Đề thi = thành phố mới, 0% có hàng xóm | Chưa | `PREREG.md`, `outputs/buoc_06/phu_hang_xom.csv` |
| Bước 6 | Vùng mạng đường = (FUA + 2 km) ∩ (bao lồi máy + 5 km) | Cả FUA quá lớn (Milan hết bộ nhớ) | Chưa | nhật ký Bước 6 |
| Bước 7 | Thang nấc khác kế hoạch: độ trễ và kriging chuyển sang nhánh phụ P1/P2 | Vì sửa đổi Bước 6 | Chưa | nhật ký Bước 7 |
| Bước 7 | P1/P2 chỉ chạy spatial, không chạy LOCO | LOCO 0% hàng xóm → vô ích, tốn ~40 phút | Đã thấy spatial nấc 3 | nhật ký Bước 7 |
| Bước 8 (PREREG, 8a592c6) | Báo **thêm** MAE có trọng số theo cơ cấu mạng | Đường nhỏ 64% km nhưng 28% máy | Đã thấy spatial; chỉ thêm con số, không đổi luật | `PREREG.md` |
| Bước 9 (PREREG, 8a592c6) | Báo **cả hai** tổng xe (thô và Duan) | Duan làm dư 17,1% trên CV | Đã thấy spatial/LOCO; không đổi model | `PREREG.md` |
| Bước 1 | Bỏ các TN 1.1, 4.1–4.4, 7.1–7.5 (không áp dụng) | Không có dữ liệu giờ thật / đồ thị mô phỏng | — | `outputs/buoc_01/bay_that.csv` |
| Bước 10 | Không đổi gì sau khi thấy điểm; ý tưởng ghi vào "Việc tương lai" | Luật 2 | Đã thấy | nhật ký Bước 10 |

---

## 8. Quyết định người dùng còn phải chọn và việc tương lai

### Quyết định còn mở
1. **Bước 12 — phản biện**: chạy ở **phiên Claude mới** (theo kế hoạch) để không tự chấm bài mình.
2. **Câu 11 Bước 0**: có báo nhóm rằng `SHA256SUMS` đã lỗi thời không? File không khớp 2 file lớn vì commit `db0617e` lưu lại bằng pandas 2.3.3; dữ liệu giống hệt nhau (nhật ký Bước 0).
3. **Push nhánh** `team6-thi-nghiem`: CLAUDE.md cấm Claude push, người dùng tự chạy `git push`. Chưa rõ đã push các commit Bước 10–11 chưa.
4. **Khi giao model cho nhóm khác**, có ghi rõ "không dùng tổng xe cho thành phố mới nếu chưa hiệu chỉnh" không (mục 5a, 6.4)?

### Việc tương lai
Lấy từ `outputs/nhat_ky.md`, mục "Việc tương lai". Chỉ thử trên CV/LOCO, **không chạy lại trên Barcelona**.
- Thử bán kính độ trễ không gian lớn hơn 5 km (P1 chọn đúng mép lưới).
- Thêm đặc trưng cấp thành phố không lấy từ nhãn (dân số FUA, mật độ đường, quy mô thành phố), hoặc hiệu chỉnh mức xe của thành phố bằng vài máy đếm đầu tiên (nhánh P1). Mục tiêu là sửa lệch +0,22 kiểu Barcelona.
- Kiểm tra trên LOCO xem model có "nén về giữa" ở đường lớn của thành phố đông xe không (trunk −41%, primary −28% tổng xe).
- Thử hệ số Duan theo loại đường, đánh giá trên LOCO.
