# PREREG F8: điểm nghẽn tiềm năng (khả năng thông qua, lát cắt nhỏ nhất, nút giao)

> Viết trước khi chạy đánh giá (7.3). Không sửa nội dung cũ; nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày, lý do, đã thấy kết quả nào chưa).

- Ngày khóa: 2026-11-25
- Người quyết định: Duy (F8, mục 7.3)
- Commit code/dữ liệu lúc khóa: `60293a1` (nhánh `Duy`). Mốc khóa là commit đầu tiên chứa tài liệu này.
- Lúc khóa đã thấy: khảo sát M0 trên N0 của 4 thành phố đợt 1 và thời gian max flow của London (mục 3); `capacity_table.csv` đã chốt; ghi chú M0 raw Paris/Madrid của Khanh (KH-2.5) trong `README.md`. **Chưa** có `k_factor.csv` (DU-2.3), chưa chạy M1–M4, chưa có nhãn tắc theo trạm.

## 1. Câu hỏi

- Đoạn đường và nút giao nào chạy gần giới hạn khả năng thông qua vào giờ cao điểm?
- Vùng nào của thành phố chỉ nối với phần còn lại qua vài đoạn đường, để một sự cố hay công trình ở đó làm tắc cả vùng?
- Kế hoạch năm tới nên ưu tiên theo dõi hay nâng cấp chỗ nào?

## 2. Dữ liệu và phạm vi

- **Mạng đường:** N0 trong `data/network/<city>_{edges,nodes}.parquet` (3B.9), do Khanh bàn giao. Đủ 8 thành phố: Vienna, Zurich, Hamburg, Oslo, Paris, Madrid, London, Rennes.
- **Lưu lượng:** `harmonized_traffic_data/traffic_clean.parquet`, cột AADT/AAWT, `flow_scope`. `data_version` (12 ký tự SHA-256) tính lúc chạy, không ghi cứng.
- **Khả năng thông qua:** `outputs/bottleneck/capacity_table.csv` (mục 4).
- **Nhãn tắc (M4):** ghi chú M0 raw Paris/Madrid (KH-2.5) và `nhan_tac.parquet` (KH-3.1) trong `README.md`. Nguồn nhãn: Paris `opendata_txt_2023` (`q`, `k`, `etat_trafic`); Madrid `historico` zip theo tháng (`intensidad`, `ocupacion`, `carga`, `vmed`, `error`).
- **Phạm vi đã chốt (7.3):** M1, M2, M2b cho **4 thành phố đợt 1** (Vienna, Zurich, Hamburg, Oslo); **M4 cho Paris và Madrid**; M3 ở Paris bằng lưu lượng đo thật. Chưa mở rộng ra 24 thành phố trước khi qua M4.

## 3. Khảo sát M0 (đã chạy, 25/11)

Trên N0 của 4 thành phố đợt 1 (đọc `data/network/`, `assets/network_n0.py`, network date 2026-11-23):

| Thành phố | Cạnh | Nút | có `lanes` | có `maxspeed` | có `lanes:forward` | Nút có đèn | Vòng xuyến | Cạnh vòng xuyến |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vienna | 51.161 | 22.393 | 32,4% | 89,8% | 4,6% | 384 | 161 | 884 |
| Zurich | 24.558 | 10.675 | 35,9% | 83,9% | 10,4% | 35 | 90 | 389 |
| Hamburg | 76.572 | 32.030 | 35,9% | 80,1% | 6,4% | 137 | 142 | 754 |
| Oslo | 104.389 | 47.905 | 11,4% | 47,3% | 0,5% | 337 | 684 | 4.251 |

- "Vòng xuyến" = số cụm liên thông của các cạnh `junction ∈ {roundabout, circular}` (mỗi cụm là một vòng xuyến); "Cạnh vòng xuyến" là số cạnh thuộc các cụm đó.
- `lanes` phủ 11–36% cạnh; `lanes:forward/backward` phủ rất thấp (0,5–10,4%). Vì vậy phần lớn cạnh phải suy số làn (mục 4), đánh dấu `lanes_imputed`.
- `osm_type` gặp trong 4 thành phố (theo số cạnh): `residential` 153k, `secondary` 27k, `tertiary` 26k, `unclassified` 16k, `primary` 15k, `living_street` 12k, `trunk` 2,8k, `motorway_link` 1,5k, `trunk_link` 885, `motorway` 820, `busway` 783, `primary_link` 454, `secondary_link` 450, `tertiary_link` 238, `road` 17, và vài loại lẻ (`emergency_bay`, `link`, `F`).

