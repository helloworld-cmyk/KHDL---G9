# Báo Cáo Đóng Góp Chuyên Môn — Phân Tích Thời Gian, Dữ Liệu Bối Cảnh & Bài Toán F11

- **Phiên bản dữ liệu giao thông (`data_version`)**: `6c4f0875dc6d` (`harmonized_traffic_data/traffic_clean.parquet`)
- **Phiên bản bản chụp dữ liệu ngoài (`snapshot_date`)**: `2026-11-25` (riêng `air_quality_stations.parquet` có fingerprint bản chụp `96c74e3033e4`)
- **Phạm vi đóng góp theo cấu trúc báo cáo (Mục 12 kế hoạch)**:
  1. **Chương Phân tích**: Phân tích biến động lưu lượng giao thông theo thời gian (2015–2025) và tự động hóa bước `temporal`.
  2. **Chương Bối cảnh thành phố**: Thu thập, chuẩn hóa dữ liệu bối cảnh (D4, D1b, D5, D6), xây dựng chỉ số lưu lượng cho F10 và thực hiện bài toán F11 (*Lưu lượng giao thông và chất lượng không khí NO2 ven đường*).

---

## Phần I. Phân Tích Biến Động Lưu Lượng Theo Thời Gian (2015–2025)

### 1. Kiểm toán dữ liệu và sàng lọc 35 thành phố
Từ `344.193` dòng quan sát trong bảng Lớp 2 (`traffic_clean.parquet`, 35 thành phố châu Âu, 2015–2025), quy trình kiểm toán tách riêng **`210.172` dòng lưu lượng tổng** (loại các chỉ tiêu phụ trợ xe tải `TR_*` và xe hai bánh `2W_*`) và áp dụng bốn điều kiện lọc chuỗi thời gian cấp trạm `(city, location_id, direction, metric_type)`:

1. Chỉ giữ giá trị quan trắc đạt chuẩn (`ml_label_ok == True`), loại toàn bộ số liệu mô hình (`modelled` tại Amsterdam, Marseille), số liệu do nhà cung cấp ngoại suy (`provider_estimated` tại 6 thành phố Anh) và các bản sao trùng lặp / hướng thành phần khi đã có tổng hai chiều (`same_value_copies` tại Montpellier, Madrid, Toulouse, Stockholm).
2. Độ phủ thời gian tối thiểu `9` tháng/năm (`months_covered.isna() | months_covered >= 9`).
3. Chỉ giữ mã trạm gốc từ cơ quan quản lý (`location_id_kind == 'source_id'`).
4. Loại các chuỗi dính cờ gây đứt gãy so sánh qua năm: `not_for_trend` (Copenhagen), `id_not_stable_across_years` (Geneva), `station_moved` (tọa độ dịch chuyển > 18 m giữa các năm), `partial_year_jan_nov` (Milan 2024).

Kết quả sàng lọc thu được **`124.870` dòng hợp lệ** và phân loại 35 thành phố thành hai nhóm rõ rệt *(xem Hình 01: `outputs/temporal/figures/01_city_year_coverage_heatmap.png`)*:
- **22 thành phố đủ điều kiện phân tích thời gian** (có chuỗi trạm $\ge 5$ năm), trong đó **10 thành phố nòng cốt (Tier 1)** có mạng lưới trạm cố định liên tục qua giai đoạn trước, trong và sau COVID-19 (`Zurich`, `Vienna`, `Hamburg`, `Oslo`, `London`, `Stockholm`, `Bordeaux`, `Montpellier`, `Luxembourg`, `Rennes`) và **12 thành phố bổ trợ (Tier 2)** (`Helsinki`, `Malmo`, `Barcelona`, `Valencia`, `Brno`, `Graz`, `Innsbruck`, `Linz`, `Salzburg`, `Basel`, `Bern`, `Lausanne` — gồm cả nhóm thành phố có chuỗi trung bình hoặc chỉ tiêu proxy).
- **13 thành phố bị loại khỏi phân tích xu hướng dài hạn**: 4 thành phố chỉ có 1 năm hợp lệ (`Paris`, `Dublin`, `Grenoble`, `Milan` còn năm 2023), 5 thành phố có cửa sổ < 5 năm hoặc mã trạm không liên tục (`Madrid`, `Berlin`, `Lisbon`, `Lyon`, `Toulouse`), và 4 thành phố có dữ liệu mô hình hoặc cờ cấm xu hướng (`Amsterdam`, `Marseille`, `Copenhagen`, `Geneva`).

