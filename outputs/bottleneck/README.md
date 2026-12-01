# F8: điểm nghẽn tiềm năng

## M0: raw Paris, Madrid (KH-2.5, 25/11)

Đọc thử raw có số đo theo giờ hoặc 15 phút, để chốt cổng G1 của F8 (ghép được mã trạm của raw) và chọn ngưỡng nhãn tắc cho M4. Chỉ đọc, không chép raw ra chỗ khác.

### Paris (`datasets/France/Paris/raw/opendata_txt_2023/`)

- 68 file theo tuần, văn bản phân cách `;`, 7,1 GB; 31.428.703 dòng, mỗi dòng là một arc trong một giờ. Đọc cả năm, chỉ lấy cột cần: 105 giây.
- Cột:
  - `iu_ac`: mã arc (đoạn có cảm biến), cùng mã với `location_id` của `traffic_clean`;
  - `iu_nd_amont`, `iu_nd_aval`: nút đầu, nút cuối của arc trong mạng của Paris;
  - `t_1h`: giờ cuối của khoảng một giờ;
  - `q`: lưu lượng (xe/giờ);
  - `k`: độ chiếm dụng (%);
  - `etat_trafic`, `etat_barre`: trạng thái;
  - `dessin`: hình học dạng XML; không cần cho F8.
- `etat_trafic` không phải nhãn độc lập: đó là `k` chia theo ngưỡng.

  | Mã | Nghĩa (tài liệu Paris) | `k` quan sát | Số dòng |
  |---|---|---|---:|
  | 0 | không rõ (không có số đo) | trống | 16.597.797 |
  | 1 | thông thoáng | 0–20 | 13.076.707 |
  | 2 | gần bão hòa | 10–30 | 1.096.099 |
  | 3 | bão hòa | 30–50 | 483.886 |
  | 4 | tắc | trên 50 | 174.214 |

  Tỷ lệ giờ cao điểm có `etat_trafic` từ 3 trở lên trùng với tỷ lệ giờ có `k` > 30% (tương quan 1,0 giữa các trạm). Vì vậy nhãn phụ `etat_trafic` của Paris không thêm thông tin so với nhãn chính.
- `etat_barre`: 1 = 3.301.226 dòng, 2 = 661.430, 3 = 27.466.047. Nghĩa trong tài liệu (mở, chặn, không hợp lệ) không khớp với tỷ lệ quan sát, nên không dùng cột này.
- Thiếu số liệu:
  - 53% dòng không có `q`, 53% dòng không có `k`;
  - 3.308 mã arc có trong raw, nhưng chỉ 1.900 arc có ít nhất một giờ có số đo.
- **File trùng:** tháng 12 có hai bộ file tuần chồng nhau (ví dụ `W48_20231201_20231208` cùng `W48_20231201_20231203` và `W48_20231203_20231210`). Mỗi arc có 9.503 dòng thay vì 8.760. Khi gắn nhãn (KH-3.1) phải bỏ trùng theo `iu_ac`, `t_1h`.
- **Ghép mã trạm:** 1.887/1.887 `location_id` của Paris trong `traffic_clean` có trong raw (100%).
- **Nút có cảm biến ở mọi hướng vào**, trên mạng N0 của Paris:
  - Cách gắn: mỗi arc có số đo gắn với cạnh N0 có hướng gần trung điểm nhất, trong 20 m, lệch hướng không quá 45°. Ghép được 1.845/1.899 arc (97%), ra 1.687 cạnh có cảm biến.
  - Nút xét: nút có từ 3 nhánh đường trở lên, nằm trong bao lồi các arc, có ít nhất 2 cạnh đi vào thuộc đường lớn (`motorway`…`tertiary` và các `_link`). "Có đèn" là có nút `traffic_signals` trong 30 m.

  | Nhóm nút | Số nút | Có cảm biến ở ít nhất một hướng vào | Đủ cảm biến ở mọi hướng vào của đường lớn | Đủ ở mọi hướng vào |
  |---|---:|---:|---:|---:|
  | Mọi nút giao | 2.945 | 962 | 96 (3,3%) | 49 |
  | Nút có đèn | 838 | 275 | 29 (3,5%) | 8 |

  M3 ở Paris chỉ làm được trên khoảng 30 nút có đèn (khoảng 100 nếu tính mọi nút giao). Mức này có đủ hay không do `PREREG_F8.md` quyết định.

### Madrid (`datasets/Spain/Madrid/raw/historico/`)

- 48 file zip theo tháng (2022–2025), 3,8 GB; mỗi file một CSV phân cách `;`, mã hóa latin-1. Đọc thẳng từ zip, không giải nén ra đĩa.
- Đọc một tháng (`2025_06`: 776 MB sau giải nén, 13.004.398 dòng, 4.754 trạm): 8,5 giây. Chỉ đọc cột `id`: khoảng 8 giây một tháng.
- Cột (theo `docs/historico_estructura.pdf`):
  - `id`: mã điểm đo, không đổi;
  - `fecha`: giờ Madrid, mỗi 15 phút;
  - `tipo_elem`: `URB` (đô thị), `M30` (vành đai M-30), `C30`;
  - `intensidad`: xe/giờ quy từ 15 phút;
  - `ocupacion`: % thời gian đầu dò bị chiếm;
  - `carga`: mức tải 0 (trống) – 100 (tắc), do hệ thống đèn tính từ cường độ và độ chiếm dụng;
  - `vmed`: tốc độ trung bình, chỉ có ở M-30;
  - `error`: `N` không lỗi, `E` chất lượng mẫu chưa tốt, `S` có mẫu bị bỏ;
  - giá trị âm là không có số liệu.
