# PREREG F10: các yếu tố của biến động lưu lượng theo năm

> Viết trước khi chạy F10 (7.7). Không sửa nội dung cũ; nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày, lý do, đã thấy kết quả nào chưa).

- Ngày khóa: 2026-11-24
- Người quyết định: Khanh (thống kê do Huy duyệt, HU-3.2)
- Commit lúc khóa: `764c0f9` (nhánh `khanh`)
- Lúc khóa đã thấy: độ phủ giá nhiên liệu và thời tiết của `context_crawl build` (đủ 35 thành phố × 2015–2025). Chưa có `chi_so_thanh_pho_nam.csv`, chưa có số xe, dân số, GDP, chưa chạy hồi quy nào.

## 1. Câu hỏi

Lưu lượng của thành phố tăng hay giảm theo năm đi cùng giá nhiên liệu, kinh tế, số xe, dân số tới mức nào. F10 mô tả liên hệ, không kết luận nhân quả.

## 2. Dữ liệu

- **Biến phụ thuộc** `y_ct`: `log_index` trong `outputs/drivers/chi_so_thanh_pho_nam.csv` (LO-2.2). Đó là chỉ số lưu lượng theo năm của thành phố c, tính trên chuỗi trạm theo luật của Team 3: bỏ `not_for_trend` và `id_not_stable_across_years`. Khi F5 đã có thì bỏ thêm dòng `khong_nen_dung`.
- **Biến giải thích**: `city_year_context.csv` do `context_crawl build` ghi ra. Ghép theo `city`, `year`, cùng năm, không trễ.
- **Thành phố**: mọi thành phố có trong `chi_so_thanh_pho_nam.csv` (khoảng 24).
- **Năm**: mọi năm có chỉ số từ 2015 tới năm cuối có số liệu.

## 3. Bốn khối chính

Mỗi khối một biến, lấy log tự nhiên:

| Khối | Biến | Cột của `city_year_context.csv` | Dấu dự kiến |
|---|---|---|---|
| Giá nhiên liệu | `log(fuel_real)`, với `fuel_real` = trung bình của `fuel_petrol_real` và `fuel_diesel_real` (EUR/l, giá năm 2015) | D3 | âm |
| Kinh tế | `log(gdp_per_capita_real)` | D5 | dương |
| Số xe | `log(cars_per_1000)` | D4 | dương |
| Dân số | `log(population)` | D1b | dương |

Dấu dự kiến chỉ để đối chiếu với tài liệu (Goodwin, Dargay, Hanly 2004: khoảng −0,1 theo giá, +0,2 theo thu nhập). Dấu không phải điều kiện của luật đánh giá.

Không dùng NO2 làm biến giải thích; thời tiết, ngày lễ, phong tỏa là khối dự phòng (mục 8).

## 4. Xử lý 2020–2021

- **Ước lượng chính:** bỏ các năm 2020 và 2021.
- **Năm 2022:** giữ lại, ghi rõ trong báo cáo là vài nước vẫn còn hạn chế đi lại.
- **Cách thứ hai** (giữ 2020–2021 và thêm khối phong tỏa D2) chỉ làm khi có D2. Khi đó báo riêng, không thay kết luận của ước lượng chính.

## 5. Mô hình

**Bước 1: phân rã phương sai.** Trên dòng AADT của các trạm trong chuỗi (cùng bộ lọc với mục 2):

`log AADT_st = α_s + γ_c(s),t + ε_st`

Báo tỷ lệ tổng bình phương của ba phần:
- giữa các trạm (`α_s`);
- cú sốc chung của thành phố theo năm (`γ_ct`);
- phần còn lại.

Các phần tính theo thứ tự trạm trước, rồi thành phố × năm. Phần thứ hai là phần F10 có thể giải thích. Đầu ra: `phan_ra_phuong_sai.csv`.

