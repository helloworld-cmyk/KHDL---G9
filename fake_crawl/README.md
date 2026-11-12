# Fake Crawl — mô phỏng thu thập dữ liệu giao thông

Tool phục vụ phần thu thập của KHDL nhóm 9. **Nguồn HTTP là web mô phỏng từ dữ liệu đã có trong repository**, không phải website chính quyền và không phải bằng chứng crawl website gốc. Không chỉnh sửa `datasets/` hoặc notebook của các thành viên.

## Chạy nhanh

Chạy từ **thư mục gốc repository** (`khdl_n9`), dùng Python 3.11 trở lên. Chỉ sử dụng thư viện chuẩn Python, không cần `pip install`, không phụ thuộc môi trường GIS. Hoạt động trên Windows, macOS và Linux.

```powershell
python -m fake_crawl demo
```

Demo tự bật server tạm trên cổng trống, lấy **12 feature thật đầu tiên** của một file Vienna đã xử lý và một file gốc không quá 10 MiB, rồi:

1. Tải file gốc qua HTTP và đối chiếu SHA-256.
2. Crawl 3 bản ghi rồi dừng có chủ đích để tạo checkpoint.
3. Chạy tiếp để lấy phần còn lại.
4. Chạy lại lần nữa để xác nhận không tải lại trang chi tiết đã thành công.

Chế độ lỗi bật sẵn: lần đầu mỗi tài nguyên trả `429`, lần thứ hai trả `503`, sau đó thành công. Danh sách có liên kết lặp. Nội dung bản ghi không bị sửa. Sau demo, server tự tắt.

Kết quả trong `fake_crawl/output/demo/`; đọc `demo_report.json` và `demo_provenance.json`. Đây là **mẫu demo**, không phải toàn bộ Vienna. Có thể thay bằng `--city Hamburg --sample 20 --output fake_crawl/output/demo_hamburg`. Cần thành phố có file `treated/*.geojson`.

## Web nguồn và crawler độc lập

Terminal thứ nhất:

```powershell
python -m fake_crawl serve
```

Mở **http://127.0.0.1:8765** để xem thống kê, danh mục theo thành phố, file tải xuống, danh sách phân trang và trang chi tiết. Server đọc từ `datasets/` trên máy chạy server; crawler chỉ dùng HTTP, không có tham số đường dẫn dataset.

Terminal thứ hai — lấy dữ liệu gốc Vienna:

```powershell
python -m fake_crawl download --city Vienna
```

Crawl bản ghi từ GeoJSON Vienna đã xử lý:

```powershell
python -m fake_crawl crawl --city Vienna
```

Có thể dùng tên đầy đủ: `--city "Austria/Vienna"`. Bỏ `--city` để chọn toàn bộ thành phố có dữ liệu phù hợp. **Kho hiện có khoảng 9,2 GB dữ liệu**; cân nhắc dung lượng trước khi tải toàn bộ raw. Các thư mục thành phố chưa có file phù hợp không xuất hiện trên web. Tool cũng phát hiện các file `raw_*.zip` đặt trực tiếp trong thư mục thành phố.

Giới hạn một đợt chạy:

```powershell
python -m fake_crawl download --city Vienna --max-files 1 --max-file-mb 10
python -m fake_crawl crawl --city Vienna --max-records 20
```

`--max-records` giới hạn số bản ghi **mới**, không giới hạn bản ghi đã có. Sau đó chạy lại cùng lệnh và bỏ giới hạn để hoàn tất. Một lượt crawl thiếu bản ghi chủ đích vẫn có `passed=false` và exit code 1, tránh báo thành công toàn bộ khi mới lấy mẫu. Giới hạn download được ghi trong `excluded` và `complete_scope=false`.

Bật lỗi và phản hồi chậm (dừng server cũ bằng Ctrl+C trước):

```powershell
python -m fake_crawl serve --chaos --delay 0.05 --page-size 10
python -m fake_crawl --verbose crawl --city Vienna --timeout 30 --retries 4 --delay 0.05
```