**Thời gian max flow cho London** (`networkx.minimum_cut`, đồ thị có hướng, gộp cạnh song song; nguồn giả = nút trong bán kính 2 km quanh tâm, đích giả = vành 8–10 km):

- 384.551 cạnh / 167.287 nút → 380.294 cạnh có hướng sau gộp (cạnh có khả năng > 0); vùng trong 2.171 nút, vành 12.006 nút.
- Lát cắt nhỏ nhất **103.100 xe/h**, 36 cạnh trong lát cắt; **8,2 giây** riêng bước min-cut (16,6 giây cả dựng đồ thị). Đủ nhanh để chạy 4 thành phố đợt 1 và London.

## 4. Khả năng thông qua (giả định, chốt ở M0)

- **Khả năng bão hòa mỗi làn `s`** theo `osm_type`, lấy từ `capacity_table.csv`, mỗi dòng có `nguon` (HCM 6th ed. hoặc HBS 2015 của Đức). Dải: cao tốc 1.800–2.200, đô thị 1.500–1.900 lúc đèn xanh.
- **Khả năng giữa đoạn** = số làn **theo hướng** × `s`.
- **Số làn:** lấy từ `lanes`, `lanes_forward`, `lanes_backward` (3B.9). Ưu tiên `lanes_forward/backward`; thiếu thì suy theo loại đường (trung vị `lanes` của loại đó trong thành phố) và đánh dấu `lanes_imputed`. Với `oneway = False`, mỗi hướng nhận nửa số làn khi không có `lanes:forward/backward`.
- **Nút có đèn** (`highway=traffic_signals`): tỷ lệ đèn xanh mỗi pha `g = (1 − L/C) / n_pha`. Mặc định `L/C = 0,1`, hai pha → `g = 0,45`. `vc_co_den = lưu lượng / (g × khả năng)` cho đoạn có ít nhất một đầu là nút có đèn.
- **Vòng xuyến** (`junction=roundabout`): khả năng mỗi hướng nhập ≈ **1.400 xe/h/làn** (HCM 6th ed., roundabout gap-acceptance), số làn vòng theo trung vị N0. M2b theo 7.3 chỉ tách **nút có đèn**; nút không đèn chỉ bị giới hạn bởi đoạn đường, nên khả năng vòng xuyến chỉ để đối chiếu, không đưa vào lát cắt.
- **Khớp `flow_scope`:** `whole_road` so với khả năng cả hai chiều; `one_direction` so với khả năng một chiều; `both_on_oneway_way` so với đường một chiều, đủ số làn; `unknown` không tính V/C.
- **Lưu lượng giờ cao điểm** `peak = K × AADT`, K là tỷ lệ giờ cao điểm trong ngày, tính theo nhóm loại đường (DU-2.3, từ raw Oslo/Zurich); dòng `AAWT` dùng K của ngày làm việc.

## 5. M1, M2, M2b

- **M1 — V/C ở trạm** cho 4 thành phố đợt 1 và Paris, Madrid: `vc_doan` (giữa đoạn) và `vc_co_den` (qua nút có đèn).
- **M2, M2b — lát cắt nhỏ nhất** cho 4 thành phố đợt 1:
  - Đồ thị có hướng từ mạng `drive`, gộp cạnh song song (cộng khả năng);
  - thêm nguồn giả nối mọi nút vùng A, đích giả nhận từ mọi nút vùng B, cạnh giả khả năng vô hạn;
  - lưu lượng tối đa = tổng khả năng lát cắt nhỏ nhất; cạnh trong lát cắt là điểm nghẽn cấu trúc.
  - **M2b:** tách mỗi nút có đèn `v` thành `v_vào → v_ra`, cạnh giữa mang khả năng nút `c_v = g × tổng khả năng bão hòa các đường dẫn vào`; chạy lại và so lát cắt (cắt dời sang nút giao nghĩa là nút giao là nơi giới hạn).
  - Bắt buộc có cả hai biến thể `chi_doan` và `co_nut`.

## 6. M3 ở Paris — luật "kiểm chứng được" (ghi trước khi chạy)

