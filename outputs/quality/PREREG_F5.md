# PREREG — F5: Rà soát chất lượng trạm hằng năm

> Viết ở M2 (trước khi chạy đánh giá M3 — `HU-2.3`). Commit lên nhánh cá nhân trước khi chạy bất kỳ phép đánh giá nào.
> Không sửa nội dung cũ sau khi đã commit; nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày + lý do + đã thấy kết quả nào chưa).

- Ngày khóa: 2026-11-24
- Người quyết định: Huy (`HU`, nhóm Dữ liệu; Lead: Khanh)
- Commit dữ liệu/code lúc khóa: `63200b6` (dữ liệu đã chốt `harmonized_traffic_data/traffic_clean.parquet`, `data_version = 6c4f0875dc6d`)

## 1. Phạm vi, đơn vị phân tích & các điểm đã chốt từ M1 (`kha_dung_dau_hieu.csv`)
- **Dữ liệu và đơn vị phân tích:** 35 thành phố châu Âu (2015–2025), 344.193 dòng tổng cộng. Bỏ các chỉ tiêu thành phần (`TR_*`, `2W_*`), chọn đúng **1 chỉ tiêu chính mỗi thành phố** theo thứ tự ưu tiên `AADT` (25 thành phố) > `AAWT_as_AADT` (1: Stockholm) > `AADT_weekday_proxy` (2: Helsinki, Malmo) > `AAWT` (5: Bordeaux, Lille, Lyon, Toulouse, Valencia) > `AADT_modelled` (2: Amsterdam, Marseille) → 158.278 dòng chỉ tiêu chính, gộp các chiều (`direction`) về **127.830 dòng trạm-năm** `(city, location_id, year)`.
- **Ba lựa chọn kỹ thuật chốt sau khảo sát M1 (`HU-1.2`):**
  1. **Thang biến đổi:** dùng `log10(value)` (không dùng `log1p`). Lý do: AADT có thang nhân (tăng/giảm theo tỷ lệ %), giá trị nhỏ nhất hợp lệ là 2, và `log10` nhất quán với mục 7.1, 7.7, 7.8 và model của Team 6.
  2. **Giữ mọi chuỗi có từ 2 năm liền nhau trở lên và chỉ nhóm theo `city × pair_label`:** không lọc cứng chuỗi `>= 4` năm như notebook chẩn đoán cũ của Thi, vì lọc 4 năm sẽ bỏ qua các thành phố chuỗi ngắn nhưng quan trọng (Berlin, Milan 2 năm; Madrid mới từ 2022) và trạm mới lắp năm 2025. Mỗi thành phố đã chọn sẵn 1 chỉ tiêu chính nên không cần nhóm thêm theo `metric_type`.
  3. **Tham chiếu `DIRECT_REF` và sàn mẫu số `scale_floor = 0.013`:**
     - Khảo sát M1 phát hiện nếu dùng toàn bộ trạm (`ALL_PAIRS`) và `scale_floor = 0`, có tới **57 cặp thành phố-năm** (chủ yếu 6 thành phố Anh có nhiều dòng `provider_estimated` hệ số tăng trưởng chung, và Brno có >50% trạm lặp y nguyên giá trị) bị sập mẫu số `MAD < 0.005` (riêng 8 cặp năm ở Brno có `MAD = 0`), đẩy tỷ lệ gắn `lech_nam_truoc` lên tới **17,16%** ở `|z| >= 3,5`.
     - Chốt tính trung vị và MAD theo **`DIRECT_REF`**: lấy nhóm trạm đo trực tiếp (`data_kind == "observed"` và không mang cờ `carried_forward`, `derived_from_neighbour`, `single_day_count_expanded`) khi nhóm có `n_direct >= 10`; nếu `n_direct < 10` thì fallback về toàn nhóm khi `n >= 10`; bỏ chấm điểm khi `n < 10`.
     - Chốt **`scale_floor = 0.013`** — tương đương đúng `0,03` trên thang `ln` trong `frontend-react/src/utils/healthStats.ts` (`0.03 / ln(10) ≈ 0.01303`). Khi chạm sàn với `|z| >= 3,5`, mức biến động tối thiểu bị gắn cờ là `3.5 × 0.013 = 0.0455` (~±11% mỗi năm). Với cấu hình này, tỷ lệ gắn `lech_nam_truoc` toàn bộ giảm từ 17,16% xuống **8,13%** (cụ thể ở Anh có `observed` tự do tham chiếu hoặc giữ sàn 0,013).

