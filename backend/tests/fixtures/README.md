# Fixture giả cho unit test

**Mọi file trong thư mục này là DỮ LIỆU GIẢ** (tên file bắt đầu bằng `FAKE_`). Thành phố `FakeCityA`/`FakeCityB` và mọi giá trị đều là bịa. Các file này chỉ dùng trong `backend/tests`: không bao giờ được đặt vào `outputs/`, không dùng khi chạy server thật hay khi demo.

| File | Mô phỏng | Cách tạo |
|---|---|---|
| `FAKE_spatial_layers.geojson` | `outputs/2025/spatial_layers.geojson` (Team 5) | `python -m backend.tests.fixtures.build_fake_fixtures` |
| `FAKE_graph_features.parquet` | `outputs/graph/graph_features.parquet` (Team 4) | cùng lệnh trên |
| `FAKE_eda_summary.json` | `outputs/eda/eda_summary.json` (Team 2) | cùng lệnh trên |
| `FAKE_temporal_panel.parquet` | `outputs/temporal/temporal_panel.parquet` (Team 3) | cùng lệnh trên |
| `FAKE_temporal_summary.json` | `outputs/temporal/temporal_summary.json` (Team 3) | cùng lệnh trên |
| `FAKE_temporal_station_trends.parquet` | `outputs/temporal/station_mann_kendall_theil_sen.parquet` (Team 3) | cùng lệnh trên |

Các fixture giữ đúng danh sách cột, thứ tự cột và kiểu dữ liệu của file thật; `data_version` là placeholder `FAKEVERSION0` và được test thay bằng fingerprint của parquet giả. Riêng fixture Team 5 được tạo bằng cùng lệnh ghi `GeoDataFrame.to_file(driver="GeoJSON")` như `run()` trong `assets/spatial_analysis.py`.