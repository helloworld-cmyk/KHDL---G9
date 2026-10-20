# Dữ liệu giao thông Lyon

**Nguồn dữ liệu gốc:**

- [Métropole de Lyon — Comptage Criter](https://data.grandlyon.com/portail/fr/jeux-de-donnees/comptage-criter-metropole-lyon/info)

## 1. Trường đầu vào

- [metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json](raw/metropole-de-lyon_pvo_patrimoine_voirie.pvocomptagecriter.json)

| Trường | Ý nghĩa |
|---|---|
| `id`, `gid`, `identifiantptm`, `identifiantcontroleur` | Mã bản ghi, điểm đo và bộ điều khiển; trường id có thể tùy phiên bản nguồn |
| `anneereference`, `nom` | Năm tham chiếu, tên điểm đo |
| `positionnement`, `distancelignearret` | Thông tin bố trí, khoảng cách đến vạch dừng |
| `typepostemesure`, `typecapteur`, `nbvoies` | Loại điểm đo, cảm biến, số làn |
| `moyennejoursouvrable` | Lưu lượng trung bình ngày làm việc |
| `debithorairemax`, `horairedebitmax`, `estvalide` | Lưu lượng giờ lớn nhất, giờ tương ứng, trạng thái xác nhận |
| `geometry` | Vị trí điểm đo |

## 2. Quy trình xử lý

Theo [lyon.ipynb](lyon.ipynb):

1. **Đọc và lọc năm.** Đọc file JSON có cấu trúc GeoJSON bằng GeoPandas. Bỏ dòng thiếu `anneereference` để mỗi bản ghi có năm tham chiếu cho bước nhóm và chia file.

2. **Chọn đếm xe cơ giới.** Chỉ giữ `typepostemesure == Comptage tous véhicules`, loại đếm xe đạp và các giá trị khác. Notebook xem `typecapteur`, `estvalide` để kiểm tra nhưng không dùng chúng làm điều kiện lọc.

3. **Cộng lưu lượng trong nhóm.** Nhóm theo `identifiantptm`, `anneereference`; cộng `moyennejoursouvrable` thành `AAWT`. Code coi các dòng cùng điểm/năm là các thành phần cần cộng; không nhân/chia theo `nbvoies`, không loại trùng trước phép cộng.

4. **Lấy thuộc tính đại diện.** Lấy `nom` và `nbvoies` của dòng đầu nhóm làm `raw_name`, `raw_lanes`; không đếm số dòng để suy số làn. Hình học đại diện là Point có tọa độ bằng trung bình cộng tọa độ các điểm trong nhóm.

5. **Chuẩn hóa bảng không gian.** Đổi `anneereference` → `year`, tạo GeoDataFrame với CRS EPSG:4326. Tọa độ được lấy trung bình trong hệ địa lý; code không có phép `to_crs` riêng chuyển từ CRS nguồn EPSG:4171 trước khi gán CRS mới.

6. **Ghép OSM.** Gọi `points_matching` trên toàn bộ bảng sau tổng hợp, không bỏ trùng mã hoặc hình học trước khi ghép. Bổ sung tên, loại đường, số làn, một chiều, khoảng cách, giới hạn tốc độ và mã OSM; giữ vị trí đại diện.

7. **Kiểm tra và xuất.** Gọi `validate_dataset`: bỏ thiếu `AAWT` hoặc hình học, giữ `2 <= AAWT <= 200000`. Duyệt các năm có trong `year`, xuất `treated/Lyon_AAWT_YYYY.geojson`; không chọn mã PTM hoặc năm vào các trường đầu ra.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `raw_lanes` | Số làn theo nguồn hoặc ánh xạ trong notebook |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Mã điểm và năm không xuất thành thuộc tính. Notebook gán CRS EPSG:4326 sau tổng hợp, không có phép chuyển riêng từ CRS nguồn EPSG:4171.

## 4. Một bản ghi mẫu

[Lyon_AAWT_2024.geojson](treated/Lyon_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AAWT": 1804.0,
    "raw_name": "155_Gailleton_Pt.Gallieni",
    "raw_lanes": 1.0,
    "osm_name": null,
    "osm_type": "primary",
    "osm_lanes": 2.0,
    "osm_oneway": "True",
    "osm_distance": 2.157488649759533,
    "osm_maxspeed": 50.0,
    "osmid": 5005979.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      4.83059142,
      45.749005
    ]
  }
}
```
