# Báo cáo triển khai Model Pipeline và Chặng 2 (MA-2.1 đến MA-2.5)

**Trạng thái cập nhật:** 24/11/2026  
**Phạm vi:** MA-2.1, MA-2.2, MA-2.3, MA-2.4 và tiến độ MA-2.5  
**Nhánh làm việc:** `team5-model`  
**Trạng thái commit:** Chưa commit các thay đổi Chặng 2. Dự kiến gom và commit phần MA-2.1 đến MA-2.4 trước; MA-2.5 tiếp tục hoàn thiện sau.

Tài liệu này tổng hợp cách hoạt động của model pipeline, các thay đổi kỹ thuật trong Chặng 2, kết quả kiểm thử và đánh giá mô hình, cũng như các vấn đề còn tồn tại. Mục đích là để các thành viên trong nhóm có thể hiểu được những gì đã thực hiện, tái lập các bước cần thiết và tiếp tục công việc mà không phải dựa vào lịch sử hội thoại.

---

# 1. Tổng quan

Pipeline hiện tại ước lượng lưu lượng giao thông AADT (Annual Average Daily Traffic, vehicles/day) cho một bản ghi đường/vị trí/năm dựa trên dữ liệu đếm giao thông đã quan sát.

Đây là **bài toán hồi quy trên lưu lượng đã quan sát**, không phải mô hình dự báo lưu lượng giao thông trong tương lai.

Các thành phần chính:

- Huấn luyện model AADT trên dữ liệu đã hài hòa.
- Chia train/test theo vị trí để tránh các năm của cùng một vị trí xuất hiện ở cả hai tập.
- So sánh model ứng viên với model đang được sử dụng trên cùng một tập test cố định.
- Quản lý model version và schema.
- Ghi nhận quá trình train bằng MLflow nếu được cấu hình.
- Sinh dự đoán AADT cho các cạnh đường trong mạng lưới.
- Xây dựng khoảng dự đoán CQR và đánh giá độ phủ.
- Thử nghiệm bổ sung các nhóm đặc trưng D1 quanh trạm và cấp thành phố.

## 1.1. Công nghệ chính

| Thành phần | Công nghệ |
|---|---|
| Model hồi quy | `HistGradientBoostingRegressor` |
| Target | `log10(AADT)` |
| Xử lý categorical/numeric | Scikit-learn pipeline |
| Hiệu chỉnh giá trị dự đoán | Duan smearing factor |
| Dự đoán theo khoảng | Conformalized Quantile Regression (CQR) |
| Dữ liệu | Parquet, CSV, JSON |
| Tracking | MLflow (tùy chọn) |
| Kiểm thử | `unittest`, giả lập MLflow trong test |
| Kiểm định | Fixed holdout, spatial CV, leave-one-city-out (LOCO) |

---

# 2. Cấu trúc artifact và nguyên tắc quản lý dữ liệu

## 2.1. Các đường dẫn quan trọng

| Đường dẫn | Mục đích |
|---|---|
| `assets/train_traffic_model.py` | Huấn luyện và quản lý model AADT |
| `assets/f1_cqr.py` | Tạo và đánh giá khoảng dự đoán CQR |
| `assets/f1_network.py` | Tạo dự đoán AADT cho mạng lưới đường |
| `assets/f1_cv.py` | Đánh giá spatial CV và LOCO cho F1 |
| `assets/d1_m3.py` | Thử nghiệm bổ sung feature D1 M3 |
| `assets/tests/` | Các kiểm thử cho pipeline và các module |
| `outputs/ml/` | Artifact và tài liệu liên quan đến model pipeline |
| `outputs/context/` | Dữ liệu và kết quả liên quan đến station/city context |
| `outputs/network_aadt/` | Preregistration, dự đoán và đánh giá F1 |
| `data/external/` | Dữ liệu ngoài phục vụ xây dựng context |

## 2.2. Nguyên tắc không commit

Các artifact sau được tạo hoặc lưu cục bộ và không đưa vào Git:

- Model đã huấn luyện (`.pkl`, `.joblib`).
- Dữ liệu Parquet đầu vào hoặc dữ liệu mạng lưới lớn.
- Dữ liệu dự đoán Parquet sinh ra từ pipeline.
- Các file chia train/test cục bộ nếu tài liệu hoặc script quy định chúng được quản lý riêng.
- Dữ liệu tải từ nguồn ngoài trong `data/`.
- Các file trung gian, cache và kết quả chạy thử chưa hoàn chỉnh.

