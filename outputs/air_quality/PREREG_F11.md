# PREREG F11: lưu lượng giao thông và chất lượng không khí (NO2 ven đường)

> Viết và khóa TRƯỚC khi tải dữ liệu D6, ghép cặp trạm và chạy ước lượng F11 (mục 7.6). Không sửa nội dung cũ; nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày, lý do, đã thấy kết quả nào chưa).

- Ngày khóa: 2026-11-25
- Người quyết định: Long (thống kê do Huy duyệt)
- Commit gốc lúc khóa: `63200b6` (nhánh `longt3`)
- Lúc khóa đã thấy: chỉ có `harmonized_traffic_data/traffic_clean.parquet` (`data_version = 6c4f0875dc6d`) và `outputs/quality/station_review.parquet` (F5). Chưa tải dữ liệu D6 (EEA, DEFRA), chưa biết số cặp trạm đo khí – máy đếm, chưa chạy ước lượng nào.

## 1. Câu hỏi

1. Trên những đoạn đường có máy đếm lưu lượng gần trạm đo chất lượng không khí loại "giao thông" (ven đường), nồng độ NO2 trung bình năm đổi bao nhiêu phần trăm khi lưu lượng (AADT) đổi 1% (độ co giãn)?
2. Khi giữ nguyên lưu lượng, NO2 ven đường thay đổi theo năm bao nhiêu (hiệu ứng năm — phản ánh đội xe sạch hơn và quy định khí thải)?

F11 đo **liên hệ thống kê**, không kết luận nhân quả.

## 2. Dữ liệu và bộ lọc

- **Dữ liệu lưu lượng (biến giải thích):** `harmonized_traffic_data/traffic_clean.parquet` (`data_version = 6c4f0875dc6d`), giai đoạn 2015–2025:
  - giữ dòng tổng lưu lượng theo luật Team 3 (`ml_label_ok == True`, không `TR_*`/`2W_*`, `data_kind` không phải `modelled`/`provider_estimated`, `months_covered.isna() | months_covered >= 9`, `location_id_kind == 'source_id'`, không gắn cờ `not_for_trend`, `id_not_stable_across_years`, `station_moved`, `partial_year_jan_nov`, `value > 0`);
  - ưu tiên chỉ tiêu chính của từng thành phố (`AADT` > `AAWT_as_AADT` > `AADT_weekday_proxy` > `AAWT`); giữ cùng một khóa `(city, location_id, direction, metric_type)` cho mỗi cặp trạm để tránh trộn chiều đếm giữa các năm;
  - **lọc theo F5:** bỏ các dòng `(city, location_id, year, metric_type)` được F5 (`outputs/quality/station_review.parquet`) xếp `muc_tin_cay == 'khong_nen_dung'`.
- **Dữ liệu chất lượng không khí (biến phụ thuộc, D6):** thống kê trung bình năm NO2 ($\mu\text{g/m}^3$, kèm PM2.5 nếu trạm có để báo phụ) từ **EEA Air Quality** (29 thành phố thuộc EEA gồm Na Uy, Thụy Sĩ) và **DEFRA UK-AIR** (6 thành phố Anh):
  - chỉ lấy trạm hợp lệ có tọa độ EPSG:4326 và phân loại trạm (`traffic` / `urban_background`);
  - chỉ giữ quan sát năm có giá trị NO2 dương, hữu hạn và đạt tỷ lệ thu thập hợp lệ của nguồn ($\ge 75\%$ khi nguồn có thông tin độ phủ).

## 3. Cách ghép cặp trạm đo khí – máy đếm

- Chiếu tọa độ trạm đo khí và tọa độ đại diện (`lon`, `lat`) của máy đếm sang hệ tọa độ mét **EPSG:3035**.
- Chỉ dùng trạm đo khí loại **"giao thông"** (`traffic`) cho ước lượng chính của F11 (trạm nền đô thị `urban_background` chỉ dùng cho trung bình cấp thành phố `city_year_context.csv` và kiểm tra độ nhạy).
- Ghép mỗi trạm đo khí `traffic` với máy đếm gần nhất nằm trong bán kính **$\le 200\text{ m}$**, khớp **cùng thành phố và cùng năm** (`city`, `year`). Mỗi trạm đo khí gắn với một chuỗi máy đếm chính duy nhất (chuỗi có khoảng cách gần nhất, ưu tiên số năm trùng nhiều nhất nếu đồng khoảng cách) để tránh nhân đôi quan sát NO2.
- Ghi đầy đủ danh sách cặp và khoảng cách tính bằng mét vào `outputs/air_quality/cap_tram.csv`.

## 4. Xử lý 2020–2021 và ngưỡng mẫu tối thiểu

- **Ước lượng chính:** bỏ các năm **2020 và 2021** (giai đoạn COVID-19 có nhiều thay đổi bất thường về thành phần xe và phát thải nền).
- **Kiểm tra độ nhạy (phụ, không thay kết luận chính):** chạy lại khi giữ 2020–2021 và ghi cạnh kết quả chính.
- **Ngưỡng mẫu tối thiểu:** yêu cầu có ít nhất **30 cặp trạm** độc lập (mỗi cặp có ít nhất 2 năm quan sát hợp lệ ngoài 2020–2021 để xác định biến thiên trong cặp).
  - Nếu **dưới 30 cặp trạm**: **không** kết luận từ mô hình hồi quy; chỉ trình bày bảng và biểu đồ mô tả các cặp hiện có, ghi rõ lý do trong `ket_qua_f11.csv`.

## 5. Mô hình ước lượng

