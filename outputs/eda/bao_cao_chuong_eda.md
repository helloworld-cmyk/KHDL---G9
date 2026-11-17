# Chương Khám phá Dữ liệu và Thống kê (EDA) & Biên bản Đối chiếu Dashboard (Giai đoạn 4)

Tài liệu này hoàn thiện **Giai đoạn 4 (Tích hợp và Viết báo cáo)** của **Team 2**, bao gồm:
1. **Mục A:** Bảng đối chiếu nghiệm thu tích hợp với Dashboard của **Team 7** trên 3 thành phố đại diện (*Zurich, Vienna, London*).
2. **Mục B:** Toàn văn **Chương Báo cáo EDA** được biên soạn theo đúng cấu trúc yêu cầu của đề bài: **Dữ liệu và cách lọc $\rightarrow$ Mô tả tổng quan $\rightarrow$ Câu hỏi Q1 $\rightarrow$ Câu hỏi Q2 $\rightarrow$ Câu hỏi Q3 $\rightarrow$ Giới hạn**.

---

## A. Bước 4.1 — Bảng đối chiếu tích hợp với Dashboard của Team 7 (3 thành phố đại diện)

Khi mở màn hình **Tổng quan (Overview)** trên Dashboard của Team 7 và chọn 3 thành phố **Zurich**, **Vienna**, **London** (chỉ tiêu `AADT`, `data_version = 6c4f0875dc6d`), các con số hiển thị trên giao diện phải khớp chính xác với dữ liệu từ `outputs/eda/eda_summary.json` và bảng chuẩn hóa Q2 như sau:

### 1. Bảng đối chiếu chỉ số cấp Thành phố (Màn hình Tổng quan)

| Thành phố | Cửa sổ năm (`year_window`) | Tổng số vị trí `n_locations` (`n_observations`) | Median AADT gộp (xe/ngày) | Median thô (`whole_road`, 4 cấp đường chính) | Median chuẩn hóa cơ cấu Q2 (`whole_road`) | Chênh lệch chuẩn hóa vs. thô | Kiểm định Q1 (`kruskal_wallis_osm_type`) trong `eda_summary.json` |
| :--- | :---: | :---: | ---: | ---: | ---: | :---: | :--- |
| **Zurich** | `2015-2025` | **214** (`214`) | `6.019,3` ($\text{IQR}=6.123,5$) | `8.122` ($n=89$) | **`7.909`** | `-213` (`-2,6%`) | • Gộp: $H = 65,67, \varepsilon^2 = 0,3204, p_{\text{adj}} = 3,22 \times 10^{-13}, n = 206$<br>• `one_direction`: $H = 37,32, \varepsilon^2 = 0,3362, p_{\text{adj}} = 5,87 \times 10^{-8}, n = 112$<br>• `whole_road`: $H = 17,59, \varepsilon^2 = 0,1912, p_{\text{adj}} = 6,39 \times 10^{-4}, n = 93$ |
| **Vienna** | `2016-2025` | **71** (`71`) | `16.397,3` ($\text{IQR}=10.209,1$) | `14.610` ($n=39$) | **`14.385`** | `-225` (`-1,5%`) | • `both_on_oneway_way`: $H = 6,28, \varepsilon^2 = 0,2992, p_{\text{adj}} = 0,0133, n = 22$<br>• `whole_road`: $H = 3,13, \varepsilon^2 = 0,0977, p_{\text{adj}} = 0,0779, n = 33$ |
| **London** | `2015-2025` | **2.587** (`2.587`) | `13.123,5` ($\text{IQR}=15.845,8$) | `10.284` ($n=1.599$) | **`5.066`** | `-5.218` (`-50,7%`) | • `whole_road`: $H = 1169,29, \varepsilon^2 = 0,6203, p_{\text{adj}} = 5,24 \times 10^{-247}, n = 1.886$<br>• `both_on_oneway_way`: $H = 297,68, \varepsilon^2 = 0,4423, p_{\text{adj}} = 3,62 \times 10^{-58}, n = 674$ |

### 2. Bảng đối chiếu chi tiết theo nhóm `(flow_scope, osm_type)` trong `by_city_road_type`

