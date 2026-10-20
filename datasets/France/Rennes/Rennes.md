# Dữ liệu giao thông Rennes

**Nguồn dữ liệu gốc:**

- [Rennes Métropole — Comptages routiers à la station](https://data.rennesmetropole.fr/explore/dataset/comptages-routiers-station/)

## 1. Trường đầu vào

Nguồn: [raw/comptages-routiers-station.geojson](raw/comptages-routiers-station.geojson).

| Trường | Ý nghĩa |
|---|---|
| `code_rm`, `annee` | Mã trạm, năm đo |
| `sens` | Hướng/làn đo: gộp hai chiều, từng chiều, làn 1 hoặc làn 2 |
| `nb_semaines`, `fiabilite`, `wms_time` | Thời lượng thu thập, độ tin cậy, thời gian theo nguồn |
| `tmja_tv`, `tmja_pl` | Lưu lượng trung bình ngày năm: tất cả xe, xe hạng nặng |
| `v85_tv`, `v85_pl` | Vận tốc phân vị 85: tất cả xe, xe hạng nặng |
| `v_moyenne_tv`, `v_moyenne_pl` | Vận tốc trung bình: tất cả xe, xe hạng nặng |
| `debit_hpm_tv`, `debit_hpm_pl` | Lưu lượng giờ cao điểm sáng |
| `debit_hps_tv`, `debit_hps_pl` | Lưu lượng giờ cao điểm chiều |
| Các cột hậu tố `_formate`, `_carto` | Giá trị phục vụ hiển thị và bản đồ |
| `geo_point_2d`, `geo_shape`, `geometry` | Thông tin vị trí/hình học; `geo_shape` có ở một số bản ghi nguồn |

## 2. Quy trình xử lý

Theo [rennes.ipynb](rennes.ipynb):

1. **Đọc nguồn và bỏ bản ghi theo làn.** Đọc `comptages-routiers-station.geojson`; loại `sens` thuộc Voie 1 hoặc Voie 2. Giữ tổng hai chiều và hai nhãn hướng Bắc–Nam/Tây–Đông, Nam–Bắc/Đông–Tây để xử lý tiếp.

2. **Chọn bản ghi tổng có sẵn.** Xét riêng mỗi cặp `code_rm`, `annee`. Nếu nhóm có Sens cumulés thì giữ các dòng tổng này, không cộng thêm các bản ghi hướng riêng của cùng trạm/năm để tránh tính lặp.

3. **Tạo tổng khi chưa có.** Nếu nhóm không có Sens cumulés và có đúng hai dòng, cộng `tmja_tv`, `tmja_pl`; lấy trung bình cộng `v85_tv`, `v85_pl`, `v_moyenne_tv`, `v_moyenne_pl`; lấy hình học dòng đầu và gán nhãn tổng hai chiều. Code kiểm tra số dòng, không kiểm tra trực tiếp hai nhãn có đối hướng hay không.

4. **Giữ hướng đơn lẻ và xử lý nhóm khác.** Nhóm chỉ có một dòng được giữ theo hướng đó. Nhóm không có tổng và có số dòng khác một hoặc hai chỉ được in để kiểm tra, không thêm vào kết quả. Kết hợp tổng nguồn, tổng tự tạo và hướng đơn lẻ; các cell kiểm tra trùng theo trạm/năm không tự sửa bản ghi trùng.

5. **Chuẩn hóa lưu lượng và vận tốc.** Đổi `tmja_tv` → `AADT`, `tmja_pl` → `TR_AADT`, `v85_tv` → `s85`, `v85_pl` → `TR_s85`, `v_moyenne_tv` → `savg`, `v_moyenne_pl` → `TR_savg`, `sens` → `raw_direction`. Trung bình tốc độ hai hướng không có trọng số; trung bình V85 không nhất thiết là V85 chung.

6. **Gán hướng và bỏ thiếu.** Dòng tổng nhận `raw_oneway=False`, hướng riêng nhận `True`; xóa `raw_direction` ở dòng tổng. Bỏ dòng thiếu `AADT` hoặc hình học, đặt `code_rm` làm index. Phép sum khi gộp mặc định bỏ qua thiếu, nên hai giá trị xe hạng nặng đều thiếu có thể tạo tổng 0.

7. **Ghép OSM theo vị trí đại diện.** Bỏ trùng theo `geometry`, gọi `points_matching` cho bảng đại diện, rồi nối các thuộc tính OSM về bảng nhiều năm bằng inner join theo index `code_rm`. Khóa bỏ trùng là hình học còn khóa nối là mã trạm; nếu dữ liệu đổi cần kiểm tra quan hệ giữa hai khóa này.

8. **Kiểm tra và xuất theo năm.** Gán CRS EPSG:4326, gọi `validate_dataset` để bỏ thiếu lưu lượng/hình học và giữ `2 <= AADT <= 200000`; không bắt buộc có OSM hay vận tốc. Cell lưu dùng `range(2015, 2025)`, xuất 2015–2024 thành `treated/Rennes_AADT_YYYY.geojson` với `index=False`; file 2025–2026 hiện có không được tạo lại bởi phạm vi này.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT`, `TR_AADT` | Lưu lượng tất cả xe, xe hạng nặng; lượt xe/ngày |
| `s85`, `TR_s85` | Vận tốc phân vị 85 của tất cả xe, xe hạng nặng; km/h; lấy trung bình hai hướng nếu gộp |
| `savg`, `TR_savg` | Vận tốc trung bình của tất cả xe, xe hạng nặng; km/h |
| `raw_oneway`, `raw_direction` | Chỉ đo một hướng hay gộp hai chiều; nhãn hướng nếu có |
| `osm_name`, `osm_type` | Tên đường, loại đường OSM |
| `osm_lanes`, `osm_oneway` | Số làn, thuộc tính một chiều từ OSM |
| `osm_distance`, `osm_maxspeed` | Khoảng cách đến đường ghép (m), giới hạn tốc độ (km/h) |
| `osmid`, `geometry` | Mã đường OSM, vị trí điểm đo |

Năm nằm trong tên file; không xuất `code_rm` hoặc `annee`. `raw_oneway` mô tả hướng đo, không xác nhận đường thực tế một chiều.

## 4. Một bản ghi mẫu

[Rennes_AADT_2024.geojson](treated/Rennes_AADT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 1703.3,
    "TR_AADT": 66.1,
    "s85": 49.7,
    "TR_s85": 42.7,
    "savg": 41.3,
    "TR_savg": 35.5,
    "raw_oneway": false,
    "raw_direction": null,
    "osm_name": "Rue de Bellevue",
    "osm_type": "tertiary",
    "osm_lanes": null,
    "osm_oneway": null,
    "osm_distance": 2.319282951894759,
    "osm_maxspeed": 30.0,
    "osmid": 5362998.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      -1.603226548886144,
      48.12360293256083
    ]
  }
}
```