Ở giờ cao điểm, **nút có `Y > 1 − L/C`** phải có **tỷ lệ giờ tắc cao hơn các nút có đèn còn lại**, và **khoảng tin cậy bootstrap 95% của hiệu số không chứa 0**.

- Tỷ lệ giờ tắc theo trạm: độ chiếm dụng `k` trên ngưỡng của nhãn chính, hoặc `etat_trafic` ở mức tắc.
- `Y` = tổng của `y` lớn nhất trong từng pha; `y` = lưu lượng hướng / khả năng bão hòa. Hai hướng vào gần ngược nhau gom một pha (theo `bearing`).
- **Nút cổ chai ẩn:** `Y > 1 − L/C` trong khi mọi đoạn dẫn vào đều có `vc_doan < 1`.
- Không đạt luật thì **báo đúng như vậy**; danh sách nút cổ chai ẩn vẫn giữ, ghi là **chưa kiểm chứng được**.
- M0 cho thấy quá ít nút có cảm biến ở mọi hướng vào thì bỏ phần Paris, ghi lý do (KH-2.5: ~30 nút có đèn; KH-3.1: 110 nút, 23 nút có đèn ở mức đủ cảm biến).
- Ở 4 thành phố đợt 1 (theo F1, `q10`): không có nhãn tắc theo nút, nên M3 chỉ báo danh sách kèm bảng độ nhạy theo `g` và `K`.

## 7. M4 — Đánh giá (Paris, Madrid)

- **Nhãn chính:** một trạm "hay tắc" khi tỷ lệ giờ cao điểm có độ chiếm dụng **trên 30%** vượt **20%** số giờ cao điểm. Giờ cao điểm: ngày thường 7–9h và 17–19h. Số khoảng tối thiểu: Paris 100 giờ cao điểm, Madrid 400 khoảng 15 phút.
- **Nhãn phụ:** Paris `etat_trafic ≥ 3`; Madrid `carga ≥ 60` (chỉ trạm `URB`). Cả hai độc lập với giả định khả năng thông qua.
- **So sánh — precision@k** (`k = 10%` và `20%` số trạm có nhãn), năm cách xếp hạng:
  1. theo `vc_co_den` (hoặc `vc_doan` khi đoạn không có đèn);
  2. theo AADT;
  3. theo AADT / số làn;
  4. theo betweenness chia khả năng;
  5. ngẫu nhiên (đây là mốc chính).
  Mốc **AADT/làn** cho biết bảng khả năng mỗi làn và giả định về đèn có thêm thông tin không; báo cáo kết quả so với mốc này nhưng **không** thay luật "có ích".
- **Luật "có ích" của M4:** V/C hơn xếp hạng theo **AADT** ở **cả Paris và Madrid**, và **khoảng tin cậy bootstrap 95% của hiệu số không chứa 0**.
  - Hiệu số = `precision@k(V/C) − precision@k(AADT)` cho `k = 10%` và `20%`, từng thành phố.
  - Bootstrap: 10.000 lần lấy mẫu lại các trạm **trong cùng thành phố**, seed 42 (`numpy.random.default_rng(42)`); khoảng theo phân vị 2,5%–97,5%.
  - Đạt khi **cả hai** thành phố có hiệu số > 0 ở cả hai `k` **và** mọi khoảng 95% không chứa 0. Không đạt thì ghi đúng như vậy (kết quả âm vẫn báo).
- **Độ ổn định:** tương quan hạng **Spearman** của danh sách **20 điểm nghẽn đầu** khi đổi `K ± 2` điểm phần trăm, `s ± 15%`, `g` từ 0,35 tới 0,55.
- **Không có nhãn tắc:** không ghép được mã trạm raw với `location_id` hoặc với cạnh mạng đường (M0) thì chỉ trình bày M1, M2, M2b kèm độ ổn định, ghi rõ chưa kiểm chứng được với tắc thật.
- **M2, M2b:** đối chiếu định tính lát cắt với các cầu, hầm qua sông và các trục vào trung tâm.

## 8. Các cặp vùng (M2, M2b)

- **(a) Hai bờ sông:** Vienna (Danube), Hamburg (Elbe), Zurich (Limmat); thành phố đánh giá có sông: London (Thames), Paris (Seine). Lát cắt thường rơi vào cạnh có `bridge`, `tunnel`.
- **(b) Vành đai:** trung tâm (bán kính **2 km** quanh tọa độ thành phố trong `cities_metadata.csv`) với vòng ngoài (**8–10 km**).
- **(c)** Cặp vùng khác chỉ thêm khi ghi lý do trước khi chạy.