- Tháng `2025_06`:
  - không có giá trị âm;
  - `carga` luôn bằng 0 ở `C30`, bằng 0 ở 7% dòng `M30` và 4,5% dòng `URB`; nhãn phụ theo `carga` chỉ dùng cho `URB`;
  - trung vị và phân vị 90%: `ocupacion` 2% và 13%; `carga` 12 và 42.
- **Ghép mã trạm:** mã trạm của raw trong tháng 6 so với `location_id` của `traffic_clean` cùng năm. Đọc cả năm thì tỷ lệ sẽ cao hơn, vì có trạm chỉ đo vài tháng.

  | Năm | Trạm trong `traffic_clean` | Có trong raw tháng 6 | Tỷ lệ |
  |---|---:|---:|---:|
  | 2022 | 4.510 | 4.125 | 91,5% |
  | 2023 | 4.699 | 4.545 | 96,7% |
  | 2024 | 4.760 | 4.683 | 98,4% |
  | 2025 | 4.775 | 4.713 | 98,7% |

### Phân phối cho ngưỡng nhãn tắc

Tỷ lệ giờ cao điểm (ngày làm việc, 7–9h và 17–19h) có độ chiếm dụng trên 30%, tính theo trạm:

| | Số trạm | Trung vị | Phân vị 75% | 90% | 95% | Trạm vượt 20% |
|---|---:|---:|---:|---:|---:|---:|
| Paris 2023 (trạm có ít nhất 100 giờ cao điểm có số đo) | 1.836 | 1,0% | 8,8% | 33,3% | 49,1% | 306 (16,7%) |
| Madrid tháng 6/2025 | 4.754 | 0,0% | 2,8% | 20,3% | 43,2% | 480 (10,1%) |

Với ngưỡng đang ghi trong kế hoạch (độ chiếm dụng trên 30% ở hơn 20% số giờ cao điểm), khoảng 10–17% số trạm được gắn nhãn "hay tắc". Mức này khớp với k = 10% và 20% của precision@k ở M4. Số Madrid mới tính trên một tháng; KH-3.1 tính lại trên cả năm.

## Nhãn tắc và lưu lượng theo giờ ở nút Paris (KH-3.1, 26/11)

Một lượt đọc raw: Paris cả năm 2023 (36 giây, đã bỏ 2.458.920 dòng trùng của tháng 12); Madrid 48 tháng 2022–2025 (10 phút). Hai file parquet không commit (`.gitignore`), đưa lên Drive của nhóm.

### `nhan_tac.parquet`

Một dòng mỗi trạm × năm.

| Cột | Nghĩa |
|---|---|
| `city`, `location_id`, `year` | khóa, cùng mã với `traffic_clean` |
| `don_vi` | `gio` (Paris) hoặc `15_phut` (Madrid): đơn vị đếm của `n_cao_diem` |
| `n_cao_diem` | số khoảng thời gian giờ cao điểm có số đo độ chiếm dụng |
| `ty_le_chiem_dung_cao` | tỷ lệ khoảng có độ chiếm dụng trên `nguong_chiem_dung` |
| `nhan_chinh` | `True` ("hay tắc") khi tỷ lệ trên vượt `nguong_ty_le` |
| `n_cao_diem_phu`, `ty_le_phu`, `nhan_phu` | như trên, theo `nhan_phu_dinh_nghia` |
| `nhan_phu_dinh_nghia` | Paris: `etat_trafic>=3`; Madrid: `carga>=60`, chỉ trạm `URB` |
| `co_trong_traffic_clean` | trạm × năm có trong `traffic_clean` |
| `data_version` | 12 ký tự SHA-256 của `traffic_clean.parquet` dùng để ghép |

- Giờ cao điểm: ngày thường (thứ Hai – thứ Sáu), 7–9h và 17–19h giờ địa phương. Chưa bỏ ngày lễ.
- Ngưỡng nhãn chính: độ chiếm dụng trên 30%, ở hơn 20% số khoảng giờ cao điểm (theo kế hoạch; giữ nguyên sau M0).
- Ngưỡng nhãn phụ của Madrid: `carga` ≥ 60, chốt ở M0. `carga` là chỉ số 0–100 của thành phố, nên ngưỡng không suy được từ khả năng thông qua.
- Số khoảng tối thiểu để có nhãn: 100 giờ cao điểm (Paris), 400 khoảng 15 phút (Madrid). Ít hơn thì nhãn để trống.
- Nhãn phụ của Paris trùng hoàn toàn với nhãn chính, vì `etat_trafic` là `k` chia theo ngưỡng (xem M0).

| Thành phố, năm | Trạm | Có nhãn chính | "Hay tắc" | Nhãn phụ `True` |
|---|---:|---:|---:|---:|
| Paris 2023 | 3.308 | 1.819 | 294 | 295 |
| Madrid 2022 | 4.532 | 4.494 | 339 | 226 |
| Madrid 2023 | 4.713 | 4.679 | 370 | 253 |
| Madrid 2024 | 4.784 | 4.722 | 410 | 248 |
| Madrid 2025 | 4.813 | 4.790 | 440 | 264 |

