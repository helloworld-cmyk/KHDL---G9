# Nhóm 9 — Báo cáo nội dung đã thực hiện

Báo cáo tổng hợp theo kế hoạch *"Kế hoạch triển khai pipeline dữ liệu giao thông đô thị, phiên bản 2.1 (26/10/2026)"* và đối chiếu với code/artifact thực tế trên các nhánh đã fetch.


## Lý do chọn đề tài và thực trạng
---

Giao thông đô thị là bài toán cấp thiết khi các thành phố châu Âu ngày càng quá tải, nhưng các dữ liệu về lưu lượng giao thông lại phân tán, rời rạc, không theo một định dạng chung; từ đó gây khó khăn trong việc  so sánh mức sử dụng đường, đánh giá ùn tắc, phục vụ quy hoạch đầu tư, tính toán phát thải và hiệu chỉnh/ước lượng lưu lượng cho các đoạn đường thiếu cảm biến, dẫn đến việc so sánh liên thành phố gần như không thể thực hiện trực tiếp. Vì vậy nhóm chúng em quyết định chuẩn hóa dữ liệu ở 35 thành phố ở Châu Âu (2015–2025), rồi tiến hành triển khai phân tích, trực quan hóa các dữ liệu và tiến hành phát triển mô hình ước lượng lưu lượng giao thông trên đó.

![tắc đường ở phần lan](image-5.png)


---

## 1. Bức tranh chung

### 1.1. Pipeline tổng thể

![Pipeline triển khai dữ liệu giao thông đô thị Nhóm 9](image-4.png)

Pipeline đi từ **chuẩn hóa dữ liệu (Team 1)** qua **Gate A**, rồi **4 nhánh phân tích chạy song song (chủ yếu là feature engineering) ** (Team 2–5), gộp vào **mô hình ML (Team 6)** ở **Gate B**; song song đó **ứng dụng (Team 7 Backend + Team 8 Frontend)** được dựng ngay từ tuần 1, qua **Gate C**, rồi tới **báo cáo và demo**. Chú giải mũi tên: nét liền = đầu vào cần có khi nghiệm thu; nét đứt cam = phần bổ sung sau baseline; nét chấm = schema/kết quả chia sẻ.

---

## 2. Dữ liệu nền — Team 1 (Chuẩn hóa dữ liệu & tài liệu nguồn)

**Nhánh:** `10_processed_cities`, `khanh`, đã hợp nhất vào `master`. Code dùng chung lấy từ `10_processed_cities@9f6671a`.

**Dữ liệu sau xử lý — `traffic_clean.parquet`:** 344.193 dòng × 38 cột, EPSG:4326, 35 thành phố, 2015–2025; **1 dòng = 1 bộ `(city, location_id, year, direction, metric_type)`**.

