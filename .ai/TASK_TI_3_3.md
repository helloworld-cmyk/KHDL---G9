# Đặc tả nhiệm vụ: TI-3.3 · Màn hình F5 (Mở rộng từ tab "Sức khỏe trạm")

- **Mục tiêu:** Mở rộng giao diện và chức năng từ tab "Sức khỏe trạm" hiện có thành màn hình F5 hoàn chỉnh (theo dõi chất lượng dữ liệu trạm & tổng quan theo thành phố).
- **Thư mục đích:** `frontend-react/`

## 1. Quy chuẩn giao diện (Bắt buộc kế thừa)

- **Mở rộng trực tiếp từ components/HealthTab:** Tìm và đọc components/HealthTab hiện có trong `frontend-react/src/`. Giữ nguyên design system (màu sắc, card, badge trạng thái, kiểu bảng, thư viện bản đồ/biểu đồ, cách gọi API) và phát triển tiếp trên nền tảng đó.
- **Không tự ý cài thêm thư viện:** Chỉ sử dụng các thư viện UI và bản đồ đã cài sẵn trong `frontend-react/package.json`.

## 2. Cấu trúc giao diện & Luồng dữ liệu F5

1. **Thanh bộ lọc (Top Bar):**
   - **Chọn thành phố (`city` - Bắt buộc):** Populate từ `GET /api/v1/cities` (mặc định chọn thành phố đầu tiên).
   - **Bộ lọc bổ sung:** Năm (`year`), Mức tin cậy (`muc_tin_cay`), Trạng thái cần kiểm tra (`can_kiem_tra`: tất cả / `true` / `false`).
2. **Phần tóm tắt đầu tab (City Summary):**
   - Gọi `GET /api/v1/quality/cities` (truyền tham số `year`).
   - Hiển thị các chỉ số tổng hợp chất lượng dữ liệu của thành phố đang chọn (hoặc bảng so sánh nhanh giữa các thành phố) ở ngay đầu tab.
3. **Khu vực chi tiết trạm (Bản đồ & Bảng đối chiếu):**
   - Gọi `GET /api/v1/quality/stations` với các tham số: `city` (bắt buộc), `year`, `muc_tin_cay`, `can_kiem_tra`, `limit`.
   - **Bản đồ trạm:** Hiển thị vị trí các trạm và phân loại màu/marker theo trường `muc_tin_cay`.
   - **Bảng danh sách trạm cần kiểm tra:** Hiển thị các trạm có `can_kiem_tra` kèm cột lý do chi tiết (`ly_do`).

## 3. Ràng buộc xử lý dữ liệu & Tài liệu API

- **Xử lý giá trị rỗng (`null`/`undefined`):** Hiển thị `"Chưa có"` (đặc biệt ở cột `ly_do` nếu trống hoặc các chỉ số thiếu), không ép kiểu thành `0`.
- **Trạng thái API:** Xử lý đầy đủ `Loading`, `Error`, và `Empty` (khi không có trạm nào khớp bộ lọc).
- **Nguồn tra cứu schema:** `backend/README.md` và `backend/openapi.json` *(Chỉ trích xuất schema request/response của đúng 3 endpoint liệt kê ở mục 2, bỏ qua toàn bộ file).*
