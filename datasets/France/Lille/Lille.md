# Dữ liệu giao thông — Lille

## Phạm vi xử lý

- Notebook xử lý: [lille.ipynb](lille.ipynb).

Dữ liệu gồm các đợt đếm giao thông ngắn hạn, thường trong 1–15 ngày. MJO biểu thị lưu lượng trung bình ngày làm việc, không gồm cuối tuần, ngày lễ và kỳ nghỉ học. Notebook chuẩn hóa chỉ số thành `AAWT`, lấy trung bình các đợt đo theo đoạn đường, năm và hướng; kết quả không phải số liệu đếm liên tục đủ cả năm.

Dữ liệu bao phủ **2012–2026**. Năm được trích từ ngày khảo sát; độ bao phủ thời gian phụ thuộc các đợt đo thực tế.

## Hai file raw và hệ tọa độ

Hai file đều có nội dung GeoJSON `FeatureCollection`. Đuôi `.json` hợp lệ với `gpd.read_file`; không cần đổi tên thành `.geojson`.

| File | Số bản ghi | Số mã đoạn khác nhau | Năm | CRS nguồn |
|---|---:|---:|---|---|
| [raw/comptages_voirie.json](raw/comptages_voirie.json) | 5.432 | 3.744 | 2012–2024 | EPSG:4326, WGS 84 |
| [raw/tmjo_par_sens_v85.json](raw/tmjo_par_sens_v85.json) | 5.988 | 4.200 | 2012–2026 | EPSG:2154, Lambert-93 |

Cả hai bảng chứa hình học `LineString` và được chuyển về EPSG:4326 sau khi đọc. Tọa độ Lambert-93 trong bảng theo hướng được biến đổi sang kinh độ, vĩ độ.

### Nguồn tổng hai hướng: `comptages_voirie.json`

| Trường | Ý nghĩa / cách dùng |
|---|---|
| `troncon` | Mã đoạn đường; chuyển sang số nguyên |
| `date2` | Ngày đo; dùng lấy `year` |
| `mjo_vl` | Lưu lượng xe nhẹ trung bình ngày làm việc, tổng hai hướng |
| `mjo_pl` | Lưu lượng xe nặng trung bình ngày làm việc, tổng hai hướng |
| `dossier`, `enquete` | Mã hồ sơ và khảo sát trong nguồn; không giữ trong đầu ra |
| `commune`, `insee` | Tên và mã đơn vị hành chính; không giữ trong đầu ra |
| `ogc_fid` | Định danh bản ghi nguồn; không dùng làm khóa ghép OSM |
| `geometry` | Hình học đoạn đường |

Ngày nguồn có thể có dạng `YYYY-MM-DDZ`; notebook lấy 10 ký tự đầu trước khi chuyển thành ngày và lấy năm. Dữ liệu này được giữ trong `gdf_total` trước khi biến `gdf` được dùng lại cho dữ liệu từng hướng.

### Nguồn theo hướng: `tmjo_par_sens_v85.json`

| Trường | Ý nghĩa / cách dùng |
|---|---|
| `troncon` | Mã đoạn đường |
| `date_mesure` | Ngày đo, dùng lấy năm |
| `aller_vl`, `aller_pl` | Lưu lượng xe nhẹ và xe nặng theo hướng `aller` |
| `retour_vl`, `retour_pl` | Lưu lượng tương ứng theo hướng `retour` |
| `aller_v85`, `retour_v85` | V85 theo hướng, km/h; vận tốc mà 85% xe chạy không vượt quá |
| `total_vl`, `total_pl` | Lưu lượng tổng theo nhóm xe; chỉ được xem trong cell kiểm tra, không trực tiếp dùng tính đầu ra từng hướng |
| `aller_taux_infraction`, `retour_taux_infraction` | Tỷ lệ vi phạm theo hướng; không đưa vào đầu ra |
| `code_insee`, `dossier`, `enquete`, `objectid`, `id` | Thông tin hành chính và định danh nguồn; không đưa vào đầu ra |
| `vm_tmjo_par_sens_v85`, `datefin` | Thuộc tính bổ sung; không đưa vào đầu ra |
| `geometry` | Hình học đoạn đường, chuyển về EPSG:4326 trước xử lý |

## Tổng hợp lưu lượng và xử lý hai hướng

Quy trình tổng hợp gồm:

1. Đọc hai file, chuyển về WGS 84 và trích xuất năm đo.
2. Với nguồn chi tiết, nhóm theo `troncon`, `year`; lấy trung bình riêng từng cột lưu lượng và V85, lấy hình học của dòng đầu tiên trong nhóm.
3. Tách thành bảng `forward` cho `aller` và `back` cho `retour`. Đổi tên lưu lượng thành `mjo_vl`, `mjo_pl`; V85 thành `s85`.
4. Áp dụng `.dropna()` trên các cột đã chọn. Một hướng thiếu lưu lượng, V85, năm, mã đoạn hoặc hình học sau tổng hợp sẽ không được giữ.
5. Đảo thứ tự tọa độ của `LineString` cho hướng `retour`, rồi nối hai bảng.
6. Bổ sung nguồn tổng hai hướng cho những cặp đoạn/năm chưa có trong bảng từng hướng.
7. Tính `AAWT = mjo_vl + mjo_pl`, đổi `mjo_pl` thành `TR_AAWT`.
8. Ghép OSM, kiểm tra dữ liệu và xuất từng năm.

`AAWT` là tổng lưu lượng xe nhẹ và xe nặng, đơn vị lượt xe/ngày làm việc. `TR_AAWT` chỉ là phần xe nặng, cùng đơn vị; không phải tỷ lệ phần trăm. `s85` là V85, không phải vận tốc trung bình.

Các phép `mean()` là trung bình cộng trên các bản ghi hiện có, không có trọng số theo độ dài đợt khảo sát. V85 được lấy trung bình từ các V85 nguồn; đây không phải phân vị 85 tính lại từ toàn bộ quan sát tốc độ.

### Cách bổ sung nguồn tổng và tránh trùng

Cell bổ sung nhóm `gdf_total` theo `troncon`, `year`, tính trung bình `mjo_vl`, `mjo_pl`, rồi chỉ giữ cặp đoạn/năm chưa xuất hiện trong bảng từng hướng. Những dòng bổ sung được gán `type = 'total'`, `s85 = NaN`.

Với hai file hiện tại, cell này thêm **0 dòng**: mọi cặp đoạn/năm của nguồn tổng đã có trong nguồn từng hướng. Nguồn tổng được đọc và đối chiếu nhưng không cộng thêm vào lưu lượng đang có. Quy tắc này kiểm tra ở cấp **đoạn/năm**; nếu đã có một hướng của đoạn/năm thì không dùng nguồn tổng để suy ra hướng còn thiếu.

Notebook hiện không loại trùng khảo sát theo `dossier`, `enquete` trước khi tính trung bình. Nó cũng không tạo bộ file tổng hai hướng riêng; các dòng tổng chỉ là phần bổ sung khi nguồn theo hướng không bao phủ đoạn/năm đó.

## Ghép đường OpenStreetMap

Notebook chọn các hình học khác nhau bằng:

```python
gdf_unique = gdf.drop_duplicates(subset=['geometry'])
gdf_unique = lines_matching(gdf_unique)
```

Trong dữ liệu hiện tại có **7.221 hình học có hướng khác nhau**, từ 9.505 bản ghi đoạn/năm/hướng trước bước kiểm tra cuối. Hai hướng đảo thứ tự tọa độ được xem là hai hình học khác nhau.

[map_matching_OSM.py](../../../assets/map_matching_OSM.py) dùng OSMnx tải mạng đường lái xe theo bounding box của dữ liệu, rồi Pytrack để ghép tuyến. Tham số mặc định là `radius=30` m, `interp=5`. Với mỗi đường đo, hàm xây dựng tập ứng viên, chạy Viterbi và chọn mã OSM xuất hiện nhiều nhất trong tuyến kết quả để lấy thuộc tính đường.

Hình học đầu ra vẫn là đoạn đường đo gốc, không bị thay bằng hình học đường OSM. Không tìm được ứng viên hoặc không ghép được tuyến thì các trường OSM được để thiếu.

Kết quả ghép được nối trở lại bảng nhiều năm bằng `troncon`, `type`. Trong dữ liệu hiện có, bảng hình học duy nhất không có khóa `troncon`, `type` trùng nhau. Nếu cập nhật nguồn, cần xem lại cell kiểm tra khóa trùng trước khi nối để tránh nhân bản ghi.

### Xử lý số làn không phải số

Các thẻ OSM như `lanes = '2 x 2'` không thể chuyển trực tiếp bằng `astype(float)`. Hàm hiện xử lý `lanes`, `lanes:forward`, `lanes:backward` bằng:

```python
pd.to_numeric(..., errors='coerce')
```

Giá trị không chuyển được trở thành `NaN`, không loại cả đường và không tự suy diễn `'2 x 2'` thành một số làn.

## Kiểm tra và xuất kết quả

[validate_dataset.py](../../../assets/validate_dataset.py) chọn `AAWT` để kiểm tra vì bảng không có `AADT`. Hàm bỏ dòng thiếu `AAWT` hoặc hình học và chỉ giữ `2 <= AAWT <= 200000`. Không bắt buộc các trường OSM phải có giá trị.

| Giai đoạn | Số bản ghi |
|---|---:|
| Nguồn tổng hai hướng | 5.432 |
| Nguồn chi tiết theo hướng | 5.988 |
| Nhóm đoạn/năm trong nguồn chi tiết | 5.487 |
| Sau tách hướng và bổ sung nguồn tổng | 9.505 |
| Bị loại do `AAWT < 2` | 2 |
| Tổng trong các file đầu ra hiện có | 9.503 |
| Trong đó thiếu `osmid` | 252 |

Cell lưu tạo thư mục `treated` nếu chưa tồn tại và xuất các năm có trong bảng thành `treated/Lille_AAWT_YYYY.geojson`. Đầu ra gồm 15 file, từ 2012 đến 2026.

### Các trường trong GeoJSON đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `AAWT` | Tổng lưu lượng xe nhẹ và xe nặng trung bình ngày làm việc, lượt xe/ngày |
| `TR_AAWT` | Lưu lượng xe nặng trung bình ngày làm việc, lượt xe/ngày |
| `s85` | Trung bình V85 nguồn cho đoạn/năm/hướng, km/h; có thể thiếu với dòng tổng bổ sung |
| `osm_name` | Tên đường OSM được chọn |
| `osm_type` | Phân loại `highway` của đường OSM |
| `osm_lanes` | Số làn sau xử lý thẻ OSM; có thể thiếu |
| `osm_oneway` | Thuộc tính một chiều theo kết quả xử lý OSM; có thể thiếu |
| `osm_maxspeed` | Giới hạn tốc độ sau xử lý thẻ OSM, km/h; có thể thiếu |
| `osmid` | Mã đường OSM được chọn; có thể thiếu |
| `geometry` | `LineString` gốc, WGS 84, nằm ngoài `properties` |

Cell xuất không giữ các cột `troncon`, `year`, `type` trong thuộc tính GeoJSON. Năm nằm trong tên file; hướng được thể hiện qua thứ tự tọa độ hình học. Không có `raw_oneway`, `raw_name` hoặc `osm_distance` trong đầu ra hiện tại.

### Thống kê file hiện có

| Năm | Số bản ghi | Thiếu `osmid` |
|---|---:|---:|
| 2012 | 15 | 0 |
| 2013 | 361 | 14 |
| 2014 | 530 | 17 |
| 2015 | 944 | 40 |
| 2016 | 770 | 20 |
| 2017 | 806 | 27 |
| 2018 | 843 | 23 |
| 2019 | 924 | 13 |
| 2020 | 569 | 11 |
| 2021 | 718 | 19 |
| 2022 | 918 | 28 |
| 2023 | 570 | 14 |
| 2024 | 532 | 13 |
| 2025 | 847 | 13 |
| 2026 | 156 | 0 |
| **Tổng** | **9.503** | **252** |

Đây là số bản ghi theo hướng và năm, không phải số đoạn đường duy nhất. Một đoạn có thể có hai hướng và xuất hiện nhiều năm. Thuộc tính OSM phản ánh mạng đường được tải khi chạy notebook, không phải mạng đường lịch sử riêng cho từng năm.

## Chạy lại notebook

Chạy với thư mục làm việc là `datasets/France/Lille`, lần lượt từ đọc raw, tổng hợp, ghép OSM, kiểm tra đến lưu file.

Các cell minh họa dùng `CartoDB.VoyagerNoLabels` và `CartoDB.VoyagerOnlyLabels`. Nếu máy chủ trả ảnh `API KEY REQUIRED` hoặc lỗi kết nối, có thể bỏ qua cell vẽ và tiếp tục xử lý. Nền CARTO chỉ dùng minh họa; bước ghép OSM sử dụng kết nối riêng tới dịch vụ dữ liệu đường.