Không sử dụng `git add .` hoặc `git add -A` để tránh vô tình commit dữ liệu lớn hoặc artifact không thuộc phạm vi công việc.

Các file báo cáo, cấu hình, preregistration, mã nguồn và test có thể được commit nếu chúng là đầu ra chính thức của task.

---

# 3. Model pipeline AADT

## 3.1. Huấn luyện

Chạy từ thư mục gốc repository bằng môi trường Python của dự án:

```powershell
python -m assets.train_traffic_model `
  --data harmonized_traffic_data/traffic_clean.parquet `
  --output-dir outputs/ml
```

Pipeline lọc các bản ghi có AADT hợp lệ và huấn luyện `HistGradientBoostingRegressor` trên target:

```text
log10(AADT)
```

Sau dự đoán, giá trị được chuyển ngược về đơn vị vehicles/day và hiệu chỉnh bằng Duan smearing factor ước lượng từ tập train.

### Model version

Nếu pipeline truyền `run_id` vào lệnh train:

```text
model_version = hgb-<pipeline_run_id>
```

Nếu chạy độc lập mà không có `--run-id`, pipeline sử dụng thời điểm bắt đầu train theo UTC làm run ID.

## 3.2. Chia train/test

Lần chia dữ liệu đầu tiên được thực hiện theo nhóm:

```text
city + location_id
```

Các thông số:

- Seed: `42`.
- Tỷ lệ test: `20%`.
- Tất cả các năm thuộc cùng một vị trí được giữ ở cùng một phía train hoặc test.

Các file:

- `test_locations.csv`: danh sách vị trí thuộc holdout cố định.
- `train_locations.csv`: danh sách vị trí thuộc tập train ban đầu.

Hai file này được tạo cục bộ và cần được bảo quản cùng workspace hoặc release tương ứng; không commit theo hướng dẫn của pipeline.

Các vị trí mới được phân vào train/test bằng SHA-256 của chuỗi:

```text
<city>::<location_id>
```

Nếu phần dư khi chia giá trị hash cho 5 bằng 0, vị trí được đưa vào test; các trường hợp còn lại thuộc train.

Nhờ vậy, các năm của một vị trí không bị phân tán giữa train và test.

## 3.3. Quy tắc thay thế model đang hoạt động

Model ứng viên chỉ được promotion khi:

```text
MAE(candidate) < MAE(current)
```

Hai model phải được đánh giá trên cùng fixed holdout.

Nếu model ứng viên không tốt hơn model hiện tại:

- Model đang hoạt động được giữ nguyên.
- Schema của model đang hoạt động được giữ nguyên.
- Không ghi đè model hiện tại bằng model ứng viên bị từ chối.
- Quyết định và các metric được ghi vào `train_summary.json`.

Không thay đổi quy tắc promotion trong MA-2.2.

## 3.4. Các artifact của pipeline

| Artifact | Nội dung | Quy tắc Git |
|---|---|---|
| `model_pipeline.joblib` | Pipeline đã fit, feature order, target transform và smearing factor | Không commit |
| `model_schema.json` | Schema của model, version, fingerprint dữ liệu và domain của feature | Contract được quản lý trong repo theo quy trình |
| `metrics.json` | Metric của lần train | Không commit output từng run |
| `test_predictions.csv` | Dự đoán trên holdout của model active | Không commit output từng run |
| `train_summary.json` | Metric và quyết định promotion | Không commit output từng run |
| `predictions.parquet` | Dự đoán của model active trên các bản ghi có nhãn hợp lệ | Không commit |

`predictions.parquet` có các khóa:

```text
city
location_id
year
direction
metric_type
```

Các trường chính:

```text
flow_scope
actual_aadt
predicted_aadt
split
model_version
data_version
```

Trong đó:

- `predicted_aadt` đã áp dụng smearing factor.
- `split` là `train` hoặc `test` theo fixed holdout.
- Dự đoán sử dụng model đang active.

## 3.5. Feature đầu vào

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

Các quy tắc xử lý:

