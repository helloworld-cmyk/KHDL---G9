# Đặc tả nhiệm vụ: Đồng bộ danh sách năm (Year) theo thành phố (City)

- **Mục tiêu:** Khi người dùng chọn một thành phố khác (hoặc khi dữ liệu thành phố được cập nhật), danh sách các năm (`years`) hiển thị ở bộ lọc phải tự động cập nhật đúng theo tập năm thực tế có dữ liệu của thành phố đó.
- **Thư mục đích:** `frontend-react/`

## 1. Phạm vi đọc & Kế thừa cấu trúc

- **File trọng tâm:** `frontend-react/src/components/Sidebar.tsx` (hoặc vị trí thực tế của `Sidebar.tsx`) và `frontend-react/src/App.tsx`.
- **Giữ nguyên giao diện:** Giữ nguyên style của dropdown/select chọn thành phố và chọn năm hiện có, không cài thêm thư viện ngoài.

## 2. Yêu cầu logic & Luồng dữ liệu

1. **Lấy danh sách năm theo thành phố:**
   - Kiểm tra cách `App.tsx` và `Sidebar.tsx` đang quản lý state của `selectedCity` và `selectedYear` (qua props, Context, hay custom hook).
   - Khi `selectedCity` thay đổi hoặc dữ liệu vừa được cập nhật, lấy danh sách năm tương ứng với thành phố đó từ API (kiểm tra endpoint trả về danh sách năm của từng thành phố trong `backend/openapi.json` / `backend/README.md`, hoặc suy xuất từ metadata của endpoint `/api/v1/cities` / `/api/v1/quality/cities`).
2. **Xử lý giá trị năm đang chọn (`selectedYear`):**
   - Nếu giá trị `selectedYear` hiện tại **vẫn nằm trong** danh sách năm mới của thành phố vừa chọn $\rightarrow$ giữ nguyên `selectedYear`.
   - Nếu `selectedYear` hiện tại **không tồn tại** trong danh sách năm mới (hoặc đang rỗng) $\rightarrow$ tự động chuyển về năm mặc định hợp lệ (ưu tiên năm mới nhất trong danh sách của thành phố đó).
3. **Trạng thái biên (Edge Cases):**
   - Trong lúc đang tải danh sách năm của thành phố mới: disable ô chọn năm hoặc hiển thị trạng thái đang tải ngắn gọn để tránh người dùng chọn nhầm năm cũ.
   - Nếu thành phố chưa có dữ liệu năm nào: hiển thị trạng thái rỗng/vô hiệu hóa ô chọn năm và không gửi request lỗi với `year=undefined`.

## 3. Nguồn dữ liệu API

- Tra cứu đúng endpoint trả về danh sách thành phố / danh sách năm khả dụng trong `backend/README.md` và `backend/openapi.json` *(chỉ đọc phần schema liên quan, bỏ qua toàn bộ file)*.