| Nhóm | Cột | Ý nghĩa | Đơn vị / kiểu | Ví dụ |
|---|---|---|---|---|
| Định danh | `city` | Thành phố | chuỗi | Vienna |
| | `country` | Quốc gia | chuỗi | Austria |
| | `year` | Năm của số liệu | năm (2015–2025) | 2016 |
| | `location_id` | Mã trạm/điểm đo | chuỗi | 1075 |
| | `location_id_kind` | Nguồn của mã | `source_id` (mã nguồn) / `geometry_derived` (ô lưới 10 m) | source_id |
| | `direction` | Chiều đo | `both` / `unknown` / hướng gốc (`aller`, `retour`…) | both |
| Giá trị | `metric_type` | Chỉ tiêu | `AADT`, `AAWT`, `TR_*`, `2W_*`, `*_modelled`… | AADT |
| | `value` | Lưu lượng | **xe/ngày** | 38711,25 |
| | `data_kind` | Bản chất số liệu | `observed` / `provider_estimated` / `modelled` / `proxy` | observed |
| | `flow_scope` | Phạm vi dòng đo | `whole_road` / `one_direction` / `both_on_oneway_way` / `unknown` | both_on_oneway_way |
| | `flow_scope_source` | Căn cứ suy ra `flow_scope` | chuỗi (`sensor`…) | sensor |
| OSM | `osmid` | ID way/đường OSM | chuỗi | 11362300 |
| | `osm_name` | Tên đường OSM | chuỗi | Reichsbrücke |
| | `osm_type` | Cấp đường OSM | `motorway`, `primary`, `secondary`… | primary |
| | `osm_lanes` | Số làn | làn (số nguyên, lưu float) | 3 |
| | `osm_oneway` | Tag oneway gốc | bool / rỗng | True |
| | `osm_oneway_implied` | Oneway theo quy ước OSM | bool / rỗng | True |
| | `osm_maxspeed` | Tốc độ tối đa | **km/h** | 50 |
| | `osm_distance` | Khoảng cách trạm→đường ghép | **mét** (AEQD) | 5,8 |
| | `osm_nearest_distance` | Khoảng cách tới đường gần nhất | **mét** | 5,8 |
| | `osm_n_candidates` | Số đường trong vùng tìm | số | 2 |
| | `importance_override` | Chọn đường khác đường gần nhất | bool | False |
| | `osm_download_date` | Ngày tải OSM | ngày | 2026-10-25 |
| | `osm_match_status` | Kết quả ghép OSM | `matched` / `no_candidate` / `not_run` | matched |
| Độ phủ | `n_valid_days` | Số ngày đủ dữ liệu | ngày | (rỗng) |
| | `n_expected_days` | Số ngày của năm | ngày | (rỗng) |
| | `months_covered` | Số tháng có dữ liệu | tháng (0–12) | (rỗng) |
| | `coverage_known` | Có thông tin độ phủ | bool | False |
| Tốc độ (chỉ dòng tổng) | `s85` | Tốc độ phân vị 85 | **km/h** | (rỗng) |
| | `savg` | Tốc độ trung bình | **km/h** | (rỗng) |
| | `tr_pct` | Tỷ lệ xe nặng | **%** | (rỗng) |
| | `tr_savg` | Tốc độ TB xe nặng | **km/h** | (rỗng) |
| | `tr_s85` | Tốc độ P85 xe nặng | **km/h** | (rỗng) |
| Hiển thị | `lon` / `lat` | Kinh/vĩ độ điểm đại diện | **độ** | 16,4131 / 48,2302 |
| | `geometry` | Hình học | Point / LineString (EPSG:4326) | POINT(16.4131 48.2302) |
| Chất lượng | `quality_flags` | Cờ chất lượng, cách nhau `;` | chuỗi | (rỗng) |
| | `ml_label_ok` | Dùng được làm nhãn huấn luyện | bool | True |

---

## 3. Team 2 — Khám phá dữ liệu & thống kê (EDA)

Vai trò: Mô tả lưu lượng xe ở 35 thành phố và giải thích đúng vì sao thành phố này "đông xe" hơn thành phố 
kia.


![alt text](image.png)

**Tóm tắt output Team 2:**

- Dựng tập phân tích chuẩn: 344.193 dòng → lọc còn 116.086 → gộp theo trạm thành **AADT 20.687 quan sát/25 TP** và **AAWT 26.099/19 TP** (một trạm = một phiếu).
- Q1 — Lưu lượng xe khác nhau rõ theo cấp đường: cứ đường càng lớn thì càng đông xe. Trung vị (median) giảm dần từ motorway (cao tốc) 37.287 xuống residential (đường dân cư) 1.244 xe/ngày, tức chênh nhau ~30 lần. Để chắc chắn đây là khác biệt thật, nhóm chạy 85 kiểm định Kruskal–Wallis (kiểm tra lưu lượng có khác nhau giữa các cấp đường không) và 1.207 cặp so sánh Dunn; 56,2% số cặp cho thấy khác biệt có ý nghĩa thống kê. Riêng Zurich, chỉ riêng cấp đường đã giải thích ~32% (ε² = 0,32) mức chênh lệch lưu lượng — cho thấy cấp đường là yếu tố chi phối rất mạnh.
- Q3 — "nhiều làn thì nhiều xe" là quan hệ thật (ρ = 0,4353), còn "đường nhanh thì đông" chỉ là tương quan giả do khác biệt cấp đường.
- Đầu ra: `eda_summary.json/.csv` (749 nhóm), `q1_dunn_posthoc.csv` (1.207 cặp), `analysis_dataset.parquet`, 4 hình mô tả, 2 notebook tái lập được.
- Còn thiếu: Q2 (chuẩn hóa cơ cấu cấp đường) chưa thấy code trên `master`, số cũ không tái lập được.

---

## 4. Team 3 — Phân tích biến động theo thời gian

