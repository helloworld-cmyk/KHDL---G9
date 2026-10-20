# Dữ liệu giao thông Montpellier

**Nguồn dữ liệu gốc:**

- [Montpellier Méditerranée Métropole — Comptage véhicules particuliers](https://data.montpellier3m.fr/dataset/comptage-vehicules-particuliers-de-montpellier)
- [Montpellier Méditerranée Métropole — Filaire des voies](https://data.montpellier3m.fr/dataset/filaire-des-voies-de-montpellier-mediterranee-metropole)

## 1. Trường đầu vào

- [MMM_MMM_Comptage.csv](raw/MMM_MMM_Comptage.csv)
- [OSM_MMM_Filaire.csv](raw/OSM_MMM_Filaire.csv)

| Trường | Ý nghĩa |
|---|---|
| `osm_id`, `annee`, `libelle_groupage`, `label_sens_circu` | Mã đường, năm và nhãn hướng trong bảng đếm |
| `type_compteur`, `type_comptage`, `id_centrale`, `code_centrale`, `libelle_centrale` | Loại đếm và thông tin trạm |
| `mja_tcj`, `mja_jo`, `mja_pl_tcj`, `v85ma_tcj`, `vtma_tcj` | Lưu lượng tất cả ngày, ngày làm việc, xe hạng nặng, V85 và vận tốc trung bình |
| `mja_johvs`, `mja_pl_johvs`, `hp_*`, `hpm_*`, `hcj_*`, `hps_*`, `hcn_*`, `tir_tcj` | Các chỉ tiêu bổ sung theo nhóm ngày và khung giờ; không xuất |
| `nb_canaux`, `list_canaux`, `nb_annee`, `list_annee`, `code_canal`, `descriptif_periode`, `time_days` | Thông tin kênh đo và kỳ khảo sát |
| `objectid`, `name`, `highway`, `nom_commune` | Mã bản ghi và mô tả đường/địa phương |
| `osm_id`, `name`, `highway`, `lanes`, `oneway`, `maxspeed` | Mã đường và thuộc tính trong bảng đường tham chiếu |
| `x1`, `y1`, `x2`, `y2`, `lanes_forward`, `lanes_backward` | Tọa độ hai đầu đoạn và số làn từng chiều |
| `Các cột còn lại của OSM_MMM_Filaire.csv` | Thuộc tính mạng đường, quản lý và thẻ OSM bổ sung; không xuất |

## 2. Quy trình xử lý

Theo [montpellier.ipynb](montpellier.ipynb):

1. **Chọn đếm xe cơ giới.** Đọc `MMM_MMM_Comptage.csv`; loại các dòng có `type_compteur` chứa vélo, không phân biệt hoa thường. Việc lọc dựa trên loại phép đếm, không loại đường chỉ vì có hạ tầng xe đạp.

2. **Làm sạch chỉ số.** Chuyển `mja_jo`, `mja_tcj`, `mja_pl_tcj`, `v85ma_tcj`, `vtma_tcj` sang số; giá trị không đọc được, vô hạn hoặc âm thành thiếu. Đổi 0 thành thiếu ở lưu lượng tổng và vận tốc; riêng `mja_pl_tcj = 0` được giữ.

3. **Bỏ dòng thiếu khóa và lưu lượng.** Yêu cầu đủ `osm_id`, `annee`, `libelle_groupage`, `mja_jo`, `mja_tcj`. Không yêu cầu có vận tốc hoặc số liệu xe hạng nặng ở bước này.

4. **Ưu tiên tổng nguồn và gộp khảo sát lặp.** Xét từng mã OSM/năm: nếu có Sens cumulés, giữ các dòng tổng, bỏ hướng riêng. Nếu chưa có tổng, nhóm theo nhãn hướng và lấy trung bình các lần khảo sát; ghép thông tin loại đếm đi kèm.

5. **Nhận diện hai hướng đối nhau.** Chỉ gộp nếu nhóm có đúng hai nhãn tách được thành A_B/B_A hoặc A-B/B-A; hỗ trợ tiền tố C_/D_, chuẩn hóa chữ thường và khoảng trắng. Nhóm một hướng hoặc không xác định chắc chắn vẫn được giữ theo từng hướng.

6. **Tạo tổng hai chiều.** Cộng `mja_jo`, `mja_tcj`; chỉ cộng xe hạng nặng khi đủ cả hai giá trị. Vận tốc trung bình được cân theo `mja_tcj` nếu cả hai hướng có tốc độ; V85 tổng để thiếu vì không thể suy từ hai phân vị riêng.

7. **Chuẩn hóa bảng lưu lượng.** Kết hợp tổng nguồn, tổng tự tạo và các hướng giữ riêng. Nhóm theo `osm_id`, `annee`, `libelle_groupage`, lấy trung bình thành `AAWT`, `AADT`, `TR_AADT`, `s85`, `savg`; tạo `raw_techno` từ loại đếm. Không cân trung bình các khảo sát theo số ngày đo.

8. **Chuẩn hóa bảng đường.** Đọc `OSM_MMM_Filaire.csv`; ánh xạ yes/true/1 thành một chiều, no/false/0 thành hai chiều, reversed/-1 thành một chiều. Giá trị chưa biết chỉ suy hai chiều khi số làn tiến và lùi đều dương; còn lại để thiếu.

9. **Tạo hình học và nối đường.** Tạo LineString nối `(x1,y1)` với `(x2,y2)`, đảo hai đầu khi reversed/-1, gán EPSG:4326. Nối inner theo `osm_id`, lấy các thuộc tính OSM có sẵn; không gọi Overpass. Một dòng lưu lượng có thể nối với nhiều đoạn cùng mã OSM.

10. **Gán hướng, kiểm tra và xuất.** Sens cumulés nhận `raw_oneway=False`, nhãn hướng thành thiếu; các hướng khác nhận `True`. Gọi `validate_dataset` dựa trên `AADT`, bỏ thiếu hình học/lưu lượng, giữ `2 <= AADT <= 200000`. Xuất mọi năm có dữ liệu thành `treated/Montpellier_AADT_AAWT_YYYY.geojson`, không ghi index.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_AADT` | Lưu lượng xe hạng nặng trung bình ngày năm, lượt xe/ngày |
| `s85` | Vận tốc phân vị 85, km/h |
| `savg` | Vận tốc trung bình theo trường nguồn, km/h |
| `raw_oneway` | Thông tin một hướng theo cách gán trong quy trình |
| `raw_direction` | Nhãn hướng đo từ nguồn |
| `raw_techno` | Loại thiết bị/phép đếm từ nguồn |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

Một mã OSM có thể nối với nhiều đoạn tham chiếu. `raw_oneway` mô tả hướng đo; năm nằm trong tên file.

## 4. Một bản ghi mẫu

[Montpellier_AADT_AAWT_2024.geojson](treated/Montpellier_AADT_AAWT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "AAWT": 2216.0,
    "AADT": 1878.0,
    "TR_AADT": null,
    "s85": null,
    "savg": null,
    "raw_oneway": false,
    "raw_direction": null,
    "raw_techno": "compteur tournant",
    "osm_name": null,
    "osm_type": "tertiary",
    "osm_lanes": null,
    "osm_oneway": null,
    "osm_maxspeed": 80.0,
    "osmid": 9509726
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        3.807002,
        43.6023181
      ],
      [
        3.8081567,
        43.6031411
      ]
    ]
  }
}
```
