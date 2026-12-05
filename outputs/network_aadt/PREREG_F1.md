# PREREG_F1 — AADT toàn mạng và khoảng dự báo CQR

> Quyết định hiện hành nằm ở mục “Sửa đổi” cuối file; mục này thay thế các lựa chọn model ban đầu bên dưới.

- Ngày khóa: 2026-11-24
- Người quyết định: Mai (Mai và Thái cùng chốt lựa chọn model theo kế hoạch)
- Commit/code lúc khóa: `2a57f71` (master sau PR #18; nhánh làm việc `team5-model`)
- Trạng thái tại thời điểm khóa: chưa chạy đánh giá F1/network cho bốn mạng.
- Trạng thái cập nhật 2026-11-26: đã chạy fixed holdout, spatial/LOCO OOF và xuất dự báo cho bốn thành phố trên N0 chung. Kết quả coverage được ghi ở mục Sửa đổi; do coverage LOCO và một số lớp thấp hơn mức danh định 80%, **chưa có căn cứ kết luận F1 đạt G2 về chất lượng coverage**.

## Những kết quả đã biết trước khi khóa

- Đã xem báo cáo Team 6, gồm CQR spatial/LOCO, độ phủ theo loại đường và kết quả Barcelona. Báo cáo cho biết q-hat LOCO `0.0875143148` trên log10 và độ phủ tổng thể 81.1% LOCO / 80.8% spatial. Các số này là kết quả thí nghiệm Team 6 đã có, không phải đánh giá trên các cạnh N0 của F1.
- Chưa có `data/network/` hoặc `outputs/network_aadt/` chứa N0/cạnh trong workspace. Chưa có model đóng gói `outputs/buoc_09/model_chot.pkl` tại đường dẫn quy định, nên chưa tạo dự báo mạng hay đánh giá mới.
- Không dùng độ phủ cạnh hoặc kết quả theo thành phố để đổi các quy tắc dưới đây. Sửa đổi sau khi đã thấy kết quả phải được ghi ở cuối.

## 1. Model F1

- Chọn model riêng của Team 6: model LightGBM điểm + hai LightGBM phân vị q10/q90 và hiệu chỉnh CQR ở `outputs/buoc_09/model_chot.pkl`.
- Lý do: model pipeline hiện tại của Mai là HistGradientBoosting và không có mô hình phân vị/CQR; 3B.5 xác định thí nghiệm `src/team6/` được dùng cho F1, trong khi pipeline giữ model riêng. Vì vậy không ghép phân vị Team 6 với điểm dự đoán HGB.
- `model_version` được chốt là `team6-lgbm-cqr-8ef47b945187`, lấy 12 ký tự đầu từ SHA-256 gói trong `model_chot.json`. Ghi cùng version ở mọi cạnh của một lần chạy. Nếu file gói không khớp SHA-256 đầy đủ trong `model_chot.json`, dừng phát hành F1; không dùng model khác ngầm định.
- `data_version` là fingerprint 12 ký tự SHA-256 của tập đầu vào traffic/feature đã dùng để fit gói. Lưu thêm fingerprint của N0 trong log/metadata để truy nguyên đầu vào mạng.

## 2. Nhãn, model điểm và CQR

- Giữ đúng nhãn AADT, quy tắc lọc và đặc trưng đã khóa trong Team 6 `PREREG.md` và `outputs/buoc_09/model_chot.json`; không train lại hoặc dò siêu tham số trong MA-2.3.
- Dự báo điểm trên thang log10 được đổi thành xe/ngày bằng `10**pred * duan`, với hệ số Duan từ gói đã khóa. Không tính lại Duan trên các thành phố F1.
- CQR dùng q10/q90 và q-hat LOCO đã khóa trong gói: `[q10 - q_hat, q90 + q_hat]` trên log10, rồi đổi mỗi cận bằng `10**cận`; không nhân Duan vào cận. Không cắt khoảng để ép dự báo điểm vào trong khoảng.
- Không hiệu chỉnh lại q-hat theo bốn thành phố F1. Chỉ dùng q-hat spatial làm phân tích độ nhạy phụ nếu báo riêng, không thay kết quả chính.

## 3. Phạm vi model theo loại đường

- Đếm số **trạm độc lập** theo `osm_type` trong dữ liệu AADT hợp lệ đã dùng để fit Team 6; khóa trạm là `(city, location_id)`, không đếm năm lặp của cùng trạm nhiều lần.
- Loại đường trong phạm vi khi có ít nhất **30 trạm độc lập** trong dữ liệu fit và `osm_type` được model phân vị xử lý. Ngưỡng 30 được khóa trước khi xem kết quả F1; nó loại các lớp có mẫu quá thưa để xác nhận độ phủ, đồng thời áp dụng thống nhất cho cả bốn thành phố.
- Áp ngưỡng theo đúng giá trị OSM `osm_type`, không gộp các loại đường sau khi xem số dự báo. `_link` là lớp riêng. `osm_type` thiếu/không nhận diện và lớp dưới ngưỡng nằm ngoài phạm vi.
- Ngoài phạm vi: `trong_pham_vi=False`; `predicted_aadt`, `q10`, `q90` để null. Không ngoại suy, không thay bằng baseline.

## 4. Đánh giá

- **Spatial:** dùng dự báo out-of-fold của thí nghiệm Team 6 với fold không gian 5 km EPSG:3035, seed 42; đánh giá MAE log10 và coverage thực của khoảng CQR 80%, tổng thể và từng `osm_type`. Đây là đánh giá chính cho vùng mới trong thành phố có dữ liệu train. Không đánh giá in-sample trên dự báo cuối để thay OOF.
- **LOCO:** dùng dự báo out-of-fold leave-one-city-out của Team 6; báo MAE log10 và coverage thực 80% tổng thể, theo loại đường, và theo thành phố. Báo số mẫu; đánh dấu nhóm dưới 10 trạm là không đáng tin theo cờ của Team 6, không diễn giải như bằng chứng đạt coverage.
- **Tập kiểm tra cố định của MA-2.3:** dùng `outputs/ml/test_locations.csv` làm tập khóa theo `(city, location_id)`. Với phép kiểm tra này, loại toàn bộ trạm test khỏi huấn luyện và hiệu chỉnh; huấn luyện/hiệu chỉnh một bản đánh giá theo cùng cách CQR Team 6 (q10/q90, calibration chỉ từ các trạm train), rồi chấm đúng một lần trên phần giao với nhãn Team 6 hợp lệ. Báo n trạm, coverage thực và kết quả theo loại đường. Không dùng tập test để chọn tham số, q-hat, ngưỡng phạm vi hay model F1. Đây là kiểm tra CQR trên holdout cố định; model phát hành vẫn là gói đã khóa ở mục 1.
- Coverage là tỷ lệ nhãn thật nằm trong `[q10,q90]` sau CQR. Báo coverage, số quan sát, và sai lệch so với 80%; không loại các loại đường có coverage xấu khỏi bảng.
- Với dữ liệu N0, phát hành dự báo trên cạnh `drive` của Vienna, Zurich, Hamburg, Oslo. Tạo đúng các cột `edge_id`, `osm_type`, `trong_pham_vi`, `predicted_aadt`, `q10`, `q90`, `model_version`, `data_version`; một cạnh một dòng, `edge_id` duy nhất.
- `danh_gia.csv` có kết quả OOF spatial/LOCO và phân rã theo loại đường. Kết quả của các cạnh N0 chỉ là đầu ra dự báo, không có nhãn để tự tính coverage.

## 5. Quy tắc khóa và triển khai

- Không đổi model, ngưỡng 30, q-hat hoặc định nghĩa coverage sau khi xem đánh giá F1. Mọi thay đổi phải ghi lý do và trạng thái đã xem kết quả.
- `outputs/network_aadt/<city>.parquet` là artifact sinh ra, không commit. Commit prereg, code tạo artifact và `danh_gia.csv`.
- Nếu thiếu gói model, OOF hoặc N0, ghi rõ đầu vào thiếu và dừng mục phụ thuộc; không tạo số đánh giá từ dữ liệu khác.

## Sửa đổi

- 2026-11-24: **Thay model F1 từ gói riêng Team 6 sang model pipeline của Mai có CQR.** Dùng model điểm HistGradientBoosting đang khóa ở `outputs/ml/model_pipeline.joblib`, cộng hai `HistGradientBoostingRegressor(loss="quantile", quantile=0.1/0.9)` với cùng đặc trưng và cấu hình chính (`max_iter=80`, `max_leaf_nodes=15`, `l2_regularization=1`, seed 42). Lý do: gói Team 6 đúng SHA và các bảng nhãn/đặc trưng đã yêu cầu hiện không có trong workspace, Thái chưa tạo/chuyển các artifact; chờ gói này sẽ chặn F1. Kế hoạch 7.8 cho phép thêm CQR vào pipeline model. Đã xem trước kết quả CQR Team 6 trong `outputs/BAO_CAO_TONG_HOP.md` và `outputs/buoc_09/model_chot.json` (q-hat LOCO 0.0875143; coverage LOCO 81.1%, spatial 80.8%); các số này không dùng để chọn hay hiệu chỉnh model pipeline.
  - Dùng holdout khóa trong `outputs/ml/test_locations.csv`; mọi năm của cùng `(city, location_id)` cùng phía. Trong số trạm train, 20% hiệu chỉnh được chọn cố định bằng `int(SHA256("<city>::<location_id>::cqr-cal-v1"), 16) % 5 == 0`; 80% còn lại fit hai model phân vị. Test không tham gia fit/hiệu chỉnh.
  - Điểm dự báo vẫn từ model pipeline hiện hành. Điểm bất thường là `max(q10_raw - y, y - q90_raw)` trên log10; q-hat lấy theo phân vị hữu hạn `ceil((n+1)*0.8)` như cách Team 6. Khoảng cuối `[q10_raw-q_hat, q90_raw+q_hat]`; đổi sang xe/ngày bằng `10**bound`, không nhân Duan. Không ép điểm dự báo vào khoảng.
  - `model_version` cho F1: `hgb-cqr-20261121T072608Z-6c4f0875dc6d-v1`, gồm version model điểm, data fingerprint và phiên bản quy trình CQR. Năm dự báo F1 là 2025; `direction="Unknown"`, `flow_scope="unknown"` cho cạnh vì mạng không có phạm vi đo đếm. `osm_oneway_implied` giữ bool/null và được mã hóa giống pipeline train.
  - Ngưỡng trong phạm vi 30 trạm độc lập áp trên dữ liệu train của pipeline (đếm duy nhất `(city, location_id)` theo `osm_type`), không đếm lặp các năm. Lớp dưới ngưỡng vẫn để null/false.
  - Tập kiểm tra CQR dùng một lần trên `test_locations.csv`, báo MAE log10, coverage tổng thể và theo `osm_type`, số dòng và số trạm. Đã ghi nhận rằng phép kiểm này là holdout trong các thành phố đã có trong train; đánh giá spatial/LOCO cho F1 tiếp tục theo mục 4 trước khi chốt G2.
  - **Kết quả holdout đã xem (24/11):** 12.249 dòng / 4.062 trạm test; q-hat `0.0204218` log10; coverage tổng thể `79.39%` và MAE log10 `0.2419`. Coverage thấp đáng kể ở một số lớp vẫn trong phạm vi: `living_street` 70.6% (n=33 trạm), `service` 70.1% (49), `trunk_link` 42.9% (29), `motorway_link` 74.8% (79), `secondary` 77.3% (765), `tertiary` 77.5% (824), `trunk` 78.9% (245). Không đổi q-hat hay ngưỡng sau khi thấy kết quả; giữ coverage theo lớp trong báo cáo và chưa kết luận F1 qua G2 cho tới khi có đánh giá spatial/LOCO.
  - **Bổ sung phương pháp đánh giá trước khi xem kết quả spatial/LOCO (24/11):** do đổi sang model pipeline, OOF Team 6 không đại diện cho model F1 hiện hành và không được dùng để chấm model này. `assets/f1_cv.py` sẽ fit lại point/quantile models cho từng outer fold, lấy q-hat chỉ từ 20% calibration locations thuộc fold train theo quy tắc đã khóa, và chấm OOF. Tập fixed-test bị loại khỏi mọi lần fit; spatial fold tái tạo quy trình Team 6 (ô 5 km EPSG:3035, nhóm cùng ô/osmid, seed 42) trên chính trạm train của pipeline, bao gồm Barcelona. LOCO là leave-one-city-out trên cùng tập train. Không thay model, cấu hình, q-hat rule, ngưỡng phạm vi hay tiêu chí sau khi xem kết quả.
  - **Kết quả OOF đã xem (24/11):** 5 spatial folds và 25 LOCO folds, mỗi phép chấm 49.633 dòng/16.247 trạm train-side; toàn bộ fixed-test bị loại khỏi fit. Spatial MAE log10 `0.2501`, coverage `78.45%`; LOCO MAE log10 `0.2923`, coverage `73.37%`. Các lớp trong phạm vi có coverage thấp gồm spatial `service` 60.50%, `trunk_link` 68.25%, `primary_link` 70.99%, `residential` 78.46%; LOCO `service` 38.15%, `trunk_link` 51.09%, `trunk` 60.84%, `primary` 67.79%, `tertiary` 75.94%. Theo thành phố LOCO, coverage dao động từ Dublin `39.05%` (420 trạm) đến Brno `88.95%` (478 trạm). Nhóm dưới 10 trạm được gắn `coverage_reliable=False` trong `danh_gia.csv`. Không đổi q-hat/ngưỡng/model sau kết quả; coverage thấp là giới hạn thực tế của F1 và **chưa đạt căn cứ để kết luận G2 đạt**.
  - **Đầu ra mạng (24/11 & cập nhật 26/11):** N0 và dự báo đã tạo trên tập $N_0$ chung cho Vienna (51.161 cạnh; 50.280 trong phạm vi), Zurich (24.558 cạnh; 24.384 trong phạm vi), Hamburg (**76.572** cạnh; 76.187 trong phạm vi), Oslo (**104.389** cạnh; 104.333 trong phạm vi), tổng **256.680** cạnh (255.184 cạnh trong phạm vi, 1.496 cạnh ngoài phạm vi được để null). Đã đối chiếu output với N0 chung nhận từ Drive: `edge_id` khớp 100% theo báo cáo đối chiếu. Quy tắc ghép F8 M3 và bản đồ sử dụng khóa duy nhất `(city, edge_id)`. Các parquet N0 và prediction là artifact sinh ra, không commit.
  - **Ghi chú thời điểm commit:** Các file preregistration (`PREREG_F1`, `PREREG_D1`) được commit lên repository cùng thời điểm với commit kết quả (`d71969d`), sau khi các quy tắc đánh giá đã được chốt và thực thi.
- 2026-11-28 (ghi vào file ngày 2026-11-30, TA-3.2): **Kết luận G2 của F1: đạt có điều kiện.** Quyết định này đưa ra **sau khi đã thấy** toàn bộ kết quả holdout, spatial và LOCO ở trên. Mục 4 chỉ chọn trước spatial là đánh giá chính, không viết trước ngưỡng đạt. Người quyết định: Thái; Mai đồng ý.
  - Số chấm: coverage spatial OOF tổng thể **78,45%** (49.633 dòng / 16.247 trạm; danh định 80%; dòng `g2_ket_luan` trong `danh_gia.csv`). Dùng spatial vì cả bốn thành phố F1 đều có trạm trong tập train (Vienna 59, Zurich 177, Hamburg 290, Oslo 685), nên dự báo cạnh N0 là "vùng mới trong thành phố có dữ liệu train". Ngưỡng đặt sau khi thấy số: tổng thể trong khoảng 75–85% thì đạt.
  - Điều kiện: loại đường trong phạm vi có coverage spatial dưới 75% được gắn `khoang_kem_tin_cay = true` trên bản đồ. Gồm `service` 60,50% (157 trạm), `trunk_link` 68,25% (114), `primary_link` 70,99% (58) và `pedestrian` 23,81% (33). Các cạnh này vẫn có dự báo, không đổi model, q-hat hay ngưỡng 30 trạm. `pedestrian` không có cạnh nào trong phạm vi ở N0 của bốn thành phố, nên không đổi bản đồ; ghi vào để luật áp nhất quán. Số cạnh bị gắn: Vienna 223, Zurich 77, Hamburg 314, Oslo 725, tổng 1.339 trên 255.184 cạnh trong phạm vi.
  - Giới hạn còn ghi rõ: holdout 79,39%; LOCO 73,37%, tức F1 **không** áp cho thành phố không có trạm train. LOCO của bốn thành phố F1: Vienna 69,54%, Zurich 83,38%, Hamburg 78,76%, Oslo 67,79%.
- **2026-12-01 — MA-5.2 / Q44 (bổ sung sau lượt chạy):** mở rộng xuất dự báo F1 sang Paris, Madrid, Rennes và London bằng bundle CQR hiện có `outputs/network_aadt/cqr_model.joblib`; không train lại hoặc hiệu chỉnh lại model/CQR. Giữ nguyên quy tắc phạm vi 30 trạm độc lập, schema và phương pháp đánh giá đã khóa. Lệnh chạy hoàn tất trước khi mục bổ sung này được ghi; đây là sai lệch trình tự preregistration và được ghi nhận công khai, không tuyên bố đây là đăng ký trước lượt chạy. Dự báo mạng không có nhãn thật để tính MAE/coverage; các số dưới đây là thống kê xuất mạng, không phải chỉ số chất lượng dự báo: Paris 65.456 cạnh (65.056 trong phạm vi, 400 ngoài phạm vi); Madrid 94.092 (93.672, 420); Rennes 76.768 (76.634, 134); London 384.551 (384.067, 484). Tổng 620.867 cạnh (619.429 trong phạm vi, 1.438 ngoài phạm vi). Cả bốn thành phố dùng `model_version=hgb-cqr-20261121T072608Z-6c4f0875dc6d-v1`, `data_version=6c4f0875dc6d`.

### MA-5.2 — kết luận theo thành phố (bổ sung 1/12)

Áp dụng luật G2 đã chốt ở Q43/TA-3.2: G2 của **F1 chung** đạt khi coverage spatial tổng thể nằm trong 75–85%; kết quả là 78,45%, nên F1 đạt G2. LOCO là thông tin tham khảo, không dùng làm cổng G2 riêng cho từng thành phố. Cả Paris, Madrid, Rennes và London đều có trạm trong dữ liệu train, nên cả bốn đủ điều kiện áp dụng F1 và được ghi **đạt theo G2 chung**. Coverage LOCO theo thành phố vẫn được báo riêng, không đổi kết luận G2. Kết luận này cập nhật trạng thái “chưa có căn cứ kết luận G2” ghi ngày 24/11, vì luật Q43 được chốt sau đó.

`khoảng_kém_tin_cậy` được đếm trên cạnh `trong_pham_vi=True` có `osm_type` thuộc `service`, `trunk_link`, `primary_link` (các loại có coverage spatial dưới 75%). Cạnh ngoài phạm vi không tính là cạnh kém tin cậy; chúng được ghi riêng.

| Thành phố | Tổng cạnh | Cạnh trong phạm vi | Ngoài phạm vi | Cạnh khoảng kém tin cậy | LOCO coverage tham khảo | Kết luận G2 |
|---|---:|---:|---:|---:|---:|---|
| Paris | 65.456 | 65.056 | 400 | 854 | 67,68% | Đạt theo G2 chung |
| Madrid | 94.092 | 93.672 | 420 | 490 | 78,84% | Đạt theo G2 chung |
| Rennes | 76.768 | 76.634 | 134 | 626 | 65,05% | Đạt theo G2 chung |
| London | 384.551 | 384.067 | 484 | 1.895 | 66,13% | Đạt theo G2 chung |
| **Tổng** | **620.867** | **619.429** | **1.438** | **3.865** | — | **F1 đạt G2 chung** |

Các số LOCO theo thành phố không phải coverage đo trên các cạnh N0; các cạnh N0 không có nhãn thật. Kết quả LOCO lấy từ `danh_gia.csv` của kiểm định đã có.

Trong bốn dòng `evaluation=network_export` của `danh_gia.csv`, `n_rows` là số cạnh trong phạm vi (`trong_pham_vi=True`); `group` ghi tổng cạnh, cạnh ngoài phạm vi, cạnh kém tin cậy, trạng thái G2 và coverage LOCO tham khảo. Các cột MAE/coverage thực để trống vì không có nhãn thật trên mạng N0.
- 2026-12-05 (Khanh quyết; **đã thấy** dự báo F1 toàn mạng của release 3/12): model điểm và hai model phân vị huấn luyện riêng nên dự báo điểm có thể nằm ngoài [q10, q90]. Release 3/12: Vienna 10,4% số cạnh trong phạm vi (đường `residential` có trung vị dự báo 16.086 xe/ngày, vì 46 trạm `residential` dùng để train của Vienna có trung vị 19.298, nhiều khả năng là trạm trên đường lớn bị gắn loại đường nhỏ khi ghép OSM), Rennes 3,4%, các thành phố khác ≤ 0,5%. Không train lại model; ở đầu ra toàn mạng (`assets.f1_network`) làm như sau:
  - **Ép dự báo điểm vào khoảng:** `predicted_aadt = clip(predicted_aadt, q10, q90)`. Đánh giá CQR (`cqr_validation.json`, `danh_gia.csv`, dự báo của tập test cố định) không đổi, vì không qua bước này.
  - **Cờ `do_tin_cay_thap`:** `true` cho cạnh trong phạm vi thuộc loại đường mà ở thành phố đó hơn **5%** cạnh trong phạm vi có dự báo nằm ngoài [q10, q90] **trước khi ép**. Trên release 3/12 luật này gắn cờ 53.985/874.613 cạnh: Vienna `residential` (15,8%) và `trunk` (6,5%), Rennes `trunk`, `primary`, `secondary`, Hamburg `trunk`, London `trunk`. Bản đồ F1 tô viền riêng cho các cạnh này.
