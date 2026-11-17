# Báo cáo kết quả phân tích biến động giao thông theo thời gian (Team 3)

- **Phiên bản dữ liệu (`data_version`)**: `6c4f0875dc6d`
- **Hạt giống ngẫu nhiên (`SEED`)**: `SEED = 42`
- **Nguồn dữ liệu đầu vào**: `harmonized_traffic_data/traffic_clean.parquet` (344.193 dòng; 210.172 dòng tổng lưu lượng không tính `TR_*`/`2W_*` qua 35 thành phố, giai đoạn 2015–2025)
- **Đơn vị đo lường (`unit`)**: `xe/ngày` (`vehicles/day`)
- **Năm gốc so sánh (`base_year`)**: `2019` (`Base Year = 100`)

---

## 1. Sàng lọc 35 thành phố và kiểm toán chuỗi trạm (GĐ 1 & GĐ 2 — Notebook `03_kiem_tra_nam_va_ma_tram.ipynb`)

Áp dụng bộ quy tắc lọc nghiêm ngặt cho chuỗi thời gian cấp trạm `(city, location_id, direction, metric_type)`:
1. **Không trộn dòng tổng hợp với dòng tách nhóm xe**: Loại toàn bộ các chỉ tiêu phụ trợ xe tải (`TR_AADT`, `TR_AAWT`) và xe hai bánh (`2W_AADT`, `2W_AAWT`), giữ **210.172 dòng** lưu lượng tổng (`AADT`, `AAWT`, `AAWT_as_AADT`, `AADT_weekday_proxy`).
2. **Chỉ giữ dòng quan trắc chuẩn (`ml_label_ok == True`)**: Loại bỏ **20.183 dòng** số liệu mô hình (`modelled` tại Amsterdam, Marseille), **21.792 dòng** số liệu ước tính/kéo dài (`provider_estimated` / `carried_forward` tại 6 thành phố UK) và **35.449 dòng** trùng khóa (`same_value_copies` tại Montpellier, Madrid, Toulouse hoặc dòng hướng lẻ khi đã có `Totalt` tại Stockholm).
3. **Độ phủ thời gian an toàn (`months_covered.isna() | (months_covered >= 9)`)**: Loại **4.068 dòng** thiếu tháng đo (< 9 tháng).
4. **Tính liên tục của mã trạm (`location_id_kind == 'source_id'`) & loại cờ nhiễu chuỗi năm**:
   - `station_moved` (**2.198 dòng** có tọa độ dịch chuyển > 18 m giữa các năm);
   - `id_not_stable_across_years` (**1.050 dòng** tại Geneva — nguồn chỉ giữ năm đếm gần nhất);
   - `not_for_trend` (**482 dòng** tại Copenhagen — mỗi mã đếm chỉ có 1 năm);
   - `partial_year_jan_nov` (**80 dòng** tại Milan năm 2024 — chỉ có tháng 1–11).

**Kết quả phân loại 35 thành phố**:
- **22 thành phố đủ điều kiện phân tích thời gian** (có chuỗi trạm kéo dài $\ge 5$ năm, tổng cộng **124.870 dòng** hợp lệ — khớp 100% với bảng tham chiếu trong `harmonized_traffic_data/README.md`). Trong đó:
  - **10 thành phố nòng cốt (Tier 1 — Core Balanced Panel)**: `Zurich`, `Vienna`, `Hamburg`, `Oslo`, `London`, `Stockholm`, `Bordeaux`, `Montpellier`, `Luxembourg`, `Rennes` (có mạng lưới trạm cố định liên tục bao phủ trước, trong và sau COVID-19).
  - **12 thành phố bổ trợ (Tier 2 — Extended Multi-Year)**: `Helsinki`, `Malmo`, `Barcelona`, `Valencia`, `Brno`, `Graz`, `Innsbruck`, `Linz`, `Salzburg`, `Basel`, `Bern`, `Lausanne`.
- **13 thành phố bị loại khỏi phân tích xu hướng dài hạn**:
  - Chỉ có 1 năm hợp lệ: `Paris` (2023), `Dublin` (2023), `Grenoble` (2022), `Milan` (chỉ còn 2023 sau khi loại 2024 thiếu tháng 12).
  - Cửa sổ năm quá ngắn (< 5 năm) hoặc mã trạm không liên tục: `Madrid` (2022–2025, 4 năm), `Berlin` (2023–2024, 2 năm), `Lisbon` (2022–2023, 2 năm), `Lyon` (mỗi mã chỉ có 1 năm), `Toulouse` (tối đa 3 năm/trạm).
  - Dữ liệu mô hình hoặc cờ cấm xu hướng: `Amsterdam`, `Marseille`, `Copenhagen`, `Geneva`.