- Numeric optional được impute bởi pipeline đã fit.
- Categorical optional được ánh xạ về `Unknown`.
- Schema lưu domain của các feature để hỗ trợ kiểm tra đầu vào và cảnh báo giá trị ngoài domain.

Các thuộc tính OSM phản ánh thời điểm tải dữ liệu OSM, có thể khác năm đếm giao thông.

Dự đoán là quan hệ thống kê học được từ các quan sát giao thông, không phải tác động nhân quả.

---

# 4. MA-2.1 — Preregistration cho D1 và F1

## 4.1. Mục tiêu

Đăng ký trước các tiêu chí đánh giá để tránh thay đổi cách đánh giá sau khi đã quan sát kết quả.

Hai tài liệu được tạo:

```text
outputs/context/PREREG_D1.md
outputs/network_aadt/PREREG_F1.md
```

## 4.2. D1

Preregistration D1 xác định:

- Hai model được so sánh.
- Hai phương pháp kiểm định.
- Quy tắc đánh giá riêng cho station package và city package.
- Cách xử lý feature không có dữ liệu ở năm mới.
- Điều kiện đưa feature vào model.

## 4.3. F1 và CQR

Preregistration F1 ghi nhận lựa chọn ban đầu sử dụng model LightGBM+CQR của Team 6:

```text
team6-lgbm-cqr-8ef47b945187
```

Ngưỡng phạm vi đã chốt:

```text
Tối thiểu 30 trạm độc lập cho mỗi osm_type
```

Đánh giá sử dụng:

- MAE trên `log10(AADT)`.
- Empirical coverage của khoảng dự đoán 80%.
- Fixed holdout.
- Spatial CV.
- Leave-one-city-out.

Lựa chọn model và ngưỡng nói trên được tự chốt để có thể tiếp tục công việc khi chưa có phản hồi từ Thái. Đây là quyết định triển khai của Mai, cần được báo cáo để nhóm nắm được và xác nhận nếu cần.

**Lưu ý:** Việc preregistration lựa chọn model Team 6 không đồng nghĩa với việc đã tái lập thành công model Team 6. Kết quả triển khai thực tế được trình bày ở phần MA-2.3 và MA-2.4.

---

# 5. MA-2.2 — Review và sửa MLflow logging

## 5.1. Vấn đề phát hiện

Trong quy trình train ban đầu, MLflow run có thể mang tên model đang active dù artifact được ghi lại là model ứng viên mới.

Điều này gây nhầm lẫn khi model ứng viên bị từ chối promotion:

- Tên run không thể hiện đúng model ứng viên.
- Schema được ghi cùng artifact có nguy cơ không thuộc model ứng viên.
- Khó phân biệt model ứng viên và model thực tế đang được phục vụ.

## 5.2. Thay đổi đã triển khai

Đã cập nhật:

```text
assets/train_traffic_model.py
outputs/ml/README.md
assets/tests/test_train_traffic_model.py
```

Quy tắc mới:

- Run name sử dụng `candidate_model_version`.
- Tag riêng `candidate_model_version`.
- Tag riêng `active_model_version`.
- Ghi nhận `candidate data_version`, `promoted` và `reason`.
- Schema của model ứng viên được lưu dưới `candidate/`.
- Schema của model còn active sau quyết định promotion được lưu dưới `active/`.

Nhờ vậy, model ứng viên và schema của nó luôn được gắn với nhau, kể cả khi ứng viên bị từ chối.

Cấu trúc `train_summary.json` và quy tắc promotion không bị thay đổi.

## 5.3. Xử lý khi MLflow không khả dụng

Nếu không cấu hình `MLFLOW_TRACKING_URI` hoặc tracking server không truy cập được:

- Training vẫn tiếp tục.
- Model vẫn được tạo.
- Predictions vẫn được tạo.
- `train_summary.json` vẫn được ghi.
- `mlflow_run_id` giữ giá trị `null`.

MLflow được sử dụng với experiment mặc định:

```text
aadt-model
```

Tên experiment có thể được thay đổi bằng:

```text
MLFLOW_EXPERIMENT_NAME
```

Các metric được log gồm:

```text
mae_new
rmse_new
r2_log10_new
r2_original_new
baseline_mae
mae_current
```

`mae_current` chỉ có ý nghĩa khi đã tồn tại model đang hoạt động để so sánh.

