# Mô hình dự đoán lưu lượng AADT

Mô hình dự đoán **AADT quan sát được** (xe/ngày) từ thành phố, năm, chiều đo, phạm vi đếm, cấp đường OSM, số làn, tốc độ giới hạn, trạng thái đường một chiều và tọa độ. Mục tiêu được biến đổi `log10` khi huấn luyện để giảm ảnh hưởng của các đại lộ có lưu lượng rất lớn. Khi đổi ngược về xe/ngày, script áp dụng hệ số Duan smearing tính trên tập train để giảm xu hướng dự đoán thấp do phép đổi log ngược.

## Chạy huấn luyện

Từ thư mục gốc repo, dùng môi trường đã cài theo `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe -m assets.train_traffic_model
```

Hoặc dùng Python hiện tại:

```powershell
python -m assets.train_traffic_model
```

Script dùng `traffic_clean.parquet`, seed 42 và chia 20% test theo nhóm `city + location_id`. Tất cả năm của một vị trí nằm cùng một phía của phép chia. Tập huấn luyện chỉ nhận `ml_label_ok`, `metric_type == AADT`, `data_kind == observed`; nếu biết độ phủ thì yêu cầu ít nhất 9 tháng. Như vậy không trộn AAWT, proxy, số mô hình hay số ước tính vào nhãn.

Kết quả mặc định:

- `aadt_model.joblib`: pipeline tiền xử lý và HistGradientBoosting đã fit trên log10(AADT).
- `metrics.json`: MAE, RMSE, R² trên thang xe/ngày và R² trên thang log10, kèm baseline median.
- `test_predictions.csv`: khóa đầy đủ của dòng (`city`, `location_id`, `year`, `direction`, `metric_type`, `flow_scope`), giá trị thật và dự đoán ở tập test.

## Dự đoán từ CSV

CSV đầu vào cần các cột sau (giá trị thiếu ở đặc trưng số được điền bằng median huấn luyện; category mới được chấp nhận):

`city, year, direction, flow_scope, osm_type, osm_lanes, osm_maxspeed, lon, lat, osm_oneway_implied`

`osm_oneway_implied` nhận `True`/`False` hoặc `yes`/`no`; có thể để trống nếu chưa biết.

```powershell
python -m assets.train_traffic_model `
  --predict-csv inputs.csv `
  --model outputs/model/aadt_model.joblib `
  --prediction-output outputs/model/my_predictions.csv
```

## Diễn giải

MAE cho biết sai lệch tuyệt đối trung bình theo xe/ngày; RMSE phạt mạnh các dự đoán sai lớn; R² càng gần 1 càng tốt. So sánh `model_metrics` với `median_baseline_metrics` trong JSON để biết mô hình có ích hơn việc luôn đoán median log của tập train hay không. Hệ số hiệu chỉnh được ghi tại `retransformation_smearing_factor` và chỉ được tính từ tập train.

Đây là dự đoán cho vị trí mới thuộc các thành phố đã có trong tập huấn luyện. `city` và tọa độ được dùng làm đặc trưng, nên không xem kết quả là đánh giá khả năng áp dụng cho thành phố hoàn toàn mới. OSM phản ánh thời điểm tải dữ liệu, không nhất thiết trùng năm đếm. Kết quả cũng không phải quan hệ nhân quả giữa đặc trưng đường và lưu lượng.