## 9. Giá trị chốt và khoảng độ nhạy

| Tham số | Giá trị chốt | Khoảng độ nhạy |
|---|---|---|
| `s` mỗi làn | theo `capacity_table.csv` | ± 15% |
| Số làn | `lanes`/`lanes_forward`/`lanes_backward`, suy theo loại khi thiếu | theo trung vị loại đường |
| `K` (tỷ lệ giờ cao điểm) | theo nhóm loại đường (DU-2.3) | ± 2 điểm phần trăm |
| `g` (tỷ lệ đèn xanh) | 0,45 (`L/C = 0,1`, hai pha) | 0,35 – 0,55 |
| Ngưỡng nhãn chính | độ chiếm dụng > 30% ở > 20% giờ cao điểm | theo KH-2.5 (giữ nguyên sau M0) |
| Ngưỡng nhãn phụ Madrid | `carga ≥ 60` | theo KH-2.5 |
| `k` precision@k | 10% và 20% số trạm | — |
| Bootstrap M4/M3 | 10.000 lần, seed 42 | — |
| Spearman top 20 | — | `K ± 2`, `s ± 15%`, `g ∈ [0,35; 0,55]` |

M2b **bắt buộc** kèm bảng độ nhạy.

## 10. Những gì sẽ báo dù kết quả xấu

- Khảo sát M0 (mục 3) và `capacity_table.csv` kèm nguồn từng dòng.
- `danh_gia.csv` với precision@k của năm cách xếp hạng (hoặc ghi rõ vì sao không có nhãn tắc), kèm khoảng bootstrap và bảng độ nhạy `do_nhay.csv`.
- `cuts_summary.csv` (M2, M2b cả hai biến thể), `vc_stations.parquet` (M1), `nodes.parquet` (M3) cho Paris (trừ khi M0 cho thấy quá ít nút đủ cảm biến).
- Kết quả M3 ở Paris theo luật mục 6; nếu không đạt, giữ danh sách nút cổ chai ẩn và ghi "chưa kiểm chứng được".
- Giới hạn (7.3): AADT là trung bình ngày còn tắc là giờ cao điểm; khả năng thông qua là giả định từ loại đường và số làn, không đo, không có chu kỳ đèn thật; máy đếm khi tắc có thể cho V/C thấp (nên cần nhãn độ chiếm dụng); max flow giả định phân tuyến tối ưu, khác cách người lái chọn; thuộc tính OSM phản ánh ngày tải, không phải năm số liệu.

## Sửa đổi

- 2026-11-25: Mục 7 (M4) — nhãn phụ Paris `etat_trafic` **không độc lập**: giá trị này chính là độ chiếm dụng `k` chia theo ngưỡng (`etat_trafic`) nên trùng với nhãn chính (độ chiếm dụng > 30% quá 20% giờ cao điểm), không phải nguồn kiểm chứng độc lập. Cách xử lý đăng ký trước khi chạy M4: Paris chỉ dùng **nhãn chính** để so precision@k; `etat_trafic` chỉ báo như kiểm tra đồng nhất (không tính là nhãn phụ độc lập). Madrid giữ `carga ≥ 60` (đại lượng khác `k`, vẫn độc lập). Chưa chạy M4 nên **chưa** thấy kết quả.
- 2026-11-25: Mục 6 (M3 Paris) — trong 110 nút `KH-3.1` có cảm biến đủ, **108 nút chỉ có 2 hướng vào**. Cách xử lý đăng ký trước: giữ đúng luật gom pha ở mục 6 — hai hướng vào gần ngược nhau (`bearing` lệch ≥ 135°) gom **một pha** nên `Y = max(y₁, y₂)`; hai hướng không gần ngược (`< 135°`) là **hai pha xung đột** nên `Y = y₁ + y₂`; nút chỉ 1 hướng vào đo được thì một pha, `Y = y`. Không vì "ít hướng vào" mà hạ `Y`: nút 2 hướng vẫn chỉ là cổ chai ẩn khi `Y > 1 − L/C` và mọi đoạn dẫn vào có `vc_doan < 1`. Chưa chạy M3 nên **chưa** thấy kết quả.
- 2026-11-25: thêm MIN_K_STATIONS = 5: nhóm loại đường dưới 5 trạm không lấy K riêng của thành phố, dùng K gộp (gop). Lý do: nhóm 1–4 trạm không đại diện (Oslo residential 1 trạm, tertiary 3 trạm). Đã thấy bảng k_factor.csv; chưa chạy M3, M4.
- 2026-11-29 (Khanh quyết, trước khi chạy M3; chưa thấy kết quả M3): mục 6 chưa ghi cách gộp theo giờ, nên chốt như sau:
  - Giờ cao điểm như mục 7: ngày thường, khoảng 7–9h và 17–19h (`gio` là giờ cuối của khoảng nên lấy `gio` 8, 9, 18, 19).
  - `y` của hướng vào = `q` / khả năng bão hòa theo hướng của cạnh N0 (`s` mỗi làn × số làn theo hướng, như M1). `Y` tính cho từng giờ cao điểm mà mọi hướng vào đều có `q`; `Y` của nút là **trung vị** qua các giờ đó.
  - `vc_doan` của hướng vào = trung vị `q` giờ cao điểm / khả năng của đoạn theo hướng.
  - Một giờ cao điểm của nút là **giờ tắc** khi **ít nhất một hướng vào** có `k > 30%` (ngưỡng nhãn chính). Tỷ lệ giờ tắc của nút = số giờ tắc / số giờ cao điểm có `k`.
  - Phép so: trong các nút có đèn, nhóm `Y > 1 − L/C` so với nhóm còn lại. Bootstrap 10.000 lần lấy mẫu lại nút trong từng nhóm, seed 42; khoảng theo phân vị 2,5–97,5%.
  - Độ nhạy theo `g` từ 0,35 tới 0,55, với ngưỡng `1 − L/C = 2g` (hai pha).