Madrid, mọi năm, trạm có cả hai nhãn: 459 trạm × năm cùng `True`, 975 chỉ nhãn chính `True`, 532 chỉ nhãn phụ `True`, 15.051 cùng `False`.

### `paris_node_flows.parquet`

Lưu lượng theo giờ trên các hướng vào của nút N0 ở Paris mà mọi hướng vào thuộc đường lớn đều có cảm biến; dùng cho M3 ở Paris (KH-3.3).

- Cột: `node_id`, `edge_id` (cạnh N0 đi vào nút), `iu_ac` (arc dùng cho cạnh đó), `osm_type`, `bearing` (hướng của cạnh), `co_den` (có nút `traffic_signals` trong 30 m), `gio` (giờ cuối của khoảng một giờ), `q` (xe/giờ), `k` (%), `data_version`.
- Gắn arc vào cạnh như M0 (trong 20 m, lệch hướng tối đa 45°). Một cạnh có nhiều arc thì giữ arc gần nút cuối nhất.
- Chọn nút: có từ 3 nhánh, nằm trong bao lồi các arc, có ít nhất 2 hướng vào thuộc đường lớn, và mọi hướng vào đó đều có cảm biến.
- Kết quả: 110 nút (23 nút có đèn), 223 hướng vào, 1.953.257 dòng; 39% giờ không có `q`. 108 nút chỉ có 2 hướng vào thuộc đường lớn, 1 nút có 3, 1 nút có 4. Với hai hướng gần ngược nhau, M3 gom vào một pha, nên Y chỉ là y lớn nhất. Số nút có từ 3 hướng vào đo được rất ít; `PREREG_F8.md` cần tính tới điều này.
- Số nút lệch nhẹ so với M0 (96 nút, 29 nút có đèn), vì ở đây chỉ dùng arc có số đo độ chiếm dụng trong giờ cao điểm.

Số đếm theo ngày của Madrid (cho N1b, dự phòng) lấy trong cùng lượt đọc. File này chưa đưa vào `outputs/`.

## Khảo sát M0 của DU-2.1 trên N0 (25/11)

Đọc `data/network/<city>_{edges,nodes}.parquet` (N0, 3B.9; ghi chú M0 raw Paris/Madrid ở mục đầu trang). `osm_type` = thẻ `highway`; đơn vị là cạnh.

| Thành phố | Cạnh | Nút | có `lanes` | có `maxspeed` | có `lanes:forward` | Nút có đèn | Vòng xuyến | Cạnh vòng xuyến |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vienna | 51.161 | 22.393 | 32,4% | 89,8% | 4,6% | 384 | 161 | 884 |
| Zurich | 24.558 | 10.675 | 35,9% | 83,9% | 10,4% | 35 | 90 | 389 |
| Hamburg | 76.572 | 32.030 | 35,9% | 80,1% | 6,4% | 137 | 142 | 754 |
| Oslo | 104.389 | 47.905 | 11,4% | 47,3% | 0,5% | 337 | 684 | 4.251 |

- "Vòng xuyến" = số cụm liên thông của các cạnh `junction ∈ {roundabout, circular}`; "Cạnh vòng xuyến" là số cạnh trong các cụm đó. "Nút có đèn" = `highway == traffic_signals`.
- `lanes` phủ 11–36% cạnh nên phần lớn cạnh phải suy số làn; `lanes:forward/backward` phủ 0,5–10,4%.

**Thời gian max flow cho London** (`networkx.minimum_cut`, đồ thị có hướng gộp cạnh song song, nguồn giả = bán kính 2 km quanh tâm, đích giả = vành 8–10 km): 384.551 cạnh / 167.287 nút, 380.294 cạnh có hướng khả năng > 0, vùng trong 2.171 nút, vành 12.006 nút; lát cắt nhỏ nhất **103.100 xe/h** (36 cạnh), **8,2 giây** cho bước min-cut (16,6 giây cả dựng đồ thị). Đủ nhanh để chạy cả 4 thành phố đợt 1 và London.

## `capacity_table.csv`

Khả năng bão hòa mỗi làn `s_vph_per_lane` theo `osm_type`, kèm `default_lanes` (trung vị số làn tổng của loại đó trên N0 4 thành phố đợt 1) và `nguon` từng dòng (HCM 6th ed. 2016 hoặc HBS 2015 của Đức; đối chiếu dải 7.3). Cột cố định theo 7.3, không thêm `data_version`. Luật dùng bảng ở `PREREG_F8.md` mục 4 (khả năng giữa đoạn = số làn **theo hướng** × `s`; thiếu làn thì suy theo trung vị loại và đánh dấu `lanes_imputed`).

## `PREREG_F8.md`

Đăng ký trước luật đánh giá M1–M4 (7.3): khả năng thông qua, các cặp vùng, `g`, `L/C`; luật "có ích" của M4 (V/C hơn xếp hạng theo AADT ở cả Paris và Madrid, khoảng tin cậy bootstrap 95% của hiệu số không chứa 0); luật M3 ở Paris; và khoảng độ nhạy (`K ± 2` điểm phần trăm, `s ± 15%`, `g` 0,35–0,55).