## 5.4. Kiểm thử

Các test bổ sung kiểm tra:

- Candidate bị từ chối không ghi đè model active.
- MLflow ghi đúng candidate version.
- MLflow ghi đúng active version.
- Schema tương ứng với candidate được log đúng.
- Lỗi log artifact không làm dừng training.
- Khi không cấu hình MLflow, quá trình train vẫn hoạt động.

Kết quả kiểm thử được ghi nhận:

```text
13/13 tests passed
```

Sau khi bổ sung các module F1, bộ test tổng thể được ghi nhận:

```text
26/26 tests passed
```

**Giới hạn:** Môi trường tại thời điểm kiểm thử chưa cài `pytest` và `mlflow`. Các test được chạy bằng `unittest` và giả lập MLflow. Chưa xác minh end-to-end với MLflow tracking server thật.

---

# 6. MA-2.3 — CQR và đánh giá khoảng dự đoán

## 6.1. Mục tiêu

CQR được sử dụng để tạo khoảng dự đoán cho AADT thay vì chỉ đưa ra một giá trị dự đoán.

Với:

```text
alpha = 0.2
```

Coverage danh định là:

```text
1 - alpha = 80%
```

Các đầu ra chính:

```text
assets/f1_cqr.py
assets/tests/test_f1_cqr.py
outputs/network_aadt/cqr_validation.json
```

## 6.2. Tình trạng artifact Team 6

Ban đầu, workspace thiếu các artifact cần thiết để tái lập model Team 6:

- `outputs/buoc_09/model_chot.pkl`
- `outputs/buoc_03/nhan_theo_nam.parquet`
- `outputs/buoc_06/dac_trung.parquet`
- Các file cạnh N0 của Vienna, Zurich, Hamburg và Oslo.

Không thể xác nhận lại model Team 6 nếu không có model và dữ liệu tương ứng.

Sau đó, để không phải chờ artifact từ Thái, pipeline CQR được triển khai và kiểm định bằng model HGB hiện có.

**Điều cần phân biệt:** Kết quả HGB+CQR dưới đây là kết quả của pipeline tự triển khai, không phải kết quả tái lập từ model LightGBM+CQR Team 6.

## 6.3. Cách chia dữ liệu CQR

Các vị trí được phân tách theo quy tắc hash cố định:

```text
int(SHA256("<city>::<location_id>::cqr-cal-v1"), 16) % 5 == 0
```

Cấu hình được ghi trong:

```text
outputs/network_aadt/cqr_validation.json
```

Thông tin chia dữ liệu:

| Tập | Locations | Rows |
|---|---:|---:|
| Fit | 13.095 | 40.055 |
| Calibration | 3.152 | 9.578 |
| Fixed test | 4.062 | 12.249 |
| Tổng | 20.309 | 61.882 |

Cấu hình quantile model:

```text
HistGradientBoostingRegressor
loss = quantile
quantiles = [0.1, 0.9]
max_iter = 80
max_leaf_nodes = 15
l2_regularization = 1.0
seed = 42
```

Giá trị hiệu chỉnh:

```text
q_hat_log10 = 0.020421785472217735
```

## 6.4. Kết quả fixed holdout

| Chỉ số | Kết quả |
|---|---:|
| Test rows | 12.249 |
| Test locations | 4.062 |
| MAE log10 | 0,2419 |
| Empirical coverage | 79,39% |
| Coverage danh định | 80% |
| Mean interval width log10 | 0,7729 |

Coverage thực tế thấp hơn mục tiêu 80% khoảng 0,61 điểm phần trăm.

Đây là kết quả cần được giữ nguyên trong báo cáo. Không điều chỉnh `q_hat` sau khi đã xem test để làm cho coverage đạt 80%.

Các nhóm `osm_type` có rất ít quan sát không đủ cơ sở để kết luận riêng. Báo cáo sử dụng cột `coverage_reliable` để phân biệt nhóm có độ tin cậy phù hợp với nhóm ít dữ liệu.

---

# 7. MA-2.4 — F1: Dự báo AADT trên mạng lưới đường

## 7.1. Mục tiêu

Sinh dự đoán AADT và khoảng dự đoán cho các cạnh đường thuộc mạng lưới của bốn thành phố:

- Vienna
- Zurich
- Hamburg
- Oslo

Các module được tạo:

```text
assets/f1_network.py
assets/f1_cv.py
assets/tests/test_f1_network.py
assets/tests/test_f1_cv.py
```

## 7.2. Đầu ra mạng lưới

Đầu ra theo từng thành phố được lưu ở:

```text
outputs/network_aadt/<city>.parquet
```

Các trường chính:

| Trường | Ý nghĩa |
|---|---|
| `edge_id` | ID cạnh đường |
| `osm_type` | Loại đường |
| `trong_pham_vi` | Cạnh có thuộc phạm vi dự báo hay không |
| `predicted_aadt` | AADT dự đoán |
| `q10` | Cận dưới khoảng dự đoán |
| `q90` | Cận trên khoảng dự đoán |
| `model_version` | Version model |
| `data_version` | Version dữ liệu |

Các nguyên tắc:

- Chỉ dự đoán các loại đường có đủ số trạm theo ngưỡng đã đăng ký.
- Cạnh ngoài phạm vi có `trong_pham_vi = False`.
- Các giá trị dự đoán và khoảng dự đoán ngoài phạm vi được để null.
- Không tự ý hạ ngưỡng số trạm sau khi xem kết quả.

Đã tạo dự đoán cho cả bốn thành phố, tổng cộng:

```text
256.683 edges
```

Các file Parquet là artifact sinh ra, không commit vào Git.

## 7.3. Đánh giá F1

Đánh giá sử dụng hai phương pháp:

1. Spatial cross-validation với 5 folds.
2. Leave-one-city-out với 25 folds.

Các metric được báo cáo:

- MAE trên log10(AADT).
- Empirical coverage của khoảng dự đoán 80%.
- Kết quả theo loại đường và nhóm đánh giá.

## 7.4. Kết quả coverage

Kết quả được ghi nhận trong:

```text
outputs/network_aadt/danh_gia.csv
```

| Phương pháp | Coverage thực tế | Coverage danh định |
|---|---:|---:|
| Spatial CV | 78,45% | 80% |
| LOCO | 73,37% | 80% |
| Fixed test | 79,39% | 80% |

Coverage của cả ba cách đánh giá đều thấp hơn mức danh định 80%.

Đặc biệt, LOCO có coverage thấp hơn spatial CV, cho thấy khả năng khái quát sang thành phố chưa xuất hiện trong tập train là một vấn đề cần chú ý.

Không được diễn giải rằng model đã đạt mục tiêu coverage 80%.

## 7.5. Ý nghĩa kết quả

Các kết quả cho thấy pipeline đã có khả năng:

- Tạo dự đoán trên mạng lưới.
- Xuất khoảng dự đoán.
- Kiểm tra phạm vi dự báo.
- Đánh giá trên spatial folds và city holdout.

Tuy nhiên, việc sinh được file dự đoán không đồng nghĩa với việc mô hình đã đạt toàn bộ tiêu chí G2.

Coverage dưới 80% cần được báo cáo để nhóm xem xét. Không hiệu chỉnh ngược tham số theo kết quả test/OOF đã xem nếu điều đó làm thay đổi giao thức preregistration.

---

# 8. MA-2.5 — D1 M3: Thử nghiệm bổ sung feature

## 8.1. Mục tiêu

MA-2.5 đánh giá liệu các nhóm đặc trưng bổ sung có cải thiện mô hình D1 hay không.

Các feature block được xem xét:

1. Population around station.
2. Service POI từ `station_context.parquet`.
3. City-level package, khi có `city_year_context.csv`.

Thử nghiệm dự kiến so sánh baseline và candidate theo:

- Hai model.
- Hai phương pháp kiểm định.
- Các feature block được thêm lần lượt.
- Spatial CV.
- Leave-one-city-out (LOCO).

Quyết định cuối cùng về việc đưa feature vào model thuộc bước G2 của MA-3.1, không tự động đưa vào model đang phát hành chỉ vì đã có dữ liệu.

## 8.2. Dữ liệu đã chuẩn bị

Đã xác minh và đặt dữ liệu station context:

```text
data/external/
outputs/context/station_context.parquet
outputs/context/sample_london_city_extract_from_station_context.csv
```