Thay cổng, nguồn và thư mục đầu ra:

```powershell
python -m fake_crawl serve --port 9000 --datasets datasets
python -m fake_crawl download --base-url http://127.0.0.1:9000 --city Vienna --output fake_crawl/output/run_02/files
python -m fake_crawl crawl --base-url http://127.0.0.1:9000 --city Vienna --output fake_crawl/output/run_02/records
```

Tool mặc định chạy tuần tự, có khoảng nghỉ. Với web nguồn do mình kiểm soát, không cần Selenium, proxy hay cơ chế chống bot. Server mặc định chỉ nghe loopback. Muốn dùng hai máy trong mạng nội bộ, có thể cấu hình `--host 0.0.0.0` và crawler dùng IP máy server; server demo không có xác thực, không triển khai trực tiếp như dịch vụ public.

## Hai luồng khác nhau

```mermaid
flowchart LR
    R[File raw có sẵn] --> S[Web nguồn mô phỏng]
    T[GeoJSON treated có sẵn] --> S
    S -->|HTTP file + Range| D[Downloader]
    D --> H[Kiểm tra bytes và SHA-256]
    H --> O[downloads / đường dẫn nguồn]
    S -->|HTML phân trang + trang chi tiết| C[Crawler]
    C --> Q[HTML thô + checkpoint SQLite]
    Q --> N[Chuẩn hóa bảo thủ]
    N --> E[GeoJSON + CSV + báo cáo]
```

**Luồng file gốc:** hỗ trợ mọi định dạng vì truyền nguyên bytes: CSV, JSON, Excel, ZIP, shapefile và các file phụ. Giữ nguyên cây đường dẫn, không giải nén hoặc ghi đè dữ liệu nhóm. `--kind treated` cũng cho tải GeoJSON nguyên vẹn nếu cần. File riêng lẻ được tải tiếp từ `.part`; phiên bản nguồn được xác định bằng checksum để tránh nối vào file đã thay đổi. File chỉ được đổi từ `.part` sang tên chính sau khi đúng kích thước và SHA-256. File đã tải sẽ được kiểm tra lại, file hỏng được tải lại.

**Luồng bản ghi:** sử dụng dữ liệu `treated`, không tự nhận là raw. Crawler đọc liên kết từ HTML, theo `rel="next"`, rồi phân tích dữ liệu có cấu trúc trong trang chi tiết. Trang chi tiết hiển thị dữ liệu cho người xem và có khối JSON trong HTML để giữ nguyên cấu trúc GeoJSON. Các API chỉ cung cấp danh mục và checksum đối soát; crawler không tải payload quan sát từ API.

## Phần nâng cao đã triển khai

| Khả năng | Cách hoạt động |
| --- | --- |
| Retry | 408/429/500/502/503/504 và lỗi truyền tải; exponential backoff, jitter, `Retry-After`, giới hạn số lần |
| Resume file | HTTP Range/206, metadata `.part.json`, kiểm tra Content-Range, byte count và SHA-256 |
| Resume crawl | SQLite commit sau từng bản ghi; chạy lại cùng nguồn/đầu ra sẽ bỏ qua bản ghi thành công |
| Nguồn thay đổi | Checksum tập feature thay đổi thì vô hiệu checkpoint nguồn đó và thu thập lại |
| Loại trùng | Chỉ bỏ liên kết trùng theo nguồn + index; giữ các quan sát khác index dù nội dung giống nhau |
| Truy vết | URL, thời gian UTC, status, số lần thử trong `requests.jsonl`; HTML thô và fingerprint trong SQLite |
| Đối soát | So sánh số lượng **và checksum toàn bộ nội dung theo thứ tự**, tách khỏi chất lượng dữ liệu |
| Chất lượng | Chuyển trường lưu lượng/tốc độ/phần trăm dạng số; kiểm tra giá trị không âm, tỷ lệ 0–100, tọa độ WGS84 Point/LineString |
| Giữ ý nghĩa dữ liệu | Giữ ID `001`, giá trị thiếu, hình học và thuộc tính bổ sung; không suy AADT từ AAWT, không điền 0 |
| Bảo vệ phạm vi | Chặn đường dẫn vượt output root; chặn liên kết crawl ngoài origin nguồn |

