# PREREG — F6+: Mức cơ giới hóa và lưu lượng giao thông giữa các thành phố

## 1. Câu hỏi nghiên cứu & phạm vi (mục 7.8, Q44)
- **Câu hỏi chính:** Thành phố có mức cơ giới hóa cao hơn (`cars_per_1000`, nguồn D4 trong `city_year_context.csv`) thì lưu lượng giao thông (trung vị AADT) trên cùng một loại đường có cao hơn không?
- **Câu hỏi phụ đối chiếu:** Quy mô dân số vùng/thành phố (`population`, nguồn D1b) liên hệ ra sao với trung vị AADT trên từng loại đường?
- **Phạm vi:** Bản rút gọn chỉ phục vụ báo cáo (không tích hợp bước pipeline, API hay màn hình). Luôn **so sánh trong cùng loại đường (`osm_type`)** và tách riêng `flow_scope`, vì mỗi thành phố có cơ cấu đặt máy đếm và cách ghi nhận 1 chiều / cả hai chiều khác nhau (bài học Q2 của EDA).

## 2. Dữ liệu, năm sử dụng & quy tắc gộp (khóa từ khảo sát độ phủ M0)
*(Các lựa chọn dưới đây được chốt hoàn toàn từ độ phủ dữ liệu, trước khi tính bất kỳ hệ số tương quan nào.)*
- **Đầu vào:** `harmonized_traffic_data/traffic_clean.parquet` và `outputs/context/city_year_context.csv` (đều mang `data_version = 6c4f0875dc6d`).
- **Năm sử dụng (phân tích chính):** Các năm phi-COVID có độ phủ `cars_per_1000` gần như đầy đủ: **`2015–2019` và `2022–2024`** (`cars_per_1000` có ở 34/35 thành phố năm 2015–2016 và 35/35 thành phố năm 2017–2024). Bỏ **2020–2021** do cú sốc phong tỏa COVID; bỏ **2025** do `cars_per_1000` mới có ở 14/35 thành phố.
- **Bộ lọc dòng lưu lượng (phân tích chính):**
  - `ml_label_ok == True`
  - `data_kind == "observed"` (bỏ `modelled`, `proxy`, `provider_estimated`)
  - `months_covered.isna() | (months_covered >= 9)`
  - `metric_type == "AADT"`
  - `flow_scope == "whole_road"` (cả hai chiều trên đường hai chiều; bỏ `unknown` và tách riêng `one_direction` ở phân tích phụ)
  - Loại bỏ dòng bị F5 xếp `muc_tin_cay == "khong_nen_dung"` (tái lập qua `assets.station_review.review_stations`).
- **Cách gộp về đúng 1 điểm mỗi thành phố trong mỗi `osm_type`:**
  1. Giữ các dòng `(city, year)` ghép được `cars_per_1000` khác null.
  2. Gộp mỗi trạm `(city, location_id, direction, osm_type)` bằng **trung vị AADT** qua các năm ghép được (tránh trạm đo nhiều năm bị tính lặp).
  3. Với mỗi `(city, osm_type)`, tính `median_aadt` là trung vị AADT của các trạm phân biệt trong loại đường đó và `n_stations` là số trạm phân biệt. Chỉ giữ thành phố có **`n_stations >= 5`** trong loại đường đang xét.
  4. `cars_per_1000_median` và `population_median` của `(city, osm_type)` là **trung vị qua chính các năm có mặt** của thành phố trong nhóm `(city, osm_type)`.