## `k_factor.csv` và `vc_stations.parquet` (DU-2.3, 25/11)

Sinh bằng `python -m assets.bottleneck`:

```bash
python -m assets.bottleneck --input harmonized_traffic_data/traffic_clean.parquet \
    --network data/network --output outputs/bottleneck
```

- `--capacity-table` mặc định là `outputs/bottleneck/capacity_table.csv`.
- `--k-factor <file>` đọc K sẵn thay vì tính từ raw theo giờ. Không truyền và không có raw theo giờ thì module dùng `k_factor.csv` đã có trong thư mục đầu ra.
- `data_version` của parquet = 12 ký tự đầu SHA-256 của `traffic_clean.parquet` lúc chạy; lần chạy này là `6c4f0875dc6d` (25/11).

### Hệ số K

- **Đơn vị:** phân số 0–1, không phải %. `peak_vph = k × AADT` (hoặc `AAWT`).
- **Định nghĩa:** mỗi trạm, mỗi ngày lấy `giờ đông nhất / tổng lưu lượng ngày`; K trạm = trung vị qua các ngày; K nhóm = trung vị qua các trạm. `AADT` dùng mọi ngày; `AAWT` chỉ thứ Hai–thứ Sáu.
- **Ngày dùng:** chỉ giữ ngày có ít nhất 22 số đo giờ. Oslo dùng mẫu 4 tuần 2023 (`hourly_sample.csv`, chỉ giờ có `coverage_percentage ≥ 90`); Zurich dùng cả năm 2024 trong `traffic_all_years.parquet`, chỉ dòng `Gemessen`. Mỗi trạm cần ít nhất 5 ngày (và 5 ngày làm việc).
- **6 nhóm loại đường** như F2 (7.2): `motorway_trunk` (motorway/trunk và `_link`), `primary`, `secondary`, `tertiary` (kèm `_link`), `residential`, `unclassified_living_street` (unclassified, living_street và các loại OSM còn lại: service, road, busway, emergency_bay, link, F…).
- **Nguồn:** `nguon = thanh_pho` cho Oslo, Zurich khi nhóm có **≥ 5 trạm**; nhóm dưới 5 trạm, hoặc thành phố không có raw theo giờ (Vienna, Hamburg, Paris, Madrid), dùng `nguon = gop` với `city = ALL` (K gộp).

K AADT (trung vị, số trạm):

| Nhóm | Oslo | Zurich | Gộp `ALL` |
|---|---|---|---|
| motorway_trunk | 0,0894 (222) | 0,0851 (8) | 0,0893 (230) |
| primary | 0,0959 (99) | 0,0742 (53) | 0,0921 (152) |
| secondary | 0,0973 (73) | 0,0844 (55) | 0,0931 (128) |
| tertiary | — (dùng gộp) | 0,0828 (80) | 0,0827 (83) |
| residential | — (dùng gộp) | 0,1081 (9) | 0,1031 (10) |
| unclassified_living_street | — (dùng gộp) | — | 0,0855 (4) |

K AAWT gần như trùng (chênh dưới 0,002); xem trực tiếp trong file. Nhóm dưới 5 trạm không ghi K thành phố mà dùng K gộp: Oslo `tertiary` (3 trạm), `residential` (1 trạm), `unclassified_living_street` (4 trạm); nhóm `residential` của Zurich 9 trạm vẫn dùng K thành phố. Lưu ý K gộp của `unclassified_living_street` cũng chỉ 4 trạm (chỉ Oslo có nhóm này) nên vẫn là mẫu nhỏ.

### V/C ở trạm (M1)

- **Phạm vi:** Vienna, Zurich, Hamburg, Oslo, Paris, Madrid; mọi năm 2015–2025; chỉ `metric_type` tổng `AADT` và `AAWT`; 1 dòng mỗi `(city, location_id, year, direction, metric_type)`. Tổng **59.384 dòng**.
- **Ghép trạm → cạnh N0:** cạnh gần nhất theo khoảng cách điểm–đoạn trong EPSG:3035, ngưỡng **20 m** (như M0 Paris). Tỷ lệ ghép 97,1–100% mỗi thành phố; 267 dòng không khớp (để trống `edge_id`, `capacity_vph`, V/C nhưng vẫn giữ dòng).
- **Khả năng thông qua:** `s_vph_per_lane` theo `capacity_table.csv`, nhân số làn **theo hướng**. Nguồn số làn: N0; thiếu thì trung vị `lanes` của loại đường trong thành phố, rồi `default_lanes` của bảng; gắn `lanes_imputed = True` khi phải suy (5.849/59.117 dòng đã ghép; 267 dòng không ghép để trống).
- **`flow_scope`:** `whole_road` và `both_on_oneway_way` so với khả năng cả hai chiều; `one_direction` so với khả năng **một chiều**, lấy trung bình số làn hai hướng khi `direction` không xác định được hướng trên cạnh N0; `unknown` không tính (132 dòng, `capacity_vph` và V/C để trống).
- **`co_den`:** cạnh có ít nhất một đầu là nút `traffic_signals`; `vc_co_den = peak / (g × capacity)` với `g = 0,45` (`L/C = 0,1`, hai pha). 8.728 dòng có đèn.
- **`vc_rank_city`:** hạng trong `(city, year, metric_type)`, xếp theo `vc_co_den` nếu `co_den` và `vc_doan` nếu không.
- **Phân phối `vc_doan`:** trung vị 0,204; phân vị 90% 0,566; 99% 1,237; lớn nhất 5,019; 2,1% dòng > 1. V/C > 1 là trạm vượt khả năng giả định (máy đếm vẫn đếm được khi tắc), không phải lỗi.

