# Fixture giả cho unit test

**Mọi file trong thư mục này là DỮ LIỆU GIẢ** (tên file bắt đầu bằng `FAKE_`). Thành phố `FakeCityA`/`FakeCityB` và mọi giá trị đều là bịa. Các file này chỉ dùng trong `backend/tests`: không bao giờ được đặt vào `outputs/`, không dùng khi chạy server thật hay khi demo.

| File | Mô phỏng | Cách tạo |
|---|---|---|
| `FAKE_spatial_layers.geojson` | Định dạng của `outputs/2025/spatial_layers.geojson` (Team 5) | `python -m backend.tests.fixtures.build_fake_fixtures`. Dùng cùng danh sách cột, kiểu dữ liệu và lệnh ghi (`GeoDataFrame.to_file(driver="GeoJSON")`) như `run()` trong `assets/spatial_analysis.py` |

Định dạng này **suy ra từ mã nguồn của Team 5, chưa đối chiếu với file thật** vì Team 5 chưa bàn giao. Khi có file thật, cần so lại và cập nhật fixture nếu khác.
