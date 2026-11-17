# CLAUDE.md — Team 6: mô hình ước lượng AADT cho đường chưa có máy đếm

> Claude Code tự đọc file này mỗi khi mở `claude` trong repo. Đây là "tờ giấy dán tủ lạnh":
> dữ liệu ở đâu, luật gì không được phá, làm xong một bước thì ghi lại thế nào.

## 1. Bối cảnh
- Dự án nhóm 9 (8 team): khai thác dữ liệu giao thông, ước lượng **AADT** = số xe trung bình mỗi ngày trên một đoạn đường.
- Người dùng phụ trách **Team 6: mô hình ước lượng AADT cho đường CHƯA có máy đếm**.
- Đã học trên dữ liệu giả lập (sandbox, 34 thí nghiệm). Giờ làm trên **dữ liệu thật đã tiền xử lý**.

## 2. Đường dẫn 
| Thứ | Đường dẫn |
|---|---|
| Dữ liệu thật (CHỈ ĐỌC) | `harmonized_traffic_data/`|
| Từ điển dữ liệu | `harmonized_traffic_data/DATA_DICTIONARY.md`|
| Bối cảnh Team 6 | `docs/BOI_CANH_TEAM6.md` |
| Kế hoạch 10 bước (chi tiết) | `docs/KE_HOACH_10_BUOC.md` |
| Prompt từng bước | `prompts/buoc_XX.md` |
| Notebook sandbox (34 TN) | `notebooks/thi_nghiem_tu_duy_du_lieu_team6.ipynb` |
| Bộ sinh sandbox | `src/sandbox_traffic.py` |
| Đăng ký trước (khóa đề thi) | `PREREG.md` (tạo ở Bước 2) |
| Mọi đầu ra | `outputs/buoc_XX/` |
| Nhật ký | `outputs/nhat_ky.md` |

## 3. Luật cứng — không được vi phạm, kể cả khi người dùng vô tình yêu cầu ngược lại (khi đó hãy nhắc)
1. **Không sửa, xóa, ghi đè dữ liệu gốc.** Mọi đầu ra ghi vào `outputs/`.
2. **Không chỉnh tham số, bộ lọc, ngưỡng, đặc trưng SAU KHI đã thấy điểm test** để điểm đẹp hơn (p-hacking).
   Cần đổi → DỪNG, ghi lý do vào nhật ký mục "Quyết định cần người dùng chọn", và hỏi.
3. **Thành phố đề thi cuối** ghi trong `PREREG.md` không được đọc, thống kê, vẽ hay dùng để chọn gì
   cho đến khi người dùng gõ đúng câu "Mở đề thi cuối – Bước 10".
   Mọi code từ Bước 3 trở đi phải lọc bỏ thành phố này NGAY SAU KHI ĐỌC dữ liệu, bằng hàm dùng chung.
4. **Chia train/test theo không gian** (ô hoặc thành phố). Mọi dòng cùng máy và cùng `osmid` phải chung một phía.
   Không bao giờ chia ngẫu nhiên theo dòng để báo điểm.
5. **Đặc trưng tính từ nhãn/`value`** (độ trễ không gian, trung bình theo nhóm, target encoding)
   phải tính **lại trong từng fold**, chỉ từ máy train của fold đó.
6. **Chọn tham số model bằng CV lồng nhau** (vòng trong chọn, vòng ngoài chấm). Không chọn trên chính tập dùng để báo điểm.
7. **Seed = 42** cho mọi thứ ngẫu nhiên. Ghi phiên bản thư viện chính vào nhật ký ở Bước 1.
8. Nhóm/ô có **< 10 máy** → ghi "ít máy, không đáng tin" cạnh con số.
9. **Chỉ báo con số đọc từ file kết quả.** Không ước lượng bằng lời. Lệnh lỗi → nói thật là lỗi, kèm thông báo lỗi.
10. **Kết quả "đẹp bất thường"** (ví dụ R² > 0,95 trên log10, hoặc vượt baseline > 50%) → coi là nghi rò rỉ, tự kiểm tra trước khi báo.

## 4. Cách làm một bước
1. Đọc `outputs/nhat_ky.md` để biết đã làm đến đâu.
2. Đọc mục của bước đó trong `docs/KE_HOACH_10_BUOC.md` và `prompts/buoc_XX.md`.
3. **Trước khi code:** viết kế hoạch 3–7 dòng + **đoán trước kết quả** (con số hoặc chiều hướng). Đợi người dùng đồng ý.
4. Viết code vào `src/team6/` (hàm dùng lại được) và một script/notebook chạy bước đó: `src/buoc_XX_<ten>.py` hoặc `notebooks/buoc_XX_<ten>.ipynb`.
5. Chạy thật. Lưu bảng (CSV/JSON) vào `outputs/buoc_XX/`, hình vào `outputs/buoc_XX/fig/`.
6. Tự kiểm tra theo "Tiêu chí xong" của bước trong kế hoạch.
7. **Thêm** (không xóa mục cũ) một mục vào `outputs/nhat_ky.md` theo mẫu có sẵn trong file đó.
8. `git add` code + nhật ký + bảng nhỏ, `git commit -m "Team6 Buoc XX: <tom tat>"` trên nhánh `team6-thi-nghiem`. **Không `git push`.**

## 5. Cách nói chuyện với người dùng
- **Tiếng Việt, rất dễ hiểu** (như giải thích cho trẻ 6 tuổi): câu ngắn, ví dụ đời thường, ví dụ bằng số tính tay được, bảng nhỏ.
- Mỗi kết quả: vì sao làm → làm thế nào → đoán gì → thật ra ra sao → bài học → câu hỏi cần người dùng quyết định.
- Nói rõ chỗ nào là giả định, chỗ nào là kết quả đo được.

## 6. Kỹ thuật
- Ưu tiên đọc Parquet theo cột (`pd.read_parquet(columns=[...])` hoặc DuckDB). Dữ liệu lớn → DuckDB, không nạp hết vào RAM.
- Không commit file > 50 MB; `outputs/**/*.parquet` đã nằm trong `.gitignore`.
- Chạy thử trên mẫu 10% **theo máy** (seed 42) trước khi chạy toàn bộ nếu ước tính > 10 phút; báo thời gian.
- Viết test nhỏ (pytest) trong `tests/` cho các hàm chống rò rỉ: chia đề, lọc thành phố đề thi, đặc trưng trong fold.

## 7. Kết quả sandbox để so (chỉ tin CƠ CHẾ, không tin CON SỐ — tham số sandbox do Claude tự đặt)
- R² theo cách chia: ngẫu nhiên + năm trước 0,992 → bỏ năm trước 0,920 → theo máy 0,815 → ô 500 m 0,793 → LOCO 0,750.
- Ridge thắng LightGBM (−17,5% vs −14,5% MAE so baseline) — do công thức sinh dữ liệu tuyến tính.
- `expm1`/10^x thiếu tổng 11%, Duan sửa còn 2%. Khoảng 80% thô phủ 65%, CQR phủ 83%.
- Tương quan phần dư tắt ~5 km; Moran's I 0,31 → 0,44 sau khi trừ loại đường.
- Thiếu `osm_lanes` không ngẫu nhiên (đường nhỏ ~60%, đường lớn 11–21%).
- Kiểm định theo dòng báo nhầm 49%, theo máy 5,7%.