### Ghi chú và giới hạn

- **Chưa lọc theo F5:** `outputs/quality/station_review.parquet` (HU-2.2) chưa có, nên chưa áp dụng "chỉ giữ trạm `tin_cay` hoặc `dung_duoc_co_ghi_chu`" (7.3). Lọc lại khi F5 xong.
- **K mẫu nhỏ:** Oslo chỉ 4 tuần 2023, Zurich một năm 2024; nhóm dưới 5 trạm không dùng K thành phố mà lấy K gộp, nên K gộp dựa phần lớn vào Zurich.
- **Số làn OSM thưa:** `lanes` phủ 11–36% cạnh; phần lớn cạnh dùng trung vị loại đường nên `capacity_vph` là giả định, không đo.
- **Hướng một chiều:** N0 không lưu `osmid`, nên không ghép được `direction` của trạm với hướng cạnh; với `one_direction` dùng trung bình hai hướng (đã chốt 25/11). Hai chiều lệch làn lớn thì V/C ước lượng kém chính xác.
- **`vc_stations.parquet` (1,9 MB) không commit** (`.gitignore`: `outputs/**/*.parquet`); cần đưa lên Drive nhóm và ghi đường dẫn vào đây.
- `k_factor.csv` không có cột `data_version` vì cột của file đã cố định ở 7.3.

## `cuts.parquet` và `cuts_summary.csv` (DU-2.4, 25/11; mở rộng DU-5.2, 1/12)

M2, M2b (7.3) cho 4 thành phố đợt 1 (DU-2.4), mở rộng thêm **Paris, Madrid, London, Rennes** (DU-5.2, Q44; Sửa đổi `PREREG_F8.md` ngày 1/12). Chỉ mở rộng lát cắt M2/M2b; **M1/V/C giữ nguyên** 6 thành phố. Cùng lệnh với DU-2.3; không gọi mạng lúc chạy:

```bash
python -m assets.bottleneck --input harmonized_traffic_data/traffic_clean.parquet \
    --network data/network --output outputs/bottleneck
```

- Bỏ bước lát cắt: `--no-cuts`. Đổi thành phố: `--cut-cities ...` (mặc định 8 thành phố: Vienna, Zurich, Hamburg, Oslo, Paris, Madrid, London, Rennes). Lệnh `bottleneck` của pipeline (10a) không đổi; nó dùng mặc định này, nên các thành phố mới vào `cuts.parquet` mà không sửa lệnh.
- `--rivers <geojson>`: đường sông; mặc định `<output>/sources/osm_rivers.geojson`. Thiếu file thì chỉ chạy cặp vành đai, cặp sông bị bỏ qua.

### Cặp vùng (PREREG_F8 §8)

- **`ring`** (mọi TP): trung tâm = nút trong **bán kính 2 km** quanh tâm thành phố (`cities_metadata.csv`); vành ngoài = nút trong **vành 8–10 km**. Khoảng cách tính trong EPSG:3035.
- **`river`** (Vienna, Hamburg, Zurich, Paris, Madrid, London, Rennes): hai bờ sông. Mỗi nút gán bờ theo dấu tích có hướng của vectơ nút so với **đoạn sông gần nhất** (sông chiếu sang EPSG:3035). Đây là xấp xỉ nửa mặt phẳng theo đoạn gần nhất; ngoài hai đầu đoạn sông, nhãn bờ vẫn suy theo đoạn gần nhất. Oslo không có sông trong danh sách nên chỉ có cặp `ring`.

### Nguồn đường sông

- Lấy **một lần** từ OpenStreetMap qua Overpass, lưu `sources/osm_rivers.geojson` + `sources/osm_rivers.geojson.metadata.json` (URL, giấy phép ODbL 1.0, ngày tải, mã way). Tải lại (chỉ khi cần):

  ```bash
  python -m assets.bottleneck --output outputs/bottleneck --fetch-rivers
  ```

- Ngày tải **2026-12-01**; lọc `waterway=river` theo **tên đúng trên OSM**: Vienna `Donau|Danube` (19 đoạn), Hamburg `Elbe` (6), Zurich `Limmat` (3), Paris `La Seine` (93), Madrid `Río Manzanares` (29), London `River Thames` (81), Rennes `La Vilaine` (50). Lúc chạy F8 **chỉ đọc cache**, không gọi mạng; pipeline không phụ thuộc Overpass.
- **Mirror:** các endpoint cũ (`overpass-api.de`, `overpass.kumi.systems`, `overpass.private.coffee`) bị chặn từ mạng chạy ngày 1/12; lần tải này dùng mirror toàn cầu **`maps.mail.ru/osm/tools/overpass`** (đặt trước trong `OVERPASS_URLS`, vẫn giữ các endpoint cũ làm dự phòng; `timeout=(8, 200)` để endpoint bị chặn fail nhanh).
- Ngoài pipeline, đúng tinh thần M0/F2 ("lấy một lần qua Overpass, ghi ngày tải").