---

## 2. Năm phát hiện định lượng cốt lõi (Findings — GĐ 2 & GĐ 3)

### Nhận xét 1 — Hiệu ứng thay đổi tập trạm làm sai lệch mạnh đường trung vị nếu không dùng Balanced Panel
- **Số liệu kiểm chứng**: Khi đối chiếu giữa tập trạm cố định (**COVID Core Balanced Panel 2019–2022**) và toàn bộ trạm từng năm (**Unbalanced Panel**), độ lệch tuyệt đối lớn nhất của trung vị lưu lượng lên tới **283,1% tại London** (`AADT`, `both_directions`, $n=58$ trạm cố định vs $291\text{–}968$ trạm biến thiên) và **35,8% tại Luxembourg** (`AADT`, `per_direction`, $n=58$ chuỗi cố định vs $110\text{–}191$ chuỗi biến thiên).
- **Giải thích kỹ thuật**: Tại Luxembourg, việc mở rộng mạng lưới thêm ~70 trạm vùng FUA năm 2021 và việc ngừng nhóm máy đếm PC năm 2025 (cờ `network_change`) làm trung vị toàn mạng nhảy vọt giả tạo từ **7.193 xe/ngày** (2024) lên **9.874 xe/ngày** (2025), trong khi trên cùng tập **58 chuỗi trạm cố định**, lưu lượng trung vị năm 2025 là **12.567 xe/ngày** so với **12.502 xe/ngày** năm 2024 (tăng thực tế chỉ $+0,5\%$).

### Nhận xét 2 — Xu hướng dài hạn 10 năm (2015–2025): Đa số đô thị Tây và Bắc Âu giảm lưu lượng xe cơ giới từ 0,7% đến 2,1%/năm
- **Số liệu kiểm định Mann–Kendall & ước lượng độ dốc Theil–Sen** (trên $N = 1.903$ chuỗi trạm có $\ge 8$ năm quan trắc, kèm khoảng tin cậy 95% của độ dốc trung vị và kiểm định dấu Wilcoxon hiệu chỉnh Holm–Bonferroni $p_{\text{adj}}$):
  - **Helsinki (`AADT_weekday_proxy`, `both_directions`, 2015–2024, $n=55$)**: Độ dốc Theil–Sen trung vị **$-2,08\%/\text{năm}$** (95% CI: $[-2,75\%, -1,49\%]$, $\tau = -0,47$, $p_{\text{adj}} = 2,1 \times 10^{-7}$); **49,1%** số trạm giảm có ý nghĩa thống kê ($p < 0,05$) so với **0,0%** trạm tăng.
  - **Hamburg (`AADT`, `per_direction`, 2015–2025, $n=303$)**: Độ dốc Theil–Sen trung vị **$-1,86\%/\text{năm}$** (95% CI: $[-2,08\%, -1,50\%]$, $\tau = -0,43$, $p_{\text{adj}} = 2,6 \times 10^{-27}$); **39,9%** số trạm giảm vs **4,6%** trạm tăng.
  - **London (`AADT`, `both_directions`, 2015–2025, $n=179$)**: Độ dốc Theil–Sen trung vị **$-0,95\%/\text{năm}$** (95% CI: $[-1,19\%, -0,78\%]$, $\tau = -0,28$, $p_{\text{adj}} = 1,5 \times 10^{-14}$); **18,4%** trạm giảm vs **1,1%** trạm tăng.
  - **Stockholm (`AAWT_as_AADT`, `both_directions`, 2015–2025, $n=475$)**: Độ dốc Theil–Sen trung vị **$-0,87\%/\text{năm}$** (95% CI: $[-1,06\%, -0,68\%]$, $\tau = -0,30$, $p_{\text{adj}} = 6,6 \times 10^{-29}$); **30,3%** trạm giảm vs **3,8%** trạm tăng.
  - **Malmo (`AAWT_as_AADT`, `both_directions`, 2015–2024, $n=105$)**: Độ dốc Theil–Sen trung vị **$-0,85\%/\text{năm}$** (95% CI: $[-1,40\%, -0,33\%]$, $\tau = -0,24$, $p_{\text{adj}} = 3,3 \times 10^{-5}$).
  - **Zurich (`AADT`, `per_direction`, 2015–2025, $n=168$)**: Độ dốc Theil–Sen trung vị **$-0,79\%/\text{năm}$** (95% CI: $[-0,98\%, -0,52\%]$, $\tau = -0,35$, $p_{\text{adj}} = 3,9 \times 10^{-10}$); **36,3%** trạm giảm vs **8,9%** trạm tăng.
  - **Vienna (`AADT`, `per_direction`, 2016–2025, $n=67$)**: Độ dốc Theil–Sen trung vị **$-0,76\%/\text{năm}$** (95% CI: $[-1,15\%, -0,51\%]$, $\tau = -0,29$, $p_{\text{adj}} = 5,4 \times 10^{-6}$).
  - **Rennes (`AAWT`, `both_directions`, 2016–2024, $n=58$)**: Độ dốc Theil–Sen trung vị **$-0,67\%/\text{năm}$** (95% CI: $[-1,07\%, -0,23\%]$, $\tau = -0,22$, $p_{\text{adj}} = 0,035$).
  - **Ngược lại**, **Oslo (`AADT`, `per_direction`, 2015–2025, $n=292$)** và **Luxembourg (`AADT`, `per_direction`, 2015–2025, $n=60$)** ghi nhận xu hướng tăng nhẹ với độ dốc Theil–Sen lần lượt là **$+0,36\%/\text{năm}$** (95% CI: $[+0,24\%, +0,48\%]$) và **$+0,84\%/\text{năm}$** (95% CI: $[+0,47\%, +1,38\%]$).