| Thành phố | `flow_scope` | `osm_type` | `year_window` | `n_locations` | `n_observations` | `mean` | `median` | `iqr` | `p10` | `p90` | `missing_lanes_rate` | `missing_maxspeed_rate` |
| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Zurich** | `one_direction` | `primary` | `2015-2025` | 21 | 21 | 8.605,26 | **7.261,10** | 5.672,49 | 4.643,52 | 13.764,13 | 0,0000 | 0,0000 |
| **Zurich** | `one_direction` | `secondary` | `2015-2025` | 30 | 30 | 4.864,74 | **4.605,17** | 2.096,89 | 2.385,17 | 7.362,61 | 0,0000 | 0,0000 |
| **Zurich** | `one_direction` | `tertiary` | `2015-2025` | 53 | 53 | 4.303,20 | **3.993,63** | 3.008,74 | 1.981,03 | 7.349,69 | 0,0189 | 0,0000 |
| **Vienna** | `both_on_oneway_way` | `primary` | `2016-2025` | 16 | 16 | 25.128,43 | **24.023,48** | 14.994,80 | 14.377,50 | 36.737,50 | 0,0000 | 0,0000 |
| **Vienna** | `whole_road` | `primary` | `2016-2025` | 15 | 15 | 18.898,97 | **15.002,50** | 10.674,25 | 11.498,40 | 31.119,60 | 0,0000 | 0,0000 |
| **London** | `whole_road` | `primary` | `2015-2025` | 720 | 720 | 15.107,18 | **13.972,75** | 8.953,12 | 7.648,30 | 24.487,65 | 0,1528 | 0,0139 |
| **London** | `whole_road` | `residential` | `2015-2025` | 476 | 476 | 2.248,01 | **1.320,25** | 1.886,12 | 396,00 | 4.872,25 | 0,8845 | 0,0840 |

---

## B. Bước 4.2 — Chương Báo cáo: Khám phá Dữ liệu và Thống kê (EDA)

### 1. Dữ liệu và Cách lọc (Data & Filtering Protocol)

Phân tích khám phá và kiểm định thống kê được thực hiện trên bộ dữ liệu giao thông hài hòa Lớp 2 (`harmonized_traffic_data/traffic_clean.parquet`, `data_version = 6c4f0875dc6d`), gồm **344.193 dòng** tại **35 thành phố châu Âu** trong giai đoạn **2015–2025**. Mỗi dòng trong bảng dữ liệu gốc biểu diễn một bộ khóa `(city, location_id, year, direction, metric_type)`.

Để đảm bảo tính độc lập thống kê và tránh sai lệch hệ thống khi so sánh liên đô thị, quy trình tiền xử lý tập phân tích tuân thủ nghiêm ngặt 4 quy tắc:
1. **Lọc nhãn chất lượng (`ml_label_ok == True`):** Loại bỏ các giá trị ngoại lai ngoài khoảng $[2; 200.000]$ xe/ngày, loại bỏ dữ liệu mô phỏng (`modelled` tại Amsterdam, Marseille) và số liệu ngoại suy từ năm trước của nhà cung cấp (`provider_estimated` tại 6 thành phố Vương quốc Anh), đồng thời chỉ giữ lại dòng đầu tiên đối với các bản sao cùng giá trị trên nhiều đoạn đường con (`same_value_copies` tại Madrid và Montpellier).
2. **Lọc độ phủ thời gian (`months_covered.isna() | months_covered >= 9`):** Đối với 10 thành phố tính lưu lượng năm từ dữ liệu giờ/ngày/tháng, chỉ giữ các trạm đo hoạt động tối thiểu 9/12 tháng trong năm để khử nhiễu mùa vụ (loại bỏ 2.035 dòng thiếu tháng). Đối với 25 thành phố công bố sẵn số liệu năm (`months_covered` rỗng), điều kiện `.isna()` bảo toàn đầy đủ dữ liệu của các thành phố này.
3. **Tách biệt chỉ tiêu lưu lượng (`metric_type`):** Không gộp chung Lưu lượng trung bình ngày năm (**`AADT`**, tính trên cả 7 ngày/tuần) với Lưu lượng trung bình ngày làm việc (**`AAWT`**, chỉ tính thứ Hai–thứ Sáu, thường cao hơn `AADT` do không tính cuối tuần) cũng như các chỉ tiêu xe tải (`TR_*`), xe hai bánh (`2W_*`), proxy (`AADT_weekday_proxy`) hay biến thể lai (`AAWT_as_AADT` tại Stockholm).
4. **Quy tắc "Một vị trí — Một phiếu" (One Location, One Vote):** Do độ dài chuỗi năm không đồng đều giữa các trạm (ví dụ London có trạm đo đủ 11 năm nhưng Paris hay Dublin chỉ có 1 năm), việc coi mỗi dòng-năm là một quan sát độc lập sẽ làm phóng đại cỡ mẫu $n$ giả tạo và thiên lệch về các thành phố có chuỗi dài. Do đó, dữ liệu được gộp theo khóa `(city, location_id, direction, metric_type)`, lấy **trung vị (`median`) của `value` qua các năm hợp lệ**, và giữ giá trị đầu tiên đối với các thuộc tính tĩnh của đường (`flow_scope`, `osm_type`, `osm_lanes`, `osm_maxspeed`, `osm_oneway_implied`).

