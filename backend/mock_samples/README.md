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
| `stats_temporal.json` | `GET /api/v1/stats/temporal?city=London` | **Dữ liệu thật** của Team 3 (`outputs/temporal/temporal_summary.json`). Chuỗi cấp trạm lấy từ `temporal_panel.parquet` + `station_mann_kendall_theil_sen.parquet` |
| `layers_clusters.geojson` | phần `data` của `GET /api/v1/layers/clusters?city=London&year=2025` | **MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT.** File Team 5 hiện chỉ có một số thành phố/năm; mẫu dùng `location_id` (`MAU-xxxx`) và giá trị bịa |
| `prediction.json` | `POST /api/v1/predict` | **MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT.** Chưa có model ở `outputs/ml/`; `predicted_aadt` là bịa. Dạng response đúng như API thật |
| `pipeline_runs.json` | `GET /api/v1/pipeline/runs?limit=20` | **MẪU MINH HỌA, CHƯA TỪ OUTPUT THẬT.** Pipeline chưa chạy lần nào; ba lần chạy (một `success` của đợt 1, một `no_new_data`, một `failed` của đợt 2 dừng ở `quality_gate`, giống lần chạy lỗi trong `contracts/pipeline_history.jsonl`) theo khung mục 3B.4: đủ 12 bước của 3B.3 gồm `publish`, lần `success` có `release_id`, lần `failed` có `failed_step`, `error`, `release_id = null` |

- Ba file minh họa đều có trường `_note` ghi rõ là dữ liệu bịa. Trường `_note` **không** có trong response thật của API.
- Không dùng các file minh họa để phân tích hay demo. Chúng sẽ được thay bằng output thật khi có.
- API thật đã trả 200 cho `/cities`, `/traffic`, `/stats/eda`, `/stats/temporal` và `/layers/*` (với thành phố/năm có trong artifact).
- `/pipeline/runs` trả danh sách rỗng khi pipeline chưa chạy lần nào.
- `/predict` và `/model/schema` vẫn trả 503 `model_not_loaded` tới khi Team 6 ghi model vào `outputs/ml/`.
- Dữ liệu thật dùng cho các mẫu có `data_fingerprint` `6c4f0875dc6d` (SHA-256 của `traffic_clean.parquet`) và 344.193 dòng.
