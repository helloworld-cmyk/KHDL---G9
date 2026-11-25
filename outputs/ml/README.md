# ML – Huấn luyện và quản lý mô hình AADT

## 1. Mục tiêu

Pipeline ML sử dụng dữ liệu AADT quan sát được để ước lượng lưu lượng giao thông trung bình ngày (xe/ngày) cho một tuyến đường hoặc vị trí trong một năm.

Đây là bài toán **hồi quy trên dữ liệu quan sát**, không phải dự báo lưu lượng giao thông tương lai.

Model hiện tại sử dụng `HistGradientBoostingRegressor`, huấn luyện trên `log10(AADT)`. Khi chuyển kết quả về đơn vị xe/ngày, pipeline áp dụng hệ số Duan smearing được tính từ tập huấn luyện.

## 2. Chạy huấn luyện

Chạy từ thư mục gốc repository:

```powershell
python -m assets.train_traffic_model `
  --data harmonized_traffic_data/traffic_clean.parquet `
  --output-dir outputs/ml
```

Nếu chạy thông qua pipeline, `model_version` sử dụng pipeline run ID. Khi chạy độc lập, run ID được tạo từ thời điểm bắt đầu huấn luyện (UTC).

## 3. Chia dữ liệu và đánh giá

- Chia dữ liệu theo nhóm `city + location_id`, với seed 42 và 20% dữ liệu được giữ lại làm test.
- Tất cả các năm của cùng một location luôn nằm trong cùng một tập.
- `test_locations.csv` lưu danh sách location thuộc test; `train_locations.csv` lưu danh sách location thuộc train ban đầu.
- Location mới được phân chia bằng SHA-256 của `city::location_id`, lấy phần dư khi chia cho 5: phần dư 0 vào test, các trường hợp còn lại vào train.
- Hai file location được tạo cục bộ và cần đi cùng workspace hoặc bản release; không commit lên Git.

Model mới chỉ được thay thế model đang sử dụng khi MAE trên cùng tập test cố định **thấp hơn nghiêm ngặt** MAE của model hiện tại.

Kết quả và quyết định thay thế model được ghi trong `train_summary.json`. Nếu model mới không đạt điều kiện, model và schema đang sử dụng được giữ nguyên.

## 4. Các file đầu ra

Thư mục mặc định: `outputs/ml/`

| File | Nội dung |
|---|---|
| `model_pipeline.joblib` | Pipeline tiền xử lý và model đã huấn luyện, danh sách feature và hệ số smearing |
| `model_schema.json` | Schema đầu vào, phiên bản model, fingerprint dữ liệu và miền giá trị feature |
| `metrics.json` | Chỉ số đánh giá model |
| `test_predictions.csv` | Dự đoán trên tập test của model đang hoạt động |
| `train_summary.json` | Thông tin lần chạy và quyết định có thay model hay không |
| `predictions.parquet` | Dự đoán AADT cho các dòng nhãn hợp lệ, kèm thông tin split và phiên bản dữ liệu |

**Lưu ý về quản lý file:**
- Không commit model đã huấn luyện và các kết quả chạy sinh ra tại máy.
- `model_pipeline.joblib` được gửi cho nhóm Backend qua kênh chia sẻ file đã thống nhất để tích hợp API `/predict`.
- `model_schema.json` là contract được quản lý trong Git.
- Các file `test_locations.csv` và `train_locations.csv` cần được lưu cùng workspace hoặc bản release để bảo đảm tái lập phép chia dữ liệu.

## 5. Đầu vào của model

Model sử dụng 10 feature:

```text
city
year
direction
flow_scope
osm_type
osm_lanes
osm_maxspeed
osm_oneway_implied
lon
lat
```

- Feature số bị thiếu được xử lý bằng giá trị median từ pipeline đã fit.
- Feature phân loại bị thiếu được gán `Unknown`.
- Schema lưu các giá trị hợp lệ của feature phân loại và khoảng min/max của feature số để hỗ trợ kiểm tra đầu vào.

Thuộc tính OSM phản ánh thời điểm tải dữ liệu OSM, có thể khác năm ghi nhận lưu lượng giao thông.

## 6. Theo dõi bằng MLflow

Nếu cấu hình `MLFLOW_TRACKING_URI`, pipeline sẽ ghi thông tin huấn luyện lên MLflow, bao gồm:
- Tham số và chỉ số đánh giá.
- Model ứng viên và schema tương ứng.
- Phiên bản model ứng viên, model đang hoạt động và quyết định thay thế.

Tên experiment mặc định là `aadt-model`, có thể thay đổi bằng `MLFLOW_EXPERIMENT_NAME`.

Nếu không cấu hình MLflow hoặc tracking server không truy cập được, quá trình huấn luyện vẫn tiếp tục; `mlflow_run_id` trong `train_summary.json` sẽ là `null`.

## 7. Kiểm tra feature `direction` bị thiếu (Q39)

Trên tập test cố định gồm 12.249 dòng:

- MAE khi sử dụng `direction` thực tế: 5.875,15 xe/ngày.
- MAE khi thay `direction` bằng `Unknown`: 5.875,87 xe/ngày.
- Mức tăng MAE: 0,0123%.

Mức tăng thấp hơn ngưỡng 5% trong kế hoạch. Vì vậy, giữ nguyên feature `direction` và schema đầu vào.

## 8. Trạng thái thử nghiệm MA-2.5 (D1 M3)

Đã chạy thử nghiệm với HistGradientBoosting (HGB), gồm ba khối feature:

- `population_station`
- `poi_station`
- `station_package`

Đánh giá theo Spatial CV và Leave-One-City-Out (LOCO).

Kết quả:
- `station_package` đạt điều kiện giữ feature theo quy tắc preregistration đối với HGB.
- Kết quả từng fold và kết quả tổng hợp được lưu tại:
  - `outputs/context/d1_m3_folds.csv`
  - `outputs/context/d1_m3_summary.csv`
- City-level package chưa đủ dữ liệu để đánh giá: hiện có 3 city-years hợp lệ, thấp hơn yêu cầu tối thiểu 5.
- LightGBM chưa được chạy do đang chờ model từ Team 6.

Kết quả HGB chưa đồng nghĩa feature đã được đưa vào pipeline chính. Quyết định G2 sẽ được chốt tại MA-3.1 sau khi có đủ căn cứ đánh giá.

## 9. Giới hạn sử dụng

- Model học mối liên hệ từ dữ liệu AADT quan sát được, không chứng minh quan hệ nhân quả.
- Đánh giá trên location mới thuộc các thành phố đã xuất hiện trong dữ liệu huấn luyện không đồng nghĩa model đã chứng minh khả năng tổng quát hóa sang một thành phố hoàn toàn chưa từng thấy.