### 2. Tập trạm cố định (Balanced Panel) và độ nhạy mẫu
Việc tính trung vị toàn mạng theo từng năm (**Unbalanced Panel**) dễ bị bóp méo nghiêm trọng mỗi khi thành phố mở rộng hoặc thay thế trạm đo *(Hình 02: `outputs/temporal/figures/02_balanced_vs_unbalanced_sensitivity.png`)*:
- Tại **Luxembourg (`AADT`, `whole_road`)**, việc mở rộng thêm ~70 trạm vùng đô thị mở rộng (FUA) từ năm 2021 và sự kiện ngừng nhóm máy đếm `PC` năm 2025 (cờ `network_change`) làm trung vị toàn mạng thay đổi giả tạo, gây độ lệch giữa Balanced Panel (`n = 58` trạm cố định 2019–2022) và Unbalanced Panel lên tới **35,8%**.
- Tại **London (`AADT`, `both_on_oneway_way`)**, cơ cấu các trạm đo thực thay đổi mạnh giữa trục chính và đường nhánh qua các năm khiến trung vị Unbalanced Panel lệch tối đa **283,1%** so với tập trạm cố định (`n = 226`).

Do đó, toàn bộ kết luận biến động qua năm trong nghiên cứu đều thực hiện trên **tập trạm cố định (`Balanced Panel`)**, chuẩn hóa theo chỉ số năm gốc **`2019 = 100`** hoặc tốc độ thay đổi theo cặp cùng trạm.

### 3. Xu hướng dài hạn (2015–2025) và đối chiếu `AADT` vs `AAWT`
Kiểm định phi tham số **Mann–Kendall** và ước lượng độ dốc **Theil–Sen** trên các chuỗi trạm có tối thiểu `8` năm quan trắc (hiệu chỉnh đa kiểm định Holm–Bonferroni) cho thấy bức tranh phân hóa rõ giữa hai nhóm đô thị *(Hình 03 và Hình 04 trong `outputs/temporal/figures/`)*:

| Thành phố | Chỉ tiêu | Phạm vi đếm (`flow_scope`) | Cửa sổ năm | Số chuỗi ($n$) | Kendall $\tau$ trung vị | Độ dốc Theil–Sen (`%/năm`) | Trạm giảm có ý nghĩa ($p < 0,05$) | $p_{\text{adj}}$ (Holm) |
|---|---|---|---|---:|---:|---:|---:|---|
| **Helsinki** | `AADT_weekday_proxy` | `both_on_oneway_way` | 2015–2024 | 55 | $-0,467$ | **$-2,09\%$** | 49,1% | $5,4 \times 10^{-7}$ |
| **Hamburg** | `AADT` | `whole_road` | 2015–2025 | 303 | $-0,429$ | **$-1,86\%$** | 39,9% | $1,4 \times 10^{-31}$ |
| **Hamburg** | `AAWT` | `whole_road` | 2015–2025 | 303 | $-0,467$ | **$-2,09\%$** | 47,9% | $3,3 \times 10^{-35}$ |
| **London** | `AADT` | `both_on_oneway_way` | 2015–2025 | 179 | $-0,278$ | **$-0,95\%$** | 18,4% | $3,0 \times 10^{-19}$ |
| **Stockholm** | `AAWT_as_AADT` | `whole_road` | 2015–2025 | 475 | $-0,297$ | **$-0,87\%$** | 30,3% | $1,2 \times 10^{-16}$ |
| **Malmo** | `AADT_weekday_proxy` | `whole_road` | 2015–2025 | 87 | $-0,357$ | **$-0,85\%$** | 28,7% | $3,5 \times 10^{-4}$ |
| **Zurich** | `AADT` | `one_direction` | 2015–2025 | 168 | $-0,346$ | **$-0,79\%$** | 36,3% | $2,6 \times 10^{-9}$ |
| **Zurich** | `AAWT` | `one_direction` | 2015–2025 | 168 | $-0,382$ | **$-1,06\%$** | 42,3% | $2,1 \times 10^{-12}$ |
| **Vienna** | `AADT` | `whole_road` | 2016–2025 | 67 | $-0,289$ | **$-0,76\%$** | 19,4% | $1,8 \times 10^{-7}$ |
| **Vienna** | `AAWT` | `whole_road` | 2016–2025 | 67 | $-0,333$ | **$-0,94\%$** | 29,9% | $2,0 \times 10^{-9}$ |
| **Rennes** | `AADT` | `both_on_oneway_way` | 2015–2025 | 72 | $-0,236$ | **$-0,68\%$** | 29,2% | $1,0 \times 10^{-3}$ |
| **Montpellier** | `AADT` | `whole_road` | 2015–2025 | 111 | $+0,071$ | $+0,12\%$ | 12,6% | $0,573$ (không rõ) |
| **Oslo** | `AADT` | `whole_road` | 2017–2025 | 292 | $+0,200$ | **$+0,36\%$** | 11,6% *(tăng 27,7%)* | $1,3 \times 10^{-4}$ |
| **Luxembourg** | `AADT` | `whole_road` | 2016–2025 | 60 | $+0,278$ | **$+0,84\%$** | 5,0% *(tăng 23,3%)* | $4,6 \times 10^{-6}$ |

