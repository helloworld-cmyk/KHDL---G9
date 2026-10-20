# Dữ liệu giao thông Toulouse

**Nguồn dữ liệu gốc:**

- [Toulouse Métropole — Comptages en section tous véhicules](https://data.toulouse-metropole.fr/explore/dataset/comptages-en-section-tous-vehicules/information/?sort=date_maj_tab&location=15,43.5664,1.49916&basemap=jawg.streets), theo [source.txt](source.txt).

## 1. Trường đầu vào

- [comptages-en-section-tous-vehicules.geojson](raw/comptages-en-section-tous-vehicules.geojson).

| Trường | Ý nghĩa |
|---|---|
| `street`, `motdir`, `section` | Tên đường, nhãn đường theo nguồn, mô tả đoạn đo |
| `id_seg_ges`, `codsti` | Các mã định danh đường/đoạn theo nguồn |
| `commune`, `code_insee`, `pole` | Tên địa phương, mã INSEE, khu vực quản lý |
| `date`, `an`, `date_maj_tab` | Ngày đo, năm dữ liệu, ngày cập nhật bảng |
| `sens_comptage`, `voie_en_sensunique` | Hướng đếm, thông tin đường một chiều của nguồn |
| `type` | Loại đếm: `TV` cho tất cả phương tiện, `VELO` cho xe đạp |
| `tmjo_tv` | Lưu lượng tất cả xe trung bình ngày làm việc |
| `nb_veh_jour_charge`, `jour_plus_charge` | Số xe và ngày có lưu lượng lớn nhất trong đợt đo |
| `hpm`, `h_matin`, `hps`, `h_soir` | Lưu lượng và giờ cao điểm sáng/chiều |
| `comptage_pl`, `tmjo_pl` | Thông tin có đếm xe hạng nặng và lưu lượng trung bình ngày làm việc tương ứng |
| `nb_pl_jour_charge`, `jour_plus_charge_pl` | Số xe hạng nặng và ngày có lưu lượng xe hạng nặng lớn nhất |
| `limitation_vitesse`, `v85` | Giới hạn tốc độ nguồn và vận tốc phân vị 85, km/h |
| `observations` | Ghi chú về phép đếm; dùng làm điều kiện lọc |
| `geo_point_2d`, `geometry` | Tọa độ phụ trợ và hình học đoạn đường LineString |

## 2. Quy trình xử lý

Theo [toulouse.ipynb](toulouse.ipynb):

1. **Đọc dữ liệu đoạn đường.** Đọc GeoJSON bằng GeoPandas; sử dụng `an` làm năm chia file và giữ hình học đoạn nguồn. Các chỉ số trung bình ngày làm việc đã có sẵn, không được tính lại từ số đếm theo giờ trong notebook.

2. **Chọn loại phương tiện.** Chỉ giữ dòng có `type == 'TV'`, loại bản ghi đếm xe đạp `VELO` và các giá trị khác. Notebook không lọc riêng địa phương theo `commune` hoặc `code_insee`.

3. **Loại phép đếm có ghi chú.** Chỉ giữ `observations.isna()`. Mọi dòng có ghi chú đều bị loại, không phân biệt nội dung ghi chú là công trình, đếm thiếu ngày hay thông tin khác; code không xử lý riêng từng loại ghi chú.

4. **Chuẩn hóa các cột.** Đổi `tmjo_tv` → `AAWT`, `tmjo_pl` → `TR_AAWT`, `v85` → `s85`, `street` → `raw_name`, `sens_comptage` → `raw_direction`. Lưu lượng xe hạng nặng được giữ dưới dạng lượt xe, không phải phần trăm; không cộng thêm vào `AAWT` vì chỉ số tổng đã là tất cả xe.

5. **Gán phạm vi hướng đo.** Ban đầu đặt `raw_oneway=True`; nếu `raw_direction == 'LES DEUX SENS'` thì đặt `False` và xóa nhãn hướng thành giá trị thiếu. Không dùng `voie_en_sensunique` để gán trường này, không cộng hai hướng hoặc gộp các lần đo cùng đoạn/năm.

6. **Ghép đường OpenStreetMap.** Gọi `lines_matching(df)` trên toàn bộ bảng sau lọc, bổ sung tên đường, loại đường, số làn, thuộc tính một chiều, giới hạn tốc độ và mã OSM; giữ hình học nguồn. Cell dùng `drop_duplicates` chỉ xem kích thước bảng, không gán lại kết quả nên không loại trùng trước khi ghép.

7. **Kiểm tra kết quả.** Gọi `validate_dataset`; do không có `AADT`, hàm chọn `AAWT`, bỏ dòng thiếu lưu lượng hoặc hình học và giữ `2 <= AAWT <= 200000`. Không áp dụng ngưỡng riêng cho `TR_AAWT`, `s85`, không bắt buộc có `osmid`; các trường này có thể thiếu.

8. **Xuất theo năm.** Duyệt các giá trị `an` có trong bảng, chọn các trường đầu ra và ghi `treated/Toulouse_AAWT_YYYY.geojson`. Không chọn mã đoạn, ngày đo hoặc `an` vào thuộc tính xuất; năm nằm trong tên file. `limitation_vitesse` không được giữ, giới hạn tốc độ đầu ra lấy từ OSM.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Lưu lượng tất cả xe trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng xe hạng nặng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `s85` | Vận tốc phân vị 85, km/h |
| `raw_name` | Tên đường từ nguồn |
| `raw_oneway` | Bản ghi đo một hướng hay tổng hai chiều theo cách gán trong notebook |
| `raw_direction` | Nhãn hướng đo; thiếu nếu tổng hai chiều |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học đoạn đường nguồn, nằm ngoài properties |

`raw_oneway` mô tả hướng đo, không xác nhận đường thực tế một chiều. `s85` là vận tốc quan sát, khác giới hạn tốc độ `osm_maxspeed`.

## 4. Một bản ghi mẫu

[Toulouse_AAWT_2023.geojson](treated/Toulouse_AAWT_2023.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AAWT": 5178,
    "TR_AAWT": 76,
    "s85": 49,
    "raw_name": "AV CRAMPEL",
    "raw_oneway": true,
    "raw_direction": "VERS RUE GRIL",
    "osm_name": "Avenue Crampel",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": null,
    "osm_maxspeed": 50.0,
    "osmid": 31898268.0
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [1.457915474400965, 43.58660189714564],
      [1.459420139501185, 43.5872209842728]
    ]
  }
}
```
