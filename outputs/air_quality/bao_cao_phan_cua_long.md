# Báo cáo Nghiên cứu và Triển khai: Phân tích Chuỗi thời gian Lưu lượng Giao thông, Xây dựng Bối cảnh Đô thị và Đánh giá Tác động lên Chất lượng Không khí (35 Thành phố Châu Âu, 2015–2025)

**Phạm vi:** Phần đóng góp của Long (Chặng 1 – Chặng 5, Nhóm 9 — IT4142 Khoa học dữ liệu)  
**Phiên bản dữ liệu tham chiếu:** `data_version = 6c4f0875dc6d` (ngày chụp `2026-11-25`)

---

## Tóm tắt

Báo cáo này trình bày toàn bộ quy trình xử lý dữ liệu, thiết kế thực nghiệm và kết quả phân tích cho ba hợp phần cốt lõi thuộc hệ thống phân tích và tự cập nhật dữ liệu lưu lượng giao thông năm (`AADT`) tại 35 thành phố châu Âu giai đoạn `2015–2025`: **(i) Phân tích biến động chuỗi thời gian (`temporal`)**, **(ii) Thu thập, chuẩn hóa và kiểm định bối cảnh kinh tế – xã hội – môi trường (`context`)**, và **(iii) Đánh giá thực nghiệm mối liên hệ giữa lưu lượng giao thông và nồng độ chất ô nhiễm không khí tại các cặp trạm đồng vị (`F11`)**.

Trên tập dữ liệu đầu vào `harmonized_traffic_data/traffic_clean.parquet` gồm `344.193` dòng quan trắc tại `35` thành phố (`16` quốc gia), quy trình kiểm định chất lượng và lọc sai lệch cấu trúc mạng lưới giữ lại `124.870` dòng chuỗi trạm hợp lệ (`valid_candidate` trong `outputs/temporal/temporal_panel.parquet`). Việc đối chiếu giữa bảng cân đối (`Balanced Panel`) và không cân đối (`Unbalanced Panel`) cho thấy sai lệch thành phần trạm có thể làm biến dạng chỉ số tổng hợp tới `84,4%` (cụm COVID Core) hoặc `89,6%` (Strict Full) tại `London` nếu không cố định tập trạm gốc. Kiểm định xu hướng phi tham số Mann–Kendall kết hợp độ dốc Theil–Sen (hiệu chỉnh đa kiểm định Holm–Bonferroni) ghi nhận xu hướng giảm dài hạn có ý nghĩa thống kê tại nhiều đô thị như `Helsinki` (`-2,09%/năm`, $p_{\text{adj}} = 5,4 \times 10^{-7}$), `Hamburg` (`-1,86%/năm`, $p_{\text{adj}} = 1,4 \times 10^{-31}$) và `London` (`-0,95%/năm`, $p_{\text{adj}} = 3,0 \times 10^{-19}$), song song với các ngoại lệ tăng nhẹ tại `Luxembourg` (`+0,84%/năm`) và `Oslo` (`+0,36%/năm`). Năm `2020` ghi nhận cú sốc đồng bộ do đại dịch COVID-19 (giảm sâu nhất tại `Barcelona` `-22,37%`, `Valencia` `-20,20%`, `Rennes` `-20,08%`), đồng thời mức giảm ngày làm việc (`AAWT`) nhẹ hơn mức giảm trung bình cả tuần (`AADT`) ở `4/5` thành phố đối chứng có ý nghĩa thống kê.

Ở hợp phần dữ liệu bối cảnh, bảng hợp nhất `outputs/context/city_year_context.csv` (`385 × 30` dòng/cột, bao phủ `35` thành phố $\times$ `11` năm) đạt trọn vẹn ngưỡng phủ G1 cho toàn bộ các trường mục tiêu (`D3`, `D4`, `D1b`, `D5` đạt `25/25` thành phố đa năm; `D6` đạt `34/35` thành phố). Ở bài toán `F11`, từ `62` cặp trạm giao thông – không khí trong bán kính `<= 200 m` (hệ tọa độ `EPSG:3035`, trung vị khoảng cách `82,97 m`), mô hình hồi quy hai chiều cố định (`pair_id + city_year`) loại bỏ năm COVID `2020–2021` trên `27` cặp trạm hiệu lực (`98` quan trắc tại `8` thành phố, sau khi loại các đơn trị theo `Sửa đổi 2026-12-01` của `outputs/air_quality/PREREG_F11.md`) cho ước lượng hệ số co giãn $\hat{\beta} = +0,1398$ (`SE = 0,0678`, `CI 95% = [+0,0005; +0,2792]`, $p = 0,0493$, $R^2_{\text{within}} = 0,0406$). Do $p$ sát ngưỡng `0,05`, cận dưới `CI` rất gần `0` (`0,0005`) và số cặp hiệu lực nhỏ hơn ngưỡng `30` đã đăng ký trước, kết luận chính thức được giữ ở mức `chi_mo_ta` (chỉ mô tả mối tương quan cùng chiều thận trọng, không quy kết nhân quả). Toàn bộ mã nguồn được đóng gói tái lập với bộ kiểm thử đơn vị (`unit tests`) vượt qua 100% và đã được tích hợp hoàn chỉnh vào `pipeline`, `backend` và giao diện người dùng.

---

## 1. Đặt vấn đề và Mục tiêu nghiên cứu

Dữ liệu lưu lượng giao thông năm (`AADT` — lưu lượng trung bình ngày trong năm, và `AAWT` — lưu lượng trung bình ngày làm việc) thu thập từ các cơ quan đô thị châu Âu thường tồn tại ba thách thức lớn khiến việc tổng hợp trực tiếp dễ dẫn đến sai lệch phân tích:

1. **Thiên lệch chọn mẫu theo thời gian (*Panel Composition Bias*):** Danh sách trạm đo thay đổi liên tục qua các năm (lắp mới trạm ngoại ô, ngừng hoạt động trạm nội đô, dời vị trí hoặc đổi mã định danh). Nếu tính trung bình trực tiếp trên toàn bộ trạm sẵn có từng năm (*Unbalanced Panel*), biến động quan sát được có thể bắt nguồn từ sự thay đổi tập trạm thay vì thay đổi hành vi di chuyển thực tế.
2. **Thiếu chuẩn hóa chuỗi dài hạn và biến ngoại sinh:** Để giải thích nguyên nhân thay đổi lưu lượng cũng như phục vụ các bài toán phân nhóm động lực (`F10`) và dự báo quy hoạch, cần liên kết nhất quán chuỗi giao thông với các biến bối cảnh kinh tế – nhân khẩu – phương tiện – môi trường (`D1b`, `D4`, `D5`, `D6`) theo đúng cấp hành chính (`NUTS2`, `NUTS3`, `UK LAD`) và chuỗi `data_version` đồng nhất.
3. **Nhiễu đồng biến trong phân tích tác động môi trường (`F11`):** Khi đánh giá mối liên hệ giữa lưu lượng giao thông và nồng độ $\text{NO}_2$, phân tích gộp chéo nhiều thành phố dễ bị nhiễu bởi khí hậu, địa hình, quy định phát thải quốc gia và đặc thù vùng đô thị. Cần một thiết kế kinh tế lượng chặt chẽ kiểm soát đồng thời dị biệt không gian từng vị trí và cú sốc vĩ mô theo từng thành phố–năm.

Xuất phát từ các yêu cầu trên, nghiên cứu đặt ra bốn mục tiêu cụ thể:

- **Mục tiêu 1 (`temporal`):** Thiết lập bộ quy tắc kiểm toán chất lượng trạm, lượng hóa sai lệch *Balanced vs Unbalanced Panel*, tách bạch cú sốc kỹ thuật khỏi cú sốc thực tế (COVID-19), và kiểm định xu hướng dài hạn `2015–2025` cùng cấu trúc ngày làm việc/cuối tuần (`AAWT` vs `AADT`).
- **Mục tiêu 2 (`context` & `city_traffic_index`):** Xây dựng pipeline tự động thu thập, chuẩn hóa không gian và đồng bộ bảng bối cảnh cấp thành phố–năm (`city_year_context.csv`) và bảng chỉ số lưu lượng theo năm (`chi_so_thanh_pho_nam.csv`) đáp ứng cổng phủ dữ liệu G1 và chuẩn kiểm định `data_version`.
- **Mục tiêu 3 (`F11`):** Thực hiện nghiên cứu ghép cặp trạm giao thông – quan trắc không khí theo giao thức đăng ký trước (`PREREG_F11.md`), ước lượng hệ số co giãn lưu lượng lên $\text{NO}_2$ bằng mô hình hiệu ứng cố định hai chiều (`TWFE`) kèm phân tích độ nhạy và kiểm định tính bền vững.
- **Mục tiêu 4 (Tích hợp & Tái lập):** Đồng bộ hợp đồng dữ liệu (`contracts/`), tích hợp vào luồng tự động hóa (`pipeline`), `backend` và `frontend`, đồng thời đảm bảo khả năng tái lập từng byte hình ảnh và bảng kết quả trong môi trường khóa (`.venv`).

---

## 2. Dữ liệu và Phương pháp nghiên cứu

### 2.1. Tập dữ liệu đầu vào và quy trình kiểm toán chuỗi thời gian

Nguồn dữ liệu giao thông gốc là `harmonized_traffic_data/traffic_clean.parquet`, chứa `344.193` dòng quan trắc từ `35` thành phố tại `16` quốc gia châu Âu (`2015–2025`). Sau khi tách các dòng tách hạng xe tải/xe hai bánh (`TR_*`, `2W_*`), tập dữ liệu còn `210.172` dòng lưu lượng tổng chính. Trong mô-đun `assets/temporal.py` (`audit_and_filter`), từng dòng được phân loại theo thứ tự ưu tiên loại trừ (`audit_status`) như Bảng 1.

| Thứ tự / Trạng thái (`audit_status`) | Tiêu chí kỹ thuật | Số dòng | Thành phố tiêu biểu |
|---|---|---:|---|
| `1_exclude_modelled` | Dữ liệu mô hình hóa, không phải đo đếm trực tiếp | 20.183 | Amsterdam, Marseille |
| `2_exclude_provider_estimated_uk` | Số liệu ước lượng nội suy từ nhà cung cấp Anh | 21.792 | 6 thành phố Anh |
| `3_exclude_duplicate_or_component` | Bản sao trùng giá trị (`same_value_copies`) hoặc nhánh lẻ khi đã có tổng `Totalt` | 35.449 | Nhiều thành phố |
| `4_exclude_low_months_covered (<9)` | Số tháng bao phủ trong năm $< 9$ tháng | 4.068 | Nhiều thành phố |
| `6_exclude_flag_not_for_trend` | Cờ cảnh báo không dùng phân tích xu hướng | 482 | Copenhagen |
| `7_exclude_flag_id_not_stable` | Mã định danh trạm không ổn định qua các năm | 1.050 | Geneva |
| `8_exclude_flag_station_moved` | Tọa độ trạm dịch chuyển $> 18\text{ m}$ | 2.198 | Nhiều thành phố |
| `9_exclude_flag_partial_year` | Năm quan trắc không đủ chu kỳ (ví dụ T1–T11/2024) | 80 | Milan (2024) |
| **`valid_candidate`** | **Đạt toàn bộ tiêu chí chất lượng** | **124.870** | **Tạo thành `temporal_panel.parquet` (35 cột)** |

*Bảng 1: Phân rã trạng thái kiểm toán chất lượng từ `210.172` dòng lưu lượng tổng chính.*