## 2. Định nghĩa 7 dấu hiệu, ngưỡng `|z| >= 3.5` và quy tắc phân mức

### 2.1. Bảy dấu hiệu chất lượng
| Mã dấu hiệu | Kiểm tra được (`checked`) khi | Bị gắn dấu hiệu (`flagged`) khi | Hiện trạng M1 (`6c4f0875dc6d`) |
|---|---|---|---|
| `thieu_do_phu` | `coverage_known == True` | `months_covered < 9` (nếu không null) hoặc có cờ `partial_year_jan_nov` | Kiểm được ở **10/35 thành phố**; cao nhất: Lisbon 62,5%, Milan 50,0%, Paris 17,5%, Barcelona 15,8%, Berlin 15,4% |
| `khong_do_truc_tiep` | Luôn kiểm tra được (100% thành phố) | `data_kind != "observed"` hoặc có cờ `single_day_count_expanded`, `carried_forward`, `derived_from_neighbour` | 6 thành phố Anh (83,9%–100%), Helsinki/Malmo (100% `proxy`), Amsterdam/Marseille (100% `modelled`) |
| `doi_vi_tri` | `location_id_kind == "source_id"`, thành phố có `>= 2` năm, không mang cờ chuỗi không ổn định, `data_kind != "modelled"` (hoặc đã mang sẵn cờ) | Có cờ `station_moved` | Cardiff 20,2%, Luxembourg 15,8%, Edinburgh 14,5%, Birmingham 11,7% |
| `nhieu_vi_tri` | `location_id_kind == "source_id"` | Có cờ `multi_geometry_id` | Montpellier 78,6%, Madrid 0,4%, Toulouse 0,3% |
| `lech_nam_truoc` | Thuộc chuỗi hợp lệ (`source_id`, không `modelled`, không `not_for_trend` / `id_not_stable_across_years`, không `duplicate_key`, `value` trong `[2, 200.000]`), có cặp năm liền nhau `(t-1, t)` trong nhóm `n >= 10` | `|z| >= 3.5` theo công thức bên dưới | **72.055** cặp được chấm ở **26/35 thành phố** (8 thành phố không có chuỗi liên tiếp; Lisbon `< 10` cặp/năm). Tỷ lệ gắn: **8,13%** |
| `xuat_hien_bien_mat` | `source_id`, không `modelled`, chuỗi thành phố ổn định (`>= 2` năm), thành phố có năm `t-1` hoặc `t+1` | Trạm vắng mặt ở `t-1` (khi thành phố có `t-1`) hoặc vắng mặt ở `t+1` (khi thành phố có `t+1`) | Cao ở thành phố đếm luân phiên/tạm thời: Lyon 100%, Toulouse 97,2%, Rouen 93,8%, Lille 93,4%, Rennes 79,9% |
| `gia_tri_bat_thuong` | Luôn kiểm tra được (100% thành phố) | `value` ngoài đoạn `[2, 200.000]` hoặc có cờ `duplicate_key` | Montpellier 79,1%, Toulouse 8,3%, Madrid 4,3%, Marseille 1,9% |

### 2.2. Công thức điểm `z` bền cho `lech_nam_truoc`
- Trên từng `(city, location_id, direction)` có hai năm liền kề `t-1` và `t`:
  $$\Delta = \log_{10}(\text{value}_t) - \log_{10}(\text{value}_{t-1})$$
- Trong từng cặp `(city, pair_label)` với `n >= 10` cặp:
  $$z = \frac{\Delta - \operatorname{median}(\Delta_{\text{ref}})}{\max(1.4826 \times \operatorname{MAD}(\Delta_{\text{ref}}),\ 0.013)}$$
  với tập tham chiếu $\Delta_{\text{ref}}$ theo luật `DIRECT_REF`.
- **Ngưỡng chốt:** **`|z| >= 3.5`** (Iglewicz & Hoaglin, 1993). Khi gộp nhiều chiều về `(city, location_id, year)`, chọn chiều có `|z|` lớn nhất.

