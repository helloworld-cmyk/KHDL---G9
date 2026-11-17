# Bước 0 — Tổng quan dữ liệu thật (chỉ đọc)

Ngày: 2026-11-15. Script: `src/buoc_00_kham_pha.py` (DuckDB, đọc theo cột, chạy ~2,4 giây).
Mọi con số dưới đây đọc từ file trong `outputs/buoc_00/`. Thành phố đề thi: **chưa chọn** (PREREG.md chưa có) → bước này được nhìn cả 35 thành phố.

## 1. File dữ liệu (`harmonized_traffic_data/`) — `danh_sach_file.csv`

| File | Định dạng | MB | Ghi chú |
|---|---|---|---|
| `traffic_clean.parquet` | Parquet | 20,63 | Lớp 2, dùng cho ML |
| `traffic_paper_v2.geojson.gz` | GeoJSON nén | 12,55 | Lớp 1, có hình học |
| `README.md`, `DATA_DICTIONARY.md` | Markdown | 0,012 / 0,008 | Hướng dẫn, từ điển |
| `quality_by_city.csv` | CSV | 0,007 | Chất lượng theo thành phố |
| `traffic_paper_v2_counts.csv`, `traffic_paper_v2_dropped.csv` | CSV | 0,005 / 0,001 | Đếm lớp 1, dòng bị bỏ |
| `SHA256SUMS` | văn bản | 0,0002 | Mã kiểm tra 2 file lớn |

**SHA256 không khớp ở cả 2 file lớn.** Đã kiểm tra nguyên nhân:
- Commit `db0617e` (2026-11-09, nhánh Frontend) ghi lại 2 file, cùng kích thước; `SHA256SUMS` vẫn là của commit `d0b9401` ("Chốt dữ liệu").
- So bản `d0b9401` với bản hiện tại (bản cũ chép ra thư mục nháp, không đụng dữ liệu gốc):
  `traffic_clean.parquet` — cùng 344.193 dòng, cùng schema, **mọi cột dữ liệu và hình học giống hệt**; chỉ khác 8 byte metadata (`pandas_version` 2.2.3 → 2.3.3, `geo version` 1.0.0 → 1.1.0).
  `traffic_paper_v2.geojson.gz` — nội dung giải nén **giống hệt** (SHA256 giải nén `5c4557…c841` ở cả hai); chỉ khác phần đầu gzip.
- Kết luận: dữ liệu không đổi, chỉ được lưu lại bằng phiên bản thư viện khác. Không sửa gì.

## 2. Đếm tổng — `tong_hop.json`

| Thứ | Số |
|---|---|
| Dòng | 344.193 |
| Thành phố | 35 |
| Máy `(city, location_id)` | 48.565 |
| Máy–chiều `(city, location_id, direction)` | 58.868 |
| Con đường `(city, osmid)` | 35.769 |
| Năm | 2015–2025 |
| Dòng `ml_label_ok` | 186.373 |
| **Dòng nhãn AADT** (`ml_label_ok` & `metric_type=='AADT'` & độ phủ đúng) | **61.882** |
| **Máy có nhãn AADT** | **20.309** |

Khớp README từng con số (344.193; 186.373; 61.882; 20.309).

## 3. Đếm theo thành phố — `dem_theo_thanh_pho.csv`

"Máy" = `location_id` trong thành phố đó. Sắp theo số dòng.

