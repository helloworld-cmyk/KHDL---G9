# Dữ liệu giao thông Paris

**Nguồn dữ liệu gốc:**

- [Paris Data — Comptage routier, Historique des capteurs permanents](https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents-historique/)

## 1. Trường đầu vào

- [opendata_txt_2023](raw/opendata_txt_2023)
- [referentiel-comptages-routiers.geojson](raw/referentiel-comptages-routiers.geojson)

| Trường | Ý nghĩa |
|---|---|
| `iu_ac`, `t_1h`, `q` | Mã đoạn đo, thời điểm theo giờ, số xe trong giờ; ba trường được đọc từ file đếm |
| `k`, `etat_trafic`, `etat_barre` | Các trường khác của file giờ; không được đọc trong bước tổng hợp |
| `iu_ac`, `libelle`, `date_debut`, `date_fin` | Mã đoạn, tên đoạn, thời gian hiệu lực trong bảng tham chiếu |
| `iu_nd_amont`, `libelle_nd_amont`, `iu_nd_aval`, `libelle_nd_aval` | Mã và tên nút đầu/cuối đoạn |
| `geo_point_2d`, `geometry` | Tọa độ phụ trợ và hình học đoạn đo |

## 2. Quy trình xử lý

Theo [paris.ipynb](paris.ipynb):

1. **Đọc các file giờ.** Đọc từng file trong `raw/opendata_txt_2023` bằng dấu `;`, chỉ lấy `iu_ac`, `t_1h`, `q`. Bỏ dòng thiếu `q` rồi nối bảng; không lọc theo các trạng thái giao thông vì chúng không được đọc vào.

2. **Chuẩn hóa thời gian và bỏ trùng.** Đổi `t_1h` → `time`, chuyển sang datetime, sắp theo thời gian và bỏ bản ghi trùng hoàn toàn theo mã/giờ/số đếm. Nếu cùng mã và giờ nhưng `q` khác nhau thì cả hai chưa được giải quyết bởi bước bỏ trùng này.

3. **Chuẩn bị tham chiếu và ghép OSM.** Đọc bảng đoạn đo; tạo `raw_direction` bằng tên nút đầu → cuối, gán `raw_oneway=True`, đổi `iu_ac` thành số nguyên. Chỉ giữ mã xuất hiện trong số đếm, chuyển hình học về EPSG:4326, gọi `lines_matching`, rồi giữ dòng đầu cho mỗi mã.

4. **Tạo lưới giờ đầy đủ.** Đặt index số đếm là `iu_ac`, `time`, gọi `hourly_to_aadt` với mặc định `limit_hours=4`, `minimum_hours=24`. Hàm tạo mọi cặp mã × giờ từ thời điểm nhỏ nhất đến lớn nhất, chèn giá trị thiếu cho giờ chưa có quan sát.

5. **Nội suy và chọn ngày.** Nội suy tuyến tính riêng từng mã, điền tối đa bốn giá trị thiếu liên tiếp theo hành vi pandas. Khoảng thiếu dài hơn vẫn có thể được điền một phần; sau đó chỉ giữ ngày có đúng 24 giờ có số liệu.

6. **Tính lưu lượng ngày và năm.** Cộng `q` trong từng mã/ngày hợp lệ. `AADT` là trung bình các tổng ngày còn lại; `AAWT` chỉ lấy ngày thứ Hai–thứ Sáu. Không coi ngày bị loại là 0, không loại riêng ngày lễ hoặc yêu cầu đủ 365 ngày.

7. **Ghép lại thông tin đường.** Đổi hai cột tổng hợp thành `AADT`, `AAWT`, nối inner với tham chiếu theo `iu_ac`. Lấy `libelle` làm `raw_name`, giữ thông tin hướng, hình học và OSM; các tỷ lệ bao phủ do hàm trả về không được xuất.

8. **Kiểm tra và lưu.** Gọi `validate_dataset` dựa trên `AADT`: bỏ thiếu lưu lượng/hình học, giữ `2 <= AADT <= 200000`; không kiểm tra ngưỡng riêng `AAWT`. Xuất `treated/Paris_AADT_AAWT_2023.geojson`, `index=False`. Hàm không tự chia năm, vì vậy khoảng thời gian đầu vào cần đúng năm muốn tổng hợp.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_direction` | Nhãn hướng đo từ nguồn |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_lanes` | Số làn từ OSM |
| `osmid` | Mã đường OSM được ghép |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Không xuất mã đoạn hoặc tỷ lệ bao phủ. Code không yêu cầu đủ 365 ngày; hàm tổng hợp không tự tách dữ liệu nhiều năm.

## 4. Một bản ghi mẫu

[Paris_AADT_AAWT_2023.geojson](treated/Paris_AADT_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 22658.92517006803,
    "AAWT": 23557.4,
    "raw_name": "Royale",
    "raw_oneway": true,
    "raw_direction": "Royale-St_Honore --> Concorde-Royale",
    "osm_name": "Rue Royale",
    "osm_type": "primary",
    "osm_oneway": null,
    "osm_lanes": 4.0,
    "osmid": 362310465.0,
    "osm_maxspeed": 50.0
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        2.32315100216499,
        48.86840946671428
      ],
      [
        2.321921968454346,
        48.866699330300804
      ]
    ]
  }
}
```