**Kết quả tập phân tích chuẩn:**
- Tập **`AADT`:** Gồm **$20.687$ quan sát** (tương ứng $20.608$ vị trí theo nhóm cấp đường và $20.309$ `location_id` duy nhất) tại **25 thành phố** (khớp tuyệt đối với bảng chuẩn: Madrid $4.787$, London $2.587$, Rennes $2.133$, Rouen $1.747$, Montpellier $1.746$, Paris $1.556$, Zurich $214$, Vienna $71$...).
- Tập **`AAWT`:** Gồm **$26.099$ quan sát** tại **19 thành phố** (trong đó có 5 thành phố chỉ công bố `AAWT`: *Bordeaux, Lille, Lyon, Toulouse, Valencia*).

---

### 2. Thống kê Mô tả Tổng quan (Descriptive Analysis)

#### 2.1. Phân phối lệch phải và phép biến đổi $\log_{10}$
Lưu lượng giao thông đô thị mang đặc trưng **phân phối lệch phải rất mạnh (strong positive skewness)**. Trên toàn tập `AADT` ($N = 20.687$), giá trị trung vị đạt **$\text{median} = 5.716$ xe/ngày** ($\text{IQR} = 9.486$ xe/ngày; $P_{10} = 838$ và $P_{90} = 22.976$ xe/ngày), nhưng giá trị trung bình cộng bị một số ít đại lộ và đường cao tốc đô thị (cực đại lên tới $\max = 178.481$ xe/ngày) kéo vọt lên **$\text{mean} = 10.606$ xe/ngày**, với hệ số bất đối xứng **$\text{skewness} \approx 3,8$**. Khi chuyển sang thang đo logarit cơ số 10 ($\log_{10}(\text{value})$), hệ số lệch giảm xuống chỉ còn **$\approx -0,6$** (gần đối xứng hình chuông). Vì vậy, toàn bộ các phân tích mô tả và so sánh dưới đây sử dụng **trung vị (`median`), khoảng tứ phân vị (`IQR`), phân vị $P_{10}/P_{90}$**, biểu diễn đồ thị trên trục log và sử dụng kiểm định phi tham số dựa trên thứ hạng.

#### 2.2. Sai lệch hệ thống từ phạm vi chiều đếm (`flow_scope`)
Biến `flow_scope` đối chiếu số chiều đếm của cảm biến với thuộc tính chiều của đoạn đường OpenStreetMap (`osm_oneway_implied`). Trên tập `AADT` ($N = 20.687$), bốn nhóm `flow_scope` có phân phối lưu lượng hoàn toàn khác biệt (*Hình `01_hist_log.png`*):
- **`whole_road`** ($n = 13.545$, chiếm $65,5\%$): Cảm biến đếm trọn vẹn cả 2 chiều trên đường 2 chiều (hoặc 1 chiều trên đường 1 chiều thật), có $\text{median} = 5.392$ xe/ngày ($\text{IQR} = 9.338$).
- **`one_direction`** ($n = 3.847$, chiếm $18,6\%$): Đường 2 chiều nhưng mỗi chiều được tách thành một dòng riêng biệt; do mỗi dòng chỉ phản ánh một nửa mặt cắt đường nên lưu lượng trung vị chỉ đạt **$\text{median} = 4.382$ xe/ngày** ($\text{IQR} = 5.998$), thấp hơn `whole_road`.
- **`both_on_oneway_way`** ($n = 2.611$, chiếm $12,6\%$): Cảm biến báo tổng lưu lượng cả 2 chiều nhưng được ghép vào một nhánh đường một chiều trên OSM (đặc trưng của các đại lộ đôi có dải phân cách cứng vẽ thành 2 `way` song song). Do đây hầu hết là các trục đại lộ lớn, lưu lượng trung vị vọt lên tới **$\text{median} = 14.079$ xe/ngày** ($\text{IQR} = 16.416$) — cao gấp **2,61 lần** `whole_road` và **3,21 lần** `one_direction`.
- **`unknown`** ($n = 684$, chiếm $3,3\%$): Toàn bộ thuộc về thành phố **Brno** (không rõ chiều đếm), có $\text{median} = 10.000$ xe/ngày ($\text{IQR} = 12.142$).

