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