| Thành phố | Dòng | Máy | Máy–chiều | osmid | Năm | Dòng nhãn AADT | Máy nhãn AADT |
|---|---|---|---|---|---|---|---|
| London | 71.679 | 2.884 | 2.884 | 2.754 | 2015–2025 | 8.046 | 2.587 |
| Montpellier | 42.273 | 1.746 | 1.888 | 1.744 | 2015–2025 | 3.672 | 1.746 |
| Madrid | 39.124 | 4.882 | 4.882 | 3.671 | 2022–2025 | 17.700 | 4.787 |
| Stockholm | 33.266 | 2.928 | 7.711 | 2.211 | 2015–2025 | 0 | 0 |
| Marseille | 31.179 | 10.193 | 10.193 | 4.475 | 2020 | 0 | 0 |
| Lille | 16.882 | 3.768 | 6.506 | 3.485 | 2015–2025 | 0 | 0 |
| Toulouse | 10.752 | 2.368 | 4.714 | 1.891 | 2018–2023 | 0 | 0 |
| Amsterdam | 9.790 | 4.939 | 4.939 | 2.814 | 2019–2025 | 0 | 0 |
| Birmingham | 8.082 | 361 | 361 | 336 | 2015–2025 | 1.155 | 329 |
| Hamburg | 6.858 | 364 | 364 | 360 | 2015–2025 | 3.429 | 364 |
| Glasgow | 6.708 | 265 | 265 | 229 | 2015–2025 | 646 | 206 |
| Rennes | 6.305 | 2.133 | 2.186 | 1.864 | 2015–2025 | 4.062 | 2.133 |
| Manchester | 6.243 | 264 | 264 | 247 | 2015–2025 | 656 | 228 |
| Luxembourg | 5.356 | 219 | 219 | 201 | 2016–2025 | 1.366 | 218 |
| Brno | 5.296 | 589 | 589 | 558 | 2015–2023 | 5.296 | 589 |
| Barcelona | 5.030 | 512 | 714 | 458 | 2017–2025 | 2.118 | 509 |
| Rouen | 4.970 | 1.747 | 1.747 | 1.443 | 2015–2025 | 2.485 | 1.747 |
| Oslo | 4.216 | 861 | 861 | 796 | 2015–2025 | 4.216 | 861 |
| Zurich | 4.044 | 221 | 221 | 169 | 2015–2025 | 1.888 | 214 |
| Paris | 3.774 | 1.887 | 1.887 | 1.303 | 2023 | 1.556 | 1.556 |
| Edinburgh | 3.492 | 155 | 155 | 138 | 2015–2025 | 329 | 118 |
| Bordeaux | 3.192 | 546 | 580 | 451 | 2019–2025 | 0 | 0 |
| Cardiff | 3.057 | 161 | 161 | 145 | 2015–2025 | 463 | 136 |
| Vienna | 2.736 | 71 | 71 | 69 | 2016–2025 | 684 | 71 |
| Malmo | 2.135 | 790 | 790 | 696 | 2015–2025 | 0 | 0 |
| Lyon | 1.695 | 1.695 | 1.695 | 1.424 | 2019–2024 | 0 | 0 |
| Berlin | 1.692 | 217 | 217 | 199 | 2023–2024 | 358 | 202 |
| Helsinki | 1.120 | 56 | 56 | 54 | 2015–2024 | 0 | 0 |
| Dublin | 1.092 | 546 | 546 | 527 | 2023 | 545 | 545 |
| Geneva | 1.050 | 525 | 525 | 415 | 2015–2025 | 525 | 525 |
| Copenhagen | 482 | 482 | 482 | 461 | 2015–2025 | 482 | 482 |
| Valencia | 222 | 32 | 32 | 31 | 2016–2022 | 0 | 0 |
| Milan | 160 | 40 | 40 | 40 | 2023–2024 | 80 | 40 |
| Lisbon | 128 | 5 | 10 | 8 | 2021–2024 | 12 | 3 — **ít máy, không đáng tin** |
| Grenoble | 113 | 113 | 113 | 102 | 2022 | 113 | 113 |

- 25/35 thành phố có nhãn AADT; 22 thành phố có ≥ 100 máy nhãn.
- 10 thành phố **không có nhãn AADT**: Stockholm, Malmo, Helsinki (chỉ tiêu khác), Lille, Toulouse, Bordeaux, Lyon, Valencia (chỉ AAWT), Amsterdam, Marseille (mô hình).

