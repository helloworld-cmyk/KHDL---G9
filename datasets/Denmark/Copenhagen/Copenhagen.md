# Dữ liệu giao thông Copenhagen

**Nguồn dữ liệu gốc:**

- [Open Data DK — Trafiktal](https://www.opendata.dk/city-of-copenhagen/trafiktal)

## 1. Trường đầu vào

- [trafiktal.geojson](raw/trafiktal.geojson)

| Trường | Ý nghĩa |
|---|---|
| `t_nr`, `ogc_fid` | Mã đếm và mã bản ghi |
| `vejnavn`, `beskrivelse`, `husnummer` | Tên đường, mô tả vị trí, số nhà |
| `type`, `taelling_type` | Mã và mô tả loại đếm |
| `aar`, `taelle_dato`, `link` | Năm, ngày đếm, liên kết báo cáo |
| `ktj_7_19`, `aadt_koretojer`, `hvdt_koretojer` | Số xe cơ giới 7–19 giờ, lưu lượng trung bình ngày năm và ngày làm việc |
| `tung_pct`, `tung_pct_real`, `lastbiler_7_19`, `lastbiler_pct`, `andre_busser_7_19` | Tỷ lệ xe hạng nặng, số/tỷ lệ xe tải và số xe buýt khác |
| `cykler_7_19`, `aadt_cykler`, `hvdt_cykler`, `ladcykler_pct`, `ladcykler_pct_real` | Lưu lượng xe đạp và tỷ lệ xe đạp chở hàng |
| `fod_7_19`, `fod_7_21`, `fod_7_24`, `aadt_fod_*`, `hvdt_fod_*`, `aadt_fod_label` | Lưu lượng người đi bộ theo khung giờ và nhãn chỉ số |
| `elloebehjul_7_19`, `elloebehjul_pct` | Số lượng và tỷ lệ scooter điện |
| `geometry` | Vị trí điểm đếm |

## 2. Quy trình xử lý

Theo [copenhagen.ipynb](copenhagen.ipynb):

1. **Đọc và chọn chỉ số.** Đọc `trafiktal.geojson`; chọn `aadt_koretojer` cho lưu lượng xe cơ giới và `tung_pct_real` cho tỷ lệ xe hạng nặng. Các chỉ số xe đạp, người đi bộ, scooter và HVDT không tham gia đầu ra.

2. **Chuẩn hóa cột.** Đổi `vejnavn` → `raw_name`, `beskrivelse` → `Description`, `aadt_koretojer` → `AADT`, `tung_pct_real` → `TR_pct_AADT`, `aar` → `Year`. Chỉ giữ các cột này và `geometry`; không giữ mã đếm.

3. **Bỏ dữ liệu thiếu.** Loại dòng thiếu `AADT` hoặc hình học trước khi ghép OSM. Không bắt buộc có tỷ lệ xe hạng nặng và không thay giá trị thiếu bằng 0.

4. **Ghép vị trí với OSM.** Gọi `points_matching` trên toàn bộ bảng đã lọc, không tạo bảng đại diện riêng theo mã trạm. Hàm tìm quanh điểm từ 3 m, tăng mỗi lần 3 m đến lần tìm 18 m; ưu tiên loại đường rồi khoảng cách trong nhóm ứng viên đầu tiên có kết quả.

5. **Kiểm tra lưu lượng.** Bỏ `AADT == 0`, sau đó gọi `validate_dataset` để bỏ thiếu hình học/lưu lượng và giữ `2 <= AADT <= 200000`. Dòng thiếu thuộc tính OSM vẫn có thể được giữ.

6. **Chia năm và xuất.** Duyệt các giá trị `Year >= 2015` có trong bảng; bỏ `Year`, `Description` trước khi lưu `treated/Copenhagen_AADT_YYYY.geojson` với `index=False`. Không cộng hoặc lấy trung bình các bản ghi cùng vị trí/năm.

## 3. Trường đầu ra

| Trường | Ý nghĩa / đơn vị |
|---|---|
| `raw_name` | Tên đường/vị trí từ nguồn |
| `AADT` | Lưu lượng trung bình ngày năm, lượt xe/ngày |
| `TR_pct_AADT` | Tỷ lệ xe hạng nặng trong AADT, % |
| `osm_name` | Tên đường OSM |
| `osm_type` | Loại đường theo thẻ highway |
| `osm_lanes` | Số làn từ OSM |
| `osm_oneway` | Thuộc tính đường một chiều từ OSM |
| `osm_distance` | Khoảng cách đến đường ghép, m, xấp xỉ |
| `osm_maxspeed` | Giới hạn tốc độ từ OSM, km/h |
| `osmid` | Mã đường OSM được ghép |
| `geometry` | Hình học điểm/đoạn đường, nằm ngoài properties |

`TR_pct_AADT` dùng tỷ lệ dạng số của nguồn, đơn vị %, không phải lưu lượng xe hạng nặng.

## 4. Một bản ghi mẫu

[Copenhagen_AADT_2024.geojson](treated/Copenhagen_AADT_2024.geojson):

```json
{
  "type": "Feature",
  "properties": {
    "raw_name": "Jagtvej",
    "AADT": 16500.0,
    "TR_pct_AADT": 2.5,
    "osm_name": "Jagtvej",
    "osm_type": "tertiary",
    "osm_lanes": 2.0,
    "osm_oneway": null,
    "osm_distance": 1.0031016688794736,
    "osm_maxspeed": 50.0,
    "osmid": 24815314.0
  },
  "geometry": {
    "type": "Point",
    "coordinates": [
      12.55326425,
      55.69824952
    ]
  }
}
```
