# ML — Huấn luyện và đánh giá model AADT

Tài liệu này ghi cách dùng model pipeline và tình hình các đầu việc ML trong chặng 2, cập nhật đến ngày 26/11/2026. Các kết quả dưới đây là kết quả thực nghiệm; chúng không tự động thay đổi model đang dùng hoặc hợp đồng API.

## 1. Mục tiêu và model pipeline

Pipeline ước lượng AADT quan sát được, đơn vị xe/ngày, cho một vị trí đường trong một năm. Đây là bài toán hồi quy trên dữ liệu quan sát, không phải dự báo lượng xe tương lai. Model điểm là `HistGradientBoostingRegressor`, fit trên `log10(AADT)`; khi chuyển về xe/ngày, pipeline áp dụng hệ số Duan smearing.

Chạy từ thư mục gốc:

```powershell
python -m assets.train_traffic_model `
  --data harmonized_traffic_data/traffic_clean.parquet `
  --output-dir outputs/ml
```

Pipeline run truyền run ID để tạo `model_version`; lần chạy độc lập dùng thời điểm bắt đầu huấn luyện UTC. Dữ liệu được chia theo `city + location_id`, seed 42, giữ 20% location làm test. Mọi năm của cùng location ở cùng phía. `test_locations.csv` và `train_locations.csv` giữ cố định quy tắc chia tại workspace/release; không commit hai file này.

Candidate chỉ được promote nếu MAE trên cùng fixed test thấp hơn nghiêm ngặt model đang active. Quyết định và metric của lần chạy nằm trong `train_summary.json`.

## 2. Artifact và cách quản lý

| File | Nội dung và quy tắc |
|---|---|
| `model_pipeline.joblib` | Model đã fit, preprocessing và hệ số smearing; tạo cục bộ, không commit; chia sẻ với Backend qua kênh đã thống nhất. |
| `model_schema.json` | Schema đầu vào, phiên bản model/dữ liệu và miền feature; đây là contract được quản lý trong Git. |
| `metrics.json`, `test_predictions.csv`, `train_summary.json` | Báo cáo chạy cục bộ; không commit output sinh tự động. |
| `predictions.parquet` | Dự đoán cho các dòng nhãn hợp lệ, gồm split và phiên bản model/dữ liệu; không commit. |

Model sử dụng 10 feature: `city`, `year`, `direction`, `flow_scope`, `osm_type`, `osm_lanes`, `osm_maxspeed`, `osm_oneway_implied`, `lon`, `lat`. Giá trị số thiếu được impute trong pipeline; category thiếu được chuẩn hóa thành `Unknown`.

## 3. MLflow

Khi có `MLFLOW_TRACKING_URI`, pipeline ghi params, metric, model candidate và schema lên experiment mặc định `aadt-model` (có thể đổi bằng `MLFLOW_EXPERIMENT_NAME`). Tag phân biệt candidate với model active và ghi quyết định promote. Không cấu hình hoặc không kết nối được MLflow thì huấn luyện vẫn tiếp tục; `mlflow_run_id` là `null`.

## 4. Công việc chặng 2 và tình hình thực hiện

### MA-2.1 — Khóa quy tắc đánh giá

Tiêu chí đánh giá D1 và F1 được ghi trước khi chạy trong `outputs/context/PREREG_D1.md` và `outputs/network_aadt/PREREG_F1.md`. Kết quả sau đó được ghi ở phần thực thi/sửa đổi; các ngưỡng và luật giữ feature đã khóa không được đổi theo kết quả.

