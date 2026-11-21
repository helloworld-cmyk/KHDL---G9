# Dữ liệu giao thông Montpellier

**Nguồn dữ liệu gốc:**

- [Montpellier Méditerranée Métropole — Comptage véhicules particuliers](https://data.montpellier3m.fr/dataset/comptage-vehicules-particuliers-de-montpellier)
- [Montpellier Méditerranée Métropole — Filaire des voies](https://data.montpellier3m.fr/dataset/filaire-des-voies-de-montpellier-mediterranee-metropole)

## 1. Trường đầu vào

- [MMM_MMM_Comptage.csv](raw/MMM_MMM_Comptage.csv)
- [OSM_MMM_Filaire.csv](raw/OSM_MMM_Filaire.csv), mô tả trong [OSM_MMM_FilaireNote.pdf](raw/OSM_MMM_FilaireNote.pdf)

| Trường | Ý nghĩa |
|---|---|
| `osm_id`, `annee`, `libelle_groupage`, `label_sens_circu` | Mã đường, năm và nhãn hướng trong bảng đếm |
| `type_compteur`, `type_comptage`, `id_centrale`, `code_centrale`, `libelle_centrale` | Loại đếm và thông tin trạm |
| `mja_tcj`, `mja_jo`, `mja_pl_tcj`, `v85ma_tcj`, `vtma_tcj` | Lưu lượng tất cả ngày, ngày làm việc, xe hạng nặng, V85 và vận tốc trung bình |
| `mja_johvs`, `mja_pl_johvs`, `hp_*`, `hpm_*`, `hcj_*`, `hps_*`, `hcn_*`, `tir_tcj` | Các chỉ tiêu bổ sung theo nhóm ngày và khung giờ; không xuất |
| `nb_canaux`, `list_canaux`, `nb_annee`, `list_annee`, `code_canal`, `descriptif_periode`, `time_days` | Thông tin kênh đo và kỳ khảo sát |
| `objectid`, `name`, `highway`, `nom_commune` | Mã bản ghi và mô tả đường/địa phương |
| `osm_id`, `name`, `highway`, `lanes`, `oneway`, `maxspeed`, `junction` | Mã đường và thuộc tính trong bảng đường tham chiếu |
| `x1`, `y1`, `x2`, `y2`, `lanes_forward`, `lanes_backward` | Tọa độ hai đầu đoạn và số làn từng chiều |
| Các cột còn lại của `OSM_MMM_Filaire.csv` | Thuộc tính mạng đường, quản lý và thẻ OSM bổ sung; không xuất |

Số đếm được gắn sẵn vào `osm_id` của bảng đường tham chiếu; bảng này được nhập từ OpenStreetMap và do Métropole kiểm duyệt.

## 2. Quy trình xử lý

Theo [montpellier.ipynb](montpellier.ipynb):

1. **Đọc và bỏ đếm xe đạp.** Đọc `MMM_MMM_Comptage.csv`, loại mọi dòng có `type_compteur` chứa `vélo` (cố định và tạm thời).

2. **Làm sạch chỉ số.** Chuyển `mja_jo`, `mja_tcj`, `mja_pl_tcj`, `v85ma_tcj`, `vtma_tcj` sang số; giá trị âm thành thiếu, giá trị 0 của mọi cột trừ `mja_pl_tcj` cũng thành thiếu. Bỏ dòng thiếu `osm_id`, `annee`, `libelle_groupage`, `mja_jo` hoặc `mja_tcj`.

3. **Chọn hướng đo.** Xét từng cặp `osm_id`, `annee`:
   - Có nhãn `Sens cumulés` (tổng hai hướng): chỉ giữ các dòng tổng này.
   - Đúng hai nhãn hướng ngược nhau (`A_B` và `B_A`, có thể có tiền tố `C_`/`D_`): lấy trung bình từng hướng qua các lần khảo sát rồi cộng hai hướng thành một dòng `Sens cumulés`. `mja_pl_tcj` chỉ cộng khi cả hai hướng có giá trị; V85 để thiếu; vận tốc trung bình cân theo `mja_tcj` khi cả hai hướng có giá trị.
   - Còn lại (một hướng, hoặc nhiều nhãn không ghép được thành cặp): giữ từng hướng, lấy trung bình qua các lần khảo sát.

4. **Tổng hợp năm.** Nhóm theo `osm_id`, `annee`, `libelle_groupage`, lấy trung bình `mja_jo` → `AAWT`, `mja_tcj` → `AADT`, `mja_pl_tcj` → `TR_AADT`, `v85ma_tcj` → `s85`, `vtma_tcj` → `savg`. `raw_techno` là `type_compteur` nếu chỉ có một loại, ngược lại là danh sách các loại.

5. **Thuộc tính đường từ bảng tham chiếu, không ghép OSM.** Từ `OSM_MMM_Filaire.csv`:
   - `osm_oneway`: `yes`/`true`/`1`/`reversed`/`-1` → `True`, `no`/`false`/`0` → `False`; nếu không có thẻ nhưng cả `lanes_forward` và `lanes_backward` > 0 thì `False`.
   - `osm_oneway_implied`: như `osm_oneway`; nếu vẫn thiếu thì suy ra như `parse_oneway_implied` (motorway và vòng xuyến là một chiều, còn lại hai chiều), coi `UNKNOWN` là không có thẻ.
   - `lanes`, `maxspeed` đọc bằng `parse_lanes`, `parse_maxspeed` (km/h).
   - Hình học là đoạn thẳng từ (`x1`, `y1`) đến (`x2`, `y2`), đảo chiều khi `oneway` là `reversed`/`-1` để đi theo chiều xe chạy.

6. **Nối đếm với đường.** Nối `inner` theo `osm_id`; đổi `osm_id` → `osmid`, `libelle_groupage` → `raw_direction`, `name` → `osm_name`, `highway` → `osm_type`, `lanes` → `osm_lanes`, `maxspeed` → `osm_maxspeed`. `raw_oneway=False` với `Sens cumulés` (khi đó `raw_direction` để thiếu), `True` với các hướng riêng.

7. **Kiểm tra.** Gọi `validate_dataset`: bỏ thiếu `AADT` hoặc hình học, giữ `2 <= AADT <= 200000`.

8. **Xuất.** `station_id` là `osm_id` của bảng đếm; `osmid` chỉ giữ khi dương, vì mã âm của bảng tham chiếu là relation OSM (vùng), không phải way. Giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Montpellier_AADT_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | `osm_id` mà số đếm gắn vào |
| `year` | Năm |
| `AADT` | Lưu lượng trung bình ngày năm, mọi loại ngày, lượt xe/ngày |
| `AAWT` | Lưu lượng trung bình ngày làm việc, lượt xe/ngày làm việc |
| `TR_AADT` | Lưu lượng xe hạng nặng trung bình ngày năm, lượt xe/ngày |
| `s85` | V85, km/h; thiếu khi hai hướng được cộng lại |
| `savg` | Vận tốc trung bình, km/h |
| `raw_oneway` | `False` với tổng hai hướng, `True` với một hướng |
| `raw_direction` | Nhãn hướng `libelle_groupage`; thiếu với tổng hai hướng |
| `raw_techno` | Loại bộ đếm `type_compteur` |
| `osmid` | Mã way OSM của đoạn tham chiếu; thiếu với relation |
| `osm_name` | Tên đường trong bảng tham chiếu |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn |
| `osm_oneway` | Thẻ `oneway`; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ, km/h |
| `coverage_known` | `False`: nguồn không cho biết số ngày đo |
| `derivation_class` | `provider_annual` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AADT;AAWT` |
| `geometry` | Đoạn thẳng nối hai đầu đoạn tham chiếu, nằm ngoài properties |

`AADT_aashto`, `raw_name`, `raw_lanes`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `osm_download_date`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Montpellier. `osm_download_date` trống vì thuộc tính đường lấy từ bảng tham chiếu, không tải OSM.

## 4. Một bản ghi mẫu

[Montpellier_AADT_AAWT_2025.geojson](treated/Montpellier_AADT_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "12975523",
    "year": 2025,
    "AADT": 3278.0,
    "AAWT": 3482.0,
    "TR_AADT": 28.0,
    "AADT_aashto": null,
    "s85": 35.0,
    "savg": 21.0,
    "raw_name": null,
    "raw_oneway": true,
    "raw_direction": "Bertrand_Normale",
    "raw_lanes": null,
    "raw_techno": "compteur ponctuel",
    "osmid": "12975523",
    "osm_name": "Avenue du Professeur Grasset",
    "osm_type": "residential",
    "osm_lanes": 1.0,
    "osm_oneway": true,
    "osm_oneway_implied": true,
    "osm_maxspeed": 30.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": null,
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://data.montpellier3m.fr/dataset/comptage-vehicules-particuliers-de-montpellier ; https://data.montpellier3m.fr/dataset/filaire-des-voies-de-montpellier-mediterranee-metropole",
    "data_kind": "observed",
    "metric_type": "AADT;AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        3.869341,
        43.6197561
      ],
      [
        3.8693049,
        43.6198297
      ]
    ]
  }
}
```
