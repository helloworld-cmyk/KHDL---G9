# Đặc tả nhiệm vụ: Thêm tính năng thu gọn / mở rộng Sidebar

- **Mục tiêu:** Cho phép người dùng thu gọn (collapse) và mở rộng (expand) thanh điều hướng bên (Sidebar) để tối ưu không gian hiển thị cho các biểu đồ và bản đồ.
- **Thư mục đích:** `frontend-react/`

## 1. Quy chuẩn giao diện & Thư viện (Bắt buộc kế thừa)

- **Bám sát 100% UI hiện có:** Đọc component Sidebar và Layout chính hiện tại trong `frontend-react/src/`. Giữ nguyên bảng màu, font chữ, hiệu ứng hover, trạng thái active và cách chia layout tổng thể.
- **Không cài thêm package:** Sử dụng thư viện icon và styling (CSS/Tailwind) đã có sẵn trong `frontend-react/package.json`.

## 2. Yêu cầu chức năng & Hành vi UI

1. **Nút điều khiển (Toggle Button):**
   - Đặt nút thu gọn/mở rộng ở vị trí trực quan (góc trên cùng của Sidebar cạnh logo/tiêu đề hoặc ở cạnh dưới cùng của Sidebar).
   - Đổi hướng icon mũi tên/menu tương ứng với trạng thái hiện tại, kèm thuộc tính `title` hoặc tooltip hiển thị tên mục khi ở chế độ thu gọn.
2. **Trạng thái Mở rộng (Expanded - Mặc định):**
   - Hiển thị đầy đủ chiều rộng như thiết kế gốc (gồm icon + nhãn text của từng mục điều hướng).
3. **Trạng thái Thu gọn (Collapsed):**
   - Thu hẹp chiều rộng Sidebar (khoảng `64px`–`80px`), ẩn phần chữ (text label) và tiêu đề phụ, chỉ giữ lại **icon** căn giữa.
   - Đảm bảo vùng nội dung chính (Main Content) tự động giãn rộng mượt mà (`transition`) để lấp đầy khoảng trống và các component biểu đồ/bản đồ bên trong tự điều chỉnh kích thước không bị tràn viền.
4. **Lưu trạng thái (Tùy chọn gọn nhẹ):**
   - Lưu trạng thái `isCollapsed` vào `localStorage` để giữ nguyên lựa chọn của người dùng khi tải lại trang.
