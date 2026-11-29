# Đặc tả tác vụ: TI-3.2 — Màn hình Bối cảnh thành phố (City Context)

## 1. Thông tin chung & Mốc thời gian

- **Repo mục tiêu:** `KHDL---G9/frontend-react`
- **Hạn hoàn thành UI + Mock:** 12:00 ngày 30/11/2026
- **Kiểm thử tích hợp (QA):** Sau release 13:00 ngày 30/11/2026 — đối chiếu số liệu trực tiếp cùng **Long (TI-4.2)**.
- **Trạng thái hiện tại:** Nhánh `master` và `team8` mới chỉ dựng khung placeholder (`PlannedScreen`). Endpoint `GET /api/v1/context/cities` hiện đang trả mã lỗi `503` cho tới khi **Minh** nối xong dữ liệu `city_context` ở backend.

## 2. Kiến trúc mã nguồn & Quy ước file

Tuân thủ đúng cấu trúc thư mục và component dùng chung của `frontend-react`:

1. **`types/index.ts`**:
   - Khai báo và export các TypeScript interface tương ứng với `CityContext`, `CityContext.years`, và `ContextYear` tham chiếu từ `backend/openapi.json`.
   - Khai báo kiểu nullable (`number | null`) đúng theo hợp đồng API để xử lý an toàn các trường thiếu dữ liệu.
2. **`services/`**:
   - Tạo/cập nhật file service gọi `GET /api/v1/context/cities` (hỗ trợ lọc theo thành phố đang chọn).
   - Chứa luôn bộ dữ liệu giả lập (`mockData`) bám sát schema trong `types/index.ts`.
   - **Cơ chế Fallback tại tầng service:** Khi API trả về `503` (Service Unavailable) hoặc lỗi kết nối trong giai đoạn chờ Minh nối `city_context`, service tự động catch lỗi và trả về `mockData` kèm cờ trạng thái (`isMock: true` hoặc tương đương) để UI hiển thị cảnh báo nhẹ, không gây crash màn hình. Khi backend release lúc 13:00, hệ thống tự động lấy dữ liệu thật mà không cần sửa code.
3. **`components/Screen` (Khung màn hình dùng chung):**
   - Kiểm tra 2 frame màn hình dùng chung có sẵn trong `components/Screen` và tái sử dụng đúng frame phù hợp để bọc màn hình TI-3.2 (thay thế `PlannedScreen`), giữ đồng bộ header, padding, trạng thái loading/empty và layout chung của toàn app.
   - Component màn hình chỉ import types từ `types/index.ts` và gọi dữ liệu từ `services/`, không hardcode mockData trực tiếp trong UI.

## 3. Yêu cầu chức năng & Hiển thị dữ liệu

Màn hình **Bối cảnh thành phố** đối chiếu xu hướng giao thông (`traffic_index`) qua các năm với các yếu tố kinh tế – xã hội – môi trường của thành phố đang chọn:

1. **Các chỉ số theo năm (`ContextYear`):**

   - Chỉ số lưu lượng giao thông (`traffic_index`)
   - Giá nhiên liệu theo năm
   - Tỷ lệ sở hữu phương tiện (`số xe / 1000 dân`)
   - Dân số (**Bắt buộc ghi chú rõ phạm vi cấp NUTS3**)
   - GDP
   - Nồng độ khí thải $NO_2$
2. **Quy tắc xử lý dữ liệu khuyết (`null` / `undefined` / `NaN`):**

   - **Trên bảng / thẻ KPI:** Bắt buộc hiển thị chuỗi `"Chưa có"`. Không hiển thị `null`, `undefined`, `-` hay `0`.
   - **Trên biểu đồ (Charts):** Không ép giá trị `null` thành `0`. Cấu hình biểu đồ ngắt điểm hoặc bỏ qua giá trị khuyết (`connectNulls={false}`) và tooltip hiển thị `"Chưa có"`.
3. **Thành phần giao diện (UI Components):**

   - **Ghi chú phạm vi dữ liệu:** Hiển thị chú thích/badge rõ ràng trên giao diện: *"Số liệu dân số được thống kê ở cấp vùng NUTS3"*.
   - **Banner trạng thái Mock (khi API trả 503):** Thông báo nhẹ nhàng khi đang dùng dữ liệu mẫu từ `services/`.
   - **Thẻ tổng quan (KPI Summary Cards):** Hiển thị số liệu của năm mới nhất có dữ liệu (hoặc năm đang chọn) kèm biến động so với năm trước.
   - **Biểu đồ đối chiếu theo năm:** Đặt `traffic_index` làm chuỗi trung tâm để đối chiếu với giá nhiên liệu, số xe/1000 dân, dân số (NUTS3), GDP và $NO_2$ theo `year`.
   - **Bảng chi tiết theo năm:** Liệt kê đầy đủ các cột chỉ số theo từng năm để phục vụ kiểm số trực tiếp cùng Long (TI-4.2) lúc 13:00.

## 4. Tiêu chí nghiệm thu (Acceptance Criteria)

- [ ] Interface `CityContext` và `ContextYear` được định nghĩa chuẩn trong `types/index.ts` khớp `backend/openapi.json`.
- [ ] Hàm gọi `GET /api/v1/context/cities`, `mockData` và logic fallback lỗi `503` nằm gọn trong thư mục `services/`.
- [ ] Tái sử dụng đúng frame màn hình dùng chung từ `components/Screen` để thay thế `PlannedScreen`.
- [ ] Mọi giá trị thiếu hiển thị đúng chữ `"Chưa có"` và không bị vẽ thành `0` trên biểu đồ.
- [ ] Có nhãn/chú thích rõ ràng: dân số cấp **NUTS3**.