Để ngăn chặn sai lệch thành phần trạm khi tính chỉ số theo năm (`base_year = 2019`), nghiên cứu áp dụng phương pháp **chuỗi xích trạm ghép cặp theo năm liền kề** kết hợp đối chiếu trên ba lát cắt chuẩn: **(i) Balanced COVID Core** (tập trạm có mặt đầy đủ `2019–2022`), **(ii) Balanced Strict Full** (tập trạm có mặt xuyên suốt toàn chuỗi), và **(iii) Unbalanced Panel**. Sai lệch cấu trúc được đo bằng chỉ tiêu $\max_t \frac{|\text{Unbalanced}_t - \text{Balanced}_t|}{\text{Balanced}_t}$. Phân tích xu hướng dài hạn áp dụng trên các chuỗi trạm có độ dài $\ge 8$ năm bằng kiểm định phi tham số **Mann–Kendall** và ước lượng độ dốc **Theil–Sen** (`%/năm`), sử dụng hiệu chỉnh **Holm–Bonferroni** (`p_adj`) để kiểm soát tỷ lệ sai lầm loại I trên toàn bộ `20` phép kiểm định. Khác biệt phản ứng năm `2020` giữa `AADT` và `AAWT` trên cùng tập trạm ghép đôi được kiểm định bằng **Wilcoxon signed-rank** kèm tương quan xếp hạng ghép cặp $r_{\text{rb}}$ và hiệu chỉnh Holm–Bonferroni.

Dữ liệu đầu ra chỉ số năm cho từng thành phố được chuẩn hóa qua `assets/city_traffic_index.py` thành tệp `outputs/drivers/chi_so_thanh_pho_nam.csv` (`239` dòng trên `25` thành phố, loại trừ nhóm thành phố không đủ điều kiện `khong_nen_dung`).

### 2.2. Pipeline dữ liệu bối cảnh đô thị (`context`)

Hệ thống thu thập và đồng bộ dữ liệu bối cảnh được tổ chức trong gói `context_crawl/` với bản đồ mã vùng chuẩn hóa tại `assets/city_region_codes.csv` (`35` thành phố theo phân cấp `NUTS 2021` gồm `nuts2`, `nuts3`, và phân cấp Anh `uk_lad`, `uk_itl3`). Một số điều chỉnh đặc thù vùng đô thị được ghi nhận minh bạch trong `contracts/CHANGELOG.md`, tiêu biểu là trường hợp `Greater London` (`E12000007` / `TLI`) được ánh xạ ở phạm vi `city`.

Quá trình tải dữ liệu từ Eurostat, ONS và các nguồn chính thống sử dụng hàm `download_file` giới hạn song song (`max_workers = 4`) nhằm tránh quá tải API, sau đó hợp nhất qua mô-đun `macro.py` và các nguồn môi trường thành tệp `outputs/context/city_year_context.csv` (`385` dòng = `35` thành phố $\times$ `2015–2025`, `30` cột). Các nguyên tắc xử lý cốt lõi bao gồm:
- **Dân số (`D1b`):** Khai thác bảng `demo_r_pjanaggr3` ở cấp `NUTS3` (ưu tiên mã mới `NL32B`, `PT1A0` cho `29` thành phố ngoài Anh) và cấp `uk_lad`/`city` cho `6` thành phố Anh và vùng đặc thù.
- **Mật độ xe con (`D4`):** Chỉ tính `cars_per_1000` khi phạm vi địa lý của số xe (`vehicles_scope`) và dân số (`pop_scope`) khớp nhau (`macro.py`), loại trừ khả năng chia lệch cấp vùng gây sai số tỷ lệ.
- **GDP thực tế (`D5`):** Chuyển đổi về đơn vị Euro cố định năm `2015` thông qua chỉ số giá tiêu dùng `HICP`/`CPI`.
- **Chất lượng không khí (`D6`):** Tổng hợp giá trị trung bình năm $\text{NO}_2$ (`no2_mean_ugm3`) cấp thành phố và đồng bộ bảng trạm chi tiết `air_quality_stations.parquet` (`2.588` dòng từ `280` trạm quan trắc, gồm `148` trạm `traffic` và `132` trạm `urban_background`, phiên bản `96c74e3033e4`).

Toàn bộ quy trình dựng dữ liệu được kiểm soát bằng đối số `--input harmonized_traffic_data/traffic_clean.parquet` nhằm gắn đúng dấu vân tay phiên bản dữ liệu `data_version = 6c4f0875dc6d`.

### 2.3. Thiết kế kinh tế lượng cho bài toán F11 (`PREREG_F11.md`)

Bài toán `F11` (`assets/air_quality_f11.py`) kiểm định giả thuyết về mối liên hệ cùng chiều giữa thay đổi lưu lượng giao thông và thay đổi nồng độ $\text{NO}_2$ đô thị theo đúng thiết kế đăng ký trước tại `outputs/air_quality/PREREG_F11.md`:

1. **Ghép cặp không gian:** Mỗi trạm quan trắc không khí được ghép 1–1 gần nhất với trạm đếm giao thông thuộc cùng thành phố trong bán kính $\le 200\text{ m}$ tính trên hệ quy chiếu mét `EPSG:3035`, sử dụng nhóm trạm giao thông tổng hợp phù hợp (`whole_road` hoặc `both_on_oneway_way`). Mẫu chính chỉ sử dụng trạm không khí loại `traffic` (ven đường); trạm `urban_background` (nền đô thị) chỉ dùng cho kiểm định độ nhạy mở rộng mẫu.
2. **Loại trừ nhiễu đại dịch và đơn trị (*Singleton Pruning*):** Mô hình chính loại bỏ hai năm `2020–2021` để tránh đồng biến bất thường từ phong tỏa COVID-19. Theo **Sửa đổi `2026-12-01`** của `PREREG_F11.md`, cách đếm cặp hiệu lực trong `fixest`/TWFE phản ánh đúng cấu trúc ước lượng thực tế: sau khi loại các quan trắc đơn trị (*singletons* không có biến thiên nội bộ trong ô `city_year`), số cặp dùng để nhận diện tham số thực tế là `27` cặp (thay vì `33` cặp thô có $\ge 2$ năm hợp lệ).
3. **Phương trình mô hình chính (`TWFE`):**
   $$\ln(\text{NO}_{2,it}) = \beta \cdot \ln(\text{AADT}_{it}) + \alpha_i + \gamma_{c(i),t} + \varepsilon_{it}$$
   trong đó $i$ là mã cặp trạm (`pair_id`), $t$ là năm, $\alpha_i$ là hiệu ứng cố định từng cặp trạm (khử toàn bộ đặc điểm bất biến như khoảng cách tới mép đường, độ hẹp hẻm phố, chiều cao tòa nhà), và $\gamma_{c(i),t}$ là hiệu ứng cố định thành phố $\times$ năm (`city_year`, khử toàn bộ thay đổi khí tượng năm, chính sách vùng phát thải thấp LEZ, đổi mới đội xe hoặc giá nhiên liệu chung của thành phố $c$ trong năm $t$). Sai số chuẩn được gom cụm theo `pair_id` (`HC1` / hiệu chỉnh bậc tự do cụm nhỏ).
4. **Hệ thống kịch bản độ nhạy và bổ sung:**
   - `do_nhay_giu_2020_2021`: Giữ lại các năm `2020–2021` trong cấu trúc `pair_id + city_year`.
   - `hieu_ung_nam_chung_bo_2020_2021`: Mô hình phụ dùng hiệu ứng cố định `pair_id + year` (cho phép ước lượng hiệu ứng xu hướng năm chung toàn châu Âu so với mốc `2019 = 0%`).
   - `do_nhay_them_nen_do_thi`: Mở rộng mẫu sang cả trạm `urban_background` để kiểm tra tính chất cục bộ của hiệu ứng.
   - `phu_pm25_bo_2020_2021`: Kiểm định phụ với biến phụ thuộc $\ln(\text{PM}_{2.5})$ trên nhóm cặp trạm có dữ liệu bụi mịn.

---

## 3. Kết quả thực nghiệm

### 3.1. Kiểm toán phủ dữ liệu và phân tầng 35 thành phố

Từ `124.870` dòng `valid_candidate` trong `outputs/temporal/temporal_panel.parquet`, bảng kiểm toán `outputs/temporal/city_temporal_audit_35_cities.csv` phân loại `35` thành phố thành 4 nhóm rõ rệt (minh họa tại `outputs/temporal/figures/01_city_year_coverage_heatmap.png`):

- **Tier 1 (`Core Long-Term`, `11` thành phố, $\ge 50$ chuỗi dài $\ge 8$ năm và $\ge 50$ chuỗi `2019–2022`):** `London` (684 chuỗi $\ge 5$ năm / 226 chuỗi COVID), `Brno` (589 / 587), `Stockholm` (542 / 461), `Oslo` (412 / 350), `Hamburg` (362 / 192), `Zurich` (181 / 152), `Montpellier` (152 / 127), `Luxembourg` (139 / 58), `Rennes` (124 / 66), `Vienna` (71 / 71), và `Helsinki` (55 / 55). Trong đó, `Brno` được phân tích tách biệt ở phần cú sốc COVID do dữ liệu được làm tròn bậc thang (*step-wise rounding*), khiến tỷ lệ biến động 2020 ghi nhận bằng `0,00%`. Tập `CORE_CITIES` dùng cho mô hình hóa cốt lõi trong `assets/temporal.py` gồm 10 thành phố: `Bordeaux`, `Hamburg`, `London`, `Luxembourg`, `Montpellier`, `Oslo`, `Rennes`, `Stockholm`, `Vienna`, `Zurich`.
- **Tier 2 (`Supplementary >=5y`, `11` thành phố):** `Bordeaux`, `Malmo`, `Barcelona`, `Lille`, `Birmingham`, `Rouen`, `Manchester`, `Glasgow`, `Cardiff`, `Valencia`, `Edinburgh` — nâng tổng số thành phố đạt chuẩn chuỗi $\ge 5$ năm lên **`22` thành phố**.
- **Nhóm loại trừ khỏi phân tích xu hướng (`13` thành phố):** `3` thành phố đơn năm (`Dublin`, `Grenoble`, `Paris`), `6` thành phố chuỗi ngắn hoặc đổi mã (`Berlin`, `Lisbon`, `Lyon`, `Madrid`, `Milan` [chỉ còn năm 2023], `Toulouse`), và `4` thành phố bị loại hoàn toàn từ bước kiểm toán nguồn (`Amsterdam`, `Marseille`, `Copenhagen`, `Geneva`).

### 3.2. Sai lệch *Balanced vs Unbalanced Panel* và Cú sốc kỹ thuật

Kết quả đối chiếu tại `outputs/temporal/figures/02_balanced_vs_unbalanced_sensitivity.png` và `outputs/temporal/figures/08_technical_vs_real_shocks_case_study.png` chứng minh việc không cố định tập trạm gây ra sai lệch đặc biệt lớn tại các mạng lưới có mở rộng hoặc thay đổi trạm đếm:

- **`London` (`whole_road`, $n_{\text{cov}}=226$, $n_{\text{strict}}=7$):** Sai lệch cực đại đạt `84,4%` trên cụm COVID Core và `89,6%` trên Strict Full.
- **`Oslo` ($n_{\text{cov}}=350$, $n_{\text{strict}}=101$):** Sai lệch lên tới `20,8%` (COVID Core) và `30,0%` (Strict Full).
- **`Zurich` ($n_{\text{cov}}=152$, $n_{\text{strict}}=101$):** Sai lệch `16,3%` (COVID Core) và `18,1%` (Strict Full).
- **`Hamburg` ($n_{\text{cov}}=192$, $n_{\text{strict}}=126$):** Sai lệch `10,9%` (COVID Core) và `12,1%` (Strict Full).
- **`Luxembourg` (`whole_road`, $n_{\text{cov}}=58$, $n_{\text{strict}}=31$):** Sai lệch `10,1%` trên COVID Core và `18,6%` trên Strict Full, bắt nguồn trực tiếp từ hai cú sốc kỹ thuật: bổ sung khoảng `70` trạm khu vực chức năng đô thị (FUA) năm `2021` và sự cố `network_change` làm rớt nhóm trạm đếm xe con `PC` năm `2025`.
- **`Vienna` (`whole_road`, $n_{\text{cov}}=71$, $n_{\text{strict}}=59$):** Do tính ổn định trạm rất cao, sai lệch chỉ ở mức `0,0%` (COVID Core) và `8,0%` (Strict Full).

Phát hiện này khẳng định tính tất yếu của việc dùng chuỗi ghép cặp *Balanced* làm tiêu chuẩn cho mọi chỉ số so sánh năm (`base_year = 2019`).

### 3.3. Xu hướng dài hạn (`Mann–Kendall` & `Theil–Sen`), Cú sốc COVID-19 và Phân hóa `AADT`/`AAWT`

Kết quả `20` kiểm định xu hướng trên các chuỗi $\ge 8$ năm (`outputs/temporal/temporal_summary.json`, minh họa ở `03_multi_city_base2019_trends.png` và `04_theil_sen_slope_distributions.png`) được tổng hợp tại Bảng 2.

| Thành phố | Chỉ số (`AADT`/`AAWT`) | Phạm vi đường | Giai đoạn | Số chuỗi ($n$) | Mann–Kendall $\tau$ | Độ dốc Theil–Sen | Tỷ lệ giảm / tăng | $p_{\text{adj}}$ (Holm) |
|---|---|---|---|---:|---:|---:|---|---:|
| **Helsinki** | `AADT_weekday_proxy` | `both_on_oneway_way` | 2015–2024 | 55 | -0,467 | **-2,09%/năm** | 49,1% giảm | $5,4 \times 10^{-7}$ |
| **Hamburg** | `AADT` | `whole_road` | 2015–2025 | 303 | -0,429 | **-1,86%/năm** | 39,9% giảm | $1,4 \times 10^{-31}$ |
| **Hamburg** | `AAWT` | `whole_road` | 2015–2025 | 303 | -0,467 | **-2,09%/năm** | 47,9% giảm | $3,3 \times 10^{-35}$ |
| **London** | `AADT` | `both_on_oneway_way` | 2015–2025 | 179 | -0,278 | **-0,95%/năm** | 18,4% giảm | $3,0 \times 10^{-19}$ |
| **Stockholm** | `AAWT_as_AADT` | `whole_road` | 2015–2025 | 475 | -0,297 | **-0,87%/năm** | 30,3% giảm | $1,2 \times 10^{-16}$ |
| **Malmo** | `AADT_weekday_proxy` | `whole_road` | 2015–2025 | 87 | -0,357 | **-0,85%/năm** | 28,7% giảm | $3,5 \times 10^{-4}$ |
| **Zurich** | `AADT` | `one_direction` | 2015–2025 | 168 | -0,346 | **-0,79%/năm** | 36,3% giảm | $2,6 \times 10^{-9}$ |
| **Zurich** | `AAWT` | `one_direction` | 2015–2025 | 168 | -0,382 | **-1,06%/năm** | 42,3% giảm | $2,1 \times 10^{-12}$ |
| **Vienna** | `AADT` | `whole_road` | 2016–2025 | 67 | -0,289 | **-0,76%/năm** | 19,4% giảm | $1,8 \times 10^{-7}$ |
| **Vienna** | `AAWT` | `whole_road` | 2016–2025 | 67 | -0,333 | **-0,94%/năm** | 29,9% giảm | $2,0 \times 10^{-9}$ |
| **Rennes** | `AADT` | `both_on_oneway_way` | 2015–2025 | 72 | -0,236 | **-0,68%/năm** | 29,2% giảm | $1,0 \times 10^{-3}$ |
| **Montpellier** | `AADT` | — | — | 111 | +0,071 | **+0,12%/năm** | Không có ý nghĩa | $0,573$ |
| **Oslo** | `AADT` | `whole_road` | 2017–2025 | 292 | +0,200 | **+0,36%/năm** | 27,7% tăng vs 11,6% giảm | $1,3 \times 10^{-4}$ |
| **Luxembourg** | `AADT` | `whole_road` | 2016–2025 | 60 | +0,278 | **+0,84%/năm** | 23,3% tăng vs 5,0% giảm | $4,6 \times 10^{-6}$ |
| **Barcelona** | `AADT` | — | 2018–2025 | 19 | — | **+0,32%/năm** | — | $0,045$ |
| **Glasgow** | `AADT` | — | — | 13 | — | **-0,83%/năm** | Không có ý nghĩa | $0,967$ |
| **Brno** | `AADT` | `unknown` | — | 588 | — | **+0,00%/năm** | Làm tròn bậc thang | — |

*Bảng 2: Tổng hợp kết quả kiểm định xu hướng dài hạn Mann–Kendall và Theil–Sen (trích xuất từ `outputs/temporal/temporal_summary.json`). Lưu ý: `Montpellier AAWT` cũng không có ý nghĩa (`+0,02%/năm`, $p_{\text{adj}} = 0,967$), `Luxembourg AAWT` tăng `+0,91%/năm` ($p_{\text{adj}} = 3,0 \times 10^{-5}$).*