Chuẩn hóa chỉ chuyển chuỗi số rõ ràng như `"123.5"`; không tự đoán dấu phân cách hàng nghìn hoặc số theo locale. Bản ghi lỗi chất lượng vẫn được xuất và liệt kê trong report để không mất quan sát. Không tự tạo cột OSM, ghép đường hoặc tính lại AADT/AAWT: đó là phần xử lý dữ liệu của nhóm. Kiểm tra hình học ở đây là cấu trúc/tọa độ, không thay thế kiểm định topology GIS.

`crawl_report.json` có hai kết luận độc lập: `passed` cho tính đầy đủ/chính xác thu thập; `quality_passed` cho kiểm tra chất lượng. Dữ liệu nguồn có vấn đề có thể được crawl chính xác. Exit code dựa trên thu thập, không dựa trên `quality_passed`.

## Đầu ra

```text
output/
  download/
    manifest.json             # Danh mục HTTP đã nhận
    download_report.json      # SHA-256, URL, byte count, file lỗi/bỏ qua
    requests.jsonl
    downloads/<Country>/<City>/raw/...  # Bytes gốc giữ nguyên
  crawl/
    sources.json
    state.sqlite              # Checkpoint, payload trước chuẩn hóa, fingerprint
    requests.jsonl
    raw_html/<source-id>/...   # Trang danh sách và chi tiết
    normalized/<Country>/<City>/treated/*.geojson
    records.csv               # UTF-8 BOM, cột phổ biến + geometry/properties JSON
    crawl_report.json          # Số lượng, checksum, lỗi thu thập/chất lượng
```

Không chạy đồng thời hai crawler ghi cùng output. Chạy lại dùng cùng **base URL** và output để resume; dùng output mới cho thí nghiệm độc lập. Ctrl+C dừng an toàn ở checkpoint gần nhất; bản ghi chưa commit sẽ được lấy lại. Đầu ra và cache Python đã được `.gitignore` riêng trong folder này.

Server chụp danh mục khi khởi động, cache feature GeoJSON sau lần đọc đầu tiên, tính checksum file khi cần. **Nếu sửa dataset, khởi động lại server** để nạp lại danh mục/feature. Từng GeoJSON được đọc vào RAM; raw lớn được stream theo khối 1 MiB. Phiên bản này tối ưu cho demo và thu thập trên máy cá nhân, không phải hệ thống xử lý phân tán.

## Kiểm thử và kịch bản trình bày

```powershell
python -m unittest discover -s fake_crawl/tests -v
```

Integration tests chạy HTTP server thật trên cổng trống với fixture nhỏ, kiểm tra phân trang, lỗi 429/503, retry hết lượt rồi phục hồi, partial/resume, 206, checksum, file hỏng, thay đổi nguồn, bảo toàn quan sát giống nhau, chất lượng và đường dẫn.

Khi trình bày: mở web → chọn Vienna → xem raw và HTML detail → chạy `demo` → đọc `demo_report.json` cho thấy lấy 3 rồi 9, lượt cuối lấy mới 0 → mở HTML thô, CSV và báo cáo đối soát. Có thể nói:

> Nhóm sử dụng dữ liệu sẵn có để dựng nguồn web mô phỏng. Pipeline thu thập qua HTTP có phân trang, retry, lưu vết, tiếp tục sau gián đoạn và kiểm tra tính toàn vẹn. File nguồn được tải nguyên vẹn; bản ghi minh họa crawl HTML lấy từ GeoJSON đã xử lý. Kết quả minh họa khả năng vận hành pipeline, không xác nhận đã truy cập website gốc.