### 2.3. Quy tắc gán 4 mức `muc_tin_cay` (ưu tiên từ trên xuống)
1. **`khong_nen_dung`**: có ít nhất một dấu hiệu nghiêm trọng trong `{thieu_do_phu, nhieu_vi_tri, gia_tri_bat_thuong}`. Không dùng cho quy hoạch, F8, F10/F11 hay train mô hình.
2. **`chua_du_thong_tin` (nhánh mô hình)**: `data_kind == "modelled"` (nếu chưa rơi vào mức 1; vẫn ghi nhận `khong_do_truc_tiep` trong cột `signals` để minh bạch, đúng mục 7.1 "hoặc là số liệu mô hình" và tránh đưa dữ liệu ước lượng từ mô hình giao thông vào F2/F8).
3. **`dung_duoc_co_ghi_chu`**: có ít nhất một dấu hiệu cảnh báo trong `{lech_nam_truoc, khong_do_truc_tiep, doi_vi_tri, xuat_hien_bien_mat}`. Dùng được có ghi chú, không so trực tiếp với năm trước.
4. **`tin_cay`**: không có dấu hiệu nào VÀ kiểm tra được ít nhất một trong `{thieu_do_phu, lech_nam_truoc}`.
5. **`chua_du_thong_tin`**: không có dấu hiệu nào nhưng không kiểm tra được cả `thieu_do_phu` lẫn `lech_nam_truoc`.

### 2.4. Quy tắc gắn `can_kiem_tra` (kiểm tra, hiệu chuẩn hoặc thay thế)
Xét trên cửa sổ nhân quả gồm tối đa **3 năm gần nhất có dữ liệu của thành phố** tính đến năm đang xét (`y <= year`), trạm nhận `can_kiem_tra = True` khi thỏa **ít nhất một** điều kiện:
- Có dấu hiệu `lech_nam_truoc` ở từ **2 năm trở lên** trong cửa sổ 3 năm;
- Có dấu hiệu `thieu_do_phu` ở **2 năm liền nhau** `(y, y+1)` trong cửa sổ 3 năm;
- Bị xếp `khong_nen_dung` ở **2 năm liền nhau** `(y, y+1)` trong cửa sổ 3 năm.

## 3. Thiết kế 4 phép đánh giá ở M3 (`HU-2.3`, `seed = 42`)
1. **Cài lỗi giả trên bản sao trong bộ nhớ** (không lưu ra đĩa, không báo cáo như số liệu thật):
   - Các mức nhân lỗi: **`0.5`**, **`0.7`**, **`1.5`**, **`2.0`** (tương ứng `Δlog10` dịch `-0.301`, `-0.155`, `+0.176`, `+0.301`).
   - Chạy độc lập từng mức: chọn ngẫu nhiên có tầng **500 trạm-năm** thuộc tập có thể chấm `lech_nam_truoc` (tối đa **5% số trạm trong mỗi cặp `(city, pair_label)`**, `seed = 42`) để tránh làm biến dạng trung vị/MAD nền của cả thành phố, rồi nhân `value` của các trạm-năm được chọn với hệ số lỗi và chạy lại toàn bộ `review_stations`.
   - Thước đo báo cáo cho từng mức: tỷ lệ bắt được bằng `lech_nam_truoc` (`recall`), tỷ lệ bị gắn `lech_nam_truoc` trên các dòng không bị sửa (`unmodified_flagged_rate`), và tỷ lệ đổi nhãn so với chạy gốc trên các dòng không bị sửa (`spillover_rate`).
2. **Kiểm tra ảnh hưởng năm COVID:**
   - So sánh tỷ lệ trạm-năm bị gắn `lech_nam_truoc` ở hai cặp năm COVID (**`2019-2020`** và **`2020-2021`**) với các cặp năm thường còn lại (`2015-2016` đến `2018-2019`, `2021-2022` đến `2024-2025`).
   - Báo tỷ lệ từng cặp năm, trung bình gộp COVID vs năm thường, và khoảng tin cậy bootstrap 95% theo thành phố của hiệu số `rate_covid - rate_normal` (1.000 lần lặp, `seed = 42`). Nếu nhóm có dữ liệu D2 (`covid_stringency.csv`), đối chiếu thêm theo mức phong tỏa.