Về **động lực cú sốc COVID-19 (`2020`) và quỹ đạo phục hồi (`2024/2025` so với mốc `2019`)** (`06_year_over_year_shock_heatmap.png`, `07_covid_shock_vs_recovery_scatter.png`):
- **Mức sụt giảm năm `2020`:** Tất cả `15` thành phố phân tích (trừ `Brno` `0,00%` do làm tròn bậc thang) đều giảm mạnh: `Barcelona` (`-22,37%`), `Valencia` (`-20,20%`), `Rennes` (`-20,08%`), `Birmingham` (`-18,61%`), `Montpellier` (`-16,43%`), `Hamburg` (`-13,74%`), `London` (`-11,85%`), `Luxembourg` (`-11,68%`), `Vienna` (`-10,45%`), `Helsinki` (`-8,72%`), `Malmo` (`-8,00%`), `Bordeaux` (`-7,64%`), `Zurich` (`-7,08%`), `Oslo` (`-4,70%`), và `Stockholm` (`-4,50%`).
- **Ba quỹ đạo phục hồi hậu COVID (năm gần nhất `2024/2025` so với `2019`):**
  1. *Phục hồi hoàn toàn ($\ge -1,5\%$):* `Oslo` (`+4,23%`), `Luxembourg` (`+1,58%`), `Montpellier` (`-0,46%`).
  2. *Phục hồi trung bình (`-1,5%` đến `-6%`):* `Barcelona` (`-2,55%`), `Birmingham` (`-2,67%`), `Vienna` (`-4,13%`), `Stockholm` (`-4,76%`), `London` (`-5,23%`), `Zurich` (`-5,49%`).
  3. *Suy giảm cấu trúc kéo dài ($< -6\%$):* `Malmo` (`-6,09%`), `Valencia` (`-6,28%`, mốc `2022`), `Bordeaux` (`-8,49%`), `Rennes` (`-8,84%`), `Helsinki` (`-10,51%`, mốc `2024`), và `Hamburg` (`-13,75%`).

Về **phân hóa giữa ngày làm việc (`AAWT`) và trung bình cả tuần (`AADT`)** (`05_aadt_vs_aawt_comparison.png`): Trên `5` thành phố có chuỗi ghép đôi đầy đủ, cú sốc năm `2020` làm `AADT` giảm sâu hơn `AAWT` với ý nghĩa thống kê tại `4/5` thành phố: `Montpellier` ($n=127$, `-16,43%` vs `-14,32%`, $r_{\text{rb}} = 0,779$, $p_{\text{adj}} = 7,7 \times 10^{-14}$), `Hamburg` ($n=192$, `-13,74%` vs `-12,95%`, $r_{\text{rb}} = 0,989$, $p_{\text{adj}} = 6,8 \times 10^{-32}$), `Vienna` ($n=71$, `-10,45%` vs `-9,97%`, $r_{\text{rb}} = 0,750$, $p_{\text{adj}} = 8,1 \times 10^{-8}$), và `Zurich` ($n=152$, `-7,08%` vs `-6,20%`, $r_{\text{rb}} = 0,826$, $p_{\text{adj}} = 4,0 \times 10^{-18}$), trong khi `Luxembourg` ($n=58$, `-11,68%` vs `-10,37%`) chưa đạt ngưỡng ý nghĩa sau hiệu chỉnh ($p_{\text{adj}} = 0,580$). Hệ quả là tỷ lệ `AAWT/AADT` vọt lên trong năm `2020` do đi lại giải trí cuối tuần sụt giảm mạnh hơn đi làm thiết yếu, trước khi hạ xuống dưới mức tiền dịch vào năm `2025` nhờ sự phổ biến của mô hình làm việc kết hợp từ xa (*hybrid work*): tại `Zurich` (`1,062 -> 1,076 -> 1,049`), `Vienna` (`1,106 -> 1,111 -> 1,091`) và `Hamburg` (`1,102 -> 1,115 -> 1,087`).

### 3.4. Đánh giá độ phủ và chất lượng bộ dữ liệu bối cảnh (`city_year_context.csv`)

Bảng `outputs/context/city_year_context.csv` (`385 × 30`, `data_version = 6c4f0875dc6d`) vượt qua toàn bộ cổng phủ G1 ghi nhận tại `outputs/context/do_phu.csv`: các biến `D3`, `D4`, `D1b`, `D5` đều đạt `25/25 dat` trên nhóm 25 thành phố đa năm, và `D6` đạt `34/35 dat` (`368/385` ô dữ liệu hợp lệ, trừ `Milan` thiếu chuỗi $\text{NO}_2$). Cụ thể:
- **`D1b` (`population`):** Phủ `385/385` dòng trên `35` thành phố (`319` dòng cấp `nuts3`, `55` dòng cấp `uk_lad`, `11` dòng cấp `city`).
- **`D4` (`cars_stock` & `cars_per_1000`):** `cars_stock` phủ `283/385` (`27` thành phố), trong khi `cars_per_1000` phủ `362/385` dòng trên cả `35` thành phố (dao động `[269,49; 682,00]` xe/1.000 dân; phân bố phạm vi: `217` `nuts2`, `88` `country`, `55` `uk_lad`, `11` `city`, `14` `NaN`).
- **`D5` (`gdp_meur` & `gdp_per_capita_real`):** Phủ `336/385` dòng qua giai đoạn `2023/2024` theo giá thực tế `2015` (`326` `nuts3`, `10` `city`, `49` `NaN`).

Bộ dữ liệu này trực tiếp cung cấp đầu vào chuẩn hóa cho phân tích động lực `F10` (`assets/drivers.py`), mô hình hồi quy bảng tổng hợp `D1 M3` (`city_package`, hoàn chỉnh `334/385` dòng), và mô hình sở hữu phương tiện `F6+` (`outputs/motorization/`).

### 3.5. Kết quả thực nghiệm bài toán F11 (Lưu lượng giao thông và $\text{NO}_2$)

