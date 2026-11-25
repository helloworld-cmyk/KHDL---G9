# PREREG_D1 — Đánh giá đặc trưng bối cảnh D1

- Ngày khóa tiêu chí: 2026-11-24
- Người quyết định: Mai
- Commit/code lúc khóa: `2a57f71` (master sau PR #18; nhánh làm việc `team5-model`)
- Trạng thái tiêu chí: đã khóa trước khi chạy M3; các tiêu chí tại thời điểm khóa được giữ nguyên.
- Trạng thái thực thi cập nhật: đã chạy paired CV cho ba khối đặc trưng quanh trạm trên model HistGradientBoosting. Chưa hoàn tất toàn bộ phạm vi hai model và city-level package theo prereg.

## Những kết quả đã biết trước khi khóa

- Đã biết báo cáo Team 6 và kết quả mô hình LightGBM/CQR ở `outputs/BAO_CAO_TONG_HOP.md`, gồm kết quả spatial và LOCO. Đây là kết quả của thí nghiệm trước, không phải kết quả M3 D1.
- Chưa có `outputs/context/station_context.parquet` trong workspace tại thời điểm khóa. Vì vậy chưa xem kết quả M3 khi thêm dân số/POI hoặc đặc trưng cấp thành phố.
- Không dùng kết quả M3 để thay các luật dưới đây. Nếu phải sửa luật, ghi ngày, lý do và đã xem kết quả nào ở mục “Sửa đổi”.

## 1. Câu hỏi và các gói đặc trưng

So sánh từng model với chính nó trên cùng các dòng đánh giá, khi thêm từng khối sau:

1. `population_station`: `pop_500m`, `pop_1km` và `pop_density_1km` (GHSL 2020; không thay theo năm). Tính thêm bán kính 250 m và 2 km từ cùng raster làm phân tích độ nhạy đã định trước.
2. `poi_station`: `poi_500m`; tính thêm bán kính 250 m và 2 km từ cùng snapshot OSM làm phân tích độ nhạy đã định trước.
3. `station_package`: các biến dân số và POI ở bán kính chính 500 m/1 km; đây là gói quanh trạm dùng cho quyết định chính. Các bán kính 250 m/2 km chỉ là phân tích độ nhạy, không thay gói chính sau khi xem kết quả.
4. `city_package`: `population`, `cars_per_1000`, `gdp_per_capita_real` từ `contracts/city_year_context.csv`, ghép chính xác theo thành phố và năm.

Hai model phải được báo riêng: (a) model pipeline HistGradientBoosting của Mai và (b) LightGBM trong thí nghiệm Team 6. Với mỗi model, chạy baseline không có khối đang xét và candidate có đúng khối đó. Không đổi nhãn, thuật toán, siêu tham số, seed hoặc cách chia giữa hai phía của một phép so sánh. Không trộn kết quả của hai model để quyết định giữ.

## 2. Nhãn, lọc và xử lý thiếu

- Nhãn là AADT quan sát hợp lệ theo quy tắc lọc của model tương ứng; loại AAWT và nhãn mô hình hóa. Giữ quy tắc `months_covered.isna() | months_covered >= 9` nếu trường này có mặt.
- Mỗi dòng kiểm định được ghép cặp với baseline bằng khóa trạm/thành phố/năm tương ứng. Khi một khối thiếu, so baseline và candidate trên cùng tập dòng complete-case của khối đó; báo số dòng và số trạm bị loại.
- Không điền giá trị D1 từ ngoài phạm vi raster/OSM. Không nội suy đặc trưng cấp thành phố, không ngoại suy sang năm chưa có. Với `city_package`, chỉ nhận dòng có đủ cả ba biến ở đúng `city, year`; nếu thiếu bất kỳ biến nào thì loại dòng đó khỏi cả hai phía của phép so sánh gói này.
- Các giá trị đặc trưng được chuẩn hóa/điền thiếu (nếu model yêu cầu) chỉ fit trên phần train của fold. Không dùng nhãn hoặc thống kê từ fold kiểm định.

## 3. Hai cách kiểm định

- **Spatial:** 5 fold theo ô vuông 5 km EPSG:3035, seed 42, theo cách chia Team 6; các bản ghi của cùng một trạm luôn ở cùng fold. Dùng MAE log10(AADT) theo fold và so sánh ghép cặp cùng fold.
- **LOCO:** lần lượt giữ lại một thành phố, train trên các thành phố còn lại và đánh giá trên thành phố bị giữ. Báo MAE log10 theo từng thành phố và trung bình macro qua các thành phố đủ điều kiện. Với city package, thành phố bị giữ vẫn chỉ được dùng biến cấp thành phố đã có đúng năm trong dữ liệu; không fit biến đổi hoặc mô hình trên nhãn của thành phố đó.
- Cùng một fold/thành phố và cùng tập dòng hợp lệ phải được dùng cho baseline và candidate của từng khối.

## 4. Thước đo và luật giữ

- Thước đo chính: MAE trên `log10(AADT)`. Báo thêm MAE xe/ngày, số dòng/trạm, và tầm quan trọng hoán vị của từng khối nếu phép đo thực hiện được mà không thay fold.
- Chênh lệch ghép cặp là `d = MAE_candidate - MAE_baseline`; độ lệch chuẩn dùng sample SD (`ddof=1`).
- **Gói quanh trạm** (`station_package`) được giữ riêng cho từng model chỉ khi: (i) spatial `-mean(d) >= SD(d)` qua 5 fold; và (ii) LOCO MAE của candidate không cao hơn baseline ở quá một nửa số thành phố đủ điều kiện. Nếu số thành phố LOCO dưới 3, không kết luận “giữ”.
- **Gói cấp thành phố** được giữ riêng cho từng model chỉ khi: (i) LOCO `-mean(d) >= SD(d)` qua các thành phố đủ điều kiện; và (ii) candidate không làm tăng MAE spatial trung bình. Cần ít nhất 5 thành phố LOCO có đủ covariate để kết luận “giữ”; ít hơn thì kết luận “chưa đủ dữ liệu”, không thay bằng chỉ số khác.
- Hai khối đơn `population_station` và `poi_station` được báo riêng để phân tích đóng góp; quyết định triển khai cho gói quanh trạm dựa trên `station_package`, không chọn hậu nghiệm khối tốt hơn.
- Kết quả âm, không đủ dữ liệu, hoặc hai model bất đồng đều được ghi vào `danh_gia.csv`.

## 5. Dùng đặc trưng cho năm mới

- Dân số quanh trạm là đặc trưng tĩnh năm 2020; POI dùng đúng snapshot có ngày trong `sources.json`.
- Với city package, chỉ dùng giá trị có sẵn cho đúng năm dự báo. Không forward-fill, nội suy hay ngoại suy giá trị thiếu/năm mới. Nếu thiếu một trong ba biến, model/package đó không phát hành dự báo cho dòng đó; báo số dòng và thành phố bị ảnh hưởng.
- Không đưa bất kỳ khối nào vào model pipeline cho tới khi kết quả qua luật ở mục 4 và có PR đổi hợp đồng 3B.5.

## 6. Sửa đổi tiêu chí

Không có sửa đổi tiêu chí sau ngày khóa 2026-11-24.

Các kết quả ở mục 7 là kết quả thực thi sau khi khóa, không được dùng để thay đổi hồi tố các ngưỡng, cách chia fold, metric hoặc luật giữ đã đăng ký tại mục 1–5.

## 7. Kết quả thực thi sau khóa

### 7.1. Phạm vi đã chạy

Đã chạy paired CV cho ba khối đặc trưng quanh trạm trên model pipeline HistGradientBoosting:

- `population_station`
- `poi_station`
- `station_package`

Kết quả được lưu tại:

- `outputs/context/d1_m3_folds.csv`
- `outputs/context/d1_m3_summary.csv`

Kiểm kê kết quả:

- `d1_m3_folds.csv`: 90 dòng, gồm 3 khối × (5 Spatial folds + 25 LOCO thành phố).
- `d1_m3_summary.csv`: 6 dòng, gồm 3 khối × 2 phương pháp đánh giá.
- Mỗi fold/thành phố có kết quả baseline, candidate và `d_mae_log10`.
- Mỗi so sánh dùng baseline và candidate trên cùng tập dòng hợp lệ của khối tương ứng.

Số dòng và số location đủ điều kiện được ghi trong CSV:

| Khối | Dòng đủ điều kiện | Location đủ điều kiện |
|---|---:|---:|
| `population_station` | 49.619 | 16.241 |
| `poi_station` | 49.633 | 16.247 |
| `station_package` | 49.619 | 16.241 |

### 7.2. Kết quả tổng hợp

Quy ước `d = MAE_candidate - MAE_baseline`; `d < 0` nghĩa là candidate tốt hơn baseline. Cột `-mean(d)` thể hiện mức cải thiện trung bình.

| Khối | Spatial `-mean(d)` | Spatial SD | LOCO `-mean(d)` | LOCO SD | LOCO thành phố candidate tốt hơn |
|---|---:|---:|---:|---:|---:|
| `population_station` | 0.004879 | 0.002537 | 0.001235 | 0.012422 | 13/25 |
| `poi_station` | 0.001992 | 0.003269 | 0.002222 | 0.009132 | 13/25 |
| `station_package` | 0.004319 | 0.003503 | 0.003067 | 0.013213 | 13/25 |

### 7.3. Đối chiếu luật giữ `station_package`

Đối với model HistGradientBoosting:

1. Điều kiện Spatial: `-mean(d) = 0.004319`, lớn hơn `SD(d) = 0.003503` → **đạt**.
2. Điều kiện LOCO: candidate có MAE thấp hơn baseline ở 13/25 thành phố và cao hơn ở 12/25 thành phố. Số thành phố candidate kém hơn không vượt quá một nửa tổng số thành phố → **đạt**.

**Kết luận theo đúng luật đã khóa: `station_package` đạt điều kiện giữ đối với model HistGradientBoosting trong thí nghiệm này.**

Kết luận này chỉ áp dụng cho model và tập dữ liệu đã chạy. Đây chưa phải quyết định đưa đặc trưng vào pipeline triển khai; việc đó vẫn cần PR thay đổi hợp đồng 3B.5 theo mục 5.

### 7.4. Kết quả các khối đơn

- `population_station`: Spatial đạt điều kiện `-mean(d) >= SD(d)`. Đây là kết quả phân tích đóng góp; không thay thế luật quyết định giữ `station_package`.
- `poi_station`: Spatial không đạt điều kiện `-mean(d) >= SD(d)` vì `0.001992 < 0.003269`. Đây cũng là kết quả phân tích đóng góp, không phải căn cứ để thay đổi thành phần của `station_package` sau khi xem kết quả.
- Cả hai khối đơn đều có 13/25 thành phố LOCO mà candidate tốt hơn baseline. Không suy rộng kết quả này thành kết luận giữ riêng từng khối.

### 7.5. Phạm vi chưa hoàn tất và giới hạn kết luận

Các nội dung sau chưa được thể hiện trong hai CSV kết quả hiện tại:

1. **LightGBM Team 6:** chưa có kết quả paired CV tương ứng trong hai CSV. Vì vậy chưa thể kết luận cho model LightGBM hoặc so sánh quyết định giữ giữa hai model.
2. **`city_package`:** dữ liệu hiện ghép được 729 dòng ở 3 thành phố, thấp hơn ngưỡng tối thiểu 5 thành phố. Theo luật đã khóa, kết luận là **chưa đủ dữ liệu**; không được kết luận giữ hoặc loại.
3. **Phân tích độ nhạy bán kính 250 m/2 km:** chưa có kết quả được ghi trong hai CSV hiện tại.
4. **Metric bổ sung:** hai CSV hiện tại báo MAE log10 và số dòng/location; chưa thể hiện MAE xe/ngày hoặc permutation importance.
5. Kết quả hiện tại không tự động cho phép đưa đặc trưng vào model pipeline. Việc thay đổi pipeline vẫn cần PR riêng và phải tuân thủ hợp đồng 3B.5.

Do đó, trạng thái tổng thể của M3 D1 là: **đã hoàn thành paired CV cho ba khối quanh trạm trên HistGradientBoosting; `station_package` đạt luật giữ của prereg đối với model này; LightGBM Team 6 và city-level package chưa đủ kết quả để kết luận.**

## 8. Sửa đổi sau khi xem kết quả

Không sửa tiêu chí đã khóa.

Mọi thay đổi về phạm vi chạy bổ sung, dữ liệu đầu vào, model hoặc phân tích độ nhạy phải được ghi rõ ngày thực hiện, lý do và kết quả đã xem trước khi thay đổi. Không thay ngưỡng hoặc luật giữ để làm cho kết quả đã quan sát trở thành đạt.