3. **Hai người xem độc lập 30 mẫu (`n = 30`, `seed = 42`):**
   - Rút mẫu phân tầng 30 trạm-năm có gắn dấu hiệu (bao phủ `lech_nam_truoc`, `thieu_do_phu`, `khong_nen_dung`, `can_kiem_tra`, đa dạng thành phố).
   - Hai thành viên xem độc lập chuỗi số liệu qua các năm, cờ gốc và vị trí trên bản đồ, ghi nhãn nhị phân **`hop_ly`** hoặc **`khong_hop_ly`**.
   - Báo cáo tỷ lệ hợp lý của từng người, trung bình 2 người, tỷ lệ đồng thuận (percent agreement) và hệ số Cohen's kappa.
4. **Train lại model khi bỏ dòng `khong_nen_dung` (nếu kịp tiến độ 25/11, phối hợp nhóm AI — Mai):**
   - Dùng đúng `assets/train_traffic_model.py` (`seed = 42`) trên bản lọc bỏ các dòng `(city, location_id, year)` bị F5 gắn `khong_nen_dung`, so sánh MAE (xe/ngày) và MAE `log10` với model gốc trên cùng tập kiểm tra cố định (đã loại tương ứng các dòng `khong_nen_dung`). Nếu không kịp phối hợp trong ngày 25/11, ghi rõ trạng thái `chua_kip_phoi_hop_ai` và lý do trong `outputs/quality/danh_gia.csv`.

## 4. Luật đọc kết quả & Điều kiện qua cổng G2 (chốt trước khi chạy M3)
Chức năng F5 được coi là **đạt cổng G2** để tích hợp hệ thống (`HU-3.1`) khi thỏa **đồng thời** cả 4 điều kiện sau:
1. **Bắt lỗi giả mạnh (`×0.5` và `×2.0`):** `recall >= 85%` ở cả hai mức; **bắt lỗi giả vừa (`×0.7` và `×1.5`):** `recall >= 60%` ở cả hai mức.
2. **Kiểm soát báo nhầm nền:** tỷ lệ gắn `lech_nam_truoc` trên các dòng không bị sửa `<= 12%`.
3. **Kháng cú sốc chung COVID:** tỷ lệ gắn `lech_nam_truoc` gộp hai cặp năm COVID (`2019-2020`, `2020-2021`) không vượt quá tỷ lệ các năm thường hơn **+3,0 điểm phần trăm** (`rate_covid - rate_normal <= +3.0` điểm phần trăm).
4. **Thẩm định thủ công 2 người (`n = 30`):** tỷ lệ đánh giá `"hop_ly"` trung bình `>= 70%` **và** mức đồng thuận giữa hai người `>= 75%` (hoặc Cohen's `kappa >= 0.40`).

- Nếu đạt đủ 4 điều kiện → kết luận **`dat_g2`**, chuyển sang tích hợp `HU-3.1`.
- Nếu có bất kỳ điều kiện nào không đạt → vẫn báo cáo trung thực kết quả trong `outputs/quality/danh_gia.csv`, chỉ giữ phần có cơ sở theo quy tắc của kế hoạch (hoặc đề xuất hiệu chỉnh trong mục "Sửa đổi" kèm lý do trước khi thử lại).

## 5. Những gì sẽ báo cáo dù kết quả xấu & giới hạn bắt buộc
Dù kết quả đánh giá đạt hay không đạt, `outputs/quality/danh_gia.csv` và báo cáo M5 sẽ ghi đầy đủ:
- Tỷ lệ bắt được và tỷ lệ báo nhầm ở cả 4 mức cài lỗi giả `0.5`, `0.7`, `1.5`, `2.0`.
- Tỷ lệ gắn dấu hiệu theo từng cặp năm gồm `2019-2020`, `2020-2021` và các năm thường.
- Kết quả chấm 30 mẫu của cả hai người xem và mức độ đồng thuận.
- Kết quả train lại model khi bỏ `khong_nen_dung` (hoặc lý do nếu chưa kịp chạy cùng nhóm AI).
- Năm giới hạn bắt buộc theo mục 7.1: rà soát sau khi hết năm; độ phủ chỉ có ở 10/35 thành phố (đợt 1 chỉ có Zurich); `station_moved` gắn mọi năm; biến động lớn không đồng nghĩa hỏng thiết bị; thuộc tính OSM phản ánh ngày tải.

## 6. Sửa đổi
<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả đánh giá -->