Việc trộn lẫn 4 nhóm `flow_scope` mà không tách riêng sẽ gây sai số hệ thống tới gấp đôi ($\times 2$).

#### 2.3. Bức tranh toàn cảnh 35 thành phố (Tái lập và nâng cấp Figure 4 của bài báo gốc)
Để đặt toàn bộ **35 thành phố** lên cùng một biểu đồ so sánh (*Hình `05_fig4_35_cities.png`*), chúng tôi dựng tập dữ liệu tổng hợp không lọc `ml_label_ok` (nhưng vẫn lọc độ phủ $\ge 9$ tháng và bỏ trùng khóa), đồng thời khắc phục hạn chế lớn nhất của Figure 4 trong bài báo gốc (*Bonnemaizon et al., 2025*) bằng cách **tách rõ 6 nhóm bản chất dữ liệu**:
1. **`AADT (observed)`:** Số đếm cảm biến thực tế cả năm tại 25 thành phố.
2. **`AAWT (observed weekday)`:** Số đếm ngày làm việc tại 19 thành phố (luôn cao hơn hộp `AADT` ở các thành phố có cả hai chỉ tiêu như Paris, Vienna, Zurich, Rouen, Berlin, Hamburg).
3. **`AADT_modelled` (Amsterdam $n=4.894$, Marseille $n=1.999$):** Số liệu đầu ra từ mô hình giao thông của thành phố, không phải cảm biến đếm thật.
4. **`AADT_weekday_proxy` (Helsinki $n=55$, Malmö $n=790$):** Đếm tạm vài ngày đại diện trong năm.
5. **`AAWT_as_AADT` (Stockholm $n=3.718$):** Dữ liệu ngày thường nhưng được gắn nhãn `AADT` trong bài báo gốc.
6. **`AADT (UK provider_estimated)`:** Tách riêng phần ước tính của Bộ Giao thông Anh (DfT) khỏi phần đếm thật tại 6 thành phố UK (*London, Birmingham, Manchester, Glasgow, Edinburgh, Cardiff*).

Panel bên phải của *Hình `05_fig4_35_cities.png`* và *Hình `03_stacked_bar_composition.png`* cho thấy sự phân bố thứ hạng trung vị thô giữa các thành phố bị chi phối trực tiếp bởi tỷ lệ đường cấp cao (`Motorway`, `Trunk`, `Primary`) trong mạng lưới cảm biến của từng thành phố.

---

### 3. Giải quyết Câu hỏi Q1: Lưu lượng khác nhau thế nào theo cấp đường (`osm_type`)?

**Phương pháp:** Trên từng cặp `(city, flow_scope)` của tập `AADT`, loại bỏ các dòng thiếu `osm_type` và các nhóm cấp đường có dưới 5 vị trí ($n < 5$). Thực hiện kiểm định phi tham số **Kruskal–Wallis** (khi có $\ge 2$ cấp đường), tính kích thước hiệu ứng **$\varepsilon^2 = \frac{H(n+1)}{n^2 - 1}$**, hiệu chỉnh đa kiểm định bằng **Benjamini–Hochberg (BH)**, và chạy kiểm định hậu nghiệm **Dunn** (hiệu chỉnh **Holm**) kèm chênh lệch trung vị cho từng cặp cấp đường.