- **Các loại đường xét:** 6 loại đường chuẩn của Q2 EDA: `motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `residential`.
  - Loại đường có **`n_cities >= 10`** đưa vào kiểm định chính (theo khảo sát độ phủ M0 gồm 4 loại đường: `primary`, `secondary`, `tertiary`, `residential`).
  - Loại đường có `n_cities < 10` (`motorway`, `trunk`) chỉ báo cáo mô tả (`chi_mo_ta`), không đưa vào phép thử chính để tránh cỡ mẫu quá nhỏ.

## 3. Thước đo & kiểm định thống kê (`seed = 42`)
- **Thước đo chính:** hệ số tương quan hạng **Spearman ($\rho$)** giữa `cars_per_1000_median` và `median_aadt` trong từng `osm_type`.
- **Kiểm định ý nghĩa:** **kiểm định hoán vị hai phía** (`10.000` lần hoán vị ngẫu nhiên giá trị biến giải thích giữa các thành phố trong cùng `osm_type`, `seed = 42`):
  $$p_{\text{perm}} = \frac{1 + \#(|\rho_{\text{perm}}| \ge |\rho_{\text{obs}}|)}{1 + 10.000}$$
- **Hiệu chỉnh đa kiểm định:** **Benjamini–Hochberg FDR** (`p_adj_bh`) trên tất cả các loại đường đạt `n_cities >= 10` trong nhóm phân tích chính.
- **Khoảng tin cậy 95%:** **bootstrap phân vị** (`2.000` lần lấy mẫu lại có hoàn lại theo thành phố, `seed = 42`).

## 4. Các phân tích độ nhạy & phụ (báo cáo minh bạch, không thay kết luận G2 chính)
1. `do_nhay_aadt_aawt_whole_road`: mở rộng gồm cả thành phố chỉ có `AAWT` (`metric_type in {"AADT", "AAWT"}`, `flow_scope == "whole_road"`).
2. `do_nhay_2022_2024`: chỉ xét giai đoạn hậu COVID `2022–2024` (`AADT`, `whole_road`).
3. `do_nhay_khong_loc_f5`: không loại các dòng F5 xếp `khong_nen_dung` (`AADT`, `whole_road`).
4. `phu_one_direction`: chạy tương tự trên nhóm `AADT`, `flow_scope == "one_direction"`.
5. `phu_dan_so_d1b`: tương quan Spearman + hoán vị `10.000` lần + BH giữa `population_median` (D1b) và `median_aadt` trên nhóm `AADT`, `whole_road`.

## 5. Luật đọc kết quả & Điều kiện qua cổng G2 (chốt trước khi chạy)
- Chức năng F6+ được kết luận **`dat_g2` (`co_quan_he_duong`)** khi tồn tại **ít nhất 1 loại đường** trong nhóm kiểm định chính (`chinh_cars_per_1000`, `AADT`, `whole_road`, `n_cities >= 10`) thỏa đồng thời cả 3 điều kiện:
  1. $\rho > 0$ (đúng chiều giả thuyết: thành phố nhiều xe/1.000 dân hơn thì lưu lượng cao hơn);
  2. $|\rho| \ge 0.35$ (độ lớn liên hệ tối thiểu có ý nghĩa thực tiễn);
  3. $p_{\text{adj, BH}} < 0.05$ (từ kiểm định hoán vị `10.000` lần, đã hiệu chỉnh BH).
- Nếu **không có loại đường nào** đạt cả 3 điều kiện → kết luận trung thực **`khong_dat_g2` (`khong_du_chac`)** ("chưa đủ bằng chứng cho thấy thành phố có mức cơ giới hóa cao hơn thì lưu lượng trên cùng loại đường cao hơn") và vẫn giữ đầy đủ kết quả âm trong báo cáo (Q29).

## 6. Những gì sẽ báo cáo dù kết quả xấu & giới hạn bắt buộc
Dù kết quả đạt hay không đạt G2, `outputs/motorization/ket_qua_f6.csv`, `danh_gia.csv` và báo cáo M5 vẫn ghi đầy đủ:
- Kết quả của đủ 6 loại đường (kể cả loại `chi_mo_ta` khi `n_cities < 10`), đủ 3 phép kiểm tra độ nhạy và 2 phân tích phụ (`one_direction`, `population`).
- **Năm giới hạn bắt buộc:**
  1. Đây là so sánh cắt ngang giữa các thành phố, chỉ phản ánh mối liên hệ đồng biến, không chứng minh quan hệ nhân quả.
  2. `cars_per_1000` được thu thập chủ yếu ở cấp vùng `nuts2` (21 thành phố) hoặc `country` (8 thành phố), rộng hơn lõi đô thị nơi đặt nhiều máy đếm, và có thể bị lệch bởi xe công ty / xe thuê đăng ký theo trụ sở.
  3. Cách đặt máy đếm không ngẫu nhiên giữa các thành phố (một số thành phố đặt nhiều máy ở trục cửa ngõ, số khác phủ cả đường nhỏ).
  4. Cỡ mẫu thành phố từng loại đường nhỏ (~15–20 thành phố) nên lực kiểm định thống kê hạn chế, đặc biệt với `motorway` và `trunk`.
  5. Chưa tách riêng ảnh hưởng của hình thái đô thị (mật độ dân cư, mạng giao thông công cộng, độ rộng đường).

## 7. Sửa đổi
<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả F6+ -->