*Nguồn: `outputs/temporal/temporal_summary.json` (`data_version = 6c4f0875dc6d`).*

**Phát hiện từ đối chiếu cặp ghép `AADT` vs `AAWT` trên cùng tập trạm *(Hình 05)*:**
- **Ngắn hạn năm đại dịch 2020:** Ở 4/5 thành phố có đủ cả hai chỉ tiêu (`Zurich`, `Vienna`, `Hamburg`, `Montpellier`), `AADT` (trung bình 7 ngày) giảm sâu hơn có ý nghĩa thống kê so với `AAWT` (ngày làm việc) theo kiểm định Wilcoxon cặp ghép (ví dụ Montpellier: `-16,43%` vs `-14,32%`, $p_{\text{adj}} = 7,7 \times 10^{-14}$; Zurich: `-7,08%` vs `-6,20%`, $p_{\text{adj}} = 4,0 \times 10^{-18}$; Hamburg: `-13,74%` vs `-12,95%`, $p_{\text{adj}} = 6,8 \times 10^{-32}$). Giao thông cuối tuần và giải trí bị cắt giảm mạnh hơn đi làm thiết yếu trong giai đoạn phong tỏa.
- **Dài hạn 2015–2025 & hậu dịch:** Ngược lại với cú sốc 2020, tốc độ giảm dài hạn của `AAWT` lại **nhanh hơn** `AADT` tại **Zurich** (`-1,06%/năm` vs `-0,79%/năm`), **Vienna** (`-0,94%/năm` vs `-0,76%/năm`) và **Hamburg** (`-2,09%/năm` vs `-1,86%/năm`), kéo tỷ số `AAWT / AADT` năm 2025 xuống thấp hơn năm 2019 (ví dụ Vienna: `1,106` $\to$ `1,091`; Zurich: `1,062` $\to$ `1,049`). Xu hướng này phản ánh nhu cầu đi lại cuối tuần phục hồi nhanh, trong khi lưu lượng đi làm ngày thường giảm mang tính cấu trúc dưới tác động của làm việc kết hợp (hybrid work) và chính sách hạn chế xe cá nhân giờ cao điểm.

### 4. Những năm biến động lớn, cú sốc COVID-19 và 3 chế độ phục hồi
Ma trận tốc độ thay đổi hàng năm (`YoY %`, *Hình 06 & Hình 07*) xác nhận **năm 2020** là cú sốc âm mạnh nhất trên toàn bộ châu Âu, tiếp theo là nhịp hồi phục 2021–2022 và phân hóa thành **ba chế độ phục hồi** tính đến năm mới nhất (2024/2025 so với gốc `2019 = 100`):