**Bước 2: hồi quy theo thành phố × năm** (`y_ct` như ở mục 2):
- **Mô hình chính (M-chính):** `y_ct = μ_c + β·x_ct + u_ct`, có hiệu ứng cố định thành phố.
- **Mô hình kiểm tra (M-năm):** thêm hiệu ứng cố định năm, `y_ct = μ_c + λ_t + β·x_ct + u_ct`.
- **Phép thử từng khối:** so mô hình nền với mô hình nền cộng một khối. Mô hình nền của M-chính chỉ có hiệu ứng cố định thành phố; của M-năm có hiệu ứng thành phố và năm.
- **Mẫu của mỗi phép thử:** mọi dòng có cả `y_ct` và biến của khối đó. Năm thiếu biến của khối thì bỏ khỏi phép thử của khối đó; ghi số dòng, số thành phố, số nước dùng được.
- **Báo thêm:** mô hình có cả bốn khối trên mẫu chung (dòng có đủ bốn khối), kèm hệ số từng khối. Mô hình này chỉ để mô tả.
- **R² hiệu chỉnh trong thành phố:** R² của `y_ct` sau khi trừ trung bình theo thành phố, hiệu chỉnh theo số bậc tự do, có tính các hiệu ứng cố định:

  `R²_adj = 1 − [SSR / (n − G − p)] / [SST_trong / (n − G)]`

  Ở đây `G` là số thành phố, `p` là số tham số còn lại (biến của khối, và hiệu ứng năm ở M-năm). Mức tăng của khối là `R²_adj` của mô hình có khối trừ `R²_adj` của mô hình nền, trên cùng mẫu.

## 6. Luật đánh giá

Một khối được coi là **"giải thích được biến động hằng năm"** khi đạt **cả hai** điều trong M-chính:
1. **Mức tăng R² hiệu chỉnh** từ 5 điểm phần trăm trở lên (≥ 0,05).
2. **Hoán vị:** mức tăng thật lớn hơn phân vị 95% của mức tăng khi hoán vị.
   - Mỗi lần hoán vị xáo giá trị của khối giữa các năm trong cùng một thành phố (không xáo giữa các thành phố); làm 1.000 lần, seed 42 (`numpy.random.default_rng(42)`).
   - Báo p = (1 + số lần hoán vị có mức tăng ≥ mức tăng thật) / 1.001.

Không đạt một trong hai điều thì ghi **"không đủ chắc"**. Kết quả này được báo như mọi kết quả khác (Q29).

Thêm:
- **M-năm:** áp cùng luật và báo cạnh M-chính. Kết luận chính theo M-chính. Nếu M-năm cho kết luận khác thì ghi rõ: với hiệu ứng năm, hệ số giá nhiên liệu chỉ còn dựa vào chênh lệch giữa các nước.
- **Số mẫu tối thiểu:** khối nào có dưới 50 dòng hoặc dưới 10 thành phố thì không thử, ghi **"không đủ dữ liệu"**.
- Không hiệu chỉnh cho nhiều phép thử (4 khối); ghi rõ điều này trong báo cáo.

## 7. Độ co giãn và sai số chuẩn

- **Độ co giãn:** là `β` của từng khối trong M-chính và M-năm (biến đã lấy log, nên `β` là độ co giãn).
- **Sai số chuẩn:** gom theo **nước**, vì giá nhiên liệu chỉ đổi theo nước (khoảng 13 nước).
- **Khoảng tin cậy 95%:** wild cluster bootstrap theo nước.
  - trọng số Webb 6 điểm; 9.999 lần lặp; seed 42;
  - phần dư của mô hình không ràng buộc;
  - khoảng theo phân vị của thống kê t bootstrap (bootstrap-t).
- Báo kèm sai số chuẩn gom cụm CR1 để tham khảo.
- Độ co giãn và khoảng tin cậy để mô tả; không phải điều kiện của luật ở mục 6.

## 8. Phần dự phòng (chỉ làm khi còn thời gian)

- **Khối thời tiết** (`rain_days_1mm`, `snow_days`, `temp_mean_c`, không lấy log) và **khối ngày lễ** (`holidays_workday`): áp đúng luật ở mục 6. Dự kiến không đạt.
- **Khối phong tỏa** (D2) cho cách xử lý COVID thứ hai: như mục 4.
- **F10b, N1b:** theo 7.7; luật riêng ghi bổ sung vào file này trước khi chạy.

## 9. Những gì sẽ báo dù kết quả xấu

- `phan_ra_phuong_sai.csv`.
- `ket_qua_f10.csv`, mỗi khối × mô hình (M-chính, M-năm) một dòng, gồm:
  - R² hiệu chỉnh của mô hình nền và mô hình có khối, mức tăng;
  - p hoán vị, phân vị 95% của mức tăng khi hoán vị;
  - hệ số, khoảng tin cậy 95% wild bootstrap, sai số CR1;
  - số dòng, số thành phố, số nước;
  - kết luận theo mục 6.
- Hệ số của mô hình có cả bốn khối.
- Giới hạn: ít nước, ít năm; biến ở mức nước hoặc vùng; chỉ số theo chuỗi trạm phụ thuộc trạm có mặt trong từng năm; liên hệ, không phải nhân quả.

## Sửa đổi

<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả -->
