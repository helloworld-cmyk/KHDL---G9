# Dữ liệu giao thông — Marseille

## Phạm vi xử lý

- Notebook: [marseille.ipynb](marseille.ipynb).
- Dữ liệu tổng: [comptage-routier-base-routiere-metropole-2020.geojson](raw/comptage-routier-base-routiere-metropole-2020.geojson).
- Dữ liệu trung gian riêng Marseille: [marseille_samples.geojson](raw/marseille_samples.geojson).
- Kết quả cuối: [Marseille_AADT_2020.geojson](treated/Marseille_AADT_2020.geojson).

Raw là GeoJSON `FeatureCollection`, có **163.998 đoạn đường**, bao phủ nhiều địa phương của Métropole Aix-Marseille-Provence. Notebook chọn các bản ghi thuộc Marseille, giữ nguyên từng hình học và thuộc tính nguồn, rồi thực hiện các bước xử lý lưu lượng và ghép đường OSM.

Đầu ra có **10.393 đoạn đường**, hệ tọa độ WGS 84, hình học `LineString`. Năm 2020 lấy theo bộ dữ liệu nguồn; notebook không tính lại lưu lượng năm từ các quan sát theo giờ.

## Các trường nguồn được sử dụng

| Trường | Cách sử dụng |
|---|---|
| `codeinsee` | Khóa chính để xác định bản ghi thuộc Marseille |
| `nomcomm` | Tên địa phương; chỉ dùng để lọc khi thiếu mã INSEE |
| `tmja_tv` | Lưu lượng trung bình ngày tất cả xe; đổi thành `AADT` |
| `tmja_pl` | Lưu lượng trung bình ngày xe hạng nặng; đổi thành `TR_AADT` |
| `tmja_2r` | Lưu lượng trung bình ngày xe hai bánh; đổi thành `2W_AADT` |
| `tmja_vl` | Lưu lượng xe nhẹ; không xuất riêng trong kết quả hiện tại |
| `vitesse` | Đổi tên thành `savg`, giữ giá trị nguồn |
| `nb_voies` | Số làn theo nguồn; đổi thành `raw_lanes` |
| `sens` | Dùng định hướng hình học và tạo `raw_oneway` |
| `source`, `specificites`, `datemaj` | Thông tin nguồn, đặc tính và ngày cập nhật; không xuất cuối cùng |
| `geometry` | Hình học đoạn đường, giữ nguyên khi lọc theo địa phương |

Nguồn chứa cả dữ liệu mô hình và giá trị quy ước. Trong 34.406 bản ghi được chọn cho Marseille, `source` gồm 24.529 `FORFAITAIRE`, 8.658 `ATMOSUD` và 1.219 `GESTIONNAIRE`. Vì vậy không nên coi mọi dòng là một phép đo trực tiếp tại cảm biến. Việc đổi `vitesse` thành `savg` cũng không xác nhận đây là tốc độ trung bình đo thực tế.

## Lọc Marseille theo từng bản ghi

Cell đầu vào của notebook thực hiện:

1. Đọc file raw tổng, kiểm tra cấu trúc `FeatureCollection`.
2. Chuẩn hóa `codeinsee` thành chuỗi, bỏ khoảng trắng và hậu tố `.0` nếu có.
3. Nếu có mã, chỉ giữ `13055` hoặc các mã quận `13201`–`13216`.
4. Nếu thiếu mã, giữ tên `nomcomm` khớp `Marseille` hoặc bắt đầu bằng `Marseille` rồi đến khoảng trắng, không phân biệt hoa thường.
5. Ghi **34.406 feature nguyên vẹn** vào `raw/marseille_samples.geojson`, rồi đọc file đó bằng GeoPandas.

Mã INSEE có ưu tiên cao hơn tên: một bản ghi có mã địa phương khác sẽ bị loại dù tên chứa Marseille. Các bản ghi thiếu cả mã và tên phù hợp không được nhận diện bằng vị trí.

Đây là lọc theo thuộc tính hành chính của từng sample, **không cắt hình học bằng polygon**. Một đoạn đường được giữ hoặc loại cả đoạn, không bị chia thành nhiều phần. Kết quả vì thế có thể khác phép cắt theo ranh giới địa lý, đặc biệt với đường giáp ranh hoặc bản ghi thiếu/sai mã địa phương.