1. **Mức sụt giảm năm 2020 gắn liền với cường độ giãn cách:** Các thành phố phong tỏa chặt giảm sâu từ `-10,5%` đến `-22,4%` (`Barcelona -22,37%`, `Valencia -20,20%`, `Rennes -20,08%`, `Birmingham -18,61%`, `Montpellier -16,43%`, `Hamburg -13,74%`, `London -11,85%`, `Luxembourg -11,68%`, `Vienna -10,45%`), trong khi hai thủ đô Bắc Âu hạn chế mềm là `Stockholm` (`-4,50%`) và `Oslo` (`-4,70%`) chỉ giảm nhẹ.
2. **Ba quỹ đạo phục hồi hậu dịch (so với 2019):**
   - *Phục hồi hoàn toàn / Vượt mức trước dịch ($\ge -1,5\%$)*: `Oslo` (`+4,23%`), `Luxembourg` (`+1,58%`), `Montpellier` (`-0,46%`).
   - *Giảm vừa phải ($-1,5\%$ đến $-6\%$)*: `Barcelona` (`-2,55%`), `Birmingham` (`-2,67%`), `Vienna` (`-4,13%`), `Stockholm` (`-4,76%`), `London` (`-5,23%`), `Zurich` (`-5,49%`).
   - *Giảm cấu trúc sâu ($< -6\%$)*: `Malmo` (`-6,09%`), `Valencia` (`-6,28%` năm 2022), `Bordeaux` (`-8,49%`), `Rennes` (`-8,84%`), `Helsinki` (`-10,51%` năm 2024), `Hamburg` (`-13,75%`).
3. **Bóc tách hiện tượng kỹ thuật (*Hình 08*):** Tại **Brno** (`n = 587` đoạn đường), chênh lệch trung vị `2019 → 2020` bằng đúng **`0,00%`** do cơ quan công bố làm tròn theo bội số `1.000 xe/ngày` và giữ nguyên giá trị giữa các kỳ điều tra (`step-wise`); do vậy Brno không được gộp vào phân tích độ lớn cú sốc COVID-19.

### 5. Đóng góp tự động hóa (`assets/temporal.py`) và giới hạn
Toàn bộ logic sàng lọc và phân tích từ 4 notebook đã được đóng gói thành module dòng lệnh `python -m assets.temporal` với tham số `--input` / `--output`, tự tính `data_version`, không giả định năm cuối là 2025, trả mã thoát chuẩn `0 / 10 / 1`, và tái lập khớp **100%** kết quả bàn giao (kiểm chứng bởi `assets/tests/test_temporal.py`, 5/5 test đạt).

**Giới hạn phương pháp:** Chuỗi trạm tối đa `8–11` năm nên kiểm định Mann–Kendall nhạy với cú sốc 2020–2021 và tự tương quan bậc 1 (nên luôn đọc kèm độ dốc Theil–Sen); không suy diễn mùa vụ do dữ liệu ở cấp năm; các thuộc tính OSM (`osm_type`, `osm_lanes`) là thuộc tính tĩnh tại ngày tải nên không dùng làm biến thay đổi theo năm; các mô tả xu hướng phản ánh biến động quan sát được, không kết luận nhân quả.

---

## Phần II. Dữ Liệu Bối Cảnh Thành Phố & Bài Toán F11 (Lưu Lượng – NO2 Ven Đường)

### 1. Bảng mã vùng và dữ liệu bối cảnh thành phố × năm (`city_year_context.csv`)
Để kết nối số liệu giao thông của 35 thành phố với các bộ dữ liệu kinh tế – xã hội và môi trường cấp châu Âu/Anh, toàn bộ 35 thành phố được lập bảng ánh xạ chuẩn hóa trong `assets/city_region_codes.csv` theo hệ **NUTS 2021** (`nuts2`, `nuts3`) và mã hành chính Anh (`uk_lad`, `uk_itl3`):
- Riêng **London**, `2.884` điểm đếm phủ toàn vùng Greater London nên được thống nhất giữ mã `E12000007` / `TLI` và ghi nhận mức địa lý thực (`*_scope`) là `city` trong `contracts/CHANGELOG.md`.

Hệ thống thu thập ngoại tuyến (`context_crawl`) được bổ sung đầy đủ các nguồn dữ liệu chính thức cho **D4, D1b, D5, D6** (chụp bản ngày `2026-11-25`, chạy `build` không cần mạng và gắn `data_version = 6c4f0875dc6d` khớp `traffic_clean.parquet`):

