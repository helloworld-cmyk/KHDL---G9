# Báo cáo Kết quả Khám phá Dữ liệu và Thống kê (EDA Findings — Team 2)

- **Phiên bản dữ liệu (`data_version`):** `6c4f0875dc6d`
- **Hạt nhân ngẫu nhiên (`seed`):** `42` (Bootstrap 2.000 lần)
- **Tập phân tích chuẩn:** Mỗi vị trí `(city, location_id, direction, metric_type)` đóng góp đúng **1 quan sát** (lấy `median` qua các năm hợp lệ có `ml_label_ok == True` và độ phủ `months_covered.isna() | months_covered >= 9`).
  - Tập **`AADT`:** $N = 20.687$ quan sát ($20.608$ vị trí theo nhóm) tại **25 thành phố** (2015–2025).
  - Tập **`AAWT`:** $N = 26.099$ quan sát tại **19 thành phố** (2015–2025).

---

## 5 Nhận xét định lượng cốt lõi (Kèm số liệu, cỡ mẫu $n$ và giới hạn)

### Nhận xét 1 (Hiệu ứng `flow_scope` và phân phối lệch phải):
Trên toàn bộ tập `AADT` ($N = 20.687$, 25 thành phố, 2015–2025), lưu lượng xe/ngày có phân phối lệch phải rất mạnh ($\text{median} = 5.716$ xe/ngày, $\text{IQR} = 9.486$ xe/ngày, trong khi $\text{mean} = 10.606$ xe/ngày và $\max = 178.481$ xe/ngày; độ lệch $\text{skewness} \approx 3,8$). Khi lấy $\log_{10}(\text{value})$, phân phối trở nên gần đối xứng ($\text{skewness} \approx -0,6$). Đặc biệt, lưu lượng trung vị phụ thuộc mạnh vào phạm vi chiều đếm (`flow_scope`):
- Nhóm đếm 1 chiều **`one_direction`** ($n = 3.847$) có $\text{median} = 4.382$ xe/ngày ($\text{IQR} = 5.998$), thấp hơn **18,7%** so với nhóm đếm cả 2 chiều **`whole_road`** ($n = 13.545, \text{median} = 5.392$ xe/ngày, $\text{IQR} = 9.338$).
- Nhóm **`both_on_oneway_way`** (tổng 2 chiều gắn lên 1 nhánh đường đôi một chiều trên OSM, $n = 2.611$) đạt $\text{median} = 14.079$ xe/ngày ($\text{IQR} = 16.416$) — cao gấp **2,61 lần** `whole_road` và **3,21 lần** `one_direction` vì các đường có dải phân cách cứng chủ yếu là đại lộ lớn.
- *Giới hạn:* Thành phố **Brno** ($n = 684, \text{median} = 10.000$ xe/ngày) không công bố chiều đếm nên toàn bộ có `flow_scope = "unknown"`, bắt buộc phải tách riêng khi so sánh liên thành phố.

### Nhận xét 2 (Trả lời Q1 — Phân tầng lưu lượng theo cấp đường `osm_type`):
Kiểm định phi tham số Kruskal–Wallis (loại bỏ nhóm $< 5$ vị trí, hiệu chỉnh Benjamini–Hochberg) khẳng định sự khác biệt lưu lượng giữa các cấp đường OSM có ý nghĩa thống kê rất cao ($p_{\text{adj}} < 0,001$) ở **23/25 thành phố** trong tập `AADT` với kích thước hiệu ứng $\varepsilon^2$ lớn ($\ge 0,26$):
- Điển hình trên nhóm `whole_road`: **London** đạt $H = 1143,7, \varepsilon^2 = 0,645$ ($p_{\text{adj}} = 5,0 \times 10^{-244}, n = 1.773$); **Madrid** đạt $H = 1295,4, \varepsilon^2 = 0,449$ ($p_{\text{adj}} = 9,6 \times 10^{-276}, n = 2.885$); **Paris** đạt $H = 269,2, \varepsilon^2 = 0,306$ ($n = 880$); **Zurich** (gộp `flow_scope`) đạt $H = 65,7, \varepsilon^2 = 0,320$ ($p_{\text{adj}} = 4,7 \times 10^{-13}, n = 206$).
- Trên toàn tập `AADT` (`whole_road`, $n = 12.125$), trung vị giảm dần đều theo đúng 6 cấp đường chính: `motorway` ($36.850$ xe/ngày, $n = 333$) $>$ `trunk` ($26.351$, $n = 582$) $>$ `primary` ($12.178$, $n = 2.617$) $>$ `secondary` ($8.100$, $n = 2.302$) $>$ `tertiary` ($4.398$, $n = 2.787$) $>$ `residential` ($1.246$, $n = 3.504$).
- *Ngoại lệ & Giới hạn:* Có **4 thành phố** xuất hiện đảo thứ tự cục bộ giữa các cấp đường nội đô (`primary > secondary > tertiary > residential`): đáng chú ý nhất là **Dublin** (`whole_road`, $n = 369$) có $H = 2,91, \varepsilon^2 = 0,008, p_{\text{adj}} = 0,251$ (không có sự khác biệt giữa các cấp đường; `tertiary` đạt $12.164$ xe/ngày $>$ `primary` $11.797$ xe/ngày) do cảm biến SCATS của Dublin đặt ngay tại các nút giao ngã tư lớn. Ngoài ra **Copenhagen** (`whole_road`, $n = 294$) có `residential` ($5.100$ xe/ngày, $n = 25$) $>$ `tertiary` ($3.597$ xe/ngày, $n = 83$) do cỡ mẫu đường dân sinh nhỏ và tập trung ở trung tâm.