Trên tập quan sát cặp trạm $p$ thuộc thành phố $c(p)$ ở năm $t$ (ngoài 2020–2021):

$$\ln(\text{NO2}_{pt}) = \alpha_p + \lambda_{c(p), t} + \beta \cdot \ln(\text{AADT}_{pt}) + \varepsilon_{pt}$$

Trong đó:
- $\alpha_p$: hiệu ứng cố định của **cặp trạm** $p$ (kiểm soát loại đường, khoảng cách tới lề đường, hẻm phố, chiều đếm cố định);
- $\lambda_{c(p), t}$: hiệu ứng cố định của **năm theo thành phố** (kiểm soát thời tiết chung, nền ô nhiễm đô thị và xu hướng đội xe theo năm của từng thành phố);
- $\beta$: **độ co giãn của NO2 ven đường theo lưu lượng** (hệ số chính cần đánh giá);
- **Kiểm tra bổ sung về xu hướng năm:** ước lượng thêm mô hình với hiệu ứng cố định cặp trạm và hiệu ứng năm chung $\lambda_t$ để báo tốc độ giảm NO2 theo năm khi giữ nguyên lưu lượng ($\hat{\lambda}_t$).
- **Sai số chuẩn:** gom cụm theo **cặp trạm** (`pair_id`, cluster-robust CR1) để xử lý tự tương quan chuỗi thời gian trong cùng cặp trạm. Seed cố định **42** cho mọi bước có yếu tố ngẫu nhiên.

## 6. Luật đánh giá ("có quan hệ")

Kết luận **"có quan hệ"** giữa lưu lượng và NO2 ven đường khi thỏa **đồng thời** tất cả điều kiện sau trên ước lượng chính (bỏ 2020–2021, $\ge 30$ cặp trạm):
1. Độ co giãn ước lượng dương: $\hat{\beta} > 0$.
2. Khoảng tin cậy 95% (tính từ sai số chuẩn gom theo cặp trạm) **không chứa 0** (tức giới hạn dưới $\text{CI}_{95,\text{low}} > 0$).

Ngược lại:
- Nếu đủ $\ge 30$ cặp nhưng không thỏa (1) hoặc (2): kết luận **"không đủ chắc"** (vẫn báo đầy đủ hệ số, CI 95%, p-value, cỡ mẫu).
- Nếu dưới 30 cặp: kết luận **"chỉ mô tả (dưới 30 cặp)"**.

## 7. Đầu ra và những gì sẽ báo dù kết quả xấu

Ghi trong `outputs/air_quality/`:
- `air_quality_stations.parquet`: thống kê năm cấp trạm đo khí (NO2, PM2.5 nếu có, loại trạm, tọa độ, `data_version`).
- `cap_tram.csv`: danh sách cặp trạm đo khí – máy đếm trong bán kính 200 m kèm khoảng cách (m) và số năm trùng nhau.
- `ket_qua_f11.csv`: kết quả mô hình chính và kiểm tra độ nhạy (gồm số cặp, số quan sát, số thành phố, $\hat{\beta}$, sai số chuẩn gom theo cặp trạm, CI 95%, $p$, hiệu ứng năm, kết luận theo mục 6, `data_version`).
- Hình minh họa trong `outputs/air_quality/fig/`.
- **Giới hạn bắt buộc ghi rõ trong báo cáo:** NO2 còn phụ thuộc thời tiết, nền ô nhiễm thành phố và tỷ lệ xe diesel; trạm đo khí và máy đếm không trùng đúng một điểm nên ghép bán kính 200 m có thể khác nhánh đường; đây là liên hệ thống kê, không phải quan hệ nhân quả.

## Sửa đổi

- **2026-12-01** *(Long thực hiện theo góp ý duyệt `TA-3.4` của Thái ngày 30/11; ghi nhận **sau khi đã thấy kết quả** trên `data_version = 6c4f0875dc6d`)*:
  1. **Làm rõ cách đếm ngưỡng `30` cặp trạm ở Mục 4:** Theo chữ gốc ("mỗi cặp có ít nhất 2 năm quan sát hợp lệ ngoài 2020–2021"), có **33 cặp**. Tuy nhiên trong mô hình chính có hiệu ứng cố định thành phố × năm ($\lambda_{c(p), t}$), 5 thành phố chỉ có 1 cặp trạm đơn lẻ (`Barcelona`, `Birmingham`, `Helsinki`, `Oslo`, `Rennes`) và 1 ô năm đơn lẻ tại `Malmo` bị hấp thụ hoàn toàn (phần dư = 0, không đóng góp vào ước lượng $\beta$), nên chỉ còn **27 cặp hiệu lực** sau khi khử singleton. Nhóm giữ theo cách đếm chặt hơn của code (**đếm theo cặp hiệu lực sau khử singleton = 27 < 30**) và **giữ nguyên kết luận chính `chi_mo_ta`** (kèm ghi chú mức tham khảo $\hat{\beta} = +0,1398$ có $\text{CI}_{95,\text{low}} = 0,00046$, $p = 0,0493$, rất sát ngưỡng 0).
  2. **Nhãn `ket_luan` cho dòng độ nhạy / bổ sung trong `ket_qua_f11.csv` và `danh_gia.csv`:** Luật `co_quan_he` ở Mục 6 chỉ áp dụng cho ước lượng chính (`chinh_bo_2020_2021`). Các dòng độ nhạy và bổ sung dùng nhãn riêng (`do_nhay_cung_chieu`, `bo_sung_cung_chieu`, `do_nhay_khong_du_chac`, `phu_chi_mo_ta`) để tránh đọc nhầm thành "F11 có quan hệ".

<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả -->