Vai trò: Cho biết lưu lượng thay đổi thế nào qua các năm và nhân tố "năm" ảnh hưởng ra sao — để Team 6 biết có cần đưa biến thời gian vào mô hình không, đồng thời tránh rò rỉ/thiên lệch khi tập trạm thay đổi giữa các năm (phải so trên cùng tập trạm).

![alt text](image-1.png)


**Q1 — 2020 và 2021 giảm bao nhiêu % so với 2019?**
- Cú sốc 2020 (nền COVID-core 2019–2022): mạnh nhất **Barcelona −22,4%**, Valencia −20,2%, Rennes −20,1%, Birmingham −18,6%, Montpellier −16,4%; nhóm lớn **Hamburg −13,7%**, London −11,9%, Luxembourg −11,7%, **Vienna −10,5%**; nhẹ hơn **Zurich −7,1%**, Oslo −4,7%, Stockholm −4,5%; Brno 0% (số nguồn dạng bậc).
- 2021 vẫn dưới 2019 ở hầu hết TP: **Hamburg −14,7%**, Birmingham −11,4%, Rennes −9,1%, London −8,8%, Vienna −7,0%, Zurich −5,0%; Oslo −3,1%, Stockholm −0,7% (gần hồi).

**Q2 — Tới 2024–2025 đã về mức 2019 chưa?**
- **Đã hồi / tăng:** **Oslo +4,2%** (2025), Luxembourg +1,6%, Montpellier −0,5% (coi như full).
- **Giảm vừa (−1,5% đến −6%):** London −5,2%, Zurich −5,5%, Stockholm −4,8%, Vienna −4,1%, Birmingham −2,7%, Barcelona −2,6%.
- **Giảm cấu trúc (< −6%, chưa hồi):** **Hamburg −13,8%**, Helsinki −10,5%, Rennes −8,8%, Bordeaux −8,5%, Valencia −6,3%, Malmö −6,1%.
- Kết luận: **Oslo/Luxembourg đã về ngang 2019; Hamburg, Helsinki, Rennes, Bordeaux còn hụt >6%; Zurich/Vienna/London/Stockholm hụt vừa 4–6%.**

**Q3 — Ngoài cú sốc COVID, có xu hướng dài hạn tăng/giảm?** (Mann–Kendall τ + Theil–Sen, chuỗi ≥8 năm, FDR Benjamini–Hochberg)
- Đa số TP nghiêng **giảm** ở cấp trạm; mạnh nhất **Hamburg −1,86 đến −2,09 %/năm** (τ ≈ −0,43…−0,47), **Helsinki −2,08 %/năm** (τ −0,47); kế đó Zurich −0,79…−1,06, London −0,95, Vienna −0,76…−0,94, Stockholm −0,87, Rennes −0,67.
- **Tăng:** **Oslo +0,36 %/năm** (τ +0,20; 27,7% trạm tăng có ý nghĩa), **Luxembourg +0,84…+0,91 %/năm** (τ +0,23…+0,28).
- **Không phát hiện xu hướng:** Montpellier (τ ≈ 0), Barcelona (τ +0,07…+0,21), Brno (dữ liệu nguồn phẳng).
- Đối chiếu **AADT vs AAWT** (5 TP): cùng chiều, AAWT giảm sâu hơn AADT một chút; tỷ số AAWT/AADT ổn định ~1,05–1,11.

---

## 5. Team 4 — Đồ thị mạng đường & đặc trưng cấu trúc

Vai trò: Tạo ra loại đặc trưng mà Team 6 không thể có từ dữ liệu gốc — vị trí của đoạn đường trong cả mạng (betweenness, degree, closeness...), tức "đoạn này nằm trên trục chính hay chỉ là nhánh cụt". Nguyên tắc: không dùng lưu lượng làm trọng số đồ thị (tránh rò rỉ) và phải kiểm tra bằng MAE xem thêm đặc trưng có giúp mô hình thật không.

![alt text](image-2.png)

**Tóm tắt output Team 4:**