| Mã | Chỉ tiêu | Nguồn chính thức | Mức địa lý (`*_scope`) | Quy tắc chuẩn hóa & Kiểm định chất lượng | Độ phủ thực tế trên 385 dòng (`35 TP × 2015–2025`) |
|---|---|---|---|---|---|
| **D4** | Số xe con (`cars_stock`, `cars_per_1000`) | Eurostat (`tran_r_vehst`, `road_eqs_carhab`), UK DfT (`VEH0105` Q4) | `nuts2` (217), `country` (88), `uk_lad` (55), `city` (11) | Giữ một `scope` cố định cho mỗi thành phố qua mọi năm; `macro.py` **chỉ suy diễn** `cars_per_1000` từ `cars_stock / population` khi `vehicles_scope == pop_scope` để tránh chia chéo ranh giới (triệt tiêu lỗi `>1.000 xe/1000 dân`). | `362/385` dòng (`35` TP), giá trị trong `[269,49; 682,00]` xe/1.000 dân |
| **D1b** | Dân số (`population`) | Eurostat (`demo_r_pjanaggr3`), UK ONS (`NM_2002_1`) | Thống nhất `nuts3` (29 TP ngoài UK = 319), `uk_lad` (55), `city` (11) | Loại bỏ `urb_cpop1` do trộn ranh giới "greater city" (`...001C/002C`) và đứt chuỗi năm 2024; dùng thống nhất `NUTS3` (ưu tiên mã NUTS 2024 `NL32B`, `PT1A0`), hết hoàn toàn gãy chuỗi ở Barcelona, Madrid. | `385/385` dòng (`35` TP, 2015–2025 đủ 100%) |
| **D5** | GDP thực (`gdp_meur`, `gdp_per_capita_real`) | Eurostat (`nama_10r_3gdp`), UK ONS (`ITL GDP`) | `nuts3` (326), `city` (10) | Quy đổi tỷ giá năm (`fx_per_eur`) và giảm phát theo HICP/CPI về **EUR giá cố định năm 2015**; giữ trống năm 2025 do độ trễ công bố 1–2 năm (không ngoại suy). | `336/385` dòng (`35` TP, đến 2023/2024) |
| **D6** | Chất lượng không khí (`no2_mean_ugm3`, `pm25_mean_ugm3`) | EEA Air Quality (`E1a` ưu tiên, `E2a` UTD), DEFRA UK-AIR (`ENV02` + SOS) | Cấp trạm (`traffic` & `urban_background`) $\to$ trung bình TP | Chỉ lấy trạm có tỷ lệ thu thập hợp lệ năm $\ge 75\%$ và tọa độ EPSG:4326. `Milan` không có trạm khớp của EEA nên D6 phủ `34/35` TP (`2.588` dòng cấp trạm-năm, `280` trạm duy nhất). | `368/385` dòng (`34` TP, 2015–2025) |

**Kết quả kiểm cổng G1 (`outputs/context/do_phu.csv`):** Trên tập các thành phố có chuỗi lưu lượng nhiều năm (`25` TP từ `chi_so_thanh_pho_nam.csv`), cả **D3, D4, D1b, D5** đều đạt **`25/25` thành phố** có ít nhất 5 năm số liệu trong `2015–2024` (ngưỡng G1 $\ge 20$), và **D6** đạt **`34/35` thành phố** $\to$ toàn bộ 5 nguồn bối cảnh đều kết luận **`dat`**.

**Chỉ số lưu lượng thành phố × năm cho F10 (`assets/city_traffic_index.py`):** Ước lượng hiệu ứng cố định hai chiều $\ln(\text{value}_{st}) = \alpha_s + \gamma_{ct} + \varepsilon_{st}$ trên thành phần liên thông lớn nhất của từng thành phố (lọc theo chuẩn Team 3 và loại các quan sát `khong_nen_dung` của F5), xuất ra `outputs/drivers/chi_so_thanh_pho_nam.csv` gồm **`239` dòng trên `25` thành phố** để làm biến phụ thuộc cho toàn bộ phần phân tích F10.

---

### 2. Bài toán F11 — Lưu lượng giao thông và NO2 ven đường

Toàn bộ thiết kế ước lượng và luật kết luận của F11 được khóa trước tại `outputs/air_quality/PREREG_F11.md` trước khi tải dữ liệu D6, và thực thi tự động bằng `python -m assets.air_quality_f11`.

