# Dữ liệu giao thông Marseille

**Nguồn dữ liệu gốc:**

- [Métropole d’Aix-Marseille-Provence — Comptage routier, Base routière métropole (2020)](https://data.ampmetropole.fr/explore/dataset/comptage-routier-base-routiere-metropole-2020/information/)

## 1. Trường đầu vào

- [comptage-routier-base-routiere-metropole-2020.geojson](raw/comptage-routier-base-routiere-metropole-2020.geojson)

| Trường | Ý nghĩa |
|---|---|
| `axe`, `tmja_tv`, `tmja_vl`, `tmja_pl`, `tmja_2r` | Trục đường; lưu lượng tất cả xe, xe nhẹ, xe hạng nặng, xe hai bánh |
| `vitesse`, `nb_voies`, `sens`, `largeur` | Giá trị tốc độ nguồn, số làn, chiều đường, chiều rộng |
| `nomcomm`, `codeinsee` | Tên địa phương và mã INSEE; dùng lọc Marseille |
| `datemaj`, `source`, `source_int`, `specificites`, `type_rout` | Ngày cập nhật, nguồn và mô tả đường |
| `shape_length`, `geo_point_2d`, `geometry` | Chiều dài nguồn, tọa độ phụ trợ và hình học đoạn đường |

## 2. Quy trình xử lý

Theo [marseille.ipynb](marseille.ipynb):

1. **Lọc địa phương từ raw tổng.** Đọc GeoJSON gốc và chuẩn hóa `codeinsee` thành chuỗi, bỏ khoảng trắng và hậu tố `.0` nếu có. Giữ `13055` hoặc `13201`–`13216`; chỉ khi thiếu mã mới xét tên khớp Marseille hoặc bắt đầu bằng Marseille rồi đến khoảng trắng, không phân biệt hoa thường.

2. **Lưu bản lọc trung gian.** Ghi các feature được chọn vào `raw/marseille_samples.geojson`, rồi đọc lại bằng GeoPandas. Giữ nguyên toàn bộ hình học và thuộc tính từng feature; không cắt đoạn đường theo ranh giới polygon, không sửa file raw tổng.

3. **Đổi tên chỉ số.** Đổi `tmja_tv` → `AADT`, `tmja_pl` → `TR_AADT`, `tmja_2r` → `2W_AADT`, `vitesse` → `savg`. Không dùng `tmja_vl` để tính lại tổng; trường tốc độ chỉ được đổi tên, không được xác minh lại ý nghĩa đo.

4. **Loại giá trị 800.** Bỏ tất cả dòng có `AADT == 800`. Điều kiện chỉ dựa trên giá trị, không kiểm tra trường `source`, nên mọi bản ghi bằng 800 đều bị loại.

5. **Chuẩn hóa chiều hình học.** Đảo thứ tự tọa độ đối với `sens == Sens inverse`. Sau đó chỉ giữ hình học `LineString`, loại các dạng khác trước khi ghép đường.

6. **Ghép OSM.** Gọi `lines_matching` trên các đoạn còn lại, bổ sung thuộc tính đường OSM và giữ hình học nguồn. Dòng không ghép được OSM nhận thuộc tính thiếu, không bị loại chỉ vì thiếu mã OSM.

7. **Chuẩn hóa làn và chiều.** Đổi `nb_voies` → `raw_lanes`, `sens` → `raw_oneway`; ánh xạ `Double sens` thành `False`, mọi giá trị khác thành `True`. Không cộng gộp các đoạn hoặc các nhóm xe tại bước này.

8. **Kiểm tra và xuất.** Gọi `validate_dataset` để bỏ thiếu `AADT`/hình học và giữ `2 <= AADT <= 200000`. Tạo thư mục đầu ra nếu cần, chọn đúng các trường đầu ra và ghi `treated/Marseille_AADT_2020.geojson` với `index=False`.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_AADT` | Lưu lượng xe hạng nặng trung bình ngày năm, lượt xe/ngày |
| `2W_AADT` | Lưu lượng xe hai bánh trung bình ngày năm, lượt xe/ngày |
| `savg` | Vận tốc trung bình theo trường nguồn, km/h |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_lanes` | Số làn theo nguồn hoặc ánh xạ trong notebook |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

`savg` chỉ là trường `vitesse` đổi tên; không có bước xác minh đây là vận tốc trung bình đo thực tế.

## 4. Một bản ghi mẫu

[Marseille_AADT_2020.geojson](treated/Marseille_AADT_2020.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 35831,
    "TR_AADT": 0,
    "2W_AADT": 537,
    "savg": 90,
    "raw_oneway": true,
    "raw_lanes": 0,
    "osm_name": null,
    "osm_type": "trunk",
    "osm_lanes": 2.0,
    "osm_oneway": "True",
    "osm_maxspeed": 50.0,
    "osmid": 4353758.0
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        5.368436000610736,
        43.31020200018062
      ],
      [
        5.368480000552986,
        43.31035200028252
      ]
    ]
  }
}
```