- GĐ1 — dựng đồ thị `drive` từ OSM cho Zurich, Oslo, Hamburg trên polygon **FUA GHSL + buffer 2 km** (bao trọn 100% điểm đo): Zurich 58.083 nút/137.358 cạnh, Oslo 47.903/104.409, Hamburg 55.248/131.292; tỷ lệ liên thông mạnh 99,7–99,8%.
- GĐ2 — tính `betweenness_length`, `betweenness_time`, `betweenness_local_2km/5km`, `degree_avg`, `closeness_avg`, `intersection_density_300m`; nối với `traffic_clean` đạt 98,2% (Zurich 217/221), 99,2% (Oslo 854/861), 97,5% (Hamburg 355/364). Lấy mẫu betweenness k = 1.000 ổn định so k = 2.000 trên Zurich: ρ = 0,9614 (> 0,95).
- Q1 — betweenness ↔ lưu lượng: Spearman dương rõ **trong từng cấp đường** (Hamburg motorway ρ = 0,837; Oslo secondary 0,567; Zurich tertiary 0,588), tức mang thông tin ngoài `osm_type` → đáng đưa vào mô hình Team 6.
- Đầu ra: `outputs/graph/shared/graph_features.parquet` (1 dòng/`(city, location_id)`), `README.md` ghi tham số/thời gian/cách chạy lại, figures + notebook `gd1/gd2/gd3`, polygon FUA. GraphML 80–96 MiB không commit.
- Còn thiếu: **Q2** (so MAE mô hình cơ bản vs +đặc trưng đồ thị, cùng fold với Team 6) chưa làm được vì Team 6 chưa có mô hình; chưa đặt file đúng đường dẫn backend đọc; mới phủ 3/35 thành phố.

---

## 6. Team 5 — Phân tích không gian & phân cụm

Vai trò: Kiểm tra lưu lượng có tự tương quan không gian không (trạm gần nhau có giống nhau?), tìm các cụm pattern trên bản đồ — vừa cung cấp lớp hiển thị cho Team 7/8, vừa định hình cách chia train/test cho Team 6: **spatial CV thay vì random split**, để tránh đánh giá lạc quan khi các điểm gần nhau bị chia vào cả train lẫn test.

**Các câu hỏi chính và câu trả lời:**

**Q1 — Team 5 chạy cái gì, trên phạm vi nào?**
Code `assets/spatial_analysis.py` (~3.100 dòng) đã merge vào `master`, đóng gói thành một lệnh CLI chạy được: `python -m assets.spatial_analysis --input harmonized_traffic_data/traffic_clean.parquet --output outputs/2025 --cities London Madrid --year 2025`. Mẫu chuẩn theo spec 0.3: chỉ **London + Madrid, năm 2025, metric AADT**, quy về **một trạm = một dòng** (khi trùng `location_id` ưu tiên `whole_road` → `observed` → không cờ chất lượng); loại dòng `station_moved`/`same_value_copies`, giá trị không dương, geometry hỏng; tọa độ phân tích EPSG:3035, xuất ra EPSG:4326. Mỗi bước lọc đều ghi vào `sample_audit.csv` để tái lập được.

**Q2 — Lưu lượng có tự tương quan không gian không?**
**Có, ở cả hai thành phố.** Dựng spatial weights KNN k=8 (chuẩn hóa theo hàng, mỗi thành phố một ma trận), chạy Moran's I toàn cục trên `log10(AADT)` với 999 hoán vị, seed cố định: **London I = 0,109 (z ≈ 10,7), Madrid I = 0,299 (z ≈ 41,8), đều p = 0,001** — trạm gần nhau có lưu lượng giống nhau ở mức có ý nghĩa thống kê, Madrid tự tương quan mạnh hơn London rõ rệt. Bảng sensitivity cho thấy kết luận ổn định khi đổi k = 5/8/12, giữ/bỏ dòng có cờ chất lượng, loại `provider_estimated`, loại điểm near-duplicate (≤ 10 m) và dùng giá trị gốc thay log10.

**Q3 — Vùng đông/vắng nằm ở đâu trên bản đồ?**
LISA (Local Moran) phân loại từng điểm thành **HH / LL / HL / LH / Không có ý nghĩa** (alpha = 0,05 trên p hoán vị; q-value Benjamini–Hochberg báo kèm nhưng không dùng làm nhãn chính, vì 999 hoán vị cho p nhỏ nhất 1/1000 trong khi có hàng nghìn kiểm định cục bộ). Kết quả: London 224 điểm có ý nghĩa (HH 87, LL 61, HL 49, LH 27); Madrid 986 điểm (HH 418, LL 410, HL 81, LH 77) — Madrid có các vùng "đông-đông" và "vắng-vắng" đậm đặc hơn hẳn.