- 2026-11-30 (Khanh quyết, trước khi chạy M3 theo F1; chưa thấy kết quả M3 của 4 thành phố): mục 6 và 7.3 chưa ghi cách đổi dự báo F1 thành lưu lượng theo hướng vào nút, nên chốt như sau:
  - Hướng vào của nút là cạnh N0 có `v` = nút (N0 là đồ thị có hướng); khả năng bão hòa theo hướng như M1 (`s` mỗi làn × số làn theo hướng).
  - Lưu lượng giờ cao điểm của hướng vào `q = AADT × K × D`. `AADT` là `predicted_aadt` (dự báo trung tâm) hoặc `q10` của F1; `K` lấy từ `k_factor.csv` theo thành phố và nhóm loại đường (`metric_type = AADT`), thiếu thì dùng K gộp; `D = 0,5` khi cạnh hai chiều (`oneway = False`, AADT của F1 là tổng hai chiều), `D = 1` khi cạnh một chiều.
  - Chỉ xét nút `traffic_signals`. Nút có hướng vào nằm ngoài phạm vi F1 (không có dự báo) thì `Y` để trống.
  - `y`, `Y`, gom pha, `vc_doan` như mục 6, với một giờ cao điểm đại diện.
  - `nut_co_chai_an = chac` khi `Y` tính bằng `q10` vượt `2g` và mọi hướng vào có `vc_doan < 1` (theo dự báo trung tâm); `co_the` khi chỉ `Y` theo dự báo trung tâm vượt `2g` và mọi hướng vào có `vc_doan < 1`. Paris (lưu lượng đo thật) ghi `chac` cho nút cổ chai ẩn của mục 6.
  - Không có nhãn tắc nên không có kết luận G2: `danh_gia_m3.csv` ghi số nút `chac`, `co_the` ở `g` chốt và bảng độ nhạy `g` 0,35–0,55, `K ± 2` điểm phần trăm, `ket_luan = chi_bao_danh_sach`.
