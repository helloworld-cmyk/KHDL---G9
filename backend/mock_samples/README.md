# Response mẫu cho Team 8

Các file trong thư mục này là response mẫu của contract API v1 (xem `backend/CHANGELOG_CONTRACT.md` và `backend/openapi.json`). Sinh lại bằng lệnh sau, chạy từ gốc repo:

```powershell
.\.venv-311\Scripts\python.exe -m backend.scripts.build_mock_samples
```

| File | Request tương ứng | Nguồn |
|---|---|---|
| `cities.json` | `GET /api/v1/cities` | **Dữ liệu thật** của Team 1 (`quality_by_city.csv`, `cities_metadata.csv`, `traffic_clean.parquet`) |
| `traffic.json` | `GET /api/v1/traffic?city=London&year=2025&limit=20` | **Dữ liệu thật** của Team 1 (`traffic_clean.parquet`). `total = 6135`, `truncated = true` |
| `stats_eda.json` | `GET /api/v1/stats/eda?city=London` | **Dữ liệu thật** của Team 2 (`outputs/eda/eda_summary.json`). Lưu ý: không có `min`, `missing_rate`, `data_kind_breakdown` (xem `CHANGELOG_CONTRACT.md` 1.3.0) |
| `layers_clusters.geojson` | phần `data` của `GET /api/v1/layers/clusters?city=London&year=2025` | **MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT.** Team 5 chưa bàn giao `spatial_layers.geojson`; `location_id` (`MAU-xxxx`) và giá trị là bịa |
| `prediction.json` | `POST /api/v1/predict` | **MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT.** Team 6 chưa bàn giao model; `predicted_aadt` là bịa |

- Hai file minh họa đều có trường `_note` ghi rõ là dữ liệu bịa. Trường `_note` **không** có trong response thật của API.
- Không dùng hai file minh họa để phân tích hay demo. Chúng sẽ được thay bằng output thật khi Team 5 và Team 6 bàn giao.
- Hiện API thật trả 503 `artifact_unavailable` cho `/layers/*` và 503 `model_not_loaded` cho `/predict`.
- Dữ liệu thật dùng cho `cities.json` và `traffic.json` có `data_fingerprint` `6c4f0875dc6d` (SHA-256 của `traffic_clean.parquet`) và 344.193 dòng.
