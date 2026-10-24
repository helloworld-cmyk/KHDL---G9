# Dữ liệu giao thông Barcelona

**Nguồn:** [Barcelona](https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id=aforaments-detall). File và checksum nằm trong `raw/official_aforaments.json`.

## 1. Trường đầu vào

`Any`, `Id_aforament`, `Mes`, `Codi_tipus_dia`, `Valor_IMD`; thiết bị cùng năm có kinh/vĩ độ, làn và công nghệ đo.

## 2. Quy trình xử lý

Theo [barcelona.ipynb](barcelona.ipynb):

Nối số liệu với thiết bị cùng năm; loại xe đạp, kiểm tra tọa độ. Chỉ dùng tháng đủ nhóm thứ Hai, thứ Ba–Năm và thứ Sáu. Gọi `weighted_avg` dùng chung với trọng số số ngày làm việc không phải ngày lễ. Không tạo chuỗi quan sát ngày giả.

Kiểm tra chỉ tiêu chính bằng `validate_dataset` dùng chung, khoảng 2–200.000 xe/ngày. Xuất `treated/annual.csv` và GeoJSON năm.

### Lưu ý

Raw và tọa độ lấy trực tiếp từ cổng Barcelona. Mạng thiết bị khác 9 tuyến trong paper; không dùng bảng hoặc hình học tự dựng của tác giả.
AAWT được tính từ ba nhóm ngày, với trọng số lịch 2021–2025. Lịch gồm các ngày lễ có tính chất recuperable; chưa biết lịch làm bù riêng của từng đơn vị.
Tháng thiếu nhóm ngày bị bỏ; năm thiếu tháng có cờ độ phủ. Độ phủ lịch không được coi là số ngày thiết bị thực đo.

OSM hiện chờ snapshot mới; các trường OSM để trống và có trạng thái `pending_snapshot_unavailable`. Đổi `OFFLINE_OSM=False` trong notebook để thử tải khi máy chủ hoạt động.

## 3. Trường đầu ra

| Trường | Ý nghĩa |
|---|---|
| `AAWT` | Chỉ tiêu chính, xe/ngày; xem cách tính và mạng đo ở trên |
| `station_id`, `year`, `direction` | Khóa nguồn, năm và hướng nếu được mô tả |
| `raw_name`, `geometry`, `location_method` | Tên, hình học và cách xác định vị trí |
| `osmid`, `osm_name`, `osm_type`, `osm_lanes`, `osm_maxspeed` | Thuộc tính OSM; hiện để thiếu |
| `source_url`, `quality_flags`, `osm_match_status` | Nguồn, giới hạn và trạng thái ghép |

Kết quả: 2,322 dòng, 2021–2025.

## 4. Một bản ghi mẫu

```json
{
  "station_id": "10-SMD-1",
  "year": 2021,
  "AAWT": 72111.768,
  "raw_name": "RONDA DE DALT - MONTBAU (Llobregat)",
  "osm_match_status": "pending_snapshot_unavailable"
}
```