#### 2.1. Ghép cặp trạm đo khí – máy đếm lưu lượng
- Chiếu tọa độ trạm đo khí loại **`traffic`** (sát đường) và máy đếm đạt chuẩn Team 3 (đã loại dòng F5 `khong_nen_dung`) sang hệ tọa độ mét **EPSG:3035**.
- Ghép mỗi trạm đo khí với **một chuỗi máy đếm chính duy nhất** nằm trong bán kính $\le 200\text{ m}$ cùng thành phố và có năm quan sát trùng nhau (ưu tiên gần nhất, nếu đồng khoảng cách thì ưu tiên nhiều năm trùng nhất để không nhân đôi quan sát NO2).
- **Kết quả ghép (`outputs/air_quality/cap_tram.csv`, *Hình 01*):** Thu được **`62` cặp trạm** thuộc **`21` thành phố** (khoảng cách từ `6,2 m` đến `192,6 m`, trung vị **`83,0 m`**; `NO2` trung bình các cặp dao động `13,1–70,7 µg/m³`, trung vị `29,0 µg/m³`; lưu lượng trung vị `11.681 xe/ngày`). Trong đó, **`33` cặp** thuộc **`13` thành phố** có $\ge 2$ năm quan sát ngoài giai đoạn COVID-19 (`2020–2021`).

#### 2.2. Mô hình hồi quy và kết quả (`ket_qua_f11.csv` & `hieu_ung_nam_f11.csv`)
Mô hình chính ước lượng độ co giãn $\beta$ của NO2 ven đường theo lưu lượng:

$$\ln(\text{NO2}_{pt}) = \alpha_p + \lambda_{c(p), t} + \beta \cdot \ln(\text{AADT}_{pt}) + \varepsilon_{pt}$$

với $\alpha_p$ là hiệu ứng cố định cặp trạm, $\lambda_{c(p), t}$ là hiệu ứng cố định thành phố $\times$ năm, ước lượng chính bỏ năm `2020–2021` và tính sai số chuẩn gom cụm CR1 theo `pair_id`. Kết quả chi tiết *(Hình 02)*:

| Mô hình / Kiểm tra độ nhạy | Vai trò | Loại trạm khí | Hiệu ứng cố định | Số cặp hiệu lực (quan sát / TP) | $\hat{\beta}$ (`SE_cluster`) | Khoảng tin cậy 95% | $p$-value | Kết luận (`danh_gia.csv`) |
|---|---|---|---|---:|---:|---:|---:|---|
| **`chinh_bo_2020_2021`** | **Chính** | `traffic` | `pair_id` + `city_year` | **27** (98 / 8 TP) | $+0,1398$ (`0,0678`) | $[+0,0005;\; +0,2792]$ | $0,0493$ | **`chi_mo_ta`** (< ngưỡng 30 cặp hiệu lực) |
| **`do_nhay_giu_2020_2021`** | Độ nhạy | `traffic` | `pair_id` + `city_year` | 30 (124 / 8 TP) | $+0,1779$ (`0,0754`) | $[+0,0236;\; +0,3322]$ | $0,0253$ | `do_nhay_cung_chieu` *(chỉ tham khảo)* |
| **`hieu_ung_nam_chung_bo_2020_2021`** | Bổ sung | `traffic` | `pair_id` + `year` chung | 33 (139 / 13 TP) | **$+0,2928$** (`0,0825`) | $[+0,1247;\; +0,4609]$ | $0,0012$ | `bo_sung_cung_chieu` (hiệu ứng năm **$-5,90\%/\text{năm}$**) |
| **`do_nhay_them_nen_do_thi`** | Độ nhạy | `traffic` + `urban_background` | `pair_id` + `city_year` | 38 (152 / 8 TP) | $-0,0121$ (`0,0537`) | $[-0,1209;\; +0,0968]$ | $0,8237$ | `do_nhay_khong_du_chac` |
| **`phu_pm25_bo_2020_2021`** | Phụ (`PM2.5`) | `traffic` | `pair_id` + `city_year` | 9 (29 / 3 TP) | $+0,3452$ (`0,1327`) | $[+0,0391;\; +0,6513]$ | $0,0316$ | `phu_chi_mo_ta` |

*Nguồn: `outputs/air_quality/ket_qua_f11.csv` (`data_version = 6c4f0875dc6d`).*