### Nhận xét 3 (Trả lời Q2 — Hiệu ứng cơ cấu mẫu và Chuẩn hóa trực tiếp 19 thành phố):
Ở **19 thành phố** có đủ 4 cấp đường nội đô chính (`primary`, `secondary`, `tertiary`, `residential` trên tập `AADT`, `whole_road`, $N = 11.774$ vị trí; loại 6 thành phố thiếu ít nhất 1 cấp đường là *Berlin, Brno, Dublin, Lisbon, Milan, Oslo*), việc chuẩn hóa trực tiếp theo cơ cấu chung (`residential` $31,3\%$, `tertiary` $24,9\%$, `primary` $23,3\%$, `secondary` $20,5\%$) làm thay đổi mạnh thứ hạng lưu lượng giữa các thành phố:
- Các thành phố đặt cảm biến thiên lệch trên trục đường lớn có **median chuẩn hóa giảm mạnh so với median thô**: **London** giảm **$-50,7\%$** (từ $10.284$ xuống $5.066$ xe/ngày, $n = 1.387$), **Luxembourg** giảm **$-69,1\%$** (từ $6.806$ xuống $2.100$ xe/ngày, $n = 152$), **Geneva** giảm **$-53,3\%$** (từ $6.668$ xuống $3.115$ xe/ngày, $n = 236$), **Hamburg** giảm **$-27,0\%$** (từ $13.675$ xuống $9.981$ xe/ngày, $n = 171$).
- Ngược lại, các thành phố đặt nhiều cảm biến trên đường dân sinh có **median chuẩn hóa tăng mạnh**: **Montpellier** tăng **$+87,0\%$** (từ $2.280$ lên $4.263$ xe/ngày, $n = 1.248$), **Rouen** tăng **$+27,8\%$** (từ $3.443$ lên $4.400$ xe/ngày, $n = 1.541$).
- **Vienna** ($n = 40$) giữ nguyên mức cao nhất cả trước và sau chuẩn hóa ($14.610 \rightarrow 14.385$ xe/ngày, chỉ lệch $-1,5\%$), chứng tỏ các tuyến đường của Vienna thực sự có mật độ xe cao chứ không chỉ do hiệu ứng chọn mẫu.
- Mô hình hỗn hợp tuyến tính $\log_{10}(\text{value}) \sim \text{osm\_type} + \text{flow\_scope} + (1 \mid \text{city})$ ($N = 18.636$) cho thấy phương sai giữa các thành phố ($\text{Var}_{\text{city}}$) giảm **$54,4\%$** (từ $0,0952$ ở mô hình rỗng xuống $0,0434$ sau khi kiểm soát cấp đường và phạm vi đếm), tức hơn một nửa chênh lệch bề nổi giữa các thành phố đến từ cơ cấu đặt cảm biến.

### Nhận xét 4 (Trả lời Q3 — Tương quan với Số làn `osm_lanes`, Tốc độ `osm_maxspeed` và Đường một chiều `osm_oneway_implied`):
Khi tính gộp mọi cấp đường trên tập `AADT` (`whole_road`), lưu lượng tương quan hạng Spearman khá mạnh với **số làn `osm_lanes`** ($\rho = 0,444$, 95% CI Bootstrap: $[0,427; 0,461], p_{\text{adj}} < 10^{-300}, n = 9.051$) và **tốc độ giới hạn `osm_maxspeed`** ($\rho = 0,312$, 95% CI: $[0,295; 0,328], n = 10.752$). Tuy nhiên, đây một phần là **tương quan giả (confounding)** do đường cấp cao vừa nhiều làn vừa cho phép chạy nhanh:
- Khi cố định từng cấp đường (`within osm_type` trên `whole_road`), hệ số tương quan giảm rõ rệt nhưng vẫn có ý nghĩa thống kê ở các trục chính: trong `primary`, $\rho(\text{lanes}) = 0,251$ (CI $[0,214; 0,289], n = 2.264$) và $\rho(\text{maxspeed}) = 0,193$ ($n = 2.400$); trong `secondary`, $\rho(\text{lanes}) = 0,238$ ($n = 1.883$) và $\rho(\text{maxspeed}) = 0,114$ ($n = 2.094$); trong `tertiary`, $\rho(\text{lanes}) = 0,163$ ($n = 1.984$) và $\rho(\text{maxspeed}) = 0,256$ ($n = 2.244$); trong `residential`, $\rho(\text{lanes})$ giảm xuống chỉ còn $0,055$ (CI $[0,006; 0,104], n = 1.186$).
- Tại **Zurich** (gộp `flow_scope`), $\rho(\text{maxspeed}) = 0,384$ (CI $[0,244; 0,501], n = 210$) nhưng $\rho(\text{lanes}) = -0,046$ (CI $[-0,175; 0,081], p_{\text{adj}} = 0,519, n = 199$), cho thấy số làn không có liên hệ đơn điệu tại thành phố mà hầu hết đường phố đều có 1–2 làn.
- Theo `osm_oneway_implied` (trên `whole_road`), trong cùng một cấp đường, **đường hai chiều (`False`) có lưu lượng trung vị cao gấp $1,5\text{--}2,3$ lần đường một chiều (`True`)**: ở `primary` là $12.502$ so với $8.481$ xe/ngày; ở `secondary` là $8.400$ so với $3.628$ xe/ngày; ở `tertiary` là $4.687$ so với $2.371$ xe/ngày.

