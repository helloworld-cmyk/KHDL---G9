# Dữ liệu giao thông Grenoble

**Nguồn dữ liệu gốc:**

- [Grenoble Alpes Métropole — Comptages tous modes de déplacement (CSV nguồn)](https://grenoble-backoffice.data4citizen.com/dataset/resultats_de_l_observatoire_des_comptages_de_mobilite/resource/c430bf0a-e6bd-42e1-ad60-0278754dbd5b)

## 1. Trường đầu vào

- [c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv](raw/c430bf0a-e6bd-42e1-ad60-0278754dbd5b.csv)

| Trường | Ý nghĩa |
|---|---|
| `_id`, `id`, `ogc_fid`, `uid_filaire`, `fid`, `boucle` | Các mã định danh và mã vòng đếm |
| `emplacement`, `orientation`, `type` | Tên vị trí, hướng, cấu hình làn/hướng |
| `fiabilite`, `orien_etiq`, `commentaire` | Độ tin cậy, nhãn hướng, ghi chú |
| `tmja_2022_mois1 … tmja_2022_mois12` | Các chỉ số lưu lượng tháng năm 2022 |
| `tmja_2022_moistmja_2022` | Lưu lượng trung bình ngày năm 2022 |
| `x`, `y`, `geo_point_2d` | Tọa độ nguồn; geo_point_2d có dạng vĩ độ, kinh độ |

## 2. Quy trình xử lý

Theo [grenoble.ipynb](grenoble.ipynb):

1. **Đọc bảng đếm.** Đọc CSV năm 2022; kiểm tra các cấu hình `type`, thông tin vòng đếm `boucle` và mức độ tin cậy `fiabilite`.

2. **Suy số làn được đo.** Ánh xạ `type` thành `raw_lanes`: các cấu hình đơn như `simple droit`, `tourne a droite`, `tourne a gauche` nhận 1; cấu hình `double` nhận 2; `triple droit` nhận 3. Đây là ánh xạ từ cấu hình nguồn, không phải số làn lấy từ OSM.

3. **Lọc độ tin cậy.** Loại đúng nhãn `Inutilisable pour les comptages`. Giữ cả nhãn độ tin cậy tốt và `Inconnue`; không yêu cầu mọi dòng phải có độ tin cậy đã xác nhận.

4. **Chọn chỉ số năm và tạo vị trí.** Dùng trực tiếp `tmja_2022_moistmja_2022` làm `AADT`, không tính lại từ 12 cột tháng. Đổi `emplacement` → `raw_name`, `orientation` → `raw_direction`; tách chuỗi `geo_point_2d` theo thứ tự vĩ độ, kinh độ để tạo Point EPSG:4326.

5. **Bỏ bản ghi không dùng được.** Loại dòng thiếu `AADT` hoặc hình học, sau đó loại `AADT == 0`. Notebook không nhóm nhiều vòng đếm hoặc cộng các làn thành một đoạn đường.

6. **Bổ sung OSM và hướng.** Gọi `points_matching` cho từng điểm, giữ nguyên vị trí nguồn và bổ sung các thuộc tính đường. Gán `raw_oneway=True` cho tất cả dòng, giữ nguyên nhãn hướng từ nguồn.

7. **Kiểm tra và lưu.** Chọn các cột đầu ra, gọi `validate_dataset` để giữ `2 <= AADT <= 200000` và hình học không thiếu. Ghi `treated/Grenoble_AADT_2022.geojson`; không xuất mã vòng đếm hoặc các chỉ số tháng.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_direction` | Nhãn hướng đo từ nguồn |
| `raw_lanes` | Số làn theo nguồn hoặc ánh xạ trong notebook |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

`raw_lanes` được suy từ cấu hình nguồn; `raw_oneway` là giá trị gán trong code.

## 4. Một bản ghi mẫu

[Grenoble_AADT_2022.geojson](treated/Grenoble_AADT_2022.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 7252.247318939523,
    "raw_name": "Catane",
    "raw_oneway": true,
    "raw_direction": 267,
    "raw_lanes": 2,
    "osm_name": null,
    "osm_type": "motorway",
    "osm_lanes": 3.0,
    "osm_oneway": "True",
    "osm_distance": 2.8125159709206953,
    "osm_maxspeed": 70.0,
    "osmid": 23766401.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      5.702365659654363,
      45.18013315934961
    ]
  }
}
```