### Nhận xét 3 — Đối chiếu động học `AADT` và `AAWT`: Cuối tuần giảm sâu hơn trong năm phong tỏa 2020, nhưng ngày làm việc (`AAWT`) suy giảm mạnh hơn trong dài hạn hậu dịch
- **Số liệu kiểm định cặp ghép Wilcoxon trên các trạm đo đồng thời cả `AADT` và `AAWT`**:
  - **Trong năm COVID-19 (2020 so với 2019)**: `AADT` luôn giảm sâu hơn `AAWT` ở cả 5 thành phố (hiệu ứng tương quan thứ bậc cặp $r_{\text{rb}}$ từ $-0,76$ đến $-0,99$, $p_{\text{adj}} < 10^{-8}$):
    - **Montpellier ($n=127$, `both_directions`)**: `AADT` giảm **$-16,4\%$** vs `AAWT` giảm **$-14,3\%$** ($\Delta = -2,07\text{ điểm \%}$).
    - **Hamburg ($n=192$, `per_direction`)**: `AADT` giảm **$-13,7\%$** vs `AAWT` giảm **$-13,0\%$** ($\Delta = -0,71\text{ điểm \%}$).
    - **Luxembourg ($n=58$, `per_direction`)**: `AADT` giảm **$-11,7\%$** vs `AAWT` giảm **$-10,4\%$** ($\Delta = -1,35\text{ điểm \%}$).
    - **Vienna ($n=71$, `per_direction`)**: `AADT` giảm **$-10,4\%$** vs `AAWT` giảm **$-10,0\%$** ($\Delta = -0,43\text{ điểm \%}$).
    - **Zurich ($n=152$, `per_direction`)**: `AADT` giảm **$-7,1\%$** vs `AAWT` giảm **$-6,2\%$** ($\Delta = -0,91\text{ điểm \%}$).
  - **Trong dài hạn 10 năm (2015–2025)**: Tốc độ suy giảm Theil–Sen của lưu lượng ngày làm việc (`AAWT`) lại **nhanh hơn** `AADT` tại Zurich (**$-1,06\%/\text{năm}$** vs **$-0,79\%/\text{năm}$**), Vienna (**$-0,94\%/\text{năm}$** vs **$-0,76\%/\text{năm}$**) và Hamburg (**$-2,09\%/\text{năm}$** vs **$-1,86\%/\text{năm}$**). Điều này chứng minh nhu cầu đi lại giải trí/cuối tuần đã phục hồi sau dịch, trong khi lưu lượng đi làm ngày thường giảm cấu trúc do mô hình làm việc kết hợp (hybrid work) và kiểm soát giao thông giờ cao điểm.