- 2026-11-30 (Khanh quyết, đã thấy kết quả M3 Paris: nút cổ chai ẩn duy nhất `206094656` là nút không có đèn): mục 6 định nghĩa nút cổ chai ẩn qua `Y` của các pha đèn, và 7.3 giới hạn M3 ở nút có đèn, nên chỉ gắn nhãn cổ chai ẩn cho nút `traffic_signals` (cột `co_den`). Theo luật này Paris có 0 nút cổ chai ẩn. Phép so của mục 6 vốn chỉ dùng nút có đèn nên kết luận `chua_kiem_chung_duoc` không đổi. Nút không có đèn vẫn giữ `Y` trong `nodes.parquet` để tra.
- 2026-11-30 (Thái quyết, TA-3.3, trước khi chạy M4; **chưa** thấy kết quả M4 nào, chỉ mới xem số trạm có nhãn của `nhan_tac.parquet` và số dòng của M1 Paris, Madrid): mục 7 chưa ghi các điểm dưới đây, nên chốt như sau:
  - **Năm:** Paris 2023 (năm duy nhất có nhãn); Madrid **2023**, cùng năm với Paris, để mỗi trạm là một dòng như luật bootstrap "lấy mẫu lại các trạm". Madrid 2022, 2024, 2025 chạy cùng cách, chỉ báo như độ nhạy, không thay kết luận.
  - **Mẫu:** `metric_type = AADT`; trạm có `nhan_chinh` khác trống; ghép được cạnh N0 và có `vc_doan` hữu hạn (bỏ `flow_scope = unknown`); **lọc theo F5** (7.3): bỏ dòng `muc_tin_cay = khong_nen_dung` của `station_review.parquet`. Năm cách xếp hạng dùng **cùng một mẫu**.
  - **Điểm xếp hạng:** (1) `vc_co_den` nếu `co_den`, ngược lại `vc_doan` (như `vc_rank_city`); (2) AADT = `peak_vph / k`; (3) AADT / `lanes_used`; (4) betweenness cạnh / `capacity_vph`; (5) ngẫu nhiên, một hoán vị `default_rng(42)`. Xếp giảm dần, hòa thì theo `location_id`.
  - **Betweenness (cách 4):** như gd1 của Team 4: betweenness cạnh lấy mẫu `k = 200` nút nguồn, seed 42, trọng số độ dài, trên đồ thị có hướng từ N0 (gộp cạnh song song, giữ cạnh ngắn nhất), chuẩn hóa mặc định của `networkx` 3.1. Cạnh của trạm là `edge_id` của M1.
  - **precision@k:** `k = round(10% × n)` và `round(20% × n)`, `n` = số trạm trong mẫu của thành phố; precision = tỷ lệ "hay tắc" trong `k` trạm đầu.
  - **Bootstrap:** mỗi lần lấy mẫu lại `n` trạm có hoàn lại trong cùng thành phố, tính lại precision@k của V/C và AADT trên mẫu đó (`k` theo `n`), lấy hiệu số; 10.000 lần, `default_rng(42)`; khoảng 2,5%–97,5%.
  - **Nhãn phụ Madrid** (`carga ≥ 60`, chỉ `URB`): báo precision@k cùng cách, không vào luật "có ích".
  - **Độ ổn định:** 20 trạm đầu theo V/C chốt; tính lại V/C với `K ± 0,02`, `s × 0,85 / 1,15`, `g = 0,35 / 0,55`; Spearman giữa hạng chốt (1–20) và hạng mới của chính 20 trạm đó trong toàn mẫu. Ghi `do_nhay.csv`.
