# D1 · Dân số và điểm dịch vụ quanh trạm

## Tải nguồn và dựng bảng trạm (MI-2.2, MI-3.1)

Chạy từ gốc repo bằng Python 3.11 với môi trường GIS trong `requirements-lock.txt`.
Tải nguồn một lần. Khi nhận gói dữ liệu D1 trên Drive, giải nén các thư mục
`ghsl/`, `osm_poi/` và `MANIFEST.json` vào `data/external/`.
Nếu `data/external/MANIFEST.json` đã ghi các nguồn của nhóm khác, gộp danh sách
`sources` theo `id` để giữ metadata đang dùng chung.

```powershell
python -m assets.context_features download --external data/external
python -m assets.context_features build --input harmonized_traffic_data/traffic_clean.parquet --external data/external --output outputs/context
```

Lệnh `download` mặc định tìm `traffic_clean.parquet` của repo. Có thể chỉ định
`--input` khi chuẩn bị dữ liệu cho bộ tọa độ khác. GHSL được đọc theo cửa sổ
cần dùng từ COG JRC và cắt theo bao lồi các vị trí trạm cộng 2 km. Lệnh
`download` mặc định lấy POI qua SliceOSM. Dịch vụ trả PBF theo vùng yêu cầu,
sau đó module lọc và cắt cục bộ. Các lần tải lại kiểm SHA-256 và dùng lại
các bản cắt đủ độ phủ từ cùng nguồn. Có thể chỉ định `--osm-provider overpass`
khi cần lấy POI từ Overpass.
[SliceOSM](https://github.com/SliceOSM/sliceosm-api) · [Giấy phép ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)

Giữ gói nguồn đã cắt trên Drive để chạy lại đúng ảnh chụp OSM. URL của tác vụ
SliceOSM chỉ phục vụ bản trích xuất tạm thời. Gói bàn giao chứa Parquet POI
theo thành phố và GeoTIFF GHSL chuẩn bị sẵn, cùng metadata và SHA-256.

Lệnh `build` đọc dữ liệu cục bộ, kiểm SHA-256 và tạo một dòng mỗi cặp
`(city, location_id)`. Nếu một mã có nhiều vị trí, lấy vị trí hợp lệ ở năm mới
nhất và chọn theo thứ tự kinh độ, vĩ độ khi trùng năm. Tọa độ lưu theo
EPSG:4326. Khoảng cách dùng để đếm trong các vòng tính ở EPSG:3035.

| Cột | Đơn vị và cách tính |
|---|---|
| `lon`, `lat` | Kinh độ, vĩ độ theo độ |
| `pop_500m`, `pop_1km` | Số người ước tính trong bán kính 500 m và 1 km, cộng dân số của các ô GHSL có tâm nằm trong vòng |
| `pop_density_1km` | Người/km², bằng `pop_1km` chia diện tích hình tròn 1 km (π km²) |
| `poi_500m` | Số đối tượng OSM mang `amenity`, `shop` hoặc `office` trong 500 m. Mỗi cặp loại đối tượng và mã OSM chỉ đếm một lần |
| `dist_center_km` | Khoảng cách Haversine đến tọa độ trong `assets/cities_metadata.csv`, theo km |
| `pop_year` | Năm dân số GHSL, cố định 2020 |
| `data_version` | 12 ký tự đầu SHA-256 của `--input` |

Vòng thiếu độ phủ hoặc có tâm ô GHSL `NoData` cho giá trị trống tại bán kính
tương ứng. Số 0 thể hiện vùng hợp lệ có tổng dân số bằng 0 hoặc không tìm
thấy POI. `sources.json` lưu nguồn, phiên bản, ngày tải, giấy phép, SHA-256
và thống kê độ phủ theo thành phố. Khi thiếu hẳn file nguồn, lệnh trả mã 10
và báo nguồn cần bổ sung.

```powershell
python -m unittest discover -s assets/tests -p test_context_features.py -v
```

## D1 tại trung điểm cạnh N0 (MI-2.4)

Lấy `vienna_edges.parquet`, `zurich_edges.parquet`, `hamburg_edges.parquet` và
`oslo_edges.parquet` từ bàn giao N0 của Khanh vào `data/network/`.
[Bộ N0 trên Drive nhóm](https://drive.google.com/drive/folders/14PX9yRZJiYguxBguNuKtpHXSVzf4yZHl)

```powershell
python -m assets.context_features download-edges --network data/network --external data/external
python -m assets.context_features build-edges --input harmonized_traffic_data/traffic_clean.parquet --network data/network --external data/external --output outputs/context
```

Lệnh `download-edges` chuẩn bị GHSL 2020 và POI SliceOSM cho bao lồi các
trung điểm cạnh cộng 1.100 m, đủ cho vòng tính lớn nhất 1 km. Bản cắt và
manifest nằm trong `data/external/edge_context/`, tách khỏi bộ nguồn quanh
trạm. Dùng manifest và các bản cắt đã bàn giao để tái lập đúng ảnh chụp OSM.

Lệnh `build-edges` chạy offline. Mỗi cạnh được lấy điểm ở nửa chiều dài hình
học trong EPSG:3035 và chuyển về `lon`, `lat` theo EPSG:4326. Mỗi thành phố
có một file `outputs/context/edge_context/<city>.parquet`, ghép với N0 bằng
`city`, `edge_id`. Các trường dân số, mật độ, POI, khoảng cách tới tâm thành
phố và `data_version` dùng cùng quy ước trong bảng cột ở trên. `sources.json`
trong thư mục kết quả ghi phiên bản nguồn, SHA-256 của N0 và của từng đầu ra,
cùng số cạnh thiếu dữ liệu theo thành phố. Vòng thiếu độ phủ hoặc có ô GHSL
NoData được để trống tại bán kính tương ứng.

### Kết quả MI-2.4 ngày 24/11/2026

Kết quả dùng N0 ngày 23/11/2026, GHSL 2020 và ảnh chụp SliceOSM
`2026-11-24T10:34:51Z` cho cả bốn thành phố. `data_version` là `6c4f0875dc6d`.

| Thành phố | Số cạnh N0 và số dòng đầu ra | Thiếu dân số 500 m | Thiếu dân số 1 km | Thiếu POI 500 m |
|---|---:|---:|---:|---:|
| Vienna | 51.161 | 0 | 0 | 0 |
| Zurich | 24.558 | 0 | 0 | 0 |
| Hamburg | 76.572 | 0 | 0 | 0 |
| Oslo | 104.389 | 0 | 0 | 0 |
| **Tổng** | **256.680** | **0** | **0** | **0** |

So khớp toàn bộ `edge_id` với từng bảng N0 và kiểm phép tính trực tiếp cho
một cạnh mẫu ở mỗi thành phố. Gói bàn giao `edge_context_6c4f0875dc6d.zip`
chứa bốn bảng kết quả, `sources.json` và bản cắt nguồn kèm manifest. Giải
nén ở gốc repo để giữ đúng đường dẫn. Bốn bảng N0 dùng bản trên Drive nhóm.
Các file Parquet bàn giao qua Drive theo kế hoạch.
[Gói bàn giao MI-2.4 trên Drive](https://drive.google.com/file/d/1j0lDfz0ldAVhJ8gePZGR2MQuWjP9rYYi/view)

## Kết quả MI-3.1 trên bộ dữ liệu đã chốt

`station_context.parquet` có **48.565 dòng của 35 thành phố**, phiên bản
`6c4f0875dc6d`. Bản nguồn gồm 35 GeoTIFF GHSL và 35 bảng POI từ SliceOSM,
gồm cả London. Các bản cắt được tải ngày 23/11/2026. Phiên bản của từng ảnh
chụp OSM nằm trong `sources.json`. Gói Drive dùng hậu tố `_sliceosm`.
London có 248.516 đối tượng POI trong vùng cắt và đủ kết quả cho 2.884 trạm.
Trung vị là 136 đối tượng trong bán kính 500 m. Mục MI-1.1 bên dưới ghi số liệu
đã đo trong lần khảo sát ban đầu bằng bản BBBike.

| Kiểm tra độ phủ | Số trạm thiếu |
|---|---:|
| GHSL tại tâm trạm | 0 |
| Dân số trong 500 m | 3 |
| Dân số và mật độ trong 1 km | 14 |
| POI trong 500 m | 0 |

Ba trạm thiếu ở 500 m thuộc nhóm 14 trạm thiếu ở 1 km. Các trường hợp này
nằm ở London và Helsinki. `danh_gia.csv` ghi số đếm độ phủ theo từng thành
phố và toàn bộ dữ liệu. Có 669 trạm có vòng POI hợp lệ nhưng đếm được 0 đối
tượng. Phép đếm trực tiếp trên một trạm mỗi thành phố khớp với chỉ mục không
gian. Giải nén gói nguồn vào thư mục sạch rồi chạy offline cho hai file đầu
ra trùng SHA-256 với bản bàn giao.

## Bàn giao D1

| Nơi bàn giao | Tệp |
|---|---|
| GitHub | `assets/context_features.py`, `assets/_context_osm.py`, `assets/tests/test_context_features.py`, `outputs/context/README.md`, `outputs/context/sources.json`, `outputs/context/danh_gia.csv` |
| [Drive nhóm](https://drive.google.com/drive/folders/1O-kJbHwb_Pg9CCYvSur0yg6hJ323stmU?usp=sharing) | `d1_external_6c4f0875dc6d_sliceosm.zip` và `station_context.parquet` |

Gói `_sliceosm.zip` là bộ nguồn chuẩn của MI-3.1. Trong gói có `ghsl/`,
`osm_poi/` và `MANIFEST.json`. Giải nén vào `data/external/` rồi chạy lệnh
`build` ở trên để tái tạo bảng trạm. `data_version` nhận diện phiên bản
`traffic_clean.parquet`. Trường `version` của từng nguồn POI trong `sources.json`
ghi mốc ảnh chụp OSM, từ 13:16:21 đến 14:26:27 ngày 23/11/2026 theo giờ Việt Nam.

Dùng các giá trị SHA-256 sau để đối chiếu file sau khi đưa lên Drive.

```text
d1_external_6c4f0875dc6d_sliceosm.zip  17b51b1fcac99e051d23f4827c98e52375ea0e0544701a14c38e5a625920fca6
station_context.parquet              bbe7e0bfb6fb5605107b25067133a2beddfa2a1900c40a4b4239e560d44a3313
```

Gửi Khanh link PR và link Drive để duyệt việc dùng SliceOSM cho D1 tại G1.
Gửi cùng link cho Mai và Thái để dùng bảng trạm cho bước đánh giá.

| Quyết định tích hợp | Mã trong `danh_gia.csv` | Lý do |
|---|---|---|
| `tich_hop_station_package` | `hoan_tich_hop` | Gói quanh trạm đạt G2 với HistGradientBoosting. Hoãn tích hợp trước 30/11/2026 vì pipeline chưa dựng `edge_context` từ GHSL và SliceOSM cho mọi cạnh N0 khi chạy F1. |

## Khảo sát London (MI-1.1)

Khảo sát ngày 23/11/2026 trên `traffic_clean.parquet`, phiên bản
`6c4f0875dc6d`. Phạm vi gồm 35 thành phố và 48.565 cặp `(city, location_id)`.
Kết quả dùng để chốt phạm vi D1 tại H3 ngày 25/11.

## Kết quả đo

| Chỉ tiêu | Kết quả | Phạm vi |
|---|---|---|
| Dung lượng GHSL sau cắt | **6.096.587 byte (5,81 MiB)** | 35 GeoTIFF nén DEFLATE, mỗi thành phố một file. Vùng trạm giao 8 tile trong lưới JRC. Riêng London là 776.019 byte (0,74 MiB). |
| Thời gian tính dân số và POI London | **3,36 giây** | Trung vị 3 lần chạy offline trên 2.884 trạm. Trung vị riêng là 1,59 giây cho dân số trong 500 m và 1 km, 1,77 giây cho POI trong 500 m. Phép đo gồm đọc các file đã chuẩn bị, tạo chỉ mục và tính trên Python 3.11.9. |
| Tâm trạm nằm ngoài vùng GHSL hợp lệ | **0/48.565 (0,00%)** | Mỗi mã trạm dùng vị trí hợp lệ của năm mới nhất. Kiểm tra chéo trên 56.199 tổ hợp mã và tọa độ phân biệt cũng không gặp tâm ngoài vùng hoặc `NoData`. |

Ở London, **2/2.884** trạm có vòng 500 m chạm ô `NoData` và **11/2.884**
trạm có vòng 1 km chạm ô `NoData`. Phép tính thử để trống tổng dân số tại
bán kính bị thiếu. Tâm trạm hợp lệ và vòng khảo sát phủ đủ là hai phép kiểm
riêng. Ví dụ trạm `7969` cho khoảng 173,21 người trong 500 m và 1.437,60 người
trong 1 km. Tổng theo chỉ mục không gian khớp phép cộng trực tiếp trên trạm mẫu.

Phần POI đếm trên **2.884/2.884** trạm. Trung vị là **136 đối tượng/trạm**
trong vòng 500 m. Có **6 trạm** không có đối tượng phù hợp trong bản chụp.
Phép đếm theo chỉ mục khớp phép đếm trực tiếp trên trạm mẫu.

## Nguồn và cách đo

- **GHSL GHS-POP R2023A, năm 2020, 100 m, ESRI:54009, CC BY 4.0.** Dựng
  bao lồi từ mọi vị trí trạm phân biệt theo thành phố trong EPSG:3035 và mở
  rộng 2 km. Chuyển vùng về CRS gốc để đọc các cửa sổ cần thiết từ GeoTIFF của
  JRC qua HTTP Range. Giữ lưới gốc, `NoData = -200` và các ô 0 người hợp lệ.
  Cộng kích thước thực tế của 35 file sau cắt. Lần đọc và cắt qua mạng mất
  69,88 giây trên máy khảo sát. Khi đo độ phủ theo mã trạm, nếu có nhiều vị
  trí cùng năm mới nhất thì chọn vị trí theo thứ tự kinh độ, vĩ độ để tái lập.
  [Đặc tả GHSL](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php) · [Bản COG do JRC cung cấp](https://registry.opendata.aws/ghs-pop/)
- **Eurostat Census Grid 2021, 1 km, EPSG:3035.** Đối chiếu trên 28 ô 1 km
  nằm trọn trong vùng cắt Milan và có giá trị hợp lệ ở cả hai nguồn. Cộng tâm
  các ô GHSL 100 m vào ô Eurostat tương ứng. Tổng GHSL 2020 khoảng **348.767**
  người, Eurostat 2021 **359.960** người, chênh **−3,11%** so với Eurostat.
  Đây là phép đối chiếu trên một phần của Milan. Hai nguồn khác năm, độ phân
  giải và phương pháp tạo lưới. [Metadata Eurostat](https://ec.europa.eu/eurostat/web/gisco/geodata/population-distribution/population-grids) · [Tile đối chiếu](https://ec.europa.eu/eurostat/cache/GISCO/tiled-grids/census/2021/v1/total/1000/8/4.parquet)
- **Điểm dịch vụ OpenStreetMap, ODbL 1.0.** Khi truy vấn Overpass không tải
  được toàn vùng, dùng bản London của BBBike, tải ngày **23/11/2026** và kiểm
  checksum theo nhà cung cấp. Bản PBF đầu vào có 201.531.314 byte (192,20 MiB),
  với `Last-Modified` là `2026-11-21 17:02:09 UTC`. Khung trích xuất cắt mất
  khoảng 7,05 km² ở rìa vùng bao lồi mở rộng 2 km. Kiểm tra hình học xác nhận
  còn đủ toàn bộ vòng **500 m của 3.075/3.075 vị trí trạm**. Tâm trạm gần mép
  bản trích xuất nhất vẫn cách khoảng 1.404 m.
  [Bản London BBBike](https://download.bbbike.org/osm/bbbike/London/) · [Ranh giới](https://download.bbbike.org/osm/bbbike/London/London.poly) · [Giấy phép OSM](https://www.openstreetmap.org/copyright)
- **Lọc POI London.** Dùng Pyogrio/GDAL đọc PBF trên máy. Giữ các đối tượng
  có `amenity`, `shop` hoặc `office`, lấy tâm hộp bao làm điểm đại diện cho
  way và relation, rồi bỏ trùng theo `(osm_type, osm_id)` và cắt theo vùng
  khảo sát. Bảng sau lọc có **248.411 đối tượng** gồm 148.934 node, 98.971 way
  và 506 relation. Đây là số đối tượng OSM, một địa điểm có thể được mô tả bởi
  nhiều đối tượng. Tải PBF mất 226,39 giây. Lọc và tạo bảng Parquet **5,87 MiB**
  mất 189,78 giây một lần. Hai bước này đứng ngoài phép đo offline 3,36 giây.
  Nguồn và SHA-256 được lưu cục bộ trong `data/external/MANIFEST.json`.

Phép đo M0 cho thấy có thể xử lý dân số cho 35 thành phố và tính POI offline
cho London. Cổng G1 do lead xác nhận tại H3.