**Kết quả định lượng:**
1. **Sự phân tầng bậc thang rất mạnh theo cấp đường (*Hình `02_boxplot_osm_type.png`*):**
   - Trên toàn tập `AADT` (`whole_road`, $n = 12.125$ tại 6 cấp đường chính), lưu lượng trung vị giảm một cách đơn điệu qua từng cấp đường:
     $$\text{motorway } (36.850\text{ xe/ngày}, n=333) > \text{trunk } (26.351, n=582) > \text{primary } (12.178, n=2.617) > \text{secondary } (8.100, n=2.302) > \text{tertiary } (4.398, n=2.787) > \text{residential } (1.246, n=3.504)$$
   - Trên nhóm `one_direction` ($n = 3.640$), quy luật bậc thang giảm dần hoàn toàn tương tự: `trunk` ($12.302$) $>$ `primary` ($8.665$) $>$ `secondary` ($5.360$) $>$ `tertiary` ($3.719$) $>$ `residential` ($2.036$).
2. **Kích thước hiệu ứng $\varepsilon^2$ đạt mức lớn ($\ge 0,26$) ở đại đa số thành phố:**
   - Kiểm định Kruskal–Wallis có ý nghĩa thống kê ($p_{\text{adj}} < 0,001$) tại **23/25 thành phố** `AADT`.
   - Các thành phố có hiệu ứng phân tầng theo cấp đường mạnh nhất trên `whole_road` gồm: **London** ($H = 1169,3, \varepsilon^2 = 0,620, p_{\text{adj}} = 5,2 \times 10^{-247}, n = 1.886$), **Madrid** ($H = 1295,4, \varepsilon^2 = 0,449, p_{\text{adj}} = 9,6 \times 10^{-276}, n = 2.885$), **Rennes** ($H = 584,6, \varepsilon^2 = 0,389, n = 1.505$), **Rouen** ($H = 547,9, \varepsilon^2 = 0,350, n = 1.568$), **Montpellier** ($H = 442,6, \varepsilon^2 = 0,327, n = 1.356$), **Paris** ($H = 269,2, \varepsilon^2 = 0,306, n = 880$), và **Zurich** (gộp `flow_scope`: $H = 65,7, \varepsilon^2 = 0,320, p_{\text{adj}} = 3,2 \times 10^{-13}, n = 206$).
   - Kiểm định hậu nghiệm Dunn (`outputs/eda/q1_dunn_posthoc.csv`) xác nhận các cặp cách bậc (như `primary` vs. `residential`, `secondary` vs. `residential`) có $p_{\text{adj, Holm}} < 10^{-6}$ ở hầu hết thành phố, với chênh lệch trung vị từ $6.000$ đến $15.000$ xe/ngày.
3. **Phát hiện các trường hợp đảo thứ tự (Inversions):**
   - Trong số các thành phố đủ mẫu, có **4 trường hợp** không tuân thủ nghiêm ngặt thứ tự `primary > secondary > tertiary > residential`:
     - **Dublin (`whole_road`, $n = 369$):** Là ngoại lệ rõ rệt nhất khi kiểm định Kruskal–Wallis **không có ý nghĩa thống kê** ($H = 2,91, \varepsilon^2 = 0,0079, p_{\text{adj}} = 0,251$); lưu lượng trung vị trên đường `tertiary` ($12.164$ xe/ngày, $n = 83$) thậm chí cao hơn `primary` ($11.797$ xe/ngày, $n = 152$) và `secondary` ($11.279$ xe/ngày, $n = 134$). Nguyên nhân là hệ thống cảm biến SCATS của Dublin đặt ngay tại các nút giao thông chính, khiến cảm biến gắn vào nhánh đường `tertiary` dẫn vào ngã tư cũng thu nhận lưu lượng xe lớn của nút giao.
     - **Copenhagen (`whole_road`, $n = 294$):** Đường `residential` ($5.100$ xe/ngày, $n = 25$) cao hơn `tertiary` ($3.597$ xe/ngày, $n = 83$) do số ít điểm đếm đường dân sinh chỉ đặt tại các tuyến phố trung tâm đông đúc.
     - **Geneva (`whole_road` & `one_direction`)** và **Zurich (`whole_road`):** Có sự đảo nhẹ giữa hai cấp liền kề (`tertiary` $7.350 > \text{secondary } 6.960$ tại Geneva; `secondary` $9.277 > \text{primary } 7.928$ tại Zurich `whole_road`), nhưng kiểm định Dunn hậu nghiệm cho thấy sự chênh lệch giữa hai cấp liền kề này không có ý nghĩa thống kê ($p_{\text{adj, Holm}} > 0,05$).