Các checksum của archive `d1_external_SliceOSM_GHSL.zip` và `station_context.parquet` khớp với checksum được ghi trong:

```text
outputs/context/README.md
```

Sample London có 2.884 trạm.

Dữ liệu HGB được chuẩn bị:

| Thành phần | Số lượng |
|---|---:|
| Training rows | 49.633 |
| Locations | 16.247 |
| Cities | 25 |

Ba khối đặc trưng quanh trạm có dữ liệu gần như đầy đủ.

## 8.3. Tình trạng city-level package

City-level package chỉ ghép được:

```text
729 rows
3 cities
```

Trong khi preregistration yêu cầu tối thiểu 5 thành phố.

Do đó, phần city-level package phải được ghi nhận:

```text
Insufficient data
```

Không hạ ngưỡng 5 thành phố sau khi đã quan sát kết quả để cố chạy thử nghiệm.

## 8.4. Tình trạng so sánh Team 6

Chưa thể tái lập so sánh Team 6 một cách đáng tin cậy vì workspace thiếu:

- Feature parquet gốc.
- Hai model đã chốt.
- Môi trường hiện tại chưa có LightGBM.

Không tự huấn luyện model khác rồi gắn nhãn kết quả đó là Team 6.

Phần so sánh Team 6 cần được ghi nhận là chưa tái lập được với artifact hiện có.

## 8.5. Tình trạng paired CV

Đã tạo:

```text
assets/d1_m3.py
assets/tests/test_d1_m3.py
```

Phép thử dự kiến thực hiện:

- 5 spatial folds.
- 25 LOCO folds.
- Baseline và candidate trên cùng fold.
- Complete-case rows cho từng feature block.

Tổng số lượt fit dự kiến:

```text
3 feature blocks × 30 folds × 2 models = 180 fits
```

Trong quá trình chạy:

- Tiến trình vẫn tiêu thụ CPU.
- Không phát hiện lỗi dữ liệu hoặc bộ nhớ trong các lần kiểm tra.
- Thời gian chạy kéo dài hơn dự kiến.
- Sau gần 3 giờ, chưa có kết quả cuối cùng.
- Script chỉ ghi CSV sau khi hoàn tất đủ các block.

Đã kiểm tra khả năng tái sử dụng OOF baseline có sẵn để giảm thời gian. Tuy nhiên, OOF baseline sử dụng đủ 49.633 dòng train, trong khi một số feature block có thể thiếu dòng. Dùng lại baseline trên tập hàng khác sẽ vi phạm yêu cầu paired comparison trên cùng complete-case rows.

Vì vậy, không sử dụng cách tái chế baseline đó để tạo kết quả có vẻ hoàn chỉnh nhưng không cùng tập dữ liệu.

Thiết bị quá tải và đã dừng trước khi nhận được kết quả CV cuối.

**Kết luận MA-2.5 tại thời điểm cập nhật README: CHƯA HOÀN THÀNH.**

Không được coi hai file CSV sau là kết quả cuối nếu chưa xác minh số fold và số lượt fit:

```text
outputs/context/d1_m3_folds.csv
outputs/context/d1_m3_summary.csv
```

Cần kiểm tra chúng có phải file cũ, file chạy dở hay kết quả đầy đủ trước khi sử dụng.

## 8.6. Việc cần tiếp tục cho MA-2.5

1. Kiểm tra tiến trình Python cũ còn chạy hay không.
2. Kiểm tra thời điểm cập nhật và nội dung hai CSV kết quả.
3. Kiểm tra code paired CV và complete-case row selection.
4. Hoàn tất 180 lượt fit theo đúng preregistration hoặc tìm cách tối ưu mà không thay đổi giao thức.
5. Kiểm tra kết quả theo từng block và từng fold.
6. Áp dụng đúng tiêu chí quyết định đã đăng ký.
7. Ghi kết luận riêng cho station package, city package và Team 6.
8. Chạy test tổng thể và kiểm tra lại báo cáo.

Không đưa kết quả chạy dở vào báo cáo như kết quả cuối cùng.

---

# 9. Tổng hợp tiến độ Chặng 2