**Diễn giải kết quả:**
1. **Đếm theo cặp hiệu lực (Sửa đổi 1/12 của `PREREG_F11.md`):** Theo chữ gốc mục 4 có `33` cặp đủ $\ge 2$ năm ngoài COVID-19, nhưng khi kiểm soát đầy đủ hiệu ứng cố định `thành phố × năm` ($\lambda_{c(p),t}$), 5 thành phố chỉ có `1` cặp đơn lẻ (`Barcelona`, `Birmingham`, `Helsinki`, `Oslo`, `Rennes`) và 1 ô năm đơn lẻ ở `Malmo` bị hấp thụ hoàn toàn (không đóng góp vào $\beta$), nên chỉ còn **`27` cặp hiệu lực** (dưới ngưỡng tối thiểu **`30` cặp**). Áp dụng cách đếm theo cặp hiệu lực trong `Sửa đổi 1/12`, kết luận chính giữ là **`chi_mo_ta`** (không khẳng định suy diễn từ mô hình chính). Ở mức tham khảo, $\hat{\beta} = +0,1398$ có **`p = 0,049` và cận dưới `CI 95% = 0,0005`** (`0,00046`), rất sát ngưỡng `0` nên kết luận vẫn mong manh ngay cả theo cách đếm 33 cặp.
2. **Độ nhạy gộp trạm nền đô thị vs trạm sát đường:** Khi gộp thêm các trạm nền đô thị (`urban_background`) nằm gần máy đếm, hệ số co giãn triệt tiêu về `0` ($\hat{\beta} = -0,012$, $p = 0,824$). Kết quả này **gợi ý** mối liên hệ dương chủ yếu xuất hiện tại các trạm ven đường (`traffic`), đồng thời lưu ý phép gộp `urban_background` là kiểm tra độ nhạy thực hiện trên một tập mẫu khác.
3. **Mô hình bổ sung về xu hướng năm chung khi giữ nguyên lưu lượng *(Hình 03, `hieu_ung_nam_f11.csv`)*:** Đây là mô hình bổ sung (`pair_id + year`), không phải mô hình kiểm định của luật mục 5. Trên `33` cặp (`139` quan sát ở `13` TP), hệ số tham khảo đạt $\hat{\beta} = +0,2928$ và nồng độ NO2 ven đường giảm đều đặn **`-5,90%/năm`** khi giữ nguyên AADT: từ **`+23,2%`** năm 2015 (so với gốc `2019 = 0%`) xuống **`-13,3%`** (2022), **`-19,6%`** (2023), **`-27,4%`** (2024) và **`-32,5%`** (2025). Điều này phù hợp với xu hướng trẻ hóa đội xe, chuẩn khí thải Euro và điện hóa phương tiện tại châu Âu.

#### 2.3. Giới hạn bắt buộc của dữ liệu bối cảnh và bài toán F11
1. **Cỡ mẫu hiệu lực của F11:** Sau khi loại 2020–2021 và khử các ô đơn lẻ của hiệu ứng `thành phố × năm`, mô hình chính chỉ còn `27` cặp hiệu lực (< `30` cặp theo PREREG) nên kết luận chính dừng ở mức mô tả.
2. **Sai số ghép không gian (`<= 200 m`):** Trạm đo khí và máy đếm không đặt trùng một điểm nên một số cặp có thể nằm trên hai nhánh đường khác nhau hoặc khác bên vỉa hè.
3. **Yếu tố nhiễu chưa quan sát:** Nồng độ NO2 ven đường còn phụ thuộc mạnh vào hướng gió, hình học hẻm phố, nền ô nhiễm khu vực và tỷ trọng xe diesel/xe buýt địa phương.
4. **Độ trễ và cấp hành chính của dữ liệu bối cảnh:** Số xe (`NUTS2`) và GDP (`NUTS3`) rộng hơn ranh giới thành phố, tính theo nơi đăng ký phương tiện thay vì nơi lưu hành, và GDP vùng có độ trễ công bố khoảng `1–2` năm.
5. **Không suy diễn nhân quả:** Cả F11 lẫn dữ liệu bối cảnh chỉ đo lường liên hệ thống kê quan sát được, không kết luận quan hệ nhân quả trực tiếp.
