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