**Q4 — Phân cụm thế nào và vì sao chọn k đó?**
K-Means trên đúng 5 đặc trưng cố định `log_value`, `osm_lanes`, `osm_maxspeed`, `osm_oneway_implied`, `dist_to_center_km`; thiếu OSM thì impute trung vị theo thành phố kèm cờ `imputed_*`; chuẩn hóa **RobustScaler**. Thử k ∈ {3, 4, 5, 6} (n_init = 20), chấm bằng Silhouette / Calinski–Harabasz / Davies–Bouldin, nhưng **không chọn k theo Silhouette một mình**: chỉ nhận k có cụm nhỏ nhất ≥ 5% số điểm và ổn định (ARI trung bình ≥ 0,85 qua 5 seed 42–46). Cả hai thành phố chọn **k = 3**; HDBSCAN chạy kèm chỉ để đối chiếu độ nhạy, K-Means vẫn là mô hình chính.

**Q5 — Mỗi cụm nghĩa là gì?**
`cluster_profiles.csv` mô tả từng cụm trên thang gốc và đặt tên theo tercile. Ví dụ London: C0 "AADT cao, xa tâm, một chiều" (256 điểm, trung vị 54.631 xe/ngày, ~2,6 làn, 72 km/h, 85% một chiều, đường trunk) đối lập C1 "AADT thấp, cách tâm trung bình, hai chiều" (165 điểm, trung vị 1.827, đường residential); cụm còn lại 1.518 điểm. Madrid: cụm lớn nhất 3.583/4.402 điểm. Mô tả ghi rõ đây là mô tả không gian/tương quan, **không phải kết luận về ùn tắc** (AADT ≠ congestion).

**Q6 — Bàn giao cho Team 7/8 cái gì, bảo đảm chất lượng thế nào?**
4 artifact hợp đồng tại `outputs/2025/` (đã commit): `spatial_layers.geojson` (EPSG:4326, đủ 15 property Team 7 yêu cầu, key duy nhất `city + year + location_id`), `cluster_labels.parquet`, `global_moran.csv`, `cluster_profiles.csv`. Pipeline **tự kiểm định trước khi xuất** (`validate_canonical` ~20 check: cột, tính duy nhất, CRS, geometry Point hợp lệ, giá trị LISA hợp lệ, contract Team 7...) và chỉ sinh bundle `view/` — bản đồ Folium tương tác 4 lớp (AADT / Cluster / LISA / Data quality) + bảng số liệu + manifest sha256, có banner fallback khi offline — sau khi toàn bộ check pass.

**Q7 — Có rò rỉ dữ liệu vào mô hình Team 6 không?**
Không, vì đã chặn chủ động: nhãn `cluster_id`/`lisa_*` được tính từ `value` nên bị **loại khỏi feature contract của Team 6** ngay trong `feature_schema.json`, và validation có check riêng `cluster_labels_not_in_team6_features` — vi phạm thì pipeline dừng thay vì cảnh báo. Ngược lại, kết quả tự tương quan không gian chính là căn cứ để Team 6 chia train/test theo không gian (spatial CV) như nêu ở phần vai trò.

**Còn thiếu:** mới phủ **2/35 thành phố** (London, Madrid theo spec mẫu chuẩn) — cần mở rộng lên 35 TP; và cần xác nhận backend `/layers/{clusters,lisa}` đọc được 4 artifact hợp đồng đã commit (trước đây 503 chờ artifact).

---

## 7. Team 6 — Mô hình ước lượng lưu lượng AADT

![alt text](image-3.png)

---

## 8. Team 7 — Backend & cung cấp dữ liệu

**Nhánh:** `team7-backend` — thư mục `backend/`. FastAPI chỉ đọc, contract **1.3.0** (`openapi.json`, `CHANGELOG_CONTRACT.md`, `mock_samples/`).

| Endpoint | Chức năng | Trạng thái |
|---|---|---|
| `/health` | Tình trạng dịch vụ (`ok`/`degraded`) | Dữ liệu thật |
| `/cities` | Danh sách thành phố | Dữ liệu thật |
| `/traffic` | Lọc city/year/metric/flow_scope/bbox; `point`/`full`; limit ≤ 5000 | Dữ liệu thật |
| `/stats/eda` | Thống kê EDA (Team 2) | Dữ liệu thật |
| `/stats/temporal` | Xu hướng thời gian (Team 3) | 503 chờ |
| `/layers/{clusters,lisa,graph}` | Lớp GIS (Team 4/5) | 503 chờ |
| `POST /predict` | Dự báo (Team 6) | 503 chờ |