File raw tổng được giữ nguyên. File trung gian trong `raw/` được tạo lại khi chạy cell lọc.

## Các bước xử lý tiếp theo

1. Đổi tên các chỉ tiêu lưu lượng và tốc độ theo bảng trên.
2. Loại mọi dòng có `AADT == 800`. Quy tắc áp dụng theo giá trị, không kiểm tra riêng trường `source`; một giá trị đo thực tế bằng 800 cũng sẽ bị loại.
3. Đảo thứ tự tọa độ đối với `sens == 'Sens inverse'`.
4. Chỉ giữ `LineString` trước khi ghép OSM; các `MultiLineString` vẫn có trong file trung gian nhưng bị loại tại bước này.
5. Gọi `df = lines_matching(df)` để bổ sung thuộc tính đường OSM.
6. Đổi `nb_voies` thành `raw_lanes`; đặt `raw_oneway=False` cho `Double sens`, các giá trị còn lại thành `True` theo code hiện tại.
7. Gọi [validate_dataset](../../../assets/validate_dataset.py): loại thiếu `AADT`, thiếu hình học và chỉ giữ `2 <= AADT <= 200000`.
8. Tạo thư mục `treated/` nếu cần và ghi kết quả cuối.

| Giai đoạn | Số bản ghi |
|---|---:|
| Raw tổng | 163.998 |
| Thuộc Marseille theo mã/tên | 34.406 |
| Sau khi loại `AADT == 800` | 10.432 |
| Sau khi chỉ giữ `LineString` | 10.397 |
| File cuối trong `treated/` | **10.393** |

Biểu đồ lưu lượng trong notebook đặt `vmax=2000`: các giá trị lớn hơn 2.000 dùng màu ở đầu thang, không bị sửa hoặc giới hạn trong file xuất.

## Ghép đường OpenStreetMap

[lines_matching](../../../assets/map_matching_OSM.py) tải mạng đường trong bounding box của dữ liệu, tìm ứng viên quanh tuyến và ghép đường. Hàm giữ hình học đoạn đường nguồn, bổ sung `osm_name`, `osm_type`, `osm_lanes`, `osm_oneway`, `osm_maxspeed`, `osmid`.

Mặc định, hàm bật cache tại `.osm_cache/lines`, thử tải tối đa 3 lần, chờ 15 rồi 30 giây giữa các lần lỗi và dừng ngay khi thành công. Đây là đường dẫn tương đối với thư mục chạy notebook. Khi có cache phù hợp, dữ liệu tải trước có thể được dùng lại; lần tải đầu vẫn cần kết nối Overpass.

File kết quả hiện có **853 dòng thiếu `osmid`**. Không ghép được OSM không tự động làm mất bản ghi nếu lưu lượng và hình học vẫn hợp lệ. Thuộc tính OSM phản ánh dữ liệu tải tại thời điểm chạy, không phải mạng đường lịch sử riêng cho năm 2020.

## Đầu ra

File cuối có các trường:

```text
AADT, TR_AADT, 2W_AADT, savg, geometry,
raw_oneway, raw_lanes,
osm_name, osm_type, osm_lanes, osm_oneway, osm_maxspeed, osmid
```

Lưu lượng tính theo lượt xe/ngày. Các trường mã địa phương, nguồn, ngày cập nhật và năm không được xuất riêng; năm nằm trong tên file. Bước kiểm tra chung dựa trên `AADT`, không kiểm tra độc lập toàn bộ chỉ tiêu xe hạng nặng, xe hai bánh và tốc độ.

## Chạy notebook

Mở notebook với thư mục làm việc là `datasets/France/Marseille`, giữ file raw tổng tại đúng đường dẫn và chạy từ trên xuống. Các cell bản đồ nền dùng Contextily/CARTO cần mạng riêng; nếu lỗi tải nền, có thể bỏ qua cell hiển thị để tiếp tục xử lý dữ liệu. Kết quả hoàn chỉnh được lưu trong `treated/`, còn bản lọc Marseille được lưu trong `raw/`.