Từ `62` cặp trạm giao thông – không khí trong bán kính `<= 200 m` thuộc `21` thành phố (`outputs/air_quality/cap_tram.csv`; khoảng cách `[6,16; 192,62] m`, trung vị `82,97 m`; phân bố $\text{NO}_2$ `[13,11; 70,73]` với trung vị `29,03 µg/m³`; AADT `[367,2; 144.550,0]` với trung vị `11.681,1 xe/ngày`), tập con có $\ge 2$ năm hợp lệ ngoài COVID gồm `33` cặp ở `13` thành phố (`Madrid` 9, `Stockholm` 6, `Malmo` 3, `Berlin` 2, `Bordeaux` 2, `Brno` 2, `London` 2, `Zurich` 2, cùng `5` thành phố chỉ có `1` cặp: `Barcelona`, `Birmingham`, `Helsinki`, `Oslo`, `Rennes`). Sau khi loại trừ các đơn trị (*singletons*, gồm `5` thành phố `1` cặp và `1` ô tại `Malmo`), mô hình chính được nhận diện trên **`27` cặp trạm hiệu lực** (`98` quan trắc thuộc `8` thành phố). Kết quả ước lượng đầy đủ từ `outputs/air_quality/ket_qua_f11.csv` và `outputs/air_quality/danh_gia.csv` được trình bày trong Bảng 3 (xem thêm `outputs/air_quality/fig/01_ban_do_cap_tram.png` và `02_do_nhay_mo_hinh.png`).

| Tên kiểm định (`ten_kiem_dinh`) | Nhóm & Mẫu trạm | Cặp hiệu lực / Quan trắc / TP | Hiệu ứng cố định | Hệ số $\hat{\beta}$ (`SE`) | Khoảng tin cậy 95% (`CI 95%`) | Trị số $p$ | $R^2_{\text{within}}$ | Kết luận chính thức (`ket_luan`) |
|---|---|---|---|---|---|---|---|---|
| **`chinh_bo_2020_2021`** | Chính — `traffic` (bỏ `2020–2021`) | 27 / 98 / 8 | `pair_id + city_year` | **+0,1398** `(0,0678)` | `[+0,0005; +0,2792]` | **0,0493** | 0,0406 | **`chi_mo_ta`** |
| `do_nhay_giu_2020_2021` | Độ nhạy — `traffic` (giữ `2020–2021`) | 30 / 124 / 8 | `pair_id + city_year` | +0,1779 `(0,0754)` | `[+0,0236; +0,3322]` | 0,0253 | — | `do_nhay_cung_chieu` |
| `hieu_ung_nam_chung_bo_2020_2021` | Bổ sung tham khảo — `traffic` | 33 / 139 / 13 | `pair_id + year` | +0,2928 `(0,0825)` | `[+0,1247; +0,4609]` | 0,0012 | 0,8960 | `bo_sung_cung_chieu` |
| `do_nhay_them_nen_do_thi` | Độ nhạy — `traffic + urban_background` | 38 / 152 / 8 | `pair_id + city_year` | -0,0121 `(0,0537)` | `[-0,1209; +0,0968]` | 0,8237 | — | `do_nhay_khong_du_chac` |
| `phu_pm25_bo_2020_2021` | Phụ — `log_pm25` | 9 / 29 / 3 | `pair_id + city_year` | +0,3452 `(0,1327)` | `[+0,0391; +0,6513]` | 0,0316 | — | `phu_chi_mo_ta` |

*Bảng 3: Kết quả ước lượng kinh tế lượng bài toán F11 từ `outputs/air_quality/ket_qua_f11.csv` và phân loại kết luận tại `outputs/air_quality/danh_gia.csv` (mã chính xác của hệ số chính: $\hat{\beta} = +0,139849$, `SE = 0,067814`, `CI 95% = [+0,000456; +0,279243]`, `p = 0,049309`).*

Ba phát hiện trọng yếu được rút ra từ Bảng 3 và `outputs/air_quality/hieu_ung_nam_f11.csv` (`03_xu_huong_nam_no2.png`):
1. **Ước lượng chính có dấu dương nhưng sát ranh giới thống kê:** Với mô hình chuẩn `pair_id + city_year`, tăng 10% lưu lượng `AADT` tại trạm ven đường gắn với mức tăng khoảng `+1,4%` nồng độ $\text{NO}_2$ ($\hat{\beta} = +0,1398$). Tuy nhiên, $p = 0,049$ và cận dưới khoảng tin cậy 95% bằng `0,0005` (`0,000456`, rất sát `0`), cùng số cặp hiệu lực `27 < 30` (đếm theo cặp hiệu lực sau loại đơn trị, `Sửa đổi 2026-12-01`), nên kết luận bắt buộc dừng ở mức `chi_mo_ta`.
2. **Vai trò xu hướng giảm nền dài hạn của $\text{NO}_2$ châu Âu:** Trong mô hình tham khảo `pair_id + year` (chỉ nhằm minh họa xu hướng thời gian chứ không thay thế mô hình kiểm soát `city_year`), hệ số góc chung `xu_huong_nam_pct` đạt `-5,904%/năm`. So với mốc `2019 = 0%`, hiệu ứng năm chung của $\text{NO}_2$ giảm liên tục từ `+23,22%` (`2015`), `+22,67%` (`2016`), `+12,98%` (`2017`), `+8,64%` (`2018`) xuống `-13,27%` (`2022`), `-19,60%` (`2023`), `-27,38%` (`2024`) và `-32,48%` (`2025`) — phản ánh quá trình điện hóa và siết chuẩn khí thải Euro trên diện rộng.
3. **Tính gợi ý cục bộ khi đối chiếu mẫu nền đô thị:** Khi mở rộng mẫu sang các trạm `urban_background` (`do_nhay_them_nen_do_thi`, `38` cặp), hệ số ước lượng triệt tiêu về `-0,0121` ($p = 0,8237$). Vì hai phép ước lượng chạy trên hai tập mẫu khác nhau (mẫu mở rộng bổ sung thêm `11` cặp trạm nền đô thị ngoài `27` cặp ven đường ban đầu), kết quả này mang tính **gợi ý** rằng tín hiệu tương quan giao thông – $\text{NO}_2$ tập trung tại khu vực lân cận trực tiếp trục đường và bị pha loãng nhanh ở nền đô thị, chứ chưa phải phép kiểm định tương tác hình thức trên cùng một mẫu cố định.

