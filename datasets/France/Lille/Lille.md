# Dữ liệu giao thông Lille

**Nguồn dữ liệu gốc:**

- [data.gouv.fr — Comptages voirie](https://www.data.gouv.fr/datasets/comptages-voirie-1)
- [data.gouv.fr — Trafic moyen en jour ouvré, vitesse, pourcentage de poids lourds et taux d'infractions](https://www.data.gouv.fr/datasets/trafic-moyen-en-jour-ouvre-vitesse-pourcentage-de-poids-lourds-et-taux-dinfractions)

## 1. Trường đầu vào

- [comptages_voirie.json](raw/comptages_voirie.json)
- [tmjo_par_sens_v85.json](raw/tmjo_par_sens_v85.json)

| Trường | Ý nghĩa |
|---|---|
| `troncon`, `date2`, `mjo_vl`, `mjo_pl` | Mã đoạn, ngày đo, lưu lượng xe nhẹ/xe nặng tổng hai hướng trong `comptages_voirie` |
| `ogc_fid`, `dossier`, `enquete`, `commune`, `insee` | Mã bản ghi, hồ sơ, khảo sát, tên và mã địa phương |
| `date_mesure`, `aller_vl`, `aller_pl`, `retour_vl`, `retour_pl` | Ngày đo và lưu lượng xe nhẹ/xe nặng từng hướng trong `tmjo_par_sens_v85` |
| `aller_v85`, `retour_v85`, `total_vl`, `total_pl` | V85 theo hướng và lưu lượng tổng theo nhóm xe |
| `aller_taux_infraction`, `retour_taux_infraction` | Tỷ lệ vi phạm theo hướng |
| `objectid`, `id`, `code_insee`, `vm_tmjo_par_sens_v85`, `datefin` | Mã định danh, mã địa phương và thuộc tính bổ sung |
| `geometry` | Hình học đoạn đường của mỗi nguồn |

## 2. Quy trình xử lý

Theo [lille.ipynb](lille.ipynb):

1. **Đọc hai nguồn.** Đọc `comptages_voirie.json` (tổng hai hướng) và `tmjo_par_sens_v85.json` (theo hướng), đổi cả hai sang EPSG:4326. Năm lấy từ `date2` và `date_mesure`.

2. **Gộp theo đoạn và năm.** Trong nguồn theo hướng, nhóm theo `troncon`, `year`, lấy trung bình `aller_*`, `retour_*`; hình học lấy từ dòng đầu nhóm.

3. **Tách hai hướng.** Tạo một dòng `aller` từ `aller_vl`, `aller_pl`, `aller_v85` và một dòng `retour` từ các cột `retour_*`, bỏ dòng thiếu giá trị. Dòng `retour` dùng hình học đảo chiều.

4. **Bổ sung từ nguồn tổng.** Từ `comptages_voirie`, nhóm theo `troncon`, `year`, lấy trung bình `mjo_vl`, `mjo_pl`, rồi chỉ thêm các cặp đoạn/năm chưa có trong nguồn theo hướng, gắn nhãn `total`. Cách này tránh đếm một đoạn/năm hai lần.

5. **Tính lưu lượng.** `AAWT` = `mjo_vl` + `mjo_pl` (xe nhẹ + xe nặng); `mjo_pl` → `TR_AAWT`; V85 → `s85`.

6. **Ghép OSM.** Gọi `lines_matching` trên các hình học không trùng: tải đồ thị đường `drive` của OSM trong khung bao (OSMnx, không cache), với mỗi đoạn lấy phần đồ thị quanh đoạn (mở rộng 100 m) và ghép theo HMM của PyTrack (bán kính 30 m, nội suy 5 m); giữ `osmid` xuất hiện nhiều nhất trên đường ghép. `osm_oneway` đọc từ thẻ gốc của đường. Nối kết quả về mọi năm theo `troncon` và hướng (`left`); đoạn không ghép được vẫn giữ.

7. **Kiểm tra.** Do không có cột `AADT`, `validate_dataset` kiểm tra `AAWT`: bỏ thiếu lưu lượng hoặc hình học, giữ `2 <= AAWT <= 200000`.

8. **Xuất.** `station_id` lấy từ `troncon`. Dòng `aller`/`retour` có `raw_direction` là nhãn hướng và `raw_oneway=True`; dòng `total` để thiếu cả hai. Bỏ dòng thiếu năm, giữ các năm 2015–2025. `finalize_treated` điền các cột cấp thành phố từ `assets/cities_metadata.csv`, ép kiểu theo schema chung và ghi `treated/Lille_AAWT_YYYY.geojson`. `check_city` kiểm tra lại các file vừa ghi.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `station_id` | Mã đoạn `troncon` |
| `year` | Năm đo |
| `AAWT` | Lưu lượng trung bình ngày làm việc (xe nhẹ + xe nặng), lượt xe/ngày làm việc |
| `TR_AAWT` | Lưu lượng xe nặng ngày làm việc, lượt xe/ngày làm việc |
| `s85` | Vận tốc V85 theo hướng, km/h |
| `raw_oneway` | `True` với dòng theo hướng, thiếu với dòng tổng hai hướng |
| `raw_direction` | `aller` hoặc `retour`; thiếu với dòng tổng |
| `osmid` | Mã đường OSM được ghép |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thẻ `oneway` của OSM; thiếu nếu đường không gắn thẻ |
| `osm_oneway_implied` | Như `osm_oneway`, nhưng đường không gắn thẻ được suy ra: motorway và vòng xuyến là một chiều, còn lại hai chiều |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osm_download_date` | Ngày tải OSM |
| `coverage_known` | `False`: nguồn không cho biết số ngày đo |
| `derivation_class` | `provider_annual` |
| `network_scope` | `unverified` |
| `source_url` | Trang nguồn ở trên |
| `data_kind` | `observed` |
| `metric_type` | `AAWT` |
| `geometry` | Đoạn đường của nguồn (đảo chiều với `retour`), nằm ngoài properties |

`AADT_aashto`, `savg`, `raw_name`, `raw_lanes`, `raw_techno`, `osm_distance`, `osm_nearest_distance`, `osm_n_candidates`, `importance_override`, `n_valid_days`, `n_expected_days`, `months_covered`, `dow_month_cells`, `quality_flags` có trong schema chung nhưng luôn trống ở Lille.

## 4. Một bản ghi mẫu

[Lille_AAWT_2025.geojson](treated/Lille_AAWT_2025.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "station_id": "3470",
    "year": 2025,
    "AAWT": 5947.0,
    "TR_AAWT": 136.0,
    "AADT_aashto": null,
    "s85": 47.0,
    "savg": null,
    "raw_name": null,
    "raw_oneway": true,
    "raw_direction": "aller",
    "raw_lanes": null,
    "raw_techno": null,
    "osmid": "313054248",
    "osm_name": "Rue des Déportés",
    "osm_type": "secondary",
    "osm_lanes": 2.0,
    "osm_oneway": false,
    "osm_oneway_implied": false,
    "osm_maxspeed": 50.0,
    "osm_distance": null,
    "osm_nearest_distance": null,
    "osm_n_candidates": null,
    "importance_override": null,
    "osm_download_date": "2026-10-25",
    "n_valid_days": null,
    "n_expected_days": null,
    "months_covered": null,
    "dow_month_cells": null,
    "coverage_known": false,
    "derivation_class": "provider_annual",
    "network_scope": "unverified",
    "source_url": "https://www.data.gouv.fr/datasets/comptages-voirie-1 ; https://www.data.gouv.fr/datasets/trafic-moyen-en-jour-ouvre-vitesse-pourcentage-de-poids-lourds-et-taux-dinfractions",
    "data_kind": "observed",
    "metric_type": "AAWT",
    "quality_flags": null
  },
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [
        2.893338731398447,
        50.6862770416302
      ],
      [
        2.895202750887095,
        50.6869369283943
      ]
    ]
  }
}
```
