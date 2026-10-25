# File raw không có trên Git: Marseille

Các file dưới đây không đẩy lên GitHub vì mỗi file từ 100 MiB trở lên (giới hạn của GitHub).
Lấy từ Google Drive của nhóm: <LINK_DRIVE>.
Đặt file đúng đường dẫn trong cột "File" (tính từ thư mục `raw/` này), rồi kiểm tra SHA-256.

| File | Dung lượng (byte) | SHA-256 | Nguồn |
|---|---:|---|---|
| `comptage-routier-base-routiere-metropole-2020.geojson` | 122,534,231 | `4aec50d93809844c311c6983386a22d0473cb52b1a4cd7d2f9dd1421a49936ca` | https://data.ampmetropole.fr/explore/dataset/comptage-routier-base-routiere-metropole-2020/information/ |

Ghi chú:
- `comptage-routier-base-routiere-metropole-2020.geojson`: SHA-256 tính ngày 24/10/2026 (file chưa có metadata).

Kiểm tra trên Windows: `certutil -hashfile <file> SHA256`; trên Linux/macOS: `sha256sum <file>`.
