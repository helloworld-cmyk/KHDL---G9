# Data contract · Dữ liệu giao thông chuẩn hóa

Áp dụng cho `treated/`, dựa trên **Table 2, Table 4 và Methods** của [paper](https://doi.org/10.1038/s41597-025-05698-y), đối chiếu với notebook và GeoJSON của 17 thành phố.

## 1. Đơn vị dữ liệu

| Nội dung | Quy định |
|---|---|
| Định dạng | GeoJSON `FeatureCollection` |
| Vị trí | `datasets/<quốc gia>/<thành phố>/treated/` |
| Tên file | `<City>_AADT_<year>.geojson`, `<City>_AAWT_<year>.geojson` hoặc `<City>_AADT_AAWT_<year>.geojson` |
| Một feature | Một quan sát lưu lượng của điểm/đoạn đường trong năm tham chiếu; phạm vi làn và hướng theo nguồn |
| Hệ tọa độ | WGS84 / EPSG:4326; tọa độ theo thứ tự **kinh độ, vĩ độ** |
| Điều kiện cốt lõi | Có hình học hợp lệ và ít nhất một giá trị `AADT` hoặc `AAWT` |
| Ngữ cảnh | Thành phố và năm lấy từ đường dẫn/tên file; bổ sung thành cột khi ghép nhiều file |

`geometry` nằm ngoài `properties`; các thuộc tính còn lại nằm trong `properties`. Năm tham chiếu không bảo đảm có đủ 365/366 ngày quan sát.

## 2. Từ điển thuộc tính

### 2.1. Hình học và chỉ tiêu lưu lượng chính

`geometry` bắt buộc. Hai chỉ tiêu lưu lượng dưới đây được phép xuất riêng hoặc cùng nhau.

| Thuộc tính | Kiểu | Đơn vị | Ý nghĩa |
|---|---|---|---|
| `geometry` | `Point` / `LineString` | Độ | Vị trí điểm đo hoặc hình học đoạn đường nguồn; ghép OSM không mặc định thay hình học này. |
| `AADT` | Số | Lượt xe/ngày | **Annual Average Daily Traffic**: lưu lượng trung bình ngày năm, gồm mọi ngày trong tuần, theo số liệu nguồn/ngày hợp lệ. |
| `AAWT` | Số | Lượt xe/ngày | **Annual Average Weekday Traffic**: lưu lượng trung bình ngày thứ Hai–thứ Sáu; quy tắc ngày lễ tùy nguồn. |

### 2.2. Nhóm xe và vận tốc

Các trường này tùy chọn. `TR_` chỉ nhóm xe tải/xe nặng; `2W_` chỉ nhóm xe hai bánh **theo phân loại của nguồn**. Hậu tố `pct` biểu diễn phần trăm, không phải số lượt xe.

| Thuộc tính | Kiểu | Đơn vị | Ý nghĩa |
|---|---|---|---|
| `TR_AADT` | Số | Lượt xe/ngày | Lưu lượng nhóm xe tải/xe nặng trung bình ngày năm. |
| `TR_AAWT` | Số | Lượt xe/ngày | Lưu lượng nhóm xe tải/xe nặng trung bình ngày thứ Hai–thứ Sáu. |
| `2W_AADT` | Số | Lượt xe/ngày | Lưu lượng nhóm xe hai bánh trung bình ngày năm; hiện có ở Marseille. |
| `TR_pct_AADT` | Số | % | Tỷ lệ nhóm xe tải/xe nặng trong lưu lượng AADT, thang 0–100. |
| `TR_pct_AAWT` | Số | % | Tỷ lệ nhóm xe tải/xe nặng trong lưu lượng AAWT, thang 0–100. |
| `savg` | Số | km/h | Chỉ số vận tốc trung bình từ nguồn hoặc từ phép tổng hợp vận tốc; cách tính cụ thể theo notebook. |
| `s85` | Số | km/h | Chỉ số vận tốc phân vị 85 (V85) từ nguồn: khoảng 85% quan sát có vận tốc không vượt giá trị này, trước các phép gộp. |
| `TR_savg` | Số | km/h | Chỉ số vận tốc trung bình của nhóm xe tải/xe nặng. |
| `TR_s85` | Số | km/h | Chỉ số V85 của nhóm xe tải/xe nặng. |

**Cách dùng:** không cộng lưu lượng tổng với thành phần. Tỷ lệ phải đúng mẫu số và kỳ đo; vận tốc không được cộng như số lượt xe.

### 2.3. Thông tin phép đo từ nguồn địa phương

Tùy chọn; có thể lấy trực tiếp từ raw hoặc được ánh xạ trong notebook.

| Thuộc tính | Kiểu | Đơn vị | Ý nghĩa |
|---|---|---|---|
| `raw_name` | Chuỗi | — | Tên đường, tên cổng hoặc mô tả vị trí đo theo nguồn. |
| `raw_oneway` | Boolean | — | `true`: bản ghi đo riêng một hướng; `false`: bản ghi đại diện tổng hai hướng; thiếu: chưa xác định. |
| `raw_direction` | Chuỗi / số | Theo nguồn | Nhãn hướng, đích đến hoặc góc chỉ hướng; để `null` khi bản ghi là tổng hai hướng. |
| `raw_lanes` | Số | Làn | Số làn thuộc phạm vi đo theo nguồn/ánh xạ; không mặc định bằng số làn của đường OSM. |
| `raw_techno` | Chuỗi | — | Kỹ thuật hoặc thiết bị đếm, giữ nhãn nguồn. |
| `raw_note` | Chuỗi | — | Ghi chú chất lượng/điều kiện đo theo năm; hiện có ở Hamburg. |
| `Street_id` | Chuỗi | — | Mã trạm nguồn của Hamburg; giữ số 0 đầu, chỉ có ý nghĩa định danh trong nguồn đó. |
| `year` | Số nguyên | Năm | Năm số liệu khi được xuất thành cột; hiện có ở Hamburg và phải khớp tên file. |

**Phân biệt hướng:** `raw_oneway` là **phạm vi đếm**, `osm_oneway` là **chế độ lưu thông của đường**. Không tự chia đôi lưu lượng hai hướng.

### 2.4. Thuộc tính đường OpenStreetMap

Sáu cột đầu là bộ cột OSM chung theo Table 2, **cho phép giá trị `null`**. `osm_distance` bổ sung cho dữ liệu điểm.

| Thuộc tính | Kiểu đang gặp | Đơn vị | Ý nghĩa |
|---|---|---|---|
| `osmid` | Số nguyên / số thực | — | Mã nguyên của đường tham chiếu OSM được ghép; không phải mã cảm biến. |
| `osm_name` | Chuỗi | — | Tên đường được ghép; có thể thiếu dù đã ghép được mã đường. |
| `osm_type` | Chuỗi | — | Phân loại đường theo thẻ `highway`, như `primary`, `secondary`, `residential`. |
| `osm_lanes` | Số | Làn | Số làn được ghi trong thuộc tính của đường OSM. |
| `osm_oneway` | Boolean / chuỗi | — | Chế độ một chiều: có cả Boolean, chuỗi `"True"`/`"False"`, nhãn `"-1"`, `"reversible"` trong dữ liệu hiện có. |
| `osm_maxspeed` | Số | km/h | Giới hạn tốc độ của đường theo OSM, khác vận tốc quan sát. |
| `osm_distance` | Số | m | Khoảng cách xấp xỉ từ điểm đo đến đường được ghép; hỗ trợ đánh giá kết quả ghép, chỉ áp dụng cho Point. |

Đọc `osm_oneway` theo nhãn, không coi mọi chuỗi khác rỗng là `true`. **`osmid` không duy nhất**: nhiều năm, hướng hoặc hình học có thể cùng mã; không dùng riêng mã này để loại trùng/cộng lưu lượng.

## 3. Quy trình chung và đầu ra bắt buộc

### 3.1. Quy trình xử lý

Áp dụng theo dạng dữ liệu nguồn; các bước tổng hợp chỉ thực hiện khi raw chưa có chỉ số năm.

| Bước | Xử lý chính | Kết quả cần đạt |
|---|---|---|
| 1. Đọc và chọn dữ liệu | Chọn thành phố, năm, nhóm xe; đọc số đếm và bảng vị trí. | Xác định được mã đo, thời gian, đơn vị và phạm vi hướng/làn. |
| 2. Làm sạch | Chuẩn hóa kiểu số, thời gian, mã nguồn; kiểm tra thiếu, trùng và ghi chú chất lượng. | Bảng dữ liệu có ý nghĩa và đơn vị nhất quán. |
| 3. Tổng hợp lưu lượng | Giữ chỉ số năm có sẵn; nếu là dữ liệu giờ/ngày thì cộng thành tổng ngày rồi tính AADT/AAWT. Gộp làn/hướng khi xác định chúng bổ sung nhau; ưu tiên tổng nguồn có sẵn. | Lưu lượng theo điểm/đoạn đo và năm, có ghi rõ khoảng thời gian được dùng. |
| 4. Chuẩn hóa không gian | Nối vị trí bằng mã nguồn; chuyển hình học về EPSG:4326. | Point/LineString hợp lệ, khớp đúng phép đo. |
| 5. Bổ sung OSM | Ghép điểm/đoạn với đường OSM hoặc nối bảng tham chiếu có sẵn. | Bộ thuộc tính OSM; giữ `null` khi thiếu thông tin. |
| 6. Kiểm tra và xuất | Kiểm tra hình học, lưu lượng chính, đơn vị và năm; tách file theo thành phố/năm. | GeoJSON trong `treated/`, đọc lại được và đúng cấu trúc bên dưới. |

### 3.2. Đầu ra bắt buộc

**Mỗi feature phải có hình học và ít nhất một trong hai giá trị AADT/AAWT hợp lệ** theo Table 4. Bộ cột OSM theo Table 2 phải có mặt nhưng cho phép thiếu giá trị.

| Thuộc tính | Yêu cầu đầu ra |
|---|---|
| `geometry` | Luôn có Point/LineString hợp lệ, EPSG:4326. |
| `AADT` | Phải có giá trị số hợp lệ nếu không có AAWT hợp lệ. |
| `AAWT` | Phải có giá trị số hợp lệ nếu không có AADT hợp lệ. |
| `osmid` | Có cột; cho phép `null`. |
| `osm_name` | Có cột; cho phép `null`. |
| `osm_type` | Có cột; cho phép `null`. |
| `osm_lanes` | Có cột; cho phép `null`. |
| `osm_oneway` | Có cột; cho phép `null`. |
| `osm_maxspeed` | Có cột; cho phép `null`. |

File phải là `FeatureCollection`, đặt tên theo Mục 1 và xác định được thành phố/năm. Các thuộc tính khác là tùy chọn; xuất khi nguồn cung cấp hoặc quy trình xác định được.

## 4. Những khác biệt cần giữ khi so sánh thành phố

| Nội dung | Đối chiếu thực tế | Cách diễn giải |
|---|---|---|
| Ngày làm việc | [Vienna](Austria/Vienna/Vienna.md) loại ngày lễ; [Berlin](Germany/Berlin/Berlin.md), [Dublin](Ireland/Dublin/Dublin.md), [Milan](Italy/Milan/Milan.md) lọc thứ Hai–thứ Sáu. | AAWT có thể dùng khác tập ngày. |
| Nhóm xe nặng | [Brno](Czechia/Brno/Brno.md) gồm xe tải và xe buýt; Vienna dùng nhóm `LkwÄ`. | Cùng tiền tố `TR_` chưa bảo đảm cùng định nghĩa loại xe. |
| Độ phủ năm | Milan 2024 dùng tháng 1–11. | Chỉ số phản ánh khoảng dữ liệu hiện có. |
| Vận tốc | [Rennes](France/Rennes/Rennes.md) lấy trung bình V85 hai hướng; [Marseille](France/Marseille/Marseille.md) đổi `vitesse` thành `savg`, chưa xác minh loại tốc độ. | Trung bình V85 không bảo đảm là V85 chung; đọc định nghĩa nguồn. |
| Chất lượng | `raw_note` của [Hamburg](Germany/Hamburg/Hamburg.md) có cảnh báo công trường/dữ liệu không dùng được; notebook vẫn giữ các dòng này. | Lọc theo ghi chú phù hợp mục đích phân tích. |

## 5. Quy tắc kiểm tra và sử dụng

1. **Thiếu dữ liệu:** dùng `null`; cột tùy chọn có thể vắng. Không tự điền thiếu bằng 0 hoặc suy AADT từ AAWT.
2. **Thời gian:** tổng hợp riêng từng năm. [Hàm tổng hợp giờ](../assets/temporal_agg.py) nội suy `limit=4`, giữ ngày đủ 24 giờ; khoảng thiếu dài có thể được điền một phần. Milan có giờ rỗng nhận 0 từ resample.
3. **Ngưỡng:** paper giữ [2, 200.000] lượt xe/ngày. [Hàm kiểm định](../assets/validate_dataset.py) chỉ lọc chỉ số chính: AADT nếu có, ngược lại AAWT. Milan hiện không gọi hàm này.
4. **Ý nghĩa:** tỷ lệ thuộc [0, 100]; lưu lượng/vận tốc không âm; không bắt buộc AAWT > AADT. Chỉ so thành phần với tổng khi cùng phạm vi và cách tổng hợp. Các kiểm tra này chưa đồng nhất giữa notebook.
5. **Định danh:** khi ghép, giữ thành phố, năm, mã nguồn và hướng đo nếu có. Số feature không phải số cảm biến độc lập; lượt qua điểm đo không phải số phương tiện duy nhất toàn thành phố.
