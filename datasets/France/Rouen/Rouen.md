# Dữ liệu giao thông Rouen

**Nguồn dữ liệu gốc:**

- [Métropole Rouen Normandie — Comptages et enquêtes sur le réseau routier](https://data.metropole-rouen-normandie.fr/explore/dataset/comptages-et-enquetes-sur-le-reseau-routier/information/?stage_theme=true&sort=annee)

## 1. Trường đầu vào

Nguồn: [raw/comptages-et-enquetes-sur-le-reseau-routier.geojson](raw/comptages-et-enquetes-sur-le-reseau-routier.geojson).

| Trường | Ý nghĩa |
|---|---|
| `id_sig`, `annee` | Mã bản ghi, năm đo |
| `type`, `type_details`, `gestionnaire` | Loại đợt đếm, mô tả chi tiết, đơn vị quản lý |
| `commune_insee`, `commune`, `voie_rue` | Mã hành chính, tên địa phương, tên đường |
| `nb_sens`, `orientation` | Số chiều được đo, hướng đo |
| `tv_tmja`, `tv_tmjo` | Lưu lượng trung bình ngày năm, trung bình ngày làm việc của tất cả xe |
| `pl_pct_tmja`, `pl_pct_tmjo` | Tỷ lệ xe hạng nặng trong hai chỉ số trên, % |
| `tv_tmja_pct_evo`, `tv_tmjo_pct_evo` | Phần trăm biến động lưu lượng |
| `tv_hpm`, `tv_hpm_h`, `tv_hps`, `tv_hps_h` | Lưu lượng và khung giờ cao điểm sáng/chiều |
| `uvp_tmja`, `uvp_tmjo`, `uvp_hpm`, `uvp_hpm_h`, `uvp_hps`, `uvp_hps_h` | Chỉ số quy đổi về đơn vị xe con và khung giờ đi kèm |
| `x_84`, `y_84`, `geometry` | Tọa độ và hình học điểm đo |

## 2. Quy trình xử lý

Theo [rouen.ipynb](rouen.ipynb):

1. **Đọc và bỏ cột không dùng.** Đọc `comptages-et-enquetes-sur-le-reseau-routier.geojson`; bỏ phần trăm biến động, lưu lượng/khung giờ cao điểm, các chỉ tiêu UVP và tọa độ phụ `x_84`, `y_84`. Giữ hình học nguồn cho ghép đường.

2. **Chọn loại đếm.** Ban đầu chỉ giữ ba loại: Comptage ponctuel en section, Comptage ponctuel directionnel sur carrefour, Comptage permanent en section. Sau đó loại loại permanent vì có thể đo riêng làn và thiếu khóa chung đáng tin cậy để gộp; kết quả chỉ còn hai loại đếm tạm thời.

3. **Đổi tên chỉ số.** Đổi `tv_tmja` → `AADT`, `tv_tmjo` → `AAWT`, `pl_pct_tmja` → `TR_pct_AADT`, `pl_pct_tmjo` → `TR_pct_AAWT`. Các cột xe hạng nặng là tỷ lệ %, không chuyển thành số lượt xe.

4. **Chuẩn hóa mô tả và hướng.** Đổi `voie_rue` → `raw_name`, `nb_sens` → `raw_oneway`, `orientation` → `raw_direction`. Gán False nếu giá trị hướng là `2 sens`, mọi giá trị khác thành True; giữ nguyên nhãn hướng nguồn, kể cả `x`. Không cộng hai chiều hoặc tổng hợp nhiều đợt đo.

5. **Yêu cầu đủ hai loại lưu lượng.** Bỏ dòng thiếu một trong hai cột `AADT`, `AAWT` bằng `dropna(subset=[...])`. Không yêu cầu đủ tỷ lệ xe hạng nặng và không điền giá trị thiếu bằng 0.

6. **Ghép OSM trên toàn bảng.** Gọi `points_matching(df)` trực tiếp, không bỏ trùng theo mã hoặc vị trí trước khi ghép. Hàm bổ sung tên đường, loại đường, số làn, một chiều, khoảng cách, giới hạn tốc độ và mã OSM; giữ hình học điểm nguồn.

7. **Kiểm tra hợp lệ.** Gọi `validate_dataset`; vì có `AADT`, hàm dùng chỉ số này để bỏ thiếu lưu lượng/hình học và giữ `2 <= AADT <= 200000`. Không áp dụng ngưỡng độc lập cho `AAWT` hoặc phần trăm xe hạng nặng; thiếu OSM không tự làm mất bản ghi.

8. **Xuất file năm.** Cell lưu dùng `range(2015, 2025)`, chọn các trường đầu ra và ghi `treated/Rouen_AADT_AAWT_YYYY.geojson` với `index=False`. Không xuất mã `id_sig` hoặc `annee`; muốn tạo lại các file 2025–2026 hiện có cần mở rộng vòng lặp năm.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_pct_AADT`, `TR_pct_AAWT` | Tỷ lệ xe hạng nặng trong AADT và AAWT, % |
| `raw_name`, `raw_oneway`, `raw_direction` | Tên đường nguồn, phạm vi hướng đo, nhãn hướng |
| `osm_name`, `osm_type` | Tên đường, loại đường OSM |
| `osm_lanes`, `osm_oneway` | Số làn, thuộc tính một chiều từ OSM |
| `osm_distance`, `osm_maxspeed` | Khoảng cách đến đường ghép (m), giới hạn tốc độ (km/h) |
| `osmid`, `geometry` | Mã đường OSM, vị trí điểm đo |

Năm nằm trong tên file; không xuất `id_sig` hoặc `annee`. `TR_pct_*` là phần trăm, không phải số xe. `raw_oneway` mô tả hướng đo, không xác nhận đường thực tế một chiều.

## 4. Một bản ghi mẫu

[Rouen_AADT_AAWT_2024.geojson](treated/Rouen_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 312.0,
    "AAWT": 361.0,
    "TR_pct_AADT": 1.0,
    "TR_pct_AAWT": 1.0,
    "raw_name": "Rue Victor Hugo",
    "raw_oneway": true,
    "raw_direction": "Sud-Nord",
    "osm_name": "Rue Victor Hugo",
    "osm_type": "residential",
    "osm_lanes": null,
    "osm_oneway": "True",
    "osm_distance": 2.8434996529551135,
    "osm_maxspeed": null,
    "osmid": 227633031.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      1.10169005,
      49.344841
    ]
  }
}
```