Phân bố khác: `phan_bo_*.csv` (metric_type, data_kind, flow_scope, direction, osm_type, location_id_kind, osm_match_status, quality_flags).

## 4. Năm khái niệm — định nghĩa thật vs sandbox

**`flow_scope`** — số đo này phủ bao nhiêu phần con đường. Ghép từ 2 câu hỏi: *máy đếm một chiều hay hai chiều?* × *đường một chiều hay hai chiều?*

| Máy đếm | Đường | flow_scope |
|---|---|---|
| hai chiều | hai chiều | `whole_road` |
| hai chiều | một chiều | `both_on_oneway_way` (đường đôi vẽ thành 2 way) |
| một chiều | hai chiều / chưa biết | `one_direction` |
| một chiều | một chiều | `whole_road` |
| chưa biết | bất kỳ | `unknown` |

Giá trị **không** bị chia đôi/nhân đôi. Tập nhãn: whole_road 35.995 · one_direction 11.781 · both_on_oneway_way 8.464 · unknown 5.642.
Khác sandbox: sandbox *tự chia đôi* giá trị cho máy một chiều và luôn có 2 dòng chiều '1','2' → cộng lại được. Thật: chỉ **10 máy** một chiều có ≥ 2 chiều để cộng. Brno 100% `unknown` (giống Brenov).

**`months_covered`** — số tháng có ít nhất 1 ngày hợp lệ. Thành phố dùng số năm do nguồn công bố sẵn (Brno, UK…) để trống → 58,6% dòng nhãn trống (sandbox: 10,8%, chỉ Brenov). Lọc đúng vẫn là `isna() | >= 9`.

**`same_value_copies`** — **không phải cột**, là một cờ trong `quality_flags`. Nghĩa: cùng khóa, cùng giá trị, cùng `osmid` — *một số đo bị gắn cho nhiều đoạn đường* (Montpellier, Madrid, Marseille, Toulouse). 43.859 dòng có cờ; chỉ dòng đầu mỗi nhóm là nhãn (9.122 dòng `ml_label_ok`). Sandbox: chép nguyên dòng 4% ở Esparra.

**Loại nhãn** (`metric_type` + `data_kind`):
- `AADT` — trung bình mọi ngày trong năm (nhãn chính).
- `AAWT` — trung bình ngày làm việc (thường cao hơn AADT); Bordeaux, Lille, Lyon, Toulouse, Valencia chỉ có loại này.
- `AAWT_as_AADT` (Stockholm), `AADT_weekday_proxy` (Malmö, Helsinki) — gọi là AADT nhưng tính theo ngày thường.
- `AADT_modelled` (Amsterdam, Marseille) — do mô hình tính, không phải đếm.
- Dòng riêng `TR_*` (xe nặng), `2W_*` (xe hai bánh).
- `data_kind`: observed · provider_estimated (phần lớn UK, DfT ước tính) · modelled · proxy.
Khác sandbox: sandbox chỉ có AADT, AAWT, AADT_modelled; không có provider_estimated, proxy, TR_/2W_.

**`ml_label_ok`** — True khi đủ mọi điều: năm 2015–2025; không phải modelled/provider_estimated; dòng tổng có giá trị 2–200.000; có hình học và `location_id`; không trùng khóa (hoặc là dòng đầu của nhóm same_value_copies); không phải dòng theo chiều khi trạm-năm đã có dòng tổng (Stockholm "Totalt"). **Proxy vẫn có thể True** → phải lọc thêm `metric_type == 'AADT'`.
Khác sandbox: sandbox chỉ là `observed & không trùng & value ≥ 2`.

## 5. Mạng đường đầy đủ (cả đường không có máy)?

**KHÔNG có sẵn.** Đã tìm:
- `harmonized_traffic_data/`: chỉ có đường **đã ghép với máy** (cột `osm_*`).
- `assets/network.py`: chỉ là hàm tải HTTP, không phải mạng đường.
- `team4-graph-features/download_graphs.py`: code tải graphml OSMnx cho **3 thành phố** (Zurich, Oslo, Hamburg) vào `outputs/graph/cache/` — thư mục cache **không có trong repo** (chỉ có hình và JSON meta).
- Không có file `.graphml`, `.gpkg` đường, `edges*.parquet` nào.

