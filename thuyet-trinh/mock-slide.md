# Slide mock — Team 3: Biến động lưu lượng theo thời gian

**Thông điệp chính:** Sau cú sốc COVID, mức phục hồi khác nhau rõ giữa các thành phố; một số nơi vẫn hụt xa mốc 2019.

---

## Biến động giao thông: cú sốc, phục hồi và xu hướng dài hạn

![Bảng câu hỏi và chỉ số phân tích thời gian của Team 3](image-1.png)

![Heatmap biến động lưu lượng từng năm trên tập trạm cố định, output từ notebook Team 3](06_year_over_year_shock_heatmap.png)

| Cú sốc COVID (2020) | Phục hồi đến 2024–2025 | Xu hướng dài hạn |
|---|---|---|
| Barcelona **−22,4%** so với 2019 | Oslo **+4,2%**; Hamburg vẫn **−13,8%** | Hamburg giảm khoảng **1,86–2,09%/năm** |

**Kết luận:** Không thể dùng một đường xu hướng chung cho mọi thành phố — cần theo dõi mức hồi phục và xu hướng dài hạn riêng, trên cùng tập trạm để tránh sai lệch do thay đổi độ phủ.

<details>
<summary>Lời thuyết trình (~40 giây)</summary>

“Team 3 trả lời ba câu hỏi: cú sốc COVID làm lưu lượng giảm bao nhiêu, thành phố đã phục hồi về mức 2019 chưa, và xu hướng dài hạn đang tăng hay giảm. Hình đầu tóm tắt các chỉ số; heatmap thứ hai cho thấy biến động từng năm trên cùng tập trạm ổn định. Oslo đã vượt mốc khoảng 4,2%, nhưng Hamburg vẫn thấp hơn 13,8%. Cùng với cú sốc ban đầu — Barcelona giảm 22,4% năm 2020 — đây cho thấy các thành phố phục hồi rất khác nhau. Hamburg còn có xu hướng giảm dài hạn khoảng 1,9–2,1% mỗi năm, nên cần tách cú sốc ngắn hạn khỏi xu hướng dài hạn và so sánh trên cùng tập trạm.”

</details>

<sub>Figures: bảng tóm tắt từ `team3` branch (`image-1.png`); heatmap chạy trực tiếp cell tạo Hình 06 trong `notebooks/06_nam_bien_dong_lon_va_anh_huong.ipynb` trên `outputs/temporal/temporal_panel.parquet` (`data_version=6c4f0875dc6d`). Local `team3` và `origin/team3` cùng trỏ tới commit `808376afbd2bf46cb657aad5cf5e1949bb65a659`.</sub>