$\Rightarrow$ **Kết luận cho Team 6:** `osm_type` giải thích từ $30\%$ đến $62\%$ biến thiên thứ hạng lưu lượng trong nội bộ thành phố và phải được chọn làm **đặc trưng cốt lõi số 1** cho mô hình dự báo.

---

### 4. Giải quyết Câu hỏi Q2: Khác biệt giữa các thành phố còn lại bao nhiêu sau khi cố định cấp đường?

**Phương pháp:** Áp dụng **Chuẩn hóa trực tiếp (Direct Standardization)** trên tập `AADT`, cố định `flow_scope == "whole_road"` và 4 cấp đường nội đô chính (`MAIN = ["primary", "secondary", "tertiary", "residential"]`). Trọng số cơ cấu chuẩn (`weights`) được tính từ tỷ lệ gộp của toàn bộ 25 thành phố ($N = 11.774$ vị trí): **`residential` chiếm $31,26\%$**, **`tertiary` chiếm $24,86\%$**, **`primary` chiếm $23,35\%$**, và **`secondary` chiếm $20,54\%$**. Với mỗi thành phố có đủ cả 4 cấp đường, tính trung vị $\log_{10}(\text{value})$ ở từng cấp đường, lấy trung bình có trọng số theo `weights` rồi lấy lũy thừa $10^{(\dots)}$ đổi ngược về đơn vị `xe/ngày`.

**Kết quả định lượng (*Hình `06_q2_raw_vs_standardized.png`* và bảng `q2_standardized_whole_road.csv`):**
1. **19 thành phố đủ 4 cấp đường** được giữ lại (6 thành phố bị loại do khuyết ít nhất 1 cấp đường trên `whole_road` gồm: *Berlin, Brno, Dublin, Lisbon, Milan, Oslo*; nếu lọc chặt mỗi ô phải có $\ge 5$ vị trí thì loại thêm *Vienna* do chỉ có 1 vị trí `residential`).
2. **Sự đảo chiều ngoạn mục giữa Median thô và Median chuẩn hóa cơ cấu:**
   - **Nhóm thành phố bị phóng đại bởi Median thô (do đặt cảm biến chủ yếu ở đường lớn):**
     - **London ($n = 1.599$):** Median thô đạt **`10.284` xe/ngày**, nhưng sau khi chuẩn hóa cơ cấu giảm **$-50,7\%$** xuống chỉ còn **`5.066` xe/ngày** (do $45\%$ cảm biến của London nằm trên đường `primary`).
     - **Luxembourg ($n = 169$):** Giảm **$-69,1\%$**, từ **`6.806`** xuống **`2.100` xe/ngày**.
     - **Geneva ($n = 247$):** Giảm **$-53,3\%$**, từ **`6.668`** xuống **`3.115` xe/ngày**.
     - **Hamburg ($n = 171$):** Giảm **$-27,0\%$**, từ **`13.675`** xuống **`9.981` xe/ngày**.
   - **Nhóm thành phố bị dìm thấp bởi Median thô (do đặt nhiều cảm biến ở đường dân sinh):**
     - **Montpellier ($n = 1.248$):** Median thô chỉ đạt **`2.280` xe/ngày**, nhưng sau khi chuẩn hóa tăng vọt **$+87,0\%$** lên **`4.263` xe/ngày** (tiệm cận mức `5.066` của London!).
     - **Rouen ($n = 1.541$):** Tăng **$+27,8\%$**, từ **`3.443`** lên **`4.400` xe/ngày**.
   - **Thành phố thực sự đông xe:** **Vienna ($n = 39$)** có Median thô **`14.610` xe/ngày** và Median chuẩn hóa **`14.385` xe/ngày** (chỉ lệch $-1,5\%$), đứng đầu châu Âu cả trước và sau chuẩn hóa; tiếp theo là **Barcelona** ($12.164 \rightarrow 11.454$ xe/ngày) và **Hamburg** ($13.675 \rightarrow 9.981$ xe/ngày).