→ Bước 8 cần mạng đường: hoặc tải bằng OSMnx (cần internet, chạy code Team 4), hoặc báo "không làm được".

## 6. Phát hiện quan trọng

1. **`location_id` không duy nhất giữa các thành phố**: 4.123 mã ở ≥ 2 thành phố (2.060 trong tập nhãn). Ví dụ '4409' có ở Madrid và Paris. → Mọi `groupby`/chia đề phải dùng `(city, location_id)`.
2. `osmid` không trùng giữa thành phố; 1,4% dòng nhãn thiếu osmid; 98 máy nhãn có > 1 osmid qua các năm.
3. `osm_type` thật có 22 loại trong tập nhãn (sandbox 5), thêm trunk 5.005 dòng, *_link, unclassified, service…
4. Thiếu ở tập nhãn: `osm_lanes` 25,8%, `osm_maxspeed` 18,2%, `osm_type` 1,4%, `osm_oneway_implied` 1,4% (867 dòng).

## 7. Những gì cần sửa trong notebook để chạy `SANDBOX = False`

(Ghi lại, chưa sửa — Bước 1 sẽ sửa trên bản sao.)

| # | Ô / TN | Vấn đề | Cách sửa đề xuất |
|---|---|---|---|
| 1 | c0 | `DATA_DIR = Path("harmonized_traffic_data")` sai nếu notebook chạy trong `notebooks/` | Dùng đường dẫn từ gốc repo (`Path("..")/...`) |
| 2 | c0 | `clean.location_id.nunique()` gộp mã trùng giữa thành phố | Đếm `(city, location_id)` |
| 3 | c1 (TN 0) | Cột `duplicate_key` không tồn tại → KeyError | `quality_flags.str.contains("duplicate_key")` |
| 4 | c2 (TN 1.1) | Không có dữ liệu giờ | Đã bọc `if SANDBOX` → ghi "không áp dụng" |
| 5 | c3 (TN 1.2) | `groupby(["location_id","direction"])` thiếu `city` | Thêm `city` |
| 6 | c4 (TN 1.3) | Bảng kiểm toán gộp cả dòng TR_/2W_ | Có thể lọc bỏ (cần duyệt) |
| 7 | c5 | `per_loc` nhóm theo cả thuộc tính OSM → máy đổi osmid bị tách thành nhiều "phiếu" | Cân nhắc nhóm theo `(city, location_id, direction)` (Bước 3 quyết) |
| 8 | c7–c11, c21, c23, c33 | Ghi cứng tên thành phố giả | Chọn thành phố thật tương ứng (cần duyệt) |
| 9 | c11 (TN 3.1) | "Đường nhỏ" = tertiary + residential | Có thêm unclassified, living_street, service… (cần duyệt) |
| 10 | c24 | `cities_metadata.csv` không có cột `city` (là `city_name`) → KeyError | `set_index("city_name")` |
| 11 | c24 | `osm_oneway_implied.astype(int)` lỗi với 867 ô rỗng | Cần chọn cách xử lý (cần duyệt) |
| 12 | c24 `spatial_groups` | `osmid.astype(str)` biến ô rỗng thành 'nan' → gộp chung một nhóm | Xử lý osmid rỗng riêng (cần duyệt) |
| 13 | c35–c40 (TN 7.x) | Dữ liệu giờ Big Data do notebook **tự sinh** | Giữ nguyên, ghi rõ là mô phỏng |
| 14 | c8, c11, c12, c34 | So với đáp án | Đã bọc `if SANDBOX`, tự bỏ qua |

## 8. Ánh xạ cột cần người dùng duyệt

Xem cột `can_nguoi_dung_duyet` trong `bang_cot.csv` (10 dòng).
