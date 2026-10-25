# File raw không có trên Git: Zurich

Các file dưới đây không đẩy lên GitHub vì mỗi file từ 100 MiB trở lên (giới hạn của GitHub).
Lấy từ Google Drive của nhóm: <LINK_DRIVE>.
Đặt file đúng đường dẫn trong cột "File" (tính từ thư mục `raw/` này), rồi kiểm tra SHA-256.

| File | Dung lượng (byte) | SHA-256 | Nguồn |
|---|---:|---|---|
| `traffic_hourly_2024.csv` | 490,228,121 | `73f6294251766954aebdd4f9faa84d2fe5e53b8fe66d7e6fc4fece0f7e2ee3d0` | https://data.stadt-zuerich.ch/dataset/sid_dav_verkehrszaehlung_miv_od2031/download/sid_dav_verkehrszaehlung_miv_OD2031_2024.csv |

Kiểm tra trên Windows: `certutil -hashfile <file> SHA256`; trên Linux/macOS: `sha256sum <file>`.