3. **Định lượng bằng Mô hình Hiệu ứng Hỗn hợp (Linear Mixed-Effects Model):**
   - Ước lượng mô hình $\log_{10}(\text{value}) \sim C(\text{osm\_type}) + C(\text{flow\_scope}) + (1 \mid \text{city})$ bằng REML trên $18.636$ vị trí thuộc 6 cấp đường chính cho thấy: phương sai giữa các thành phố ($\text{Var}_{\text{city}}$) giảm từ **$0,0952$** (ở mô hình rỗng chỉ có hiệu ứng ngẫu nhiên thành phố, $\text{ICC} = 26,8\%$) xuống còn **$0,0434$** ($\text{ICC} = 18,2\%$) sau khi kiểm soát cấp đường và phạm vi chiều đếm. Như vậy, **54,4% phương sai chênh lệch giữa các thành phố thực chất bắt nguồn từ sự khác biệt về cơ cấu cấp đường và quy ước đếm chiều**, chỉ còn 45,6% là khác biệt thực chất giữa các đô thị.

---

### 5. Giải quyết Câu hỏi Q3: Mối liên hệ với Số làn (`osm_lanes`), Tốc độ giới hạn (`osm_maxspeed`) và Đường một chiều (`osm_oneway_implied`)

**Phương pháp:** Tính hệ số tương quan hạng **Spearman ($\rho$)** giữa `value` với `osm_lanes` và `osm_maxspeed` kèm **khoảng tin cậy 95% Bootstrap 2.000 lần** (`seed = 42`, lấy mẫu có hoàn lại theo vị trí) và hiệu chỉnh $p\text{-value}$ bằng BH. Để tránh hiện tượng tương quan giả (confounding do đường cấp lớn vừa có nhiều làn vừa đông xe), phép tính được thực hiện cả khi **gộp chung mọi cấp đường (`all_pooled`)** và **tách riêng trong từng `osm_type`** (*Hình `04_lanes_maxspeed.png`*).

**Kết quả định lượng:**
1. **Tương quan của Số làn (`osm_lanes`) và Tốc độ giới hạn (`osm_maxspeed`) — Gộp vs. Tách theo cấp đường:**
   - **Khi gộp chung mọi cấp đường (`whole_road`, AADT):**
     - `osm_lanes` có tương quan dương khá mạnh: **$\rho = 0,4443$** (95% CI: $[0,4271; 0,4613], p_{\text{adj}} < 10^{-300}, n = 9.051$).
     - `osm_maxspeed` có tương quan dương mức vừa: **$\rho = 0,3117$** (95% CI: $[0,2950; 0,3281], p_{\text{adj}} < 10^{-230}, n = 10.752$).
   - **Khi cố định từng cấp đường (`within osm_type` trên `whole_road`) để khử biến nhiễu `osm_type`:**
     - Hệ số tương quan giảm khoảng một nửa, chứng minh một phần lớn tương quan gộp là tương quan giả:
       - Trong **`primary`:** $\rho(\text{osm\_lanes}) = \mathbf{0,2514}$ (CI $[0,2135; 0,2888], n = 2.264$); $\rho(\text{osm\_maxspeed}) = \mathbf{0,1927}$ (CI $[0,1528; 0,2319], n = 2.400$).
       - Trong **`secondary`:** $\rho(\text{osm\_lanes}) = \mathbf{0,2384}$ (CI $[0,1945; 0,2818], n = 1.883$); $\rho(\text{osm\_maxspeed}) = \mathbf{0,1139}$ (CI $[0,0711; 0,1574], n = 2.094$).
       - Trong **`tertiary`:** $\rho(\text{osm\_lanes}) = \mathbf{0,1627}$ (CI $[0,1194; 0,2064], n = 1.984$); $\rho(\text{osm\_maxspeed}) = \mathbf{0,2557}$ (CI $[0,2175; 0,2934], n = 2.244$).
       - Trong **`residential`:** $\rho(\text{osm\_lanes})$ giảm xuống rất yếu **$\mathbf{0,0548}$** (CI $[0,0061; 0,1042], n = 1.186$), trong khi $\rho(\text{osm\_maxspeed}) = \mathbf{0,2118}$ (CI $[0,1749; 0,2475], n = 2.605$).
   - **Đối chiếu tại Zurich (`all_pooled`, AADT):** $\rho(\text{osm\_maxspeed}) = \mathbf{0,3836}$ (95% CI: $[0,2442; 0,5007], n = 210, p_{\text{adj}} = 1,47 \times 10^{-8}$), trong khi $\rho(\text{osm\_lanes}) = \mathbf{-0,0460}$ (95% CI: $[-0,1749; 0,0812], n = 199, p_{\text{adj}} = 0,545$) — khoảng tin cậy chứa số 0, cho thấy tại Zurich số làn không có quan hệ đơn điệu với lưu lượng.
