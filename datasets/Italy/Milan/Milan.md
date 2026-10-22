# Dữ liệu giao thông Milan

**Nguồn dữ liệu gốc:**

- [Comune di Milano — AREA C: accessi mensili settembre 2024](https://dati.comune.milano.it/dataset/ds2850_area-c-accessi-mensili-settembre-2024): ví dụ bộ lưu lượng theo tháng trong [source.txt](source.txt).
- [Comune di Milano — Varchi Area C](https://dati.comune.milano.it/dataset/ds82_infogeo_varchi_elettronici_localizzazione_/resource/87908ed9-9640-43c3-9678-cecf6cf1773f): vị trí các cổng vào Area C.

## 1. Trường đầu vào

**Số đếm mỗi 30 phút:** các ZIP trong [raw](raw/), tên dạng `dsNNNN_ingressi_areac_YYYY_MM.zip`, chứa CSV `ingressi_areac_YYYY_MM.csv`.

| Năm | File raw hiện có | Khoảng thời gian được tổng hợp |
|---|---|---|
| 2023 | 12 tháng, tháng 1–12 | 01/01/2023–31/12/2023 |
| 2024 | 11 tháng, tháng 1–11 | 01/01/2024–30/11/2024 |

| Trường CSV được sử dụng | Ý nghĩa |
|---|---|
| `dataora` | Thời điểm đo |
| `id_varco` | Mã cổng đo, dùng để tổng hợp và nối với bảng vị trí |
| `numero_transiti` | Số lượt xe đi qua trong kỳ đo của dòng dữ liệu |

**Bảng vị trí:** [ingressi_areac_varchi.shp](raw/ingressi_areac_varchi_shp/ingressi_areac_varchi.shp), hệ tọa độ EPSG:4326.

| Trường shapefile | Ý nghĩa |
|---|---|
| `id_amat` | Mã cổng, tương ứng `id_varco` trong CSV |
| `label` | Tên cổng/vị trí đo |
| `geometry` | Hình học Point WGS84, thứ tự tọa độ kinh độ, vĩ độ |

## 2. Quy trình xử lý

Theo [milan.ipynb](milan.ipynb), sử dụng hàm trong [temporal_agg.py](../../../assets/temporal_agg.py):

1. **Đọc dữ liệu từng năm.** Chọn các ZIP của 2023 và 2024, đọc ba trường lưu lượng trong CSV. Cộng `numero_transiti` theo thời điểm và mã cổng, sau đó nối các tháng với khóa năm.

2. **Chuẩn hóa và tổng hợp giờ.** Đổi tên thành `datetime`, `checkpoint_id`, `number_of_transits`; bỏ hậu tố múi giờ và chuyển thời gian sang datetime. Cộng số đếm thành giờ bằng `resample('h').sum()` riêng cho từng năm và cổng. Giờ rỗng trong khoảng resample có thể nhận giá trị 0.

3. **Xử lý giờ thiếu.** Gọi `hourly_to_aadt` riêng từng năm, nội suy tuyến tính tối đa bốn giá trị NaN liên tiếp và giữ ngày có đủ 24 giờ có giá trị. Phạm vi tổng hợp lấy theo thời gian hiện có; năm 2024 dùng tháng 1–11.

4. **Tính AADT/AAWT.** Cộng số đếm giờ thành tổng ngày. Lấy trung bình các ngày hợp lệ để tạo `AADT`, lấy riêng thứ Hai–thứ Sáu để tạo `AAWT`.

5. **Nối vị trí.** Nối `inner` theo mã cổng `checkpoint_id` ↔ `id_amat` cho từng năm. Đổi `label` thành `raw_name`, giữ hình học Point EPSG:4326.

6. **Ghép OSM.** Gọi `points_matching` để bổ sung tên đường, loại đường, số làn, thuộc tính một chiều, giới hạn tốc độ, khoảng cách và mã OSM.

7. **Xuất theo năm.** Ghi `treated/Milan_AADT_AAWT_YYYY.geojson` với các trường bên dưới. Năm nằm trong tên file.

Kết quả hiện có:

| File | Số bản ghi |
|---|---:|
| [Milan_AADT_AAWT_2023.geojson](treated/Milan_AADT_AAWT_2023.geojson) | 40 |
| [Milan_AADT_AAWT_2024.geojson](treated/Milan_AADT_AAWT_2024.geojson) | 40 |

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Trung bình tổng lượt xe/ngày qua cổng trong khoảng dữ liệu hợp lệ của năm |
| `AAWT` | Trung bình tổng lượt xe/ngày thứ Hai–thứ Sáu trong khoảng dữ liệu hợp lệ của năm |
| `raw_name` | Tên cổng/vị trí từ `label` trong shapefile |
| `osm_name` | Tên đường OSM được ghép |
| `osm_type` | Loại đường theo thẻ `highway` |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính một chiều của đường OSM |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học Point EPSG:4326, nằm ngoài `properties` |

Các giá trị thiếu được ghi là `null`.

## 4. Một bản ghi mẫu

Lấy từ file hiện có [Milan_AADT_AAWT_2024.geojson](treated/Milan_AADT_AAWT_2024.geojson), tính trên tháng 1–11/2024:

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 4350.065671641791,
    "AAWT": 4650.925,
    "raw_name": "PORTA TENAGLIA",
    "osm_name": "Via di Porta Tenaglia",
    "osm_type": "residential",
    "osm_lanes": null,
    "osm_oneway": "True",
    "osm_distance": 1.237908145121698,
    "osm_maxspeed": null,
    "osmid": 23331378
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      9.181736387055386,
      45.477615016763224
    ]
  }
}
```