- 2026-12-01 (DU-5.2, Q44; Duy quyết, **ghi trước khi chạy**, chưa thấy kết quả lát cắt của 4 thành phố mới): mở rộng **M2, M2b** (lát cắt nhỏ nhất) thêm **Paris, Madrid, London, Rennes** (7.3, dòng "riêng M2, M2b ... thêm Paris, Madrid, London, Rennes"). Chỉ thêm lát cắt; **không** mở rộng M1/V/C (giữ nguyên phạm vi 6 thành phố `Vienna, Zurich, Hamburg, Oslo, Paris, Madrid`) vì 7.3 chưa cho mở rộng V/C trước khi M4 qua G2.
  - **Ghi chú commit (bổ sung 2026-12-01):** nội dung Sửa đổi này và kết quả lát cắt nằm chung commit `2aaaca2` (`done du 5.2`), trái quy tắc "commit Sửa đổi trước khi chạy". Lý do: mã, tài liệu và kết quả của DU-5.2 được gộp vào cùng một commit khi nộp; không viết lại lịch sử được nên ghi rõ ở đây để người đọc biết mốc Sửa đổi không tách khỏi commit kết quả.
  - **Ghi chú sửa lỗi `cuts_summary.csv` (2026-12-01, sau khi chạy):** với London và Rennes, `n_co_may`, `observed_peak_vph`, `ty_le_da_dem` trước đây ghi `0` cho mọi lát cắt là sai (0 ngụ ý "không có máy trên lát cắt"), trong khi hai thành phố này có máy đếm nhưng nằm ngoài phạm vi M1/V-C nên không có `vc_stations` để ghép trạm. Cách xử lý: để **trống** ba cột này cho London và Rennes; ghi `data_version` của lần chạy (`6c4f0875dc6d`) trong `README.md`. Đã thấy kết quả lát cắt của 4 thành phố mới.
  - **Cặp `ring`:** giữ đúng quy tắc 4 thành phố đợt 1 — trung tâm (nút trong bán kính **2 km** quanh tâm `cities_metadata.csv`) với vành ngoài (**8–10 km**), khoảng cách trong EPSG:3035.
  - **Cặp `river`:** giữ đúng quy tắc 4 thành phố đợt 1 — mỗi nút gán bờ theo dấu tích có hướng so với **đoạn sông gần nhất**; lấy `waterway=river` theo đúng tên OSM trong khung quanh tâm: Paris **sông Seine** (OSM `La Seine`), Madrid **sông Manzanares** (OSM `Río Manzanares`), London **sông Thames** (OSM `River Thames`), Rennes **sông Vilaine** (OSM `La Vilaine`). Tải một lần bằng `python -m assets.bottleneck --output outputs/bottleneck --fetch-rivers` (ngoài `pipeline run`), cập nhật `sources/osm_rivers.geojson`.
  - **Đánh giá định tính:** như M2 cũ (7.3) — đối chiếu lát cắt với các cầu, hầm qua sông và các trục vào trung tâm; ghi tỷ lệ phần tử có `bridge`/`tunnel`.
  - **Thời gian:** đo thời gian bước `bottleneck` khi chạy 8 thành phố; **London quá 30 phút thì bỏ London** khỏi `CUT_CITIES` và ghi lý do trong `README.md`.
  - Kết quả báo cáo dù xấu: bảng max flow `ring`/`river` cho cả `chi_doan` và `co_nut` của 4 thành phố mới trong `cuts_summary.csv`, kèm giới hạn của mục 10.
  - **Giới hạn M0:** M0 (mục 3) mới khảo sát thẻ OSM của 4 thành phố đợt 1, nên độ phủ `lanes`/`maxspeed`/`traffic_signals` của Paris, Madrid, London, Rennes chưa ai khảo sát; phần lớn số làn của chúng vẫn suy theo loại đường (`lanes_imputed`).
- 2026-12-05 (Khanh quyết; sửa lỗi code, **đã thấy** kết quả lát cắt và M1 của release 3/12): hai lỗi làm sai khả năng thông qua, sửa như sau rồi chạy lại `bottleneck` và M3:
  - **Đường hai chiều bị tính hai lần (M2, M2b).** osmnx lưu mỗi đường hai chiều thành hai dòng `(u, v)` và `(v, u)` (Vienna: cả 36.616 dòng hai chiều đều có dòng ngược). Code cũ coi mỗi dòng là cả con đường: chia nửa số làn cho mỗi chiều rồi tự sinh thêm chiều ngược, nên mỗi chiều nhận khả năng gấp đôi. Từ nay dòng có dòng ngược chỉ góp khả năng theo chiều của chính nó (nửa số làn × `s`, mục 4); chiều ngược chỉ tự sinh khi N0 không có dòng ngược. `lanes:forward`/`lanes:backward` theo hướng vẽ con đường trong OSM, mà N0 không cho biết dòng nào bị đảo, nên với các cặp có hai thẻ này (≤ 8% số dòng hai chiều) mỗi chiều lấy nửa tổng số làn. `max_flow_vph` của mọi lát cắt sẽ thấp hơn bản 3/12; vị trí lát cắt có thể đổi.
  - **Trạm ghép vào làn xe buýt (M1).** 15 trạm ghép vào đoạn `busway` (Madrid 13, Paris 1, Vienna 1; trạm Vienna `1170` có V/C 3,12 vì làn buýt chỉ 2.000 xe/h). Từ nay đoạn `busway` và `bus_guideway` bị bỏ khỏi N0 khi đọc (`load_edges`): không ghép trạm (M1), không vào lát cắt (M2, M2b) và không làm đường dẫn vào nút (M3), vì xe thường không đi trên các đoạn này. Trạm từng ghép vào đó ghép sang đoạn gần nhất kế tiếp trong 20 m, hoặc không ghép được.