| Task | Nội dung | Trạng thái |
|---|---|---|
| MA-2.1 | Preregistration D1/F1 | Đã hoàn thành phần soạn và chốt tiêu chí |
| MA-2.2 | Review và sửa MLflow logging | Đã triển khai, test bằng mock; chưa xác minh server thật |
| MA-2.3 | CQR | Đã triển khai và đánh giá fixed holdout bằng HGB+CQR |
| MA-2.4 | F1 network AADT | Đã tạo dự đoán và báo cáo spatial/LOCO |
| MA-2.5 | D1 M3 feature ablation | Chưa có kết quả CV cuối, chưa hoàn thành |

## 9.1. Những nội dung đã có thể bàn giao

- Hai tài liệu preregistration D1 và F1.
- Thay đổi MLflow logging.
- Module CQR.
- Module dự đoán mạng lưới.
- Module đánh giá F1.
- Các test tương ứng.
- Báo cáo fixed test, spatial CV và LOCO.
- Tài liệu mô tả pipeline.

## 9.2. Những nội dung chưa thể khẳng định

- F1 đạt G2: chưa đủ căn cứ do coverage thấp hơn 80%.
- Team 6 đã được tái lập: chưa đúng, thiếu artifact.
- MA-2.5 đã hoàn thành: chưa đúng, CV chưa có kết quả cuối.
- MLflow tracking server thật hoạt động đúng: chưa kiểm chứng end-to-end.

---

# 10. Kiểm thử phần mềm

Các lần kiểm thử đã ghi nhận trong quá trình triển khai:

| Kiểm tra | Kết quả ghi nhận |
|---|---|
| Test MA-2.2 | 13/13 passed |
| Full test suite sau MA-2.4 | 26/26 passed |
| `py_compile` | Passed |
| `git diff --check` | Passed |

Các test MA-2.2 sử dụng `unittest` và giả lập MLflow vì môi trường chưa cài `pytest` và `mlflow`.

Cần lưu ý:

- Test pass là bằng chứng các tình huống phần mềm đã kiểm thử hoạt động như kỳ vọng.
- Test pass không thay thế đánh giá mô hình.
- Test pass không chứng minh coverage đạt 80%.
- Test pass không xác nhận MLflow tracking server thật.
- MA-2.5 cần được kiểm thử lại sau khi hoàn tất CV và chỉnh sửa code nếu cần.

Để chạy lại test:

```powershell
.venv\Scripts\python.exe -m unittest discover -s assets/tests -v
```

Để kiểm tra cú pháp các module:

```powershell
.venv\Scripts\python.exe -m py_compile `
  assets/train_traffic_model.py `
  assets/f1_cqr.py `
  assets/f1_network.py `
  assets/f1_cv.py `
  assets/d1_m3.py
