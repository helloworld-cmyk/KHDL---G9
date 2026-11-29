# TA-3.7 — Chạy F1 (train → f1_cqr → f1_network) cho Vienna, Zurich, Hamburg, Oslo

- Ngày chạy: 2026-11-29. Nhánh `thai/ta37-f1-run` (tách từ `origin/master` `fcbb78a`), worktree `KHDL---G9-ta37`.
- Môi trường: Python 3.11, scikit-learn 1.7.0, pandas 2.2.3, geopandas 1.1.3, numpy 1.26.4, pyarrow 23.0.1, shapely 2.0.1, joblib 1.5.1 (theo `requirements-lock.txt`).
- Dữ liệu: `harmonized_traffic_data/traffic_clean.parquet`, `data_version` = `6c4f0875dc6d` (trùng bộ bàn giao của Mai).
- Đầu vào bàn giao của Mai (nhánh `team5-model`): `model_pipeline.joblib`, `model_schema.json`, `train_summary.json`, `test_locations.csv`. Bản gốc chép nguyên ở `outputs/ml/ban_giao_mai/`.

## Chuẩn bị `outputs/ml/` trước khi train
1. Chép `model_pipeline.joblib` và `test_locations.csv` của Mai vào `outputs/ml/`.
2. `model_schema.json`: giữ bản trên master. Nội dung trùng bản của Mai (so bằng JSON), chỉ khác cách xuống dòng.
3. Tạo `train_locations.csv` = mọi trạm có nhãn hợp lệ trừ trạm test (16.247 trạm). Thiếu file này thì `train` sẽ chia lại khoảng 20% trạm train cũ sang test theo hash, làm lệch holdout.

## Ba lệnh (chạy ở thư mục gốc repo, đúng thứ tự)

```bash
# 0) train: giữ model của Mai nếu model mới không tốt hơn
python -m assets.train_traffic_model \
  --data harmonized_traffic_data/traffic_clean.parquet \
  --output-dir outputs/ml \
  --seed 42

# 1) F1 CQR: q10/q90 + hiệu chỉnh trên holdout cố định
python -m assets.f1_cqr \
  --data harmonized_traffic_data/traffic_clean.parquet \
  --ml-dir outputs/ml \
  --output-dir outputs/ml/network_aadt \
  --seed 42

# 2) F1 network: dự báo cho mọi cạnh N0 của 4 thành phố
python -m assets.f1_network \
  --cities Vienna Zurich Hamburg Oslo \
  --network-dir data/network \
  --output-dir outputs/ml/network_aadt \
  --bundle outputs/ml/network_aadt/cqr_model.joblib
```

Lần chạy này đặt `--network-dir "data/network/N0 cho F1 trong 8 thành phố"` vì trên máy này file N0 nằm trong thư mục con đó.
Đầu ra F1 đặt ở `outputs/ml/network_aadt/` để không ghi đè `outputs/network_aadt/cqr_validation.json` và `danh_gia.csv` đang được theo dõi trong git.
Log từng lệnh: `outputs/ml/run_logs/`.

## Kết quả (đọc từ file)

| Bước | Thời gian | Mã thoát | Kết quả chính |
|---|---|---|---|
| 0 train | 38 s | 0 | `promoted=false`, `reason=not_better`, `model_version=hgb-20261121T072608Z`; n_rows 61.882, train 49.633, test 12.249; MAE 5.875,1 xe/ngày, baseline 6.708,4, R² log10 0,681. Trùng `train_summary.json` của Mai (trừ `run_at`). `model_pipeline.joblib` không đổi (cmp từng byte). |
| 1 f1_cqr | 49 s | 0 | `hgb-cqr-20261121T072608Z-6c4f0875dc6d-v1`; holdout 4.062 trạm: coverage 79,39% (danh nghĩa 80%), MAE log10 0,242, q-hat 0,0204. `cqr_validation.json` trùng bản trên master. |
| 2 f1_network | 26 s | 0 | Xem bảng dưới. |

| Thành phố | Số cạnh | Trong phạm vi | Ngoài phạm vi |
|---|---|---|---|
| Vienna | 51.161 | 50.280 | 881 |
| Zurich | 24.558 | 24.384 | 174 |
| Hamburg | 76.572 | 76.187 | 385 |
| Oslo | 104.389 | 104.333 | 56 |

So với 4 file `<city>.parquet` trong bộ của Mai: cùng số dòng, cùng cột, giá trị khớp (sai số tương đối 1e-9).

Coverage theo loại đường trên holdout còn thấp ở một số loại: `service` 70,1%, `trunk_link` 42,9%, `living_street` 70,6% (xem `outputs/ml/network_aadt/danh_gia.csv`). Kết luận G2 (TA-3.2) chưa ghi ở đây.

## File trong `outputs/ml/`
| File | Có vào git? |
|---|---|
| `model_pipeline.joblib`, `train_summary.json`, `test_locations.csv`, `train_locations.csv`, `metrics.json`, `test_predictions.csv`, `predictions.parquet` | Không (`.gitignore`) |
| `network_aadt/*.parquet`, `network_aadt/cqr_model.joblib` | Không (`.gitignore`) |
| `network_aadt/cqr_validation.json`, `network_aadt/danh_gia.csv`, `run_logs/`, file này | Có thể commit |
