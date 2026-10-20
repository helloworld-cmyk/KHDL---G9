# Dữ liệu giao thông Lille

**Nguồn dữ liệu gốc:**

- [Métropole Européenne de Lille — Comptages voirie](https://www.data.gouv.fr/datasets/comptages-voirie-1)
- [Métropole Européenne de Lille — Trafic moyen en jour ouvré, vitesse, pourcentage de poids lourds et taux d’infractions](https://www.data.gouv.fr/datasets/trafic-moyen-en-jour-ouvre-vitesse-pourcentage-de-poids-lourds-et-taux-dinfractions)

## 1. Trường đầu vào

- [comptages_voirie.json](raw/comptages_voirie.json)
- [tmjo_par_sens_v85.json](raw/tmjo_par_sens_v85.json)

| Trường | Ý nghĩa |
|---|---|
| `troncon`, `date2`, `mjo_vl`, `mjo_pl` | Mã đoạn, ngày đo, lưu lượng xe nhẹ/xe nặng tổng hai hướng trong comptages_voirie |
| `ogc_fid`, `dossier`, `enquete`, `commune`, `insee` | Mã bản ghi, hồ sơ, khảo sát, tên và mã địa phương |
| `date_mesure`, `aller_vl`, `aller_pl`, `retour_vl`, `retour_pl` | Ngày đo và lưu lượng xe nhẹ/xe nặng từng hướng trong tmjo_par_sens_v85 |
| `aller_v85`, `retour_v85`, `total_vl`, `total_pl` | V85 theo hướng và lưu lượng tổng theo nhóm xe |
| `aller_taux_infraction`, `retour_taux_infraction` | Tỷ lệ vi phạm theo hướng |
| `objectid`, `id`, `code_insee`, `vm_tmjo_par_sens_v85`, `datefin` | Mã định danh, mã địa phương và thuộc tính bổ sung |
| `geometry` | Hình học đoạn đường của mỗi nguồn |

## 2. Quy trình xử lý

Theo [lille.ipynb](lille.ipynb):

1. **Đọc hai nguồn.** Đọc `comptages_voirie.json` và `tmjo_par_sens_v85.json` bằng GeoPandas, chuyển cả hai về EPSG:4326. Chuẩn hóa mã `troncon` ở nguồn tổng; lấy năm từ `date2` và `date_mesure`.

2. **Gộp khảo sát lặp của nguồn theo hướng.** Nhóm `tmjo_par_sens_v85` theo `troncon`, `year`; lấy trung bình riêng các cột lưu lượng và V85 của `aller`, `retour`. Hình học lấy dòng đầu nhóm; không cộng các đợt khảo sát lặp.

3. **Tách từng hướng thành dòng.** Tạo bảng `aller` và `retour`; mỗi bảng chỉ giữ dòng đủ lưu lượng xe nhẹ, xe nặng, V85, năm, mã đoạn và hình học. Đổi về `mjo_vl`, `mjo_pl`, `s85`; đảo thứ tự tọa độ cho `retour`, rồi nối hai bảng.

4. **Bổ sung nguồn tổng hai chiều.** Từ `comptages_voirie`, bỏ dòng thiếu mã/năm/lưu lượng/hình học; lấy trung bình theo đoạn/năm. Chỉ thêm nhóm chưa có bất kỳ dòng hướng hợp lệ nào trong bảng đã tách, tránh dùng cả tổng và hướng riêng cho cùng đoạn/năm. Các dòng thêm có `type=total`, `s85` thiếu.

5. **Tính lưu lượng tất cả xe.** Tạo `AAWT = mjo_vl + mjo_pl`, đổi `mjo_pl` → `TR_AAWT`, giữ `s85`. Không cộng `aller` với `retour`; hai hướng vẫn là hai bản ghi riêng khi có đủ số liệu.

6. **Ghép OSM và nối lại.** Đặt lại index, bỏ trùng theo `geometry` để ghép `lines_matching` trên các hình học đại diện. Sau đó nối các cột OSM về bảng đầy đủ bằng `left join` theo `troncon`, `type`; bản ghi không có kết quả OSM vẫn được giữ.

7. **Kiểm tra lưu lượng.** Gọi `validate_dataset` với chỉ số `AAWT`: bỏ dòng thiếu chỉ số/hình học và giữ `2 <= AAWT <= 200000`. Không yêu cầu có V85 cho dòng tổng bổ sung hoặc có `osmid`.

8. **Xuất các năm hiện có.** Duyệt toàn bộ năm không thiếu trong bảng, xuất `treated/Lille_AAWT_YYYY.geojson`. Chỉ chọn lưu lượng, V85, hình học và thuộc tính OSM; không xuất mã đoạn, năm hoặc loại hướng.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng xe hạng nặng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `s85` | Vận tốc phân vị 85, km/h |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Năm nằm trong tên file; mã đoạn và nhãn aller/retour/total không xuất thành thuộc tính.

## 4. Một bản ghi mẫu

[Lille_AAWT_2024.geojson](treated/Lille_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AAWT": 2440.5,
    "TR_AAWT": 101.5,
    "s85": 74.5,
    "osm_name": null,
    "osm_type": "unclassified",
    "osm_lanes": null,
    "osm_oneway": null,
    "osm_maxspeed": null,
    "osmid": 1306247128.0
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        3.035615787996308,
        50.60222608571709
      ],
      [
        3.03518396813234,
        50.60158694184497
      ]
    ]
  }
}
```
