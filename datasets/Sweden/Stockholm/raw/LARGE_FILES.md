# File raw không có trên Git: Stockholm

Các file dưới đây không đẩy lên GitHub vì mỗi file từ 100 MiB trở lên (giới hạn của GitHub).
Lấy từ Google Drive của nhóm: <LINK_DRIVE>.
Đặt file đúng đường dẫn trong cột "File" (tính từ thư mục `raw/` này), rồi kiểm tra SHA-256.

| File | Dung lượng (byte) | SHA-256 | Nguồn |
|---|---:|---|---|
| `annual_traffic.geojson` | 340,695,640 | `ff7534ca014f7891a89688ba366b88e96c366daafa252d55f2da835c5bfb43a5` | https://openstreetgs.stockholm.se/Home/Data/ |

Kiểm tra trên Windows: `certutil -hashfile <file> SHA256`; trên Linux/macOS: `sha256sum <file>`.
