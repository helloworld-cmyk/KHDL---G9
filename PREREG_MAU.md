# PREREG — Đăng ký trước cách chấm điểm (Team 6)

> Viết ở Bước 2, TRƯỚC khi xây model. Người dùng tự commit. Không sửa nội dung cũ;
> nếu buộc phải đổi, thêm vào mục "Sửa đổi" ở cuối (ngày + lý do + đã thấy kết quả nào chưa).

- Ngày khóa: YYYY-MM-DD
- Người quyết định: <tên>
- Commit dữ liệu/code lúc khóa: <hash>

## 1. Thành phố đề thi cuối
- Tên: `<TEN_THANH_PHO>`
- Lý do: <số máy, cơ cấu loại đường, nhãn sạch>
- Không được đọc/thống kê/vẽ cho đến câu lệnh "Mở đề thi cuối – Bước 10".

## 2. Cách chia CV
- Kiểu: ô vuông không gian, hệ tọa độ: <EPSG:xxxx>
- Kích thước ô: <X> km (lý do: tương quan phần dư tắt ở <Y> km, Bước 1)
- Số fold: <5>; cùng `osmid` chung fold; seed 42
- Cách chia phụ để so: LOCO (bỏ từng thành phố)

## 3. Thước đo
- Chính: MAE trên log10(AADT)
- Phụ: MAPE (%) trên xe/ngày; MAE theo loại đường; độ phủ và độ rộng khoảng 80%

## 4. Baseline
- Median log10 theo `osm_type` × thành phố, fallback theo `osm_type` khi nhóm < 10 máy train

## 5. Nhãn
- Năm gốc: <YYYY>
- AAWT: <chia hệ số ... / bỏ>
- Máy một chiều không có chiều kia: <bỏ / gắn cờ>
- Ngưỡng tháng: `months_covered.isna() | months_covered >= 9`
- Gộp năm: median các năm đã quy đổi

## 6. Luật "thắng" và chọn model cuối
- Một nấc được giữ nếu giảm MAE chính ≥ <1> sd giữa các fold so với nấc trước.
- Model cuối có ích nếu giảm MAE chính ≥ <5>% so baseline trên spatial CV.
- Hòa → chọn model đơn giản hơn.

## 7. Những gì sẽ báo dù kết quả xấu
- Điểm baseline, điểm model, theo loại đường, độ phủ khoảng, kết quả đề thi cuối.

## Sửa đổi
<!-- - YYYY-MM-DD: đổi ... vì ... ; đã/chưa thấy kết quả test -->
