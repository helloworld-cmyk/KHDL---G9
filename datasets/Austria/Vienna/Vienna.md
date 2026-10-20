# Dữ liệu giao thông Vienna

**Nguồn dữ liệu gốc:**

- [Stadt Wien — Verkehrszählstellen Zählwerte Wien](https://www.data.gv.at/katalog/dataset/4707e82a-154f-48b2-864c-89fffc6334e1)
- [Stadt Wien — Verkehrszählstellen Standorte Wien](https://www.data.gv.at/datasets/3d66f423-def8-467e-af82-2fa98146b967?locale=de)

## 1. Trường đầu vào

- [DAUERZAEHLOGDPoint.shp](raw/DAUERZAEHLOGD/DAUERZAEHLOGDPoint.shp)
- [dauerzaehlstellen.csv](raw/dauerzaehlstellen.csv)

| Trường | Ý nghĩa |
|---|---|
| `ZST_ID`, `ZST_NAME` | Mã và tên trạm trong bảng vị trí |
| `STR_NR`, `BETRIEBNAH`, `RICHTUNG_1`, `RICHTUNG_2`, `LAGE`, `GERAETEART`, `GERAETEAR0` | Số hiệu đường, thông tin hoạt động, hướng, vị trí và thiết bị |
| `JAHR`, `MONAT`, `ZNR`, `ZNAME` | Năm, tháng, mã và tên trạm trong CSV |
| `STRTYP`, `STRNR`, `RINAME`, `FZTYP` | Loại đường, số hiệu đường, hướng đo, nhóm xe |
| `DTVMS`, `DTVMF` | Lưu lượng trung bình ngày mọi ngày và ngày thứ Hai–thứ Sáu không gồm ngày lễ |
| `DTVMO`, `DTVDD`, `DTVFR`, `DTVSA`, `DTVSF` | Lưu lượng theo các nhóm ngày trong tuần |
| `TVMAX`, `TVMAXT` | Lưu lượng ngày lớn nhất và ngày tương ứng |
| `geometry` | Vị trí điểm đếm trong shapefile |

## 2. Quy trình xử lý

Theo [vienna.ipynb](vienna.ipynb):

1. **Đọc hai nguồn.** Đọc shapefile vị trí trạm và CSV `dauerzaehlstellen.csv` với dấu phân cách `;`, mã hóa Latin-1. `ZST_ID` của bảng vị trí tương ứng `ZNR` trong bảng lưu lượng.

2. **Ghép OSM cho vị trí.** Đổi `ZST_NAME` thành `raw_name`, gọi `points_matching` trên bảng vị trí với cache `osm_cache`, tối đa 5 lần thử tải. Thuộc tính OSM của một trạm được dùng chung cho các năm.

3. **Làm sạch và chuẩn hóa.** Chỉ giữ `DTVMS >= 0`; đổi `JAHR` → `Year`, `MONAT` → `Month`, `RINAME` → `Direction`, `FZTYP` → `Vehicle_type`, `DTVMS` → `AADT`, `DTVMF` → `AAWT`. Chỉ giữ các trường cần cho tổng hợp; không có bước riêng loại `DTVMF` âm.

4. **Chọn hướng đo.** Xét từng cặp `ZNR`, `Year`: nếu có `Gesamt` thì chỉ giữ các dòng tổng này, bỏ dòng hướng riêng; nếu không có thì giữ các hướng hiện có. `Gesamt` được gán `raw_oneway=False`, hướng để thiếu; các hướng khác nhận `True` và giữ nhãn.

5. **Tổng hợp tháng thành năm.** Nhóm theo `Year`, `ZNR`, `Vehicle_type`, lấy trung bình cộng `AADT`, `AAWT`; tên và hướng lấy từ dòng đầu nhóm. Không cân theo số ngày trong tháng. Khi không có `Gesamt`, các dòng nhiều hướng cùng nhóm cũng được lấy trung bình, không cộng.

6. **Tách nhóm xe thành cột.** Dùng `unstack` cho `Vehicle_type`: `Kfz` tạo `AADT`, `AAWT`; `LkwÄ` tạo `TR_AADT`, `TR_AAWT`. Thông tin hướng lấy theo nhóm `Kfz`; bỏ các cột tên/hướng lặp của `LkwÄ`.

7. **Nối lưu lượng với vị trí.** Đổi `ZST_ID` thành `ZNR`, nối `inner` theo mã trạm để lấy hình học, tên trạm và thuộc tính OSM. Mã không có vị trí bị loại; tạo GeoDataFrame EPSG:4326 và bỏ tên đường trung gian `Street_name`.

8. **Kiểm tra và xuất.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`. Không kiểm tra ngưỡng riêng cho `AAWT` hoặc lưu lượng `LkwÄ`. Xuất 2016–2025 thành `treated/Vienna_AADT_AAWT_YYYY.geojson`, `index=False` nên không ghi mã trạm và năm trong thuộc tính.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_AADT` | Lưu lượng nhóm LkwÄ theo nguồn, lượt xe/ngày tương ứng |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng nhóm LkwÄ theo nguồn, lượt xe/ngày tương ứng |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_direction` | Nhãn hướng đo từ nguồn |
| `raw_name` | Tên đường/vị trí từ nguồn |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Mã trạm và năm không xuất thành thuộc tính; năm nằm trong tên file. `raw_oneway` mô tả hướng đo.

## 4. Một bản ghi mẫu

[Vienna_AADT_AAWT_2024.geojson](treated/Vienna_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AADT": 10269.0,
    "TR_AADT": 469.75,
    "AAWT": 11256.833333333334,
    "TR_AAWT": 586.5,
    "raw_oneway": false,
    "raw_direction": null,
    "raw_name": "Hochstraße",
    "osm_name": "Hochstraße",
    "osm_type": "primary",
    "osm_distance": 1.3358045016745028,
    "osm_lanes": 3.0,
    "osm_oneway": null,
    "osm_maxspeed": 50.0,
    "osmid": 504535627.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      16.258624197268464,
      48.132038939536706
    ]
  }
}
```
