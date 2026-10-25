# File raw không có trên Git: Luxembourg

Các file dưới đây không đẩy lên GitHub vì mỗi file từ 100 MiB trở lên (giới hạn của GitHub).
Lấy từ Google Drive của nhóm: <LINK_DRIVE>.
Đặt file đúng đường dẫn trong cột "File" (tính từ thư mục `raw/` này), rồi kiểm tra SHA-256.

| File | Dung lượng (byte) | SHA-256 | Nguồn |
|---|---:|---|---|
| `donneestrafic-2023.xlsx` | 152,622,432 | `6427e8fd630aa3247ac4de0ebd446108f16c96e4ea03c4fa5d29ba1ab87e1a3d` | https://download.data.public.lu/resources/pch-comptage-trafic/20240821-100613/donneestrafic-2023.xlsx |
| `donneestrafic-2024.xlsx` | 158,673,802 | `c9ca0e629d061f9a7d9cda284d54233cbe53b42d199a514bf8b60260bd8f8025` | https://download.data.public.lu/resources/pch-comptage-trafic/20251217-104253/donneestrafic-2024.xlsx |
| `donneestrafic-2025.xlsx` | 150,902,823 | `65c6b061803a8f7c847e03a0f8471549927ef152ab7e0e2216ac4331732cb8d8` | https://download.data.public.lu/resources/pch-comptage-trafic/20260427-044456/donneestrafic-2025.xlsx |

Kiểm tra trên Windows: `certutil -hashfile <file> SHA256`; trên Linux/macOS: `sha256sum <file>`.
