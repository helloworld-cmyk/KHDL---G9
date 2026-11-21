# Slide: Tổng quan phần việc Team 4 — Đặc trưng cấu trúc đồ thị mạng đường

**Hình chọn:** `team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_zurich.png`

![Zurich — log10(betweenness_length) + điểm đo AADT](../team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_zurich.png)

**Caption đi kèm hình:** "Mạng đường OSM của Zurich tô theo betweenness (vàng = trục huyết mạch, tím = cấp địa phương/cụt); chấm đỏ là các vị trí đo lưu lượng AADT đã nối được vào đồ thị."

*Nguồn: `team4-graph-features/outputs/graph/gd3/figures/gd3_centrality_zurich.png` — Zurich, màu = log10 betweenness_length trên đồ thị OSM `drive`, k=1000; chấm đỏ = vị trí đo AADT, kích thước ∝ log AADT.*

---

## Nội dung trên slide (5 bullet, không quá 40 từ/bullet)

1. **Mục tiêu:** biến mạng đường OSM thành **đặc trưng cấu trúc** gắn được vào bảng đo lưu lượng hiện có, làm biến giải thích cho Team 6/8.
2. **Cách làm 3 giai đoạn:** dựng đồ thị (FUA + buffer 2 km) → tính đặc trưng (betweenness, closeness, mật độ giao lộ) → kiểm định với AADT.
3. **Quy mô:** 3 thành phố (Zurich, Oslo, Hamburg), ~48–58 nghìn nút / 102–136 nghìn cạnh; khớp **97.5–99.2%** vị trí đo.
4. **Kết quả:** betweenness tương quan **dương, có ý nghĩa trong từng cấp đường** (pooled: secondary ρ = 0.605, motorway_link ρ = 0.630; Hamburg motorway ρ = 0.837) → mang thông tin **ngoài** cấp đường.
5. **Bàn giao:** `outputs/graph/graph_features.parquet` — mỗi `(city, location_id)` một dòng, kèm README tái lập đầy đủ tham số.

---

## Script nói (75–90 giây)

> "Phần của Team 4 là **lớp đặc trưng đồ thị**: từ dữ liệu OSM thô, bọn em dựng đồ thị mạng đường cho từng thành phố, rồi biến vị trí đo lưu lượng thành các **đặc trưng cấu trúc** mà model có thể dùng.
>
> Hình này là kết quả cô đọng nhất của cả quy trình. Đây là mạng đường Zurich — khoảng 58 nghìn nút, 136 nghìn cạnh — tải trong vùng FUA cộng buffer 2 km. Mỗi cạnh được tô theo **betweenness**: càng vàng là càng nhiều tuyến đi qua, tức là trục huyết mạch; càng tím là đường cụt, cấp địa phương. Chấm đỏ là các vị trí đo AADT, kích thước theo log lưu lượng.
>
> Nhìn là thấy ngay hai điều. Thứ nhất, các trục vành đai và đường nối đông–tây nổi vàng rõ — đúng trực giác giao thông. Thứ hai, điểm đo tập trung ở trung tâm, nơi mật độ đường dày, nên **nối dữ liệu là bài toán thật**, không phải chuyện hiển nhiên. Bọn em nối theo `osmid` và đạt 97.5–99.2% ở cả ba thành phố.
>
> Kết quả kiểm định: xét **trong cùng một cấp đường** để loại yếu tố 'đường to thì đông xe', betweenness vẫn tương quan dương và có ý nghĩa với AADT — mạnh nhất ở motorway, và ở bảng gộp thì secondary đạt ρ = 0.605 với n = 521. Nghĩa là biến này **không trùng** với cấp đường, nó bổ sung thông tin.
>
> Đầu ra bàn giao là `graph_features.parquet`, một dòng cho mỗi cặp thành phố–vị trí đo, kèm README ghi đủ tham số và cách chạy lại."

---

## Nếu bị hỏi (backup)

| Câu hỏi | Trả lời ngắn |
| :-- | :-- |
| Vì sao tin được betweenness xấp xỉ? | k = 1000 mẫu nguồn; kiểm tra lại với k = 2000 trên Zurich, Spearman ρ = 0.961 (ngưỡng đặt ra là > 0.95). |
| Vì sao không dùng `edge_betweenness` chính xác? | Đồ thị 136 nghìn cạnh; exact quá đắt. Đã đo: k=200 mất 81 giây, ngoại suy k=1000 khoảng 6.8 phút — chấp nhận được cho 3 thành phố. |
| Khác gì betweenness theo length và theo time? | length đo vai trò **cấu trúc**, time (dùng `speed_kph` + `travel_time`) gần hành vi hơn. Bản time cho ρ cao hơn ở hầu hết cấp đường → nên ưu tiên. |
| Sao chỉ 3 thành phố? | Đây là giai đoạn khởi động (GĐ 1–3); pipeline đã tham số hóa theo `city`, chạy lại chỉ cần đổi tên thành phố. |
| Hạn chế? | Betweenness cục bộ 2 km/5 km nhiều giá trị 0 (nhiều cạnh không nằm trên đường đi ngắn trong bán kính đó) — cần cân nhắc trước khi đưa vào model; closeness cũng là xấp xỉ bằng 500 đích mẫu. |

---

## Ghi chú thiết kế slide

- **Một hình, một thông điệp:** hình đã chứa cả "đồ thị" và "điểm đo", nên không cần thêm sơ đồ pipeline; pipeline chỉ nói bằng 1 bullet.
- **Không đưa hình scatter 4 panel** (`gd3_scatter_*.png`): panel local 2 km bị dồn về sàn −12, trông như lỗi và dễ bị hỏi khó.
- **Hình dự phòng** nếu bị hỏi "nối dữ liệu thế nào": `gd2_match_rates.png` (tỷ lệ matched 3 thành phố).
- Nếu chỉ có 30 giây: bỏ bullet 3 và đoạn nói về điểm đo, giữ nguyên câu chốt "betweenness mang thông tin ngoài cấp đường".