### Đồ thị và lát cắt

- **Đồ thị có hướng** từ N0; khả năng mỗi hướng = số làn **theo hướng** × `s` (`capacity_table.csv`); cạnh song song cùng `(u, v)` **gộp, cộng khả năng**; giữ danh sách cạnh gốc để ghi `cuts.parquet`.
- Thêm **nguồn giả** nối mọi nút vùng A và **đích giả** nhận từ mọi nút vùng B, cạnh giả khả năng vô hạn; `networkx.minimum_cut`.
- **M2b (`co_nut`)**: tách mỗi nút có đèn `v` thành `v_in → v_out` với `c_v = g × tổng khả năng các đường dẫn vào` (`g = 0,45`); nút khác `v_in → v_out` khả năng vô hạn. Nguồn nối `A_out`, đích nhận từ `B_in` để nút đầu/cuối không bị chặn bởi `c_v`.

### Kết quả (max flow, xe/giờ)

| Thành phố | ring `chi_doan` | ring `co_nut` | river `chi_doan` | river `co_nut` |
|---|---:|---:|---:|---:|
| Vienna | 132.900 | 127.605 | 32.800 | 32.800 |
| Zurich | 84.700 | 84.700 | 93.400 | 93.400 |
| Hamburg | 120.100 | 118.830 | 170.900 | 170.900 |
| Oslo | 67.200 | 65.760 | — | — |
| Paris | 138.100 | 124.785 | 721.650 | 721.650 |
| Madrid | 140.000 | 132.285 | 130.200 | 130.200 |
| London | 103.100 | 103.100 | 277.400 | 277.400 |
| Rennes | 70.850 | 69.160 | 222.750 | 222.750 |

- Ở Vienna, Hamburg, Paris, Madrid, Oslo và Rennes (`ring`), `co_nut` < `chi_doan`: thêm giới hạn nút có đèn làm giảm lưu lượng tối đa → nút giao là nơi giới hạn một phần. Zurich và London (`ring`), cùng mọi cặp `river`, hai biến thể bằng nhau: lát cắt vẫn nằm trên đoạn đường.
- Cắt `river` rơi vào cầu/hầm: Vienna 5 cạnh đều `bridge`; Hamburg 73 cạnh có 20 `bridge` + 4 `tunnel`; Zurich 43 cạnh có 36 `bridge`. Thành phố mở rộng (tỷ lệ phần tử `bridge` trên lát cắt `river`, tính trên cả hai biến thể): **Madrid 89,3%** (50/56), **London 36,2%** (92/254), **Rennes 31,5%** (80/254), **Paris 22,8%** (118/518) — phần lớn khớp "lát cắt thường rơi vào `bridge`, `tunnel`" (7.3); Paris thấp hơn vì nhãn bờ nửa mặt phẳng gần hai đầu sông kém chính xác.
- **Paris `river` > `ring` nhiều** (721.650 so 138.100): sông Seine có rất nhiều cầu nên không phải điểm nghẽn cấu trúc; lát cắt `river` trải trên 259 phần tử. London `river` (277.400) cũng cao hơn `ring` (103.100); London `ring` trùng với con số M0 (103.100) — kiểm chứng lại được.
- **Kiểm nhất quán:** tổng `capacity_vph` của các phần tử = `max_flow_vph` cho cả **30 lát cắt** (sai khác 0).
- **Thời gian (DU-5.2):** chạy cả 8 thành phố (kèm K và V/C 6 thành phố) hết **229 giây**; riêng London không quá 30 phút nên **giữ London**. Máy: MacBook (arm64), Python 3.11 trong `venv`.

### Cột đầu ra

- `cuts.parquet` (có hình học): `city`, `cut_id`, `zone_pair` (`ring`/`river`), `bien_the` (`chi_doan`/`co_nut`), **`edge_id`** (cạnh đường) **hoặc `node_id`** (cung nút của M2b), `osm_type`, `bridge`, `tunnel`, `capacity_vph`, `has_counter`, `observed_peak_vph`, `data_version`, `geometry`.
  - 7.3 ghi "`edge_id` hoặc `node_id`"; file có **cả hai cột**, mỗi dòng điền đúng một cột (cạnh → `edge_id`, cung nút → `node_id`). `geometry` là LineString (cạnh) hoặc Point (nút), EPSG:4326 (7.3: "có hình học").
- `cuts_summary.csv`: `city`, `cut_id`, `bien_the`, `max_flow_vph`, `n_phan_tu`, `n_co_may`, `observed_peak_vph`, `ty_le_da_dem`.
  - File không có cột `data_version` (cột cố định ở 7.3), nhưng `n_co_may`, `observed_peak_vph`, `ty_le_da_dem` phụ thuộc dữ liệu và file được commit lên git, nên ghi `data_version` của lần chạy ở đây: **`6c4f0875dc6d`** (12 ký tự đầu SHA-256 của `traffic_clean.parquet`, trùng `data_version` trong `cuts.parquet`).

### So với số đo