2. **Ảnh hưởng của Đường một chiều (`osm_oneway_implied`):**
   - Khi kiểm soát đúng `flow_scope == "whole_road"`, trong cùng một cấp đường, **đường hai chiều (`osm_oneway_implied == False`) luôn có lưu lượng trung vị cao gấp $1,5$ đến $2,3$ lần đường một chiều (`True`)**:
     - `primary`: Đường 2 chiều đạt **$12.502$ xe/ngày** ($n = 2.419$) so với đường 1 chiều **$8.481$ xe/ngày** ($n = 198$).
     - `secondary`: Đường 2 chiều đạt **$8.400$ xe/ngày** ($n = 2.081$) so với đường 1 chiều **$3.628$ xe/ngày** ($n = 221$).
     - `tertiary`: Đường 2 chiều đạt **$4.687$ xe/ngày** ($n = 2.388$) so với đường 1 chiều **$2.371$ xe/ngày** ($n = 399$).
     - `residential`: Đường 2 chiều đạt **$1.335$ xe/ngày** ($n = 2.752$) so với đường 1 chiều **$1.011$ xe/ngày** ($n = 752$).

$\Rightarrow$ **Kết luận cho Team 6:** Cả 3 biến `osm_lanes`, `osm_maxspeed` và `osm_oneway_implied` đều mang thông tin dự báo bổ sung có ý nghĩa thống kê ngay cả bên trong từng cấp đường ($\rho \approx 0,11\text{--}0,26$), đáng đưa vào mô hình bên cạnh `osm_type` và `flow_scope`.

---

### 6. Giới hạn của Dữ liệu và Phân tích (Limitations)

1. **Dữ liệu khuyết không ngẫu nhiên (Missing Not At Random — MNAR) ở `osm_lanes` và `osm_maxspeed`:**
   - Trong tập `AADT` ($N = 20.687$), tỷ lệ thiếu `osm_lanes` là **$34,0\%$** ($7.024$ vị trí) và thiếu `osm_maxspeed` là **$18,0\%$** ($3.719$ vị trí).
   - Sự khuyết dữ liệu này tập trung cực mạnh ở các cấp đường nhỏ: **`residential` thiếu tới $66,3\%$ `osm_lanes`** ($3.166 / 4.775$ vị trí, chiếm $45,1\%$ toàn bộ số vị trí thiếu làn của tập dữ liệu) và **`unclassified` thiếu $75,4\%$**, trong khi `motorway` chỉ thiếu **$1,2\%$**, `trunk` thiếu **$7,5\%$** và `primary` thiếu **$14,9\%$**.
   - *Hệ quả:* Các kiểm định tương quan với `osm_lanes` (khi bỏ dòng thiếu) thực chất đang đại diện nhiều hơn cho các đường trục chính. Khi xây dựng mô hình, Team 6 tuyệt đối không điền khuyết bằng trung vị toàn cục mà phải điền theo từng nhóm `osm_type` kết hợp biến cờ `is_missing`.
2. **Độ lệch thời gian của thuộc tính OpenStreetMap (`osm_download_date`):**
   - Toàn bộ thuộc tính `osm_type`, `osm_lanes`, `osm_maxspeed`, `osm_oneway_implied` phản ánh trạng thái mạng lưới đường tại thời điểm tải bản đồ OSM (năm 2025/2026), không phản ánh lịch sử thay đổi hạ tầng (ví dụ: thu hẹp làn xe cơ giới hoặc hạ tốc độ giới hạn từ 50 xuống 30 km/h) trong suốt giai đoạn 2015–2024.
3. **Sự không đồng nhất về công nghệ đo và vị trí đặt trạm:**
   - Ngay cả sau khi đã chuẩn hóa cơ cấu 4 cấp đường chính và kiểm soát `flow_scope`, vẫn còn $45,6\%$ phương sai giữa các thành phố chưa được giải thích bởi cấp đường (ví dụ: đặc thù đặt cảm biến SCATS tại giao lộ của Dublin hay mật độ đô thị nén tại Vienna và Barcelona).