### Nhận xét 5 (Giới hạn dữ liệu khuyết và tính đại diện không gian-thời gian):
- **Dữ liệu khuyết không ngẫu nhiên (MNAR):** Trên tập `AADT` ($N = 20.687$), `osm_lanes` thiếu **$34,0\%$** ($7.024$ vị trí) và `osm_maxspeed` thiếu **$18,0\%$** ($3.719$ vị trí). Tỷ lệ thiếu `osm_lanes` tập trung rất nặng ở đường nhỏ: **`residential` thiếu $66,3\%$** ($3.166/4.775$ vị trí — chiếm $45,1\%$ tổng số dòng thiếu `osm_lanes` của toàn bộ dữ liệu) và **`unclassified` thiếu $75,4\%$**, trong khi `motorway` chỉ thiếu $1,2\%$ và `primary` thiếu $14,9\%$. Team 6 không nên điền khuyết bằng trung vị toàn cục mà phải điền theo nhóm `osm_type` kèm biến chỉ báo khuyết (`missing_indicator`).
- **Giới hạn thuộc tính tĩnh OSM:** Các cột `osm_*` phản ánh trạng thái bản đồ tại ngày tải (`osm_download_date`), không phản ánh các đợt cải tạo làn đường hoặc đổi tốc độ giới hạn theo từng năm trong giai đoạn 2015–2025.

---

## Hướng dẫn tái tạo từng Bảng và Hình vẽ (Reproducibility Map)

| Đầu ra (Hình / Bảng) | Đường dẫn file | Notebook tạo ra | Ô code (Cell) |
| :--- | :--- | :--- | :--- |
| Tập phân tích chuẩn (`20.687` AADT + `26.099` AAWT) | `outputs/eda/analysis_dataset.parquet` | `outputs/eda/notebooks/01_khoi_dong_va_bang_mo_ta.ipynb` | Cell 3 (Code) |
| Bảng mô tả `by_city_road_type` | `outputs/eda/eda_summary.csv` & `.json` | `outputs/eda/notebooks/01_khoi_dong_va_bang_mo_ta.ipynb` | Cell 5 (Code) |
| **Hình 1:** Histogram `log10(value)` theo `flow_scope` | `outputs/eda/figures/01_hist_log.png` | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 2 (Code) |
| **Hình 2:** Boxplot lưu lượng theo `osm_type` (trục log) | `outputs/eda/figures/02_boxplot_osm_type.png` | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 3 (Code) |
| **Hình 3:** Cột chồng 100% cơ cấu cấp đường theo thành phố | `outputs/eda/figures/03_stacked_bar_composition.png` | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 4 (Code) |
| **Hình 4:** Lưu lượng theo `osm_lanes` và `osm_maxspeed` | `outputs/eda/figures/04_lanes_maxspeed.png` | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 5 (Code) |
| Kiểm định Q1 (Kruskal–Wallis, $\varepsilon^2$, Dunn hậu nghiệm) | `outputs/eda/q1_dunn_posthoc.csv` & `eda_summary.json` | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 6 & Cell 7 |
| Kiểm định Q3 (Spearman $\rho$, Bootstrap 2.000 lần) | `outputs/eda/eda_summary.json` (`tests`) | `outputs/eda/notebooks/02_hinh_mo_ta_va_kiem_dinh_q1_q3.ipynb` | Cell 8, 9, 10 |
| **Hình 5:** Tái lập Fig. 4 của bài báo cho đủ 35 thành phố | `outputs/eda/figures/05_fig4_35_cities.png` | `outputs/eda/notebooks/03_fig4_chuan_hoa_q2_va_ban_giao.ipynb` | Cell 2 & Cell 3 |
| **Hình 6:** So sánh Median thô vs Median chuẩn hóa (Q2) | `outputs/eda/figures/06_q2_raw_vs_standardized.png` | `outputs/eda/notebooks/03_fig4_chuan_hoa_q2_va_ban_giao.ipynb` | Cell 4 & Cell 5 |

