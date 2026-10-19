# Dữ liệu lớn lưu riêng trên Drive

Các mục dưới đây được giữ trên máy và bỏ qua bằng `.gitignore` để giảm dung lượng Git. Code, notebook và dữ liệu trong `treated/` vẫn được quản lý bằng Git.

Đường dẫn trong bảng tính từ thư mục gốc dự án. Dung lượng là dung lượng file chưa nén, tính bằng MiB (1 MiB = 1.048.576 byte).

| Dữ liệu cần tải lên Drive | Dung lượng gần đúng |
| --- | ---: |
| `datasets/France/Paris/raw/opendata_txt_2023/` (toàn bộ thư mục) | 7.183 MiB |
| `datasets/France/Marseille/raw/comptage-routier-base-routiere-metropole-2020.geojson` | 116,9 MiB |
| `datasets/France/Marseille/raw/marseille_samples.geojson` | 26,2 MiB |
| `datasets/France/Montpellier/raw/OSM_MMM_Filaire.csv` | 45,9 MiB |

Liên kết Drive: chưa có; bổ sung sau khi tải dữ liệu lên.

Sau khi clone dự án, tải các mục này từ Drive và đặt lại đúng đường dẫn trong bảng trước khi chạy các notebook tương ứng. Có thể nén thư mục Paris để tải lên thuận tiện hơn; cần giải nén về đúng đường dẫn trước khi chạy.

Thư mục `datasets/Austria/Vienna/osm_cache/` (khoảng 29,8 MiB) cũng được bỏ khỏi Git. Đây là cache tải OSM; chỉ cần lưu riêng nếu muốn tái sử dụng cache, nếu không chương trình sẽ cần tải lại dữ liệu OSM khi chạy. Các thư mục có tên `osm_cache/` được bỏ qua trong toàn bộ dự án.
