# F10: các yếu tố của biến động lưu lượng theo năm

Theo `PREREG_F10.md` (khóa 24/11). F10 chạy trên dữ liệu đã chốt, không có bước pipeline; kết quả chỉ dùng cho báo cáo.

## Cách chạy

```
python -m assets.station_review --input harmonized_traffic_data/traffic_clean.parquet --output <thư mục tạm>
python -m assets.drivers \
  --traffic harmonized_traffic_data/traffic_clean.parquet \
  --review <thư mục tạm>/station_review.parquet \
  --index outputs/drivers/chi_so_thanh_pho_nam.csv \
  --context outputs/context/city_year_context.csv \
  --output outputs/drivers
```

Mất khoảng 70 giây. Seed 42, 1.000 lần hoán vị, 9.999 lần bootstrap; chạy lại cho kết quả giống từng byte. `--review` để phần phân rã dùng đúng tập trạm của `chi_so_thanh_pho_nam.csv` (Long tính có bỏ `khong_nen_dung`; đã tái lập khớp từng byte).

## File

| File | Nội dung |
|---|---|
| `chi_so_thanh_pho_nam.csv` | Chỉ số lưu lượng theo năm của thành phố (Long, `assets.city_traffic_index`) |
| `phan_ra_phuong_sai.csv` | Bước 1: tỷ lệ tổng bình phương giữa các trạm, thành phố × năm, phần còn lại; theo thành phố và `tat_ca`; mẫu `tat_ca` và `bo_2020_2021`. `ty_le_thanh_pho_nam_trong_tram` là phần thành phố × năm trong phương sai bên trong trạm (chỉ để mô tả) |
| `ket_qua_f10.csv` | Bước 2: `loai = phep_thu` là 4 khối × 2 mô hình theo luật mục 6; `loai = mo_ta_4_khoi` là mô hình có cả bốn khối trên mẫu chung, chỉ để mô tả |
| `hinh_f10_khoi.png` | Mức tăng R² hiệu chỉnh và độ co giãn của từng khối |

Cách tính:
- Các khối lấy log: `fuel_real` là trung bình giá xăng và dầu thực (giá năm 2015).
- Bỏ 2020–2021.
- R² hiệu chỉnh trong thành phố theo công thức mục 5.
- Hiệu ứng cố định thành phố khử bằng cách trừ trung bình theo thành phố.
- Sai số CR1 gom theo nước, không tính bậc tự do của hiệu ứng thành phố, vì thành phố nằm trong nước.
- Wild cluster bootstrap-t: trọng số Webb, phần dư của mô hình không ràng buộc.

## Kết quả (data_version `6c4f0875dc6d`)

**Phân rã (bỏ 2020–2021, 54.874 dòng trạm × năm):**
- Giữa các trạm chiếm 98,6% tổng bình phương; cú sốc chung thành phố × năm chiếm 0,08%; phần còn lại 1,4%.
- Trong phương sai bên trong trạm, phần thành phố × năm chiếm 5,5%: thấp ở Madrid (0,1%), cao ở Hamburg, Valencia (29–32%).
- Phần lớn biến động hằng năm của một trạm là của riêng trạm đó, không phải của cả thành phố.

**Hồi quy (193 dòng, 25 thành phố, 11 nước):**

| Khối | M-chính: mức tăng / q95 hoán vị | β (KTC 95%) | Kết luận M-chính | M-năm: mức tăng | Kết luận M-năm |
|---|---|---|---|---|---|
| Giá nhiên liệu | 0,135 / 0,017 | −0,18 (−0,34; −0,03) | giải thích được | 0,019 | không đủ chắc |
| Kinh tế (GDP/người) | 0,001 / 0,011 | −0,14 (−0,34; 0,06) | không đủ chắc | 0,047 | không đủ chắc |
| Số xe/1000 dân | −0,004 / 0,002 | −0,04 (−0,14; 0,06) | không đủ chắc | 0,012 | không đủ chắc |
| Dân số | 0,208 / 0,016 | −0,70 (−1,28; −0,13) | giải thích được | 0,020 | không đủ chắc |

GDP có 162 dòng (24 thành phố), số xe có 181 dòng.

**Đọc kết quả:**
- Theo luật, giá nhiên liệu và dân số "giải thích được biến động hằng năm" trong M-chính. Khi thêm hiệu ứng năm (M-năm), cả bốn khối đều "không đủ chắc".
- Như mục 6 yêu cầu: với hiệu ứng năm, hệ số giá nhiên liệu chỉ còn dựa vào chênh lệch giữa các nước. Ở M-năm, β vẫn khoảng −0,16 nhưng khoảng tin cậy chứa 0.
- Độ co giãn theo giá nhiên liệu (−0,18) cùng dấu và cùng cỡ với tài liệu (Goodwin, Dargay, Hanly 2004: khoảng −0,1).
- Hệ số dân số âm, ngược dấu dự kiến. Dân số tăng đều qua các năm trong khi lưu lượng giảm, nên trong M-chính khối này hút xu hướng chung theo thời gian. Ở M-năm, dấu đổi lại thành dương và khoảng tin cậy rất rộng. Không nên đọc thành "dân số tăng thì lưu lượng giảm".
- Riêng hiệu ứng năm đã giải thích khoảng 37% biến động trong thành phố (R² hiệu chỉnh của mô hình nền M-năm). Phần lớn biến động hằng năm là cú sốc chung của mọi thành phố.

## Giới hạn

- Ít nước (11), ít năm; giá nhiên liệu chỉ đổi theo nước; số xe phần lớn ở cấp NUTS2 hoặc nước; dân số cấp NUTS3 (Anh: LAD).
- Chỉ số theo chuỗi trạm phụ thuộc trạm nào có mặt trong từng năm.
- Năm 2022 vài nước còn hạn chế đi lại; không có D2 nên không làm cách xử lý COVID thứ hai.
- Bốn phép thử không hiệu chỉnh cho nhiều phép thử.
- Liên hệ, không phải nhân quả.