Quy ước: artifact thiếu/hỏng → **503** kèm lý do; **giá trị thiếu luôn `null`, không bao giờ 0**. Kiểm thử: **126 test passed**, `integration_check` **15/15**; benchmark `point` < 100 ms (5.000 record). Đã tích hợp Team 2: 749/749 dòng `eda_summary.json` khớp.

---

## 9. Team 8 — Frontend Dashboard & tích hợp GIS


**Đã dựng được gì:** một **dashboard giao thông dạng bản đồ (Web GIS)** để tra cứu và khám phá dữ liệu lưu lượng AADT/AAWT đã chuẩn hóa của 35 thành phố châu Âu. Giao diện chia thành **3 màn hình**:

- **Tổng quan & EDA:** dải chỉ số (số điểm đo đã tải, median/mean AADT, tỷ lệ ghép OSM, tỷ lệ đủ nhãn ML, mức thiếu số làn/tốc độ) cùng **cảnh báo chất lượng** tự động (bản ghi modelled/proxy/provider_estimated, các cờ như station_moved, same_value_copies). Kèm cụm biểu đồ mô tả: phân phối AADT thang log, AADT theo cấp đường, cơ cấu data_kind/flow_scope, thống kê cờ chất lượng, bảng EDA theo cấp đường, đường xu hướng theo năm và bảng dữ liệu đầy đủ.
- **Bản đồ:** bản đồ tương tác vẽ từng điểm đo, tô màu theo **AADT** hoặc theo **lớp phân tích** — cụm K-Means và LISA High-High/Low-Low (Team 5), độ trung tâm mạng đường như betweenness/degree/closeness (Team 4); click một điểm để xem **popup chi tiết** (giá trị, cấp đường, số làn, chất lượng, nhãn cụm/LISA, đặc trưng đồ thị). Có chú giải màu và ghi rõ vùng thiếu dữ liệu.
- **Dự báo AADT:** form nhập thuộc tính đoạn đường (thành phố, cấp đường, số làn, tốc độ, một chiều, vị trí) được sinh tự động từ mô tả mô hình của Team 6; kiểm tra đầu vào ngay trên giao diện trước khi gửi; gọi API dự báo rồi trả về AADT dự kiến kèm khoảng tham chiếu và cảnh báo (ngoài miền huấn luyện, thiếu dữ liệu).

**Tương tác chính:** bộ lọc ở thanh bên — **thành phố / năm / metric_type / flow_scope / chỉ nhãn ML** — điều khiển **đồng bộ** cả bản đồ, biểu đồ, bảng và chỉ số; bật/tắt từng lớp bản đồ và giới hạn số điểm tải về.


> Còn phụ thuộc: các tính năng xu hướng, lớp GIS và dự báo chỉ hiển thị **dữ liệu thật** khi Team 3/4/5/6 bàn giao đủ artifact và backend mở các endpoint tương ứng (hiện đang báo chưa có dữ liệu).

---

## 10. Định hướng mở rộng (dự định tương lai)

Bên cạnh bản baseline trên, Nhóm 9 hướng tới một **nền tảng dữ liệu tự động** (tích hợp DataOps & MLOps): **Mock Source Web → Web Crawler (Airflow DAG) → Data Lake (MinIO) → ETL/ELT (dbt/Spark) → Data Warehouse (PostgreSQL/TimescaleDB) → Feature Store/ML Pipeline (MLflow) → Backend API (FastAPI + Redis) → Web GIS Dashboard**. Toàn bộ luồng được **orchestrate tự động** (Airflow/Prefect: crawl → clean → train → update dashboard) và **giám sát chất lượng dữ liệu**. Các Gate được cập nhật tương ứng: **Gate A** = Mock Web + Crawler + MinIO + PostgreSQL; **Gate B** = ETL chạy được, dữ liệu sạch vào DB, API đọc DB, Data Quality có hiệu lực; **Gate C** = MLflow train xong và đẩy predictions vào DB, Frontend vẽ bản đồ từ API thật, CI/CD (GitHub Actions) pass.

---