- `has_counter` / `observed_peak_vph` lấy từ `vc_stations.parquet`: cạnh có trạm ghép được thì `has_counter = True`; `observed_peak_vph` của cạnh = **peak_vph lớn nhất** qua các trạm × năm trên cạnh đó.
- `observed_peak_vph` của lát cắt = **tổng** giá trị trên các phần tử có máy; `ty_le_da_dem = tổng đo được / max_flow_vph` (phần lưu lượng tối đa được máy đếm quy về).
- Máy đếm thưa trên cạnh lát cắt nên tỷ lệ đã đếm thấp (0–14%); Vienna và Hamburg `ring` gần 0. **London và Rennes để trống `n_co_may`, `observed_peak_vph`, `ty_le_da_dem` cho mọi lát cắt** (để trống, không phải 0) vì M1/V/C không mở rộng cho hai thành phố này (7.3, chờ M4 qua G2), nên không có `vc_stations` để ghép máy. Paris (phạm vi M1 cũ) có 12–43 máy mỗi lát cắt, Madrid 8–10.

### Ghi chú và giới hạn

- **Bờ sông xấp xỉ:** nhãn bờ theo đoạn sông gần nhất là nửa mặt phẳng, không phải đường bờ thật; nút xa hai đầu sông có thể bị gán bờ theo đoạn gần nhất. Đối chiếu định tính với cầu/hầm cho kết quả hợp lý (mục trên).
- **`c_v` của M2b:** dùng tổng khả năng các hướng vào × `g` (một pha hiệu dụng), không mô hình từng pha đèn; đúng công thức 7.3 nhưng là xấp xỉ.
- **Chưa lọc F5:** `station_review.parquet` chưa có nên `has_counter`/`observed_peak_vph` chưa lọc trạm `tin_cay`.
- **Không commit parquet:** `cuts.parquet` (~90 KB) bị `.gitignore` (`outputs/**/*.parquet`); cần đưa lên Drive nhóm và ghi đường dẫn. `cuts_summary.csv` và cache sông (`sources/`, ~16 KB) commit được.
- Đường sông lấy theo tên trên OSM tại ngày tải; nếu OSM đổi hình học, tải lại `--fetch-rivers`.
- **Phạm vi mở rộng (DU-5.2):** chỉ M2/M2b (dùng khả năng thông qua, không dùng V/C). London và Rennes không có M1/V-C. Sông Manzanares của Madrid nằm phía tây thành phố nên bờ phía tây ít nút, nhưng vẫn ra lát cắt `river` (28 phần tử, 89,3% cầu); nếu một bờ rỗng thì code in `empty zone, skipped` và bỏ cặp `river` của thành phố đó.
- **Chưa khảo sát M0 cho 4 thành phố mới:** M0 (mục 3 PREREG) mới khảo sát thẻ OSM của 4 thành phố đợt 1; độ phủ `lanes`, `maxspeed`, `traffic_signals` của Paris, Madrid, London, Rennes chưa ai khảo sát, nên phần lớn số làn của chúng vẫn suy theo loại đường (`lanes_imputed`).

## M3 ở Paris (KH-3.3, 29/11)

Lệnh (chạy khoảng 12 giây, chạy lại cho kết quả giống từng byte):

```
python -m assets.f8_m3 --flows outputs/bottleneck/paris_node_flows.parquet --network data/network --capacity outputs/bottleneck/capacity_table.csv --output outputs/bottleneck
```

Theo `PREREG_F8.md` mục 6 và phần Sửa đổi 25/11, 29/11:
- giờ cao điểm là ngày thường 7–9h, 17–19h;
- `y` = `q` / khả năng bão hòa theo hướng của cạnh N0;
- pha gom theo `bearing` (lệch từ 135° là cùng pha);
- `Y` là trung vị qua các giờ mà mọi hướng vào cùng có `q`;
- một giờ là giờ tắc khi ít nhất một hướng vào có `k > 30%`.

File:
- `nodes.parquet`: 110 nút, mỗi nút một dòng (`Y`, `qua_tai`, `vc_doan_max`, `co_chai_an`, `ty_le_gio_tac`).
- `danh_gia_m3.csv`: dòng kết luận chính (`g = 0,45`) và bảng độ nhạy `g` từ 0,35 tới 0,55. Để riêng file, không ghi vào `danh_gia.csv` của M4.

Kết quả:
- 62/110 nút tính được `Y` (16/23 nút có đèn). 48 nút không có giờ nào mà mọi hướng vào cùng có `q`.
- `Y` trung vị 0,21; lớn nhất ở nút có đèn là 0,44.
- Không nút có đèn nào có `Y > 1 − L/C`, kể cả khi hạ ngưỡng xuống 0,7 (`g = 0,35`). Vì vậy luật mục 6 không so được: **chưa kiểm chứng được**.
- Nút cổ chai ẩn: 1 nút (`206094656`). Nút này không có đèn, hai pha xung đột, `Y = 1,18`, mọi đoạn dẫn vào có `vc_doan` < 0,64, tỷ lệ giờ tắc 42%. Với `g = 0,35` có 4 nút cổ chai ẩn. Danh sách vẫn giữ.
- Giới hạn: phần lớn nút chỉ có 2 hướng vào đo được, và hai hướng ngược nhau nên `Y` chỉ là `y` lớn nhất. Khả năng bão hòa lấy theo loại đường và số làn, không có chu kỳ đèn thật.

## M4: đánh giá với nhãn tắc ở Paris, Madrid (TA-3.3, Thái, 30/11)