### Nhận xét 4 — Phân hóa mức độ sụt giảm COVID-19 (2020) và 3 chế độ phục hồi hậu dịch (2022–2025)
- **Biên độ sụt giảm năm 2020**: Các thành phố áp dụng lệnh phong tỏa nghiêm ngặt tại Pháp, Đức, Anh, Áo giảm trung vị từ **$-10,4\%$ đến $-16,4\%$**, trong khi hai thủ đô Bắc Âu có chính sách hạn chế mềm hơn là **Stockholm ($n=461$)** và **Oslo ($n=350$)** chỉ giảm lần lượt **$-4,5\%$** và **$-4,7\%$**.
- **Ba quỹ đạo hậu dịch (tính đến 2024/2025 so với gốc `2019 = 100`)**:
  1. **Phục hồi hoàn toàn / Vượt mức trước dịch ($\ge -1\%$)**: `Luxembourg` ($+1,6\%$ năm 2025, `AADT`), `Oslo` ($+1,1\%$ năm 2025, `AADT`), `Montpellier` ($+0,8\%$ năm 2025, `AADT`).
  2. **Giảm vừa phải ($-2\%$ đến $-6\%$ so với 2019)**: `Zurich` ($-4,2\%$ năm 2025, `AADT`), `Bordeaux` ($-4,7\%$ năm 2025, `AAWT_as_AADT`), `Stockholm` ($-5,2\%$ năm 2025, `AAWT_as_AADT`).
  3. **Giảm cấu trúc sâu ($< -6\%$ so với 2019)**: `Hamburg` ($-12,3\%$ năm 2025, `AADT`), `Helsinki` ($-11,8\%$ năm 2024, `AADT_weekday_proxy`), `Vienna` ($-6,8\%$ năm 2025, `AADT`), `London` ($-6,4\%$ năm 2025, `AADT`).

### Nhận xét 5 — Bóc tách biến động kỹ thuật (`Brno`, `London`, `Luxembourg`) khỏi biến động thực tế
- **Brno (`AADT`, `both_directions`, $n=587$ đoạn đường, 2015–2023)**: Trung vị thay đổi giai đoạn 2019 $\to$ 2020 bằng **0,0%** vì nguồn dữ liệu công bố lưu lượng làm tròn theo bội số 1.000 xe/ngày và giữ nguyên giá trị giữa các kỳ điều tra (dữ liệu bậc thang — `step-wise`). Do đó, không được gộp Brno vào thống kê biên độ suy giảm COVID-19 năm 2020.
- **London (`AADT`, `both_directions`)**: Nếu gộp cả các dòng `provider_estimated` (`ml_label_ok == False`), trung vị toàn mạng chỉ còn ~18.700 xe/ngày do hàng trăm điểm đếm đường nhánh được ngoại suy từ năm cũ, làm méo hoàn toàn phân phối lưu lượng quan trắc thực tế (~27.800 xe/ngày trên 188 trạm đo thực).

---

## 3. Giới hạn của dữ liệu và phương pháp (GĐ 3 — Bước 3.2)

1. **Giới hạn độ dài chuỗi và tự tương quan thời gian**: Các chuỗi trạm có độ dài tối đa 10–11 năm (2015–2025). Với $n \in [8, 11]$, kiểm định phi tham số Mann–Kendall nhạy với cú sốc cấu trúc giai đoạn 2020–2021 và tự tương quan bậc 1. Vì vậy, báo cáo luôn đặt **độ lớn hiệu ứng** (độ dốc Theil–Sen kèm khoảng tin cậy 95% theo $\%/\text{năm}$ và $\text{xe/ngày/năm}$) cùng chỉ số năm gốc ($2019=100$) bên cạnh $p_{\text{adj}}$.
2. **Không đồng nhất `flow_scope` giữa các nguồn dữ liệu**: Một số thành phố đo theo từng chiều (`per_direction`: Zurich, Vienna, Hamburg, Oslo, Luxembourg), trong khi các thành phố khác công bố tổng hai chiều (`both_directions`: London, Stockholm, Bordeaux, Montpellier, Helsinki). Do đó, mọi phép so sánh liên thành phố về xu hướng đều thực hiện trên **chỉ số tương đối (`Base Year 2019 = 100`)** và **tốc độ thay đổi phần trăm (`%/năm`)**, kèm chú thích rõ `flow_scope` trên từng biểu đồ và bảng.
3. **Không suy diễn mùa vụ và không dùng thuộc tính OSM tĩnh làm biến giải thích theo năm**: Bảng Lớp 2 chỉ chứa chỉ tiêu tổng hợp năm nên không dùng để kết luận về biến động theo mùa. Ngoài ra, các cột `osm_type`, `osm_lanes`, `osm_maxspeed` phản ánh trạng thái tại ngày tải OSM (`osm_download_date`), không phải lịch sử mở đường từng năm.
4. **Không suy diễn nhân quả trực tiếp**: Sự thay đổi lưu lượng quan sát được là kết quả tổng hợp của nhiều yếu tố (đại dịch, giá nhiên liệu, làm việc từ xa, phân luồng giao thông); báo cáo phân biệt rõ biến động quan sát được trên tập trạm với tác động nhân quả.

