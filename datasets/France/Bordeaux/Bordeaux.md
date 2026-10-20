# Dữ liệu giao thông Bordeaux

**Nguồn dữ liệu gốc:**

- [Bordeaux Métropole — Comptage du trafic (bộ năm 2019; các năm khác dùng bộ tương ứng)](https://opendata.bordeaux-metropole.fr/explore/dataset/comptage_trafic_2019/export/)
- [Bordeaux Métropole — Compteur de trafic (vị trí sensor)](https://opendata.bordeaux-metropole.fr/explore/dataset/pc_capte_p/)

## 1. Trường đầu vào

- [comptage_trafic_2019.csv](raw/comptage_trafic_2019.csv)
- [pc_capte_p.geojson](raw/pc_capte_p.geojson)

| Trường | Ý nghĩa |
|---|---|
| `IDENT` | Mã sensor trong các CSV comptage_trafic_YYYY.csv, năm 2019–2025 |
| `MJO_VAL`, `PL_VAL` | Lưu lượng trung bình ngày làm việc của tất cả xe và xe hạng nặng |
| `HPM_VAL`, `HPS_VAL`, `HPM_%`, `HPS_%`, `MJO_%`, `PL_%` | Lưu lượng giờ cao điểm và các chỉ số phần trăm đi kèm |
| `VIT_VAL`, `VIT_EVO`, `V85_VL`, `V85_PL` | Vận tốc trung bình, biến động và V85 theo nhóm xe |
| `NOM_VOIE`, `SENS_CIR`, `COMMENT` | Tên đường, hướng đo, ghi chú |
| `ident`, `gid`, `type`, `zone` | Mã sensor, mã bản ghi, thiết bị và vùng trong GeoJSON vị trí |
| `comptage_5m`, `cdate`, `mdate`, `code_commune`, `commune` | Số đếm 5 phút, thời gian tạo/cập nhật, mã và tên địa phương |
| `geo_point_2d`, `geometry` | Tọa độ và hình học điểm sensor |

## 2. Quy trình xử lý

Theo [bordeaux.ipynb](bordeaux.ipynb):

1. **Nối dữ liệu nhiều năm.** Đọc bảy CSV `comptage_trafic_YYYY.csv` cho 2019–2025 bằng dấu `;`, thêm `year` theo tên file rồi nối các bảng theo hàng bằng `pd.concat`.

2. **Ghép vị trí sensor.** Đọc `pc_capte_p.geojson`; đổi `IDENT` thành `ident`, đặt mã này làm index ở cả hai bảng và nối `inner`. Bản ghi lưu lượng không tìm thấy mã sensor trong bảng vị trí bị loại.

3. **Làm sạch lưu lượng.** Đặt `MJO_% < 0` thành thiếu nhưng không dùng cột này để tính lưu lượng. Đặt `MJO_VAL <= 0` thành thiếu; sau khi đổi tên, bỏ dòng thiếu `AAWT`. Không loại dòng chỉ vì thiếu vận tốc hoặc lưu lượng xe hạng nặng.

4. **Chuẩn hóa thuộc tính.** Đổi `MJO_VAL` → `AAWT`, `PL_VAL` → `TR_AAWT`, `VIT_VAL` → `savg`, `NOM_VOIE` → `raw_name`, `SENS_CIR` → `raw_direction`, `type` → `raw_techno`. Giữ năm, hình học và các cột này, tạo GeoDataFrame EPSG:4326.

5. **Ghép OSM một lần mỗi sensor.** Từ bảng nhiều năm, giữ dòng đầu của mỗi index `ident`, rồi gọi `points_matching` với cache `raw/.osm_cache`, `tile_size=None`, `retries=2`. Hàm tải một vùng bao chung và bổ sung các thuộc tính OSM cho bảng sensor đại diện.

6. **Đưa OSM về bảng nhiều năm.** Nối các cột OSM về bảng ban đầu theo index `ident`, dùng `inner`; mỗi sensor dùng chung kết quả OSM qua các năm. Gán `raw_oneway=True` cho mọi dòng, không suy giá trị này từ OSM.

7. **Kiểm tra kết quả.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ dòng thiếu lưu lượng/hình học, giữ `2 <= AAWT <= 200000`. Không bắt buộc có `TR_AAWT`, `savg` hoặc `osmid`.

8. **Xuất theo năm.** Duyệt 2019–2025, chọn các trường đầu ra và ghi `treated/Bordeaux_AAWT_YYYY.geojson` với `index=False`. Không xuất mã sensor hoặc `year`; không tổng hợp lại các dòng sensor/năm trong notebook.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng xe hạng nặng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `savg` | Vận tốc trung bình theo trường nguồn, km/h |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_direction` | Nhãn hướng đo từ nguồn |
| `raw_techno` | Loại thiết bị/phép đếm từ nguồn |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

`raw_oneway` được gán trong code. Mã sensor và năm không xuất thành thuộc tính; năm nằm trong tên file.

## 4. Một bản ghi mẫu

[Bordeaux_AAWT_2024.geojson](treated/Bordeaux_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AAWT": 3380.0,
    "TR_AAWT": null,
    "savg": null,
    "raw_name": "Bordeaux rue Sem",
    "raw_oneway": true,
    "raw_direction": "Sud > Nord",
    "raw_techno": "BOUCLE",
    "osm_name": "Rue Sem",
    "osm_type": "tertiary",
    "osm_lanes": 2.0,
    "osm_oneway": null,
    "osm_distance": 1.4216511097764575,
    "osm_maxspeed": null,
    "osmid": 458690503.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -0.561341,
      44.840426
    ]
  }
}
```
