# Dữ liệu giao thông Dublin

**Nguồn dữ liệu gốc:**

- [Dublin City Council — SCATS Detector Volume, January–June 2023](https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jan-jun-2023).
- [Dublin City Council — SCATS Detector Volume, July–December 2023](https://data.smartdublin.ie/dataset/dcc-scats-detector-volume-jul-dec-2023).
- [Dublin City Council — Traffic Signals and SCATS Sites Locations](https://data.smartdublin.ie/dataset/traffic-signals-and-scats-sites-locations-dcc).

Các liên kết được lưu trong [source.txt](source.txt).

## 1. Trường đầu vào

**Số đếm theo giờ:** 12 file `raw/scats<month>2023.zip`, từ tháng 1 đến tháng 12/2023. Mỗi ZIP chứa một CSV; ví dụ [scatsjanuary2023.zip](raw/scatsjanuary2023.zip) chứa `SCATSJanuary2023.csv`. Tên tháng trong tên ZIP viết thường, trong tên CSV viết hoa chữ đầu; notebook dùng `filenames` và `filenames2` tương ứng.

| Trường | Ý nghĩa |
|---|---|
| `End_Time` | Thời điểm kết thúc kỳ đo, định dạng `YYYYMMDDHHMMSS` |
| `Region` | Mã khu vực của trạm |
| `Site` | Mã trạm SCATS, dùng để tổng hợp và nối với bảng vị trí |
| `Detector` | Mã detector thuộc trạm |
| `Sum_Volume` | Tổng số xe được detector ghi nhận trong kỳ đo |
| `Avg_Volume`, `Weighted_Avg`, `Weighted_Var`, `Weighted_Std_Dev` | Các thống kê bổ sung trong CSV; không được đọc vào quy trình vì notebook chỉ lấy năm cột đầu |

**Bảng vị trí:** [dcc_traffic_signal_sites_20221130.geojson](raw/dcc_traffic_signal_sites_20221130.geojson).

| Trường | Ý nghĩa |
|---|---|
| `SiteID` | Mã trạm, tương ứng `Site` trong CSV |
| `Site_Description_Cap`, `Site_Description_Lower` | Mô tả vị trí viết hoa và viết thường |
| `Region` | Mã khu vực |
| `Lat`, `Long` | Vĩ độ, kinh độ |
| `Site_Type` | Loại vị trí: `SCATS Site` có detector SCATS và đèn tín hiệu; `Signal Site` chỉ có đèn tín hiệu, theo chú thích notebook |
| `geometry` | Hình học Point WGS84, thứ tự tọa độ kinh độ, vĩ độ |

Khác Hamburg, nguồn lưu lượng Dublin chưa cung cấp sẵn AADT/AAWT. Hai chỉ số được tính từ số đếm giờ, có bước nội suy giờ thiếu như mô tả dưới đây.

## 2. Quy trình xử lý

Theo [dublin.ipynb](dublin.ipynb), sử dụng hàm trong [temporal_agg.py](../../../assets/temporal_agg.py):

1. **Đọc từng tháng.** Đặt `year = 2023`, mở lần lượt 12 ZIP và CSV bên trong bằng `zipfile`, không cần giải nén thủ công. Đọc năm cột đầu bằng `usecols=range(5)`; chuyển `End_Time` sang thời gian với định dạng `%Y%m%d%H%M%S`. Code không gán múi giờ hoặc xử lý riêng giờ mùa hè.

2. **Cộng số đếm detector tại trạm.** Nhóm theo `End_Time`, `Site`, cộng `Sum_Volume` của các detector và đặt tên cột kết quả là `AADT`. Ở bước này, tên cột chỉ là tên trung gian: giá trị vẫn là số đếm theo kỳ giờ, chưa phải trung bình ngày năm. Không có bước lọc riêng số đếm âm, detector trùng hoặc kiểm tra đủ detector của từng trạm.

3. **Nối tháng và tạo lưới giờ.** Nối 12 bảng, đổi thứ tự index thành `Site`, `End_Time`; gọi `hourly_to_aadt` với `counts_name=['AADT']`, mặc định `limit_hours=4`, `minimum_hours=24`. Hàm tạo lưới mọi trạm × mọi giờ từ thời điểm nhỏ nhất đến lớn nhất của bảng đã nối, bổ sung các dòng thiếu bằng NaN. Khoảng này không được ép thành toàn bộ năm lịch.

4. **Nội suy giờ thiếu.** Với từng trạm, dùng `interpolate(method='linear', limit=4)` cho cột số đếm. Đây là bước ước tính giá trị giờ bị thiếu, không phải mô hình dự báo lưu lượng. `limit=4` giới hạn số giá trị được điền liên tiếp; một khoảng thiếu dài hơn vẫn có thể được điền một phần, không bị loại nguyên khoảng ngay tại bước này.

5. **Chọn ngày hợp lệ và cộng lưu lượng ngày.** Sau nội suy, đếm số giờ có số liệu của từng trạm–ngày. Chỉ giữ ngày có đúng 24 giờ hiện diện, rồi cộng các số đếm giờ thành tổng ngày. Các ngày không đạt điều kiện bị loại, không điền tổng ngày bằng 0.

6. **Tính AADT và AAWT.** Lấy trung bình tổng ngày hợp lệ của từng trạm để tạo `AADT`; lấy riêng thứ Hai–thứ Sáu để tạo `AADT_AAWT`. Không loại riêng ngày lễ, không yêu cầu đủ 365 ngày hợp lệ và không cân chỉnh thêm theo mùa. Hàm trả về tỷ lệ bao phủ giờ/ngày, lưu trong `hourly_capture_rate`, `daily_capture_rate`; các tỷ lệ này không được ghi vào GeoJSON cuối.

7. **Đọc và nối vị trí.** Đọc GeoJSON vị trí, chỉ giữ `Site_Type == 'SCATS Site'`. Đổi `SiteID` → `Sites`, `Site_Description_Lower` → `Street_name`, đặt index `Sites` rồi nối bảng chỉ số theo mã trạm. Lệnh `.join(df)` mặc định là `left`: giữ các vị trí SCATS trong bảng tham chiếu; mã lưu lượng không có vị trí tương ứng không được đưa vào bảng này.

8. **Ghép đường OSM.** Gọi `points_matching` trên bảng đã nối, giữ vị trí nguồn và bổ sung tên đường, loại đường, số làn, thuộc tính một chiều, khoảng cách, giới hạn tốc độ và mã OSM. Hàm mặc định tìm từ bán kính 3 m, tăng 3 m đến giới hạn tham số 20 m, vòng lặp hiện tại xét đến 18 m; ưu tiên mức quan trọng của `highway`, rồi khoảng cách. Không ghép được đường thì các thuộc tính OSM để thiếu; không dùng kết quả ghép để tính lại lưu lượng.

9. **Kiểm tra hợp lệ.** Gọi `validate_dataset`: bỏ dòng thiếu AADT hoặc hình học; giữ `2 <= AADT <= 200000`. Không kiểm tra ngưỡng riêng cho AAWT và không yêu cầu có kết quả OSM.

10. **Đổi tên và xuất.** Đổi `AADT_AAWT` → `AAWT`, `Street_name` → `raw_name`; chọn các chỉ số, hình học và thuộc tính OSM để xuất `treated/Dublin_AADT_AAWT_2023.geojson`, `index=False`. Không xuất mã trạm, năm, khu vực, loại vị trí hoặc tỷ lệ bao phủ vào thuộc tính; năm nằm trong tên file.

File [Dublin_AADT_AAWT_2023.geojson](treated/Dublin_AADT_AAWT_2023.geojson) hiện có **546 bản ghi**, trong đó **2 bản ghi thiếu `osmid`**. Đây là số đếm từ file đầu ra hiện có; không lấy số lượng từ các output cũ trong notebook.

Số đếm được cộng ở cấp trạm SCATS từ các detector. Notebook không phân tách hướng đo hoặc đối chiếu từng detector với một mặt cắt đường; không suy diễn phạm vi đếm của trạm từ thuộc tính một chiều của đường OSM.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Trung bình tổng số đếm ngày hợp lệ trong năm tại trạm, lượt xe/ngày |
| `AAWT` | Trung bình tổng số đếm ngày hợp lệ thứ Hai–thứ Sáu, lượt xe/ngày |
| `raw_name` | Mô tả vị trí từ `Site_Description_Lower` |
| `osm_name` | Tên đường OSM được ghép |
| `osm_type` | Loại đường theo thẻ `highway` |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính một chiều của đường OSM; file hiện có có thể biểu diễn bằng chuỗi `"True"`/`"False"` |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học Point WGS84, nằm ngoài `properties` |

Các giá trị thiếu được ghi là `null`. Không có chỉ số riêng cho xe tải hoặc vận tốc thực đo. `osm_maxspeed` là giới hạn tốc độ trên đường, không phải vận tốc trung bình của xe; `osm_oneway` không xác định hướng đếm của trạm.

## 4. Một bản ghi mẫu

Lấy từ file hiện có [Dublin_AADT_AAWT_2023.geojson](treated/Dublin_AADT_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 5935.690410958904,
    "AAWT": 6316.325,
    "raw_name": "abbey st @ marlborough st (luas)",
    "osm_name": "Abbey Street Lower",
    "osm_type": "unclassified",
    "osm_lanes": 1.0,
    "osm_oneway": "True",
    "osm_distance": 0.06434185650025455,
    "osm_maxspeed": 30.0,
    "osmid": 529166764.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -6.257607,
      53.348754
    ]
  }
}
```