---

## 4. Hướng dẫn dựng lại các bảng và hình (Truy nguyên GĐ 3)

Toàn bộ kết quả được tạo tự động từ 4 Jupyter Notebooks trong thư mục `notebooks/` (và bản sao tại `outputs/temporal/notebooks/`):

| Hình / Bảng đầu ra | Notebook tạo ra | Ô code (Cell) | Thông tin bắt buộc trên hình / bảng |
|---|---|---|---|
| `01_city_year_coverage_heatmap.png` | `notebooks/03_kiem_tra_nam_va_ma_tram.ipynb` | Cell 5 | `metric_type`, `year_window` (2015–2025), `unit` (xe/ngày), `flow_scope`, $n=35$ thành phố. |
| `02_balanced_vs_unbalanced_sensitivity.png` | `notebooks/04_tao_tap_tram_on_dinh.ipynb` | Cell 4 | So sánh trung vị lưu lượng (`xe/ngày`), `metric_type`, `flow_scope`, `year_window` và cỡ mẫu $n$ của từng thành phố. |
| `outputs/temporal/temporal_panel.parquet` | `notebooks/04_tao_tap_tram_on_dinh.ipynb` | Cell 5 | Bảng dữ liệu Panel chuẩn hóa (124.870 dòng) kèm cờ `is_strict_balanced`, `is_covid_19_22_balanced`, `is_mk_eligible_8y`. |
| `03_multi_city_base2019_trends.png` | `notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb` | Cell 4 | Quỹ đạo chỉ số lưu lượng năm gốc (`2019 = 100`, Median & IQR, gốc từ `xe/ngày`) kèm `metric_type`, `flow_scope`, `year_window`, $n$. |
| `04_theil_sen_slope_distributions.png` | `notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb` | Cell 6 | Phân phối độ dốc Theil–Sen (`%/năm` từ `xe/ngày`) và tỷ lệ phân loại Mann–Kendall tại 12 thành phố kèm `flow_scope`, `year_window`, $n$. |
| `05_aadt_vs_aawt_comparison.png` | `notebooks/05_phan_tich_xu_huong_aadt_aawt.ipynb` | Cell 8 | So sánh song song quỹ đạo `AADT` vs `AAWT` và tỷ số `AAWT / AADT` trên cùng tập trạm kèm `unit`, `flow_scope`, `year_window`, $n$. |
| `06_year_over_year_shock_heatmap.png` | `notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb` | Cell 4 | Heatmap tốc độ thay đổi YoY (`%` từ `xe/ngày`) phát hiện các năm biến động lớn (2016–2025) kèm `metric_type`, `flow_scope`, $n$. |
| `07_covid_shock_vs_recovery_scatter.png` | `notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb` | Cell 6 | Biểu đồ tương quan giữa mức sụt giảm COVID-19 (2020) và mức phục hồi hậu dịch (2024/2025) kèm `metric_type`, `flow_scope`, $n$. |
| `08_technical_vs_real_shocks_case_study.png` | `notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb` | Cell 7 | Minh họa 3 bẫy kỹ thuật: `Luxembourg network_change`, `London DfT estimated`, `Brno step-wise` kèm đơn vị `xe/ngày`, `flow_scope`, $n$. |
| `outputs/temporal/temporal_summary.json` & `.csv` | `notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb` | Cell 8 | File tổng hợp chuẩn bàn giao (`data_version = "6c4f0875dc6d"`) cho Team 7 (Backend API) và Team 8 (Web GIS Dashboard). |