---

## 4. Tích hợp hệ thống và Khả năng tái lập

Toàn bộ các mô-đun nghiên cứu đã được đưa vào vận hành ổn định trong kiến trúc chung của Nhóm 9:

- **Hợp đồng dữ liệu (`contracts/`):** Định nghĩa rõ cấu trúc và nguồn gốc dữ liệu giữa các thành viên (`contracts/CHANGELOG.md`), chuẩn hóa trường `data_version = 6c4f0875dc6d` cho toàn bộ đầu ra bối cảnh và chỉ số lưu lượng.
- **Tích hợp Pipeline, Backend và Giao diện (`pipeline` / `backend` / `frontend`):** Bước `city_context` trong pipeline tự động dựng `city_year_context.csv` khi truyền tham số `--input harmonized_traffic_data/traffic_clean.parquet`. Backend FastAPI phục vụ dữ liệu qua endpoint `/api/v1/context/cities` để hiển thị trực quan trên thẻ `CityContextTab` của dashboard React, đồng thời dashboard đọc các mã trạng thái của `outputs/air_quality/danh_gia.csv` để báo cáo đúng mức độ bằng chứng (`chi_mo_ta`, `do_nhay_cung_chieu`, `bo_sung_cung_chieu`, v.v.) mà không gây hiểu lầm thành kết luận nhân quả.
- **Tái lập chính xác trong môi trường khóa (`.venv`):** Mọi biểu đồ trong `outputs/air_quality/fig/` được vẽ lại bằng phiên bản thư viện khóa (`Python 3.11.14`, `matplotlib 3.10.3`, `pyproj 3.7.2`), cho kết quả khớp `0` sai khác điểm ảnh qua kiểm định chéo độc lập của nhóm trưởng kỹ thuật (`outputs/DUYET_TA-3.4_F10_F11.md`).
- **Kiểm thử tự động:** Toàn bộ bộ kiểm thử đơn vị liên quan đều đạt trong môi trường khóa `.venv`:
  - `test_temporal.py`: `5/5` kiểm thử đạt.
  - `test_city_traffic_index.py`: `2/2` kiểm thử đạt.
  - `test_air_quality_f11.py`: `4/4` kiểm thử đạt.
  - `context_crawl/tests`: `21/21` kiểm thử đạt.

---

## 5. Thảo luận, Giới hạn và Kết luận

### 5.1. Giới hạn của nghiên cứu

1. **Cỡ mẫu hiệu lực của bài toán `F11`:** Sau khi kiểm soát chặt chẽ `pair_id + city_year`, loại bỏ giai đoạn COVID và loại các ô đơn trị, độ tự do nhận diện chỉ còn `27` cặp trạm tập trung ở `8` thành phố. Mức $p = 0,0493$ và cận dưới khoảng tin cậy `0,0005` cho thấy ước lượng còn nhạy cảm với lựa chọn mẫu; đồng thời biến động nội bộ lưu lượng theo năm tại cùng trạm vốn nhỏ ($R^2_{\text{within}} = 0,0406$), nên kết quả chỉ có giá trị mô tả thận trọng.
2. **Độ trễ dữ liệu bối cảnh và chuẩn hóa vùng:** Một số chỉ tiêu `GDP` (`D5`) mới cập nhật đến `2023/2024` (`336/385` ô) và `Milan` thiếu dữ liệu trạm $\text{NO}_2$ đạt chuẩn (`D6`). Ngoài ra, việc ghép dữ liệu ở cấp `NUTS2`/`NUTS3` hoặc `city` cho các đô thị đặc thù (`Greater London`, `NL32B`, `PT1A0`) đòi hỏi lưu ý khi so sánh ngang hàng mật độ dân số hoặc sở hữu xe.
3. **Đặc thù nguồn đếm giao thông:** Một số mạng lưới có đặc điểm đo đếm riêng biệt đòi hỏi tách riêng khi phân tích, như `Brno` (làm tròn bậc thang), `Milan` (chỉ hợp lệ 2023 do thiếu tháng 2024), hay `Luxembourg` (biến động cấu trúc trạm năm 2021 và 2025).

### 5.2. Kết luận

Công trình đã hoàn thiện trọn vẹn chuỗi giá trị khoa học dữ liệu từ bước làm sạch và kiểm toán chuyên sâu (`344.193` dòng thô về `124.870` dòng hợp lệ), chuẩn hóa bảng bối cảnh `385 × 30` vượt ngưỡng G1, phát hiện và lượng hóa chính xác tác động của sai lệch chọn trạm (lên tới `89,6%` tại `London`) cùng ba quỹ đạo phục hồi hậu COVID-19 trên `22` thành phố đạt chuẩn, đến thiết kế thực nghiệm `TWFE` cho bài toán môi trường `F11` tuân thủ minh bạch đăng ký trước (`Sửa đổi 2026-12-01`) với kết luận khiêm tốn và đúng mực (`chi_mo_ta`, $\hat{\beta} = +0,1398$, $p = 0,0493$, `CI 95% = [+0,0005; +0,2792]`). Toàn bộ sản phẩm đều tái lập được hoàn toàn bằng `.venv` khóa, vượt qua kiểm thử đơn vị và sẵn sàng phục vụ quy hoạch giao thông – môi trường đô thị.