```

---

# 11. Câu hỏi Q39 — Direction bị thiếu

Trên fixed test set gồm 12.249 dòng:

| Trường hợp | MAE |
|---|---:|
| Sử dụng direction thực tế | 5.875,15 vehicles/day |
| Đặt direction = Unknown | 5.875,87 vehicles/day |

Mức tăng MAE:

```text
0,0123%
```

Kết quả thấp hơn ngưỡng 5% trong kế hoạch để xem xét gộp các giá trị direction.

Vì vậy:

- Giữ feature `direction`.
- Không thay đổi request schema.
- Không gộp các giá trị direction dựa trên kết quả này.

Đánh giá sử dụng model active sau quyết định promotion, kể cả khi model ứng viên mới bị từ chối.

---

# 12. Các vấn đề và rủi ro cần nhóm nắm được

## 12.1. Coverage dưới mục tiêu

Coverage ghi nhận:

- Fixed test: 79,39%.
- Spatial CV: 78,45%.
- LOCO: 73,37%.

Các con số này đều thấp hơn coverage danh định 80%.

Đặc biệt, LOCO thấp hơn spatial CV. Cần thận trọng khi triển khai sang thành phố mới.

## 12.2. Chưa có artifact Team 6

Việc thiếu artifact Team 6 khiến không thể xác nhận lại kết quả theo model gốc đã đăng ký.

Cần phân biệt rõ kết quả HGB+CQR tự triển khai với kết quả Team 6.

## 12.3. MA-2.5 tốn thời gian

180 lượt fit paired CV trên nhiều fold và dữ liệu lớn khiến thời gian chạy vượt dự kiến.

Không nên giảm số fold hoặc lấy mẫu tùy tiện vì sẽ làm thay đổi giao thức đã đăng ký.

Nếu tối ưu code, phải giữ nguyên:
- Fold assignment.
- Complete-case rows.
- Baseline/candidate pairing.
- Metric và cách tổng hợp.
- Tiêu chí kết luận.

## 12.4. City package thiếu độ phủ

Chỉ có 3 thành phố ghép được, thấp hơn ngưỡng tối thiểu 5 thành phố.

Phần này chưa đủ điều kiện để đưa ra kết luận về tác động của city-level package.

## 12.5. MLflow chưa được kiểm tra với server thật

Các test mô phỏng đã kiểm tra lỗi logging và việc training tiếp tục khi MLflow không khả dụng. Tuy nhiên, chưa có xác minh end-to-end với tracking server thật.

---

# 13. Quy trình Git và commit

Các thay đổi MA-2.1 đến MA-2.4 được chuẩn bị để commit chung.

Các file MA-2.5:

```text
assets/d1_m3.py
assets/tests/test_d1_m3.py
```

và các CSV liên quan chưa được đưa vào commit MA-2.1 đến MA-2.4 vì chưa có kết quả CV cuối.

Hai file kế hoạch ở thư mục gốc cũng không thuộc commit:

```text
KE_HOACH_CHI_TIET_V4_0.md
KE_HOACH_V4_0.md
```

Trước mỗi commit:

```powershell
git status --short
git diff --cached --check
git diff --cached --stat
```

Chỉ stage đúng các file thuộc task. Không stage dữ liệu, model, kết quả Parquet hoặc file chạy dở.

Commit dự kiến cho phần MA-2.1 đến MA-2.4:

```powershell
git commit -m "Complete MA-2.1 to MA-2.4"
```

Không push trực tiếp lên `master`. Làm việc trên nhánh được giao và tuân thủ quy trình pull request của nhóm.

---

# 14. Kế hoạch tiếp theo

## Ưu tiên 1 — Chốt MA-2.1 đến MA-2.4

- Hoàn thiện README và báo cáo.
- Chạy lại test.
- Kiểm tra các file staged.
- Commit phần MA-2.1 đến MA-2.4.

## Ưu tiên 2 — Hoàn tất MA-2.5

- Xác định trạng thái tiến trình CV cũ.
- Xác minh các file CSV kết quả.
- Hoàn tất paired CV.
- Kiểm tra và tổng hợp metric.
- Ghi kết luận theo preregistration.
- Chạy test.
- Commit riêng hoặc bổ sung theo quy trình nhóm.

## Ưu tiên 3 — Trao đổi với nhóm

Cần thông báo cho các thành viên liên quan:

- Preregistration D1/F1 đã được soạn và chốt trong phạm vi công việc của Mai.
- F1 đang dùng HGB+CQR tự triển khai vì chưa tái lập được Team 6.
- Coverage thực tế thấp hơn mức danh định 80%.
- MA-2.5 chưa có kết quả CV cuối.
- City-level package hiện chưa đủ số thành phố.
- Cần thống nhất cách xử lý các kết quả chưa đạt trước khi đưa ra quyết định G2 tại MA-3.1.

---

# 15. Kết luận

Đến thời điểm cập nhật:

**MA-2.1 đến MA-2.4:** Đã có các thay đổi code, tài liệu và báo cáo kết quả để chuẩn bị bàn giao. Bộ test phần mềm được ghi nhận pass 26/26. Tuy nhiên, F1 chưa có căn cứ để tuyên bố đạt G2 do coverage thấp hơn 80%.

**MA-2.5:** Đã chuẩn bị dữ liệu, tạo code và test ban đầu, nhưng paired CV chưa hoàn tất. City-level package chưa đủ số thành phố; so sánh Team 6 chưa thể tái lập vì thiếu artifact.

Các kết quả chưa đạt hoặc chưa đủ điều kiện được giữ nguyên và ghi nhận trung thực, không điều chỉnh tiêu chí sau khi xem kết quả.

Mục tiêu tiếp theo là hoàn thành phần CV còn lại của MA-2.5, kiểm tra toàn bộ code và test, sau đó cập nhật báo cáo để nhóm có thể đưa ra quyết định G2 dựa trên bằng chứng đầy đủ.