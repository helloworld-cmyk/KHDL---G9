# PREREG_D1 — Đánh giá đặc trưng bối cảnh D1

- Ngày khóa tiêu chí: 2026-11-24
- Người quyết định: Mai
- Commit/code lúc khóa: `2a57f71` (master sau PR #18; nhánh làm việc `team5-model`)
- Trạng thái tiêu chí: đã khóa trước khi chạy M3; các tiêu chí tại thời điểm khóa được giữ nguyên.
- Trạng thái thực thi cập nhật: đã hoàn thành paired CV cho ba khối đặc trưng quanh trạm trên cả hai model HistGradientBoosting và LightGBM. station_package đạt luật giữ đối với HistGradientBoosting nhưng không đạt đầy đủ luật giữ đối với LightGBM. city_package chưa đủ dữ liệu để kết luận.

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

### 7.1. Phạm vi đã chạy và file kết quả

Đã hoàn thành paired CV cho ba khối đặc trưng quanh trạm trên hai model:

- HistGradientBoosting (model pipeline của Mai).
- LightGBM (model sử dụng cấu hình đã chọn trong thí nghiệm Team 6).

Các khối được đánh giá:

- `population_station`
- `poi_station`
- `station_package`

Mỗi model có hai file kết quả riêng:

**HistGradientBoosting**

- `outputs/context/d1_m3_folds.csv`
- `outputs/context/d1_m3_summary.csv`

**LightGBM**

- `outputs/context/d1_m3_lgbm_folds.csv`
- `outputs/context/d1_m3_lgbm_summary.csv`

Mỗi cặp file gồm:

- File `folds`: 90 dòng, tương ứng 3 khối × (5 Spatial folds + 25 LOCO thành phố).
- File `summary`: 6 dòng, tương ứng 3 khối × 2 phương pháp đánh giá.
- Mỗi fold/thành phố có kết quả baseline, candidate và `d_mae_log10`.
- Mỗi so sánh dùng baseline và candidate trên cùng tập dòng hợp lệ của khối tương ứng.

Số dòng và số location đủ điều kiện:

| Khối | Dòng đủ điều kiện | Location đủ điều kiện |
|---|---:|---:|
| `population_station` | 49.619 | 16.241 |
| `poi_station` | 49.633 | 16.247 |
| `station_package` | 49.619 | 16.241 |

Quy ước trong các bảng kết quả: `d = MAE_candidate - MAE_baseline`; `d < 0` nghĩa là candidate tốt hơn baseline. Cột `-mean(d)` thể hiện mức cải thiện trung bình. SD là sample standard deviation (`ddof=1`).

### 7.2. Kết quả HistGradientBoosting

| Khối | Spatial `-mean(d)` | Spatial SD | LOCO `-mean(d)` | LOCO SD | LOCO thành phố candidate tốt hơn |
|---|---:|---:|---:|---:|---:|
| `population_station` | 0.004879 | 0.002537 | 0.001235 | 0.012422 | 13/25 |
| `poi_station` | 0.001992 | 0.003269 | 0.002222 | 0.009132 | 13/25 |
| `station_package` | 0.004319 | 0.003503 | 0.003067 | 0.013213 | 13/25 |

#### Đối chiếu luật giữ `station_package`

Đối với HistGradientBoosting:

1. Điều kiện Spatial: `-mean(d) = 0.004319`, lớn hơn `SD(d) = 0.003503` → **đạt**.
2. Điều kiện LOCO: candidate tốt hơn baseline ở 13/25 thành phố và kém hơn ở 12/25 thành phố. Số thành phố candidate kém hơn không vượt quá một nửa tổng số thành phố → **đạt**.

**Kết luận theo đúng luật đã khóa: `station_package` đạt điều kiện giữ đối với HistGradientBoosting trong thí nghiệm này.**

Kết luận này chỉ áp dụng cho model và tập dữ liệu đã chạy. Đây chưa phải quyết định đưa đặc trưng vào pipeline triển khai; việc đó vẫn cần PR thay đổi hợp đồng 3B.5 theo mục 5.

#### Kết quả các khối đơn

- `population_station`: Spatial đạt điều kiện `-mean(d) >= SD(d)`. Đây là kết quả phân tích đóng góp; không thay thế luật quyết định giữ `station_package`.
- `poi_station`: Spatial không đạt điều kiện `-mean(d) >= SD(d)` vì `0.001992 < 0.003269`. Đây cũng là kết quả phân tích đóng góp, không phải căn cứ để thay đổi thành phần của `station_package` sau khi xem kết quả.
- Cả hai khối đơn đều có 13/25 thành phố LOCO mà candidate tốt hơn baseline. Không suy rộng kết quả này thành kết luận giữ riêng từng khối.

### 7.3. Kết quả LightGBM

LightGBM được đánh giá bằng paired CV riêng, giữ cùng cách chia fold/thành phố và nguyên tắc so sánh baseline-candidate theo preregistration.

| Khối | Spatial `-mean(d)` | Spatial SD | LOCO `-mean(d)` | LOCO SD | LOCO thành phố candidate tốt hơn |
|---|---:|---:|---:|---:|---:|
| `population_station` | 0.003352 | 0.001488 | 0.008622 | 0.027142 | 11/25 |
| `poi_station` | 0.003780 | 0.002311 | 0.001758 | 0.019619 | 13/25 |
| `station_package` | 0.003337 | 0.002147 | 0.006160 | 0.022807 | 12/25 |

#### Đối chiếu luật giữ `station_package`

Đối với LightGBM:

1. Điều kiện Spatial: `-mean(d) = 0.003337`, lớn hơn `SD(d) = 0.002147` → **đạt**.
2. Điều kiện LOCO: candidate tốt hơn baseline ở 12/25 thành phố và kém hơn ở 13/25 thành phố. Số thành phố candidate kém hơn vượt quá một nửa tổng số thành phố → **không đạt**.

**Kết luận theo đúng luật đã khóa: `station_package` không đạt đầy đủ điều kiện giữ đối với LightGBM trong thí nghiệm này.**

#### Kết quả các khối đơn

- `population_station`: Spatial đạt điều kiện `-mean(d) >= SD(d)`, nhưng candidate kém hơn baseline ở 14/25 thành phố LOCO.
- `poi_station`: các so sánh số liệu của khối này đạt điều kiện Spatial và candidate kém hơn baseline ở 12/25 thành phố LOCO. Đây là kết quả phân tích đóng góp của khối đơn.
- Theo mục 4, hai khối đơn chỉ phục vụ phân tích đóng góp. Không dùng kết quả riêng của `poi_station` để thay thế quyết định đối với `station_package` hoặc chọn hậu nghiệm một khối để đưa vào pipeline.

### 7.4. So sánh quyết định giữa hai model

| Model | Spatial `station_package` | LOCO candidate kém hơn baseline | Kết luận theo luật giữ |
|---|---|---:|---|
| HistGradientBoosting | `0.004319 >= 0.003503` — đạt | 12/25 | **Đạt** |
| LightGBM | `0.003337 >= 0.002147` — đạt | 13/25 | **Không đạt đầy đủ** |

Hai model cho kết quả khác nhau đối với `station_package`:

- HistGradientBoosting đạt cả điều kiện Spatial và LOCO.
- LightGBM đạt điều kiện Spatial nhưng không đạt điều kiện LOCO.

Không gộp kết quả hai model thành một kết luận chung và không dùng kết quả của model này để thay cho model còn lại. Theo đúng preregistration, kết luận giữ được áp dụng riêng cho từng model.

### 7.5. Phạm vi chưa hoàn tất và giới hạn kết luận

Các nội dung sau chưa có kết quả đầy đủ:

1. **`city_package`:** dữ liệu hiện ghép được 729 dòng ở 3 thành phố, thấp hơn ngưỡng tối thiểu 5 thành phố. Theo luật đã khóa, kết luận là **chưa đủ dữ liệu**; không được kết luận giữ hoặc loại.
2. **Phân tích độ nhạy bán kính 250 m/2 km:** chưa có kết quả được ghi trong các CSV kết quả hiện tại. Kết quả bán kính chính không thay thế cho phân tích độ nhạy đã đăng ký.
3. **Metric bổ sung:** các CSV hiện tại báo MAE log10 và số dòng/location; chưa thể hiện MAE xe/ngày hoặc permutation importance.
4. **Phạm vi city-level:** chưa đủ số thành phố có covariate để áp dụng luật giữ `city_package`. Không suy rộng kết quả của các khối quanh trạm sang gói cấp thành phố.
5. **Triển khai:** kết quả thực nghiệm không tự động cho phép đưa đặc trưng vào model pipeline. Việc thay đổi pipeline vẫn cần PR riêng và phải tuân thủ hợp đồng 3B.5.

Do đó, trạng thái tổng thể của M3 D1 là: **đã hoàn thành paired CV cho ba khối quanh trạm trên cả HistGradientBoosting và LightGBM; `station_package` đạt luật giữ đối với HistGradientBoosting nhưng không đạt đầy đủ luật giữ đối với LightGBM; `city_package` chưa đủ dữ liệu để kết luận. Phân tích độ nhạy và metric bổ sung vẫn chưa hoàn tất.**

## 8. Sửa đổi sau khi xem kết quả

Không sửa tiêu chí đã khóa.

Mọi thay đổi về phạm vi chạy bổ sung, dữ liệu đầu vào, model hoặc phân tích độ nhạy phải được ghi rõ ngày thực hiện, lý do và kết quả đã xem trước khi thay đổi. Không thay ngưỡng hoặc luật giữ để làm cho kết quả đã quan sát trở thành đạt.