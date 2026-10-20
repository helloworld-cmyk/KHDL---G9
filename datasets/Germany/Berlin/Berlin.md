# Dữ liệu giao thông Berlin

**Nguồn dữ liệu gốc:**

- [Digitale Plattform Stadtverkehr Berlin — Verkehrsdetektion](https://api.viz.berlin.de/daten/verkehrsdetektion), theo [source.txt](source.txt).
- Mô tả định dạng và kiểm soát chất lượng: [raw/readme.txt](raw/readme.txt).

## 1. Trường đầu vào

Notebook dùng **bản kiểm soát chất lượng cũ, cấp MQ**: tổng các làn của một mặt cắt theo một chiều đường. Không cần bộ `det_val_hr_*` của từng detector.

**Số liệu theo giờ:** `raw/mq_hr_YYYY_MM.csv.gz`, đủ 12 tháng cho mỗi năm **2023 và 2024**, phân cách bằng `;`.

| Trường | Ý nghĩa |
|---|---|
| `mq_name` | Mã ngắn của mặt cắt đo; khóa nối với bảng vị trí |
| `tag`, `stunde` | Ngày và giờ địa phương; giờ 8 tương ứng 08:00–08:59 |
| `qualitaet` | Chất lượng giờ đo; theo readme, MQ chỉ có giá trị khi đủ số liệu hợp lệ từ mọi detector thuộc mặt cắt |
| `q_kfz_mq_hr`, `q_pkw_mq_hr`, `q_lkw_mq_hr` | Số tất cả xe cơ giới, xe con, xe tải trong giờ |
| `v_kfz_mq_hr`, `v_pkw_mq_hr`, `v_lkw_mq_hr` | Vận tốc trung bình tương ứng của ba nhóm xe, km/h |

**Bảng vị trí:** [Stammdaten_Verkehrsdetektion_2022_07_20.xlsx](raw/Stammdaten_Verkehrsdetektion_2022_07_20.xlsx).

| Trường | Ý nghĩa |
|---|---|
| `MQ_KURZNAME`, `MQ_ID15` | Mã ngắn và mã định danh mặt cắt |
| `DET_NAME_ALT`, `DET_NAME_NEU`, `DET_ID15` | Tên cũ, tên mới và mã detector thuộc mặt cắt |
| `STRASSE`, `POSITION`, `POS_DETAIL` | Tên đường, vị trí và mô tả chi tiết |
| `RICHTUNG`, `SPUR` | Hướng đo và thông tin làn |
| `LÄNGE (WGS84)`, `BREITE (WGS84)` | Kinh độ, vĩ độ |
| `INBETRIEBNAHME`, `ABBAUDATUM`, `DEINSTALLIERT` | Thời điểm hoạt động, tháo dỡ và trạng thái ngừng lắp đặt |
| `annotation`, `KOMMENTAR` | Ghi chú nguồn |

## 2. Quy trình xử lý

Theo [berlin.ipynb](berlin.ipynb):

1. **Kiểm tra và đọc từng năm.** Đặt `YEARS = (2023, 2024)`. Hàm `load_mq_year` yêu cầu đủ 12 file tháng của năm đang xử lý; thiếu file thì báo lỗi. Đọc từng CSV nén, không cần giải nén thủ công. Phần đầu notebook đọc thử tháng 1/2024 chỉ phục vụ xem dữ liệu và biểu đồ.

2. **Tạo thời gian và chỉ mục.** Ghép `tag` với `stunde`, chuyển theo định dạng `%d.%m.%Y %H`. Chỉ giữ thời điểm thuộc đúng năm yêu cầu, đặt index `mq_name`, `time`; nối 12 tháng và sắp xếp chỉ mục. Không cộng thêm các làn vì dữ liệu MQ đã được nguồn tổng hợp.

3. **Làm sạch và đổi tên.** Bỏ `tag`, `stunde`, `qualitaet`; code không lọc chất lượng thêm theo cột này. Đổi vận tốc âm thành thiếu. Đổi các cột số đếm thành `flow`, `flow_cars`, `flow_trucks`, vận tốc thành `average_speed`, `speed_cars`, `speed_trucks`. Không có bước riêng đổi số đếm âm thành thiếu ở đây.

4. **Bổ sung giờ thiếu.** Gọi `hourly_to_aadt` riêng cho từng năm với `limit_hours=4`, `minimum_hours=24`. Hàm tạo lưới mọi mã mặt cắt × mọi giờ từ thời điểm nhỏ nhất đến lớn nhất của bảng năm; nội suy tuyến tính riêng từng mã, điền tối đa bốn giá trị thiếu liên tiếp. Khoảng thiếu dài hơn vẫn có thể được điền một phần.

5. **Chọn ngày và tổng hợp ngày.** Sau nội suy, giữ ngày có đúng 24 giờ mà ít nhất một trong ba cột số đếm có giá trị. Cộng từng loại số đếm thành lưu lượng ngày. Vận tốc ngày được tính bằng trung bình có trọng số theo lưu lượng của nhóm xe tương ứng; không cộng vận tốc.

6. **Tính chỉ số năm.** Lấy trung bình các lưu lượng ngày hợp lệ để tạo `AADT`, `TR_AADT`; chỉ lấy thứ Hai–thứ Sáu để tạo `AAWT`, `TR_AAWT`, không loại riêng ngày lễ. `savg`, `TR_savg` là trung bình cộng các vận tốc ngày đã tính trọng số ở bước trước. Không yêu cầu đủ 365/366 ngày hợp lệ, không bù ngày bị loại bằng 0.

7. **Giữ kết quả hai năm riêng biệt.** Chỉ giữ sáu chỉ số lưu lượng/vận tốc, lưu tỷ lệ bao phủ giờ/ngày trong `capture_rates`, giải phóng bảng giờ rồi mới xử lý năm tiếp theo. Nối kết quả với index `year`, `mq_name` để cùng mặt cắt ở hai năm vẫn là hai dòng riêng; không trộn số liệu khi tính trung bình.

8. **Chuẩn bị vị trí mặt cắt.** Đọc bảng Excel, tạo Point EPSG:4326 từ kinh độ/vĩ độ. Giữ dòng đầu cho mỗi `MQ_KURZNAME` để có một vị trí đại diện; đổi tên trường, lấy `STRASSE` làm `raw_name`, `RICHTUNG` làm `raw_direction`. Không lọc theo thời điểm đưa vào hoạt động hoặc tháo dỡ.

9. **Nối vị trí và ghép OSM.** Nối `inner` theo `mq_name` ↔ `MQ_KURZNAME`, loại kết quả không có mặt cắt tương ứng trong bảng vị trí. Gọi `points_matching` trên bảng hai năm, bổ sung thuộc tính đường OSM và giữ vị trí nguồn; không tách bảng vị trí duy nhất trước khi ghép. Gán `raw_oneway=True` cho mọi dòng vì số liệu ở cấp mặt cắt theo chiều.

10. **Kiểm tra và xuất.** Gọi `validate_dataset` dựa trên `AADT`: bỏ dòng thiếu chỉ số hoặc hình học, giữ `2 <= AADT <= 200000`. Không kiểm tra ngưỡng riêng cho AAWT, xe tải, vận tốc hoặc yêu cầu có OSM. Tách theo index năm, xuất `treated/Berlin_AADT_AAWT_2023.geojson` và `treated/Berlin_AADT_AAWT_2024.geojson` với `index=False`; không ghi mã mặt cắt, năm hoặc tỷ lệ bao phủ vào thuộc tính.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT`, `TR_AADT` | Lưu lượng tất cả xe cơ giới và xe tải trung bình ngày năm, lượt xe/ngày |
| `AAWT`, `TR_AAWT` | Lưu lượng tương ứng trung bình ngày thứ Hai–thứ Sáu, lượt xe/ngày |
| `savg`, `TR_savg` | Vận tốc trung bình ngày được lấy trung bình qua các ngày hợp lệ, km/h |
| `raw_name`, `raw_direction` | Tên đường và hướng từ bảng vị trí |
| `raw_oneway` | Giá trị True gán cho số liệu mặt cắt theo chiều |
| `osm_name`, `osm_type` | Tên và loại đường OSM |
| `osm_lanes`, `osm_oneway` | Số làn và thuộc tính một chiều từ OSM |
| `osm_distance`, `osm_maxspeed` | Khoảng cách đến đường ghép (m, xấp xỉ) và giới hạn tốc độ (km/h) |
| `osmid`, `geometry` | Mã đường OSM và hình học điểm đo |

`raw_oneway` mô tả phạm vi hướng đo, không xác nhận đường thực tế chỉ cho lưu thông một chiều. Năm nằm trong tên file; các giá trị thiếu được ghi là `null`.

## 4. Một bản ghi mẫu

Lấy từ file hiện có [Berlin_AADT_AAWT_2024.geojson](treated/Berlin_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 11171.411347517731,
    "TR_AADT": 2214.113475177305,
    "AAWT": 12390.015,
    "TR_AAWT": 2416.665,
    "savg": 41.99492629887885,
    "TR_savg": 41.379974494859134,
    "raw_name": "Bundesallee",
    "raw_direction": "Nord",
    "osm_name": "Bundesallee",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": "True",
    "osm_distance": 1.2529520207845357,
    "osm_maxspeed": 50.0,
    "osmid": 61423419.0,
    "raw_oneway": true
  },
  "geometry": {
    "type": "Point",
    "coordinates": [13.33104097, 52.48843966]
  }
}
```