Luật ở PREREG_F8 mục 7. Các điểm mục 7 chưa ghi được chốt ở dòng Sửa đổi 30/11 **trước khi chạy**: Madrid lấy năm 2023, lọc F5, betweenness như gd1 Team 4.

```bash
# M1 cho Paris, Madrid (vc_stations.parquet không commit)
python -m assets.bottleneck --input harmonized_traffic_data/traffic_clean.parquet \
    --network data/network --output <W> --cities Paris Madrid \
    --k-factor outputs/bottleneck/k_factor.csv --no-cuts
python -m assets.station_review --input harmonized_traffic_data/traffic_clean.parquet --output <W>
python -m assets.bottleneck_m4 --vc <W>/vc_stations.parquet \
    --labels outputs/bottleneck/nhan_tac.parquet --review <W>/station_review.parquet \
    --network data/network --output outputs/bottleneck
```

Mất khoảng 4 phút, phần lớn là betweenness và 10.000 lần bootstrap. `data_version` là `6c4f0875dc6d`.

| File | Nội dung |
|---|---|
| `danh_gia.csv` | precision@k của 5 cách xếp hạng; dòng `vc_tru_aadt` là hiệu số kèm khoảng bootstrap 95%, `ket_luan` ghi ở dòng chính; Madrid 2022, 2024, 2025 là `do_nhay_nam`; nhãn phụ Madrid là `nhan = phu_carga60` |
| `do_nhay.csv` | Spearman 20 trạm đầu theo V/C khi đổi K, s, g |
| `m4_mau.csv` | số trạm qua từng bước lọc |

**Mẫu:**

| Thành phố | M1 (AADT) | có nhãn chính | ghép nhãn | có V/C | qua F5 (mẫu) |
|---|---:|---:|---:|---:|---:|
| Paris 2023 | 1.887 | 1.819 | 1.459 | 1.456 | 1.207 |
| Madrid 2023 | 4.778 | 4.679 | 4.752 | 4.733 | 4.354 |

**Kết quả (nhãn chính, precision@k):**

| | k | Trạm hay tắc | V/C | AADT | AADT/làn | betweenness/khả năng | ngẫu nhiên |
|---|---:|---:|---:|---:|---:|---:|---:|
| Paris, 10% | 121 | 209 / 1.207 (17,3%) | 0,545 | 0,686 | 0,702 | 0,149 | 0,198 |
| Paris, 20% | 241 | | 0,456 | 0,494 | 0,477 | 0,145 | 0,178 |
| Madrid, 10% | 435 | 344 / 4.354 (7,9%) | 0,115 | 0,097 | 0,110 | 0,076 | 0,085 |
| Madrid, 20% | 871 | | 0,099 | 0,084 | 0,104 | 0,077 | 0,084 |

Hiệu V/C − AADT (KTC bootstrap 95%): Paris 10% −0,140 (−0,215; −0,050), Paris 20% −0,037 (−0,095; 0,004), Madrid 10% +0,018 (−0,014; 0,051), Madrid 20% +0,015 (−0,001; 0,031).

**Kết luận theo luật: `khong_dat`.** V/C kém AADT rõ ở Paris với k = 10%. Ở Madrid V/C nhỉnh hơn AADT nhưng cả hai khoảng tin cậy đều chứa 0.

- V/C vẫn hơn ngẫu nhiên ở cả hai thành phố. Nó thua AADT chứ không phải vô dụng.
- Ở cả hai thành phố, AADT/làn ngang hoặc hơn V/C. Phần bảng khả năng mỗi làn và giả định đèn (`g`) không thêm thông tin so với "AADT chia số làn" (M4 không tách riêng được phần nào làm kém).
- Betweenness/khả năng không hơn ngẫu nhiên ở cả hai thành phố (ngẫu nhiên chỉ là một hoán vị, seed 42).
- Ở Paris, `q` và `k` đo bằng cùng vòng cảm biến, nên AADT gắn chặt với nhãn tắc. Mốc AADT ở đây mạnh hơn bình thường.
- Madrid các năm khác: hiệu ở k = 20% là +0,020 (2022) và +0,021 (2025), khoảng tin cậy không chứa 0; k = 10% thì mọi năm đều chứa 0. Chỉ là độ nhạy, không đổi kết luận.
- Nhãn phụ Madrid (`carga ≥ 60`): AADT/làn cao nhất ở mọi năm và cả hai k; V/C và AADT xấp xỉ nhau (chênh tối đa 0,030).
- Độ ổn định top 20: K ± 0,02 và s ± 15% gần như không đổi (ρ ≥ 0,99). `g` là tham số làm danh sách đổi nhiều nhất: ρ 0,84–0,95, giữ lại 16–19/20 trạm.

**Ghi chú dữ liệu:** `traffic_clean` có dòng Madrid trùng `(location_id, year, AADT)`: 814, 157, 102, 560 dòng cho 2022–2025. Các dòng trùng khác nhau ở `ml_label_ok`, `flow_scope` và thuộc tính OSM, nên `vc_stations.parquet` của M1 cũng trùng theo. Năm 2023, toàn bộ trạm trùng bị F5 xếp `khong_nen_dung`. `bottleneck_m4` kiểm không còn trạm trùng trong mẫu, và nếu còn thì dừng.
