# Dữ liệu giao thông Valencia

**Nguồn:** [Valencia](https://dadesobertes.gva.es/va/dataset/intensidad-media-diaria-anual-imd-de-trafico-por-tramos-red-autonomica-de-carreteras-2009-2025). File và checksum nằm trong `raw/official_gva_sources.json`.

## 1. Trường đầu vào

`AforosYYYY`: `clau_tramo`, `carretera`, `imd`, `tipo_medida_trafico`, hình học; `ICV.Municipios`: `cod_ine_mun`, địa giới.

## 2. Quy trình xử lý

Theo [valencia.ipynb](valencia.ipynb):

Đọc lớp năm, giữ đoạn có hơn 1 m giao với địa giới INE 46250. IMD là AADT đã công bố, giữ nguyên giá trị và hình học đầy đủ; không suy AAWT. HMM hỗ trợ MultiLineString qua một đường thử, không thay hình học xuất.

Kiểm tra chỉ tiêu chính bằng `validate_dataset` dùng chung, khoảng 2–200.000 xe/ngày. Xuất `treated/annual.csv` và GeoJSON năm.

### Lưu ý

Nguồn GVA thay cho bản lưu GitHub paper theo lựa chọn của bạn. Đây là mạng đường vùng đi qua Valencia, không phải các điểm đô thị hoặc mã ATA của thành phố.
Giữ IMD ở AADT; chưa có AAWT. Các kiểu P/1a/2a/C/Est... phản ánh lịch đo hoặc ước tính khác nhau của cơ quan công bố.
Hình học có MultiLineString; HMM dùng thành phần liên thông dài nhất để lấy thuộc tính OSM, còn file xuất giữ đủ hình học nguồn. Một mã OSM không mô tả mọi nhánh của đoạn.
Các ODS đô thị và lớp vị trí bạn tải được giữ riêng, chưa trộn vào mạng GVA.

OSM hiện chờ snapshot mới; các trường OSM để trống và có trạng thái `pending_snapshot_unavailable`. Đổi `OFFLINE_OSM=False` trong notebook để thử tải khi máy chủ hoạt động.

## 3. Trường đầu ra

| Trường | Ý nghĩa |
|---|---|
| `AADT` | Chỉ tiêu chính, xe/ngày; xem cách tính và mạng đo ở trên |
| `station_id`, `year`, `direction` | Khóa nguồn, năm và hướng nếu được mô tả |
| `raw_name`, `geometry`, `location_method` | Tên, hình học và cách xác định vị trí |
| `osmid`, `osm_name`, `osm_type`, `osm_lanes`, `osm_maxspeed` | Thuộc tính OSM; hiện để thiếu |
| `source_url`, `quality_flags`, `osm_match_status` | Nguồn, giới hạn và trạng thái ghép |

Kết quả: 197 dòng, 2016–2025.

## 4. Một bản ghi mẫu

```json
{
  "station_id": "30010",
  "year": 2016,
  "AADT": 76460.0,
  "raw_name": "CV-30 | V-30 → CV-31",
  "osm_match_status": "pending_snapshot_unavailable"
}
```