Hai preregistration được commit cùng thời điểm với kết quả ban đầu tại commit `d71969d`. Sau đó nhánh `team5-model` đã merge `origin/master` (PR #19); trạng thái làm việc mới nhất cần xem bằng `git status` trước khi tiếp tục commit.

### MA-2.2 — Dữ liệu bối cảnh quanh trạm

Dữ liệu nguồn D1 được đặt dưới `data/external/`. Bảng feature quanh trạm được tạo tại `outputs/context/station_context.parquet`, kèm `sources.json`; dữ liệu có 48.565 station thuộc 35 thành phố và được kiểm tra `data_version` theo fingerprint của traffic input. Các feature chính là `pop_500m`, `pop_1km`, `pop_density_1km`, `poi_500m`; đặc trưng dân số là GHSL 2020 và POI gắn với snapshot OSM trong metadata.

Đầu vào city package dùng bảng đầy đủ do bước crawl context tạo tại `outputs/context/city_year_context.csv`. Không dùng `contracts/city_year_context.csv` làm dữ liệu thí nghiệm: đó là mẫu contract, không phải bảng quan sát đầy đủ. Ghép đúng `city, year`, chỉ giữ dòng có đủ `population`, `cars_per_1000`, `gdp_per_capita_real`; không nội suy/ngoại suy giá trị còn thiếu.

### MA-2.3 — CQR cho model pipeline

F1 dùng điểm dự báo HGB của pipeline Mai và hai model phân vị q10/q90 để hiệu chỉnh CQR. Fixed test bị loại khỏi fit và calibration; calibration lấy 20% location train theo quy tắc hash đã đăng ký. Ngưỡng phạm vi đường là tối thiểu 30 location train độc lập theo `osm_type`; lớp ngoài phạm vi nhận `trong_pham_vi=False` và dự đoán/khoảng null.

Fixed holdout có 12.249 dòng / 4.062 location: MAE `log10(AADT)` là **0,2419**, coverage **79,39%**, `q-hat` **0,0204218**. Điểm dự báo đổi về xe/ngày có nhân Duan; hai cận khoảng đổi bằng `10**bound` và không nhân Duan.

### MA-2.4 — F1: AADT trên mạng N0

Do gói model/artifact Team 6 cần thiết không có sẵn tại thời điểm triển khai, F1 được xuất bằng **HGB pipeline của Mai có CQR**. Đây là phần thay thế có ghi trong `PREREG_F1.md`; không gọi kết quả này là kết quả model F1 gốc của Team 6/Thái.

Bốn file Parquet Vienna, Zurich, Hamburg và Oslo có schema 8 cột theo contract. Trên N0 chung, tổng là **256.680 cạnh**, trong đó **255.184** cạnh trong phạm vi có dự đoán và **1.496** cạnh ngoài phạm vi để null. Số cạnh: Vienna 51.161; Zurich 24.558; Hamburg **76.572**; Oslo **104.389**. Các output đã được đối chiếu với N0 chung từ Drive theo `edge_id`; join cho F8 M3/bản đồ dùng `(city, edge_id)`.

Đánh giá OOF trên 49.633 dòng / 16.247 location train-side: spatial 5-fold MAE log10 **0,2501**, coverage **78,45%**; LOCO 25 thành phố MAE log10 **0,2923**, coverage **73,37%**. Coverage thấp ở một số lớp/ thành phố được giữ nguyên trong báo cáo; **chưa có căn cứ kết luận F1 đạt G2 về coverage**.

### MA-2.5 — D1 M3: so sánh feature blocks

Đã chạy paired CV cho bốn khối (`population_station`, `poi_station`, `station_package`, `city_package`) trên HGB và LightGBM; mỗi model có spatial 5-fold và LOCO 25 thành phố. Baseline và candidate dùng cùng fold và cùng complete-case rows của từng khối. Fixed test không tham gia CV.

**Phạm vi và giới hạn so sánh:** HGB là model pipeline của Mai. LightGBM dùng siêu tham số Team 6 (`num_leaves=31`, `min_child_samples=50`, `n_estimators=200`, `learning_rate=0.05`, `subsample=0.8`, `colsample_bytree=0.8`) nhưng chạy trên feature pipeline. Do thiếu `dac_trung.parquet` và model/artifact Team 6 tương ứng, đây **không phải** LightGBM trong thí nghiệm gốc của Thái/Team 6. Không dùng kết quả này thay thế kết quả của model gốc Team 6.

`city_package` dùng bảng thật `outputs/context/city_year_context.csv`: giao với train cho **36.855 dòng / 15.064 location / 25 thành phố**. Bảng fold và summary:

- HGB: `outputs/context/d1_m3_folds.csv`, `outputs/context/d1_m3_summary.csv`.
- LightGBM: `outputs/context/d1_m3_lgbm_folds.csv`, `outputs/context/d1_m3_lgbm_summary.csv`.
- Bảng đánh giá chung: `outputs/context/danh_gia.csv`.

Kết quả chính, với `d = MAE_candidate - MAE_baseline`:

| Khối / model | Spatial `-mean(d)` / SD | LOCO `-mean(d)` / SD | Kết luận theo preregistration |
|---|---:|---:|---|
| HGB `station_package` | 0,004319 / 0,003503 | 0,003067; candidate tốt hơn ở 13/25 thành phố | Đạt luật giữ cho model HGB trong phép thử này. |
| LightGBM `station_package` | 0,003337 / 0,002147 | 0,006160; candidate tốt hơn ở 12/25 | Không đạt đầy đủ vì candidate kém hơn ở 13/25 thành phố. |
| HGB `city_package` | `mean(d)` = +0,001331 | `mean(d)` = +0,002688 | Không đạt; MAE tăng ở cả hai cách kiểm định. |
| LightGBM `city_package` | `mean(d)` = -0,001357 | `-mean(d)` = 0,001934, SD = 0,046242 | Không đạt; cải thiện LOCO không đạt ngưỡng một SD. |

Vì vậy, M3 đã cho kết luận theo từng model/khối; không nên diễn đạt là cả hai model đều vượt G2. Kết quả HGB `station_package` chưa tự động đưa feature vào model production: việc đó cần quyết định ở MA-3.1 và PR riêng cập nhật contract 3B.5.

**Các phần MA-2.5 còn thiếu:** chưa có kết quả phân tích độ nhạy bán kính 250 m/2 km, MAE xe/ngày cho các phép paired CV, hoặc permutation importance. Chưa ghi các phần này là đã hoàn thành và chưa dùng chúng làm căn cứ giữ feature.

## 5. Kiểm tra feature `direction` bị thiếu (Q39)

Trên fixed test 12.249 dòng, MAE khi giữ `direction` thực tế là **5.875,15 xe/ngày**; khi thay bằng `Unknown` là **5.875,87 xe/ngày**, tăng **0,0123%**. Mức tăng dưới ngưỡng 5% của kế hoạch nên giữ nguyên feature và schema.

## 6. Giới hạn sử dụng và công việc tiếp theo

- Model học quan hệ từ dữ liệu AADT quan sát, không chứng minh quan hệ nhân quả.
- LOCO đánh giá thành phố chưa nhìn thấy ở fold train, nhưng không thay thế một đánh giá độc lập trên miền dữ liệu mới ngoài phạm vi này.
- Hoàn thiện các metric/độ nhạy còn thiếu của MA-2.5 nếu cần trước báo cáo cuối; giữ nguyên preregistration và ghi rõ nếu không chạy.
- Không đưa feature D1 vào model đang phục vụ chỉ dựa trên bảng so sánh; cần review, quyết định MA-3.1 và cập nhật contract/API bằng PR.
