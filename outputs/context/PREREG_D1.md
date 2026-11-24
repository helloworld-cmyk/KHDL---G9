# PREREG_D1 — Đánh giá đặc trưng bối cảnh D1

- Ngày khóa: 2026-11-24
- Người quyết định: Mai
- Commit/code lúc khóa: `2a57f71` (master sau PR #18; nhánh làm việc `team5-model`)
- Trạng thái: khóa tiêu chí trước khi chạy M3; chưa chạy M3 trên các đầu vào D1 của đợt này.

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

## 6. Sửa đổi

Chưa có.
