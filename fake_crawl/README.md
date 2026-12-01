# Mock web công bố dữ liệu giao thông

`fake_crawl` phát lại file **treated thật** trong `datasets/<Country>/<City>/treated/`.
Chỉ website nguồn và thời điểm công bố được mô phỏng. Không sinh số liệu giả,
không sửa dữ liệu gốc. Mock web dùng thư viện chuẩn Python 3.11.
`traffic_crawl/` là package dùng chung để tải dữ liệu và dựng GeoJSON. Hai
package nằm cạnh nhau ở gốc repo và được đưa vào cùng image Docker.

## Chạy mock web

Từ gốc repo:

```powershell
python -m fake_crawl serve --release-file fake_crawl/releases/release_0.json
```

Mở `http://127.0.0.1:8765`. Trang chủ ghi đợt hiện hành và danh sách thành phố
đã công bố số liệu 2025. Dừng bằng Ctrl+C, chạy lại với file khác để đổi đợt.
Có thể chọn file bằng biến môi trường `RELEASE_FILE` thay cho `--release-file`.

| File | Trạng thái công bố cộng dồn |
|---|---|
| `release_0.json` | Cả 35 thành phố, các năm hiện có tới 2024; chưa có 2025 |
| `release_1.json` | Thêm 2025 của Vienna, Zurich, Hamburg, Oslo |
| `release_2.json` | Giữ đợt 1; thêm 2025 của London, Madrid |
| `release_3.json` | Thêm 17 thành phố còn lại có 2025 |

`default_max_year` áp dụng cho thành phố không có trong `max_year`.
Các endpoint danh sách và chi tiết đều chặn năm chưa công bố.

## Cài lỗi và thử lại

```powershell
python -m fake_crawl serve --release-file fake_crawl/releases/release_1.json --fault negative-aadt
python -m fake_crawl serve --release-file fake_crawl/releases/release_1.json --fault missing-column
python -m fake_crawl serve --release-file fake_crawl/releases/release_1.json --chaos
```

Chạy từng lệnh riêng. `negative-aadt` đặt một lưu lượng 2025 thành -1;
`missing-column` bỏ `osmid` khỏi dữ liệu 2025 đang phục vụ. Dữ liệu trên đĩa
và dữ liệu tới 2024 giữ nguyên. Trang chủ có cảnh báo khi bật cài lỗi.
`--chaos` trả HTTP 429 rồi 503 trước khi thành công và thêm link trùng để kiểm
tra retry, loại link trùng của crawler. Mặc định các chế độ này tắt.

## Chạy và đổi đợt bằng Docker

Bật Docker Desktop rồi mở PowerShell ở gốc repo. Để build lại image mà bỏ qua
cache và mở đợt 0, chạy ba lệnh sau.

```powershell
$env:RELEASE_NAME = 'release_0.json'
docker compose -f fake_crawl/compose.local.yaml build --no-cache
docker compose -f fake_crawl/compose.local.yaml up -d --wait
```

Mở [mock web](http://127.0.0.1:8765) và kiểm tra đợt 0 chưa có dữ liệu 2025.
Đổi sang đợt 1 bằng hai lệnh sau rồi tải lại trang.

```powershell
$env:RELEASE_NAME = 'release_1.json'
docker compose -f fake_crawl/compose.local.yaml up -d --wait
```

Đợt 1 công bố 1.081 bản ghi 2025 cho Vienna, Zurich, Hamburg và Oslo. Thay
`release_1.json` bằng `release_2.json` hoặc `release_3.json` để kiểm đợt sau.
Số bản ghi 2025 cộng dồn của bốn đợt là 0, 1.081, 8.181 và 19.910.

Service `mock-web` dùng cổng 8765 và gắn thư mục `datasets` ở chế độ chỉ đọc.
Khi đổi đợt, dùng `up -d --wait` để Compose áp dụng biến mới.

Trên máy chỉ có Docker và Git, có thể thử tải và dựng lại dữ liệu Vienna
ngay trong container sau khi chuyển sang `release_1.json`.

```powershell
docker compose -f fake_crawl/compose.local.yaml exec -T mock-web python -m fake_crawl crawl --base-url http://127.0.0.1:8765 --city Vienna --output /tmp/crawl-test/raw/run-1 --state-dir /tmp/crawl-test/state --treated-output /tmp/crawl-test/workspace/datasets --delay 0
docker compose -f fake_crawl/compose.local.yaml exec -T mock-web python -m fake_crawl crawl --base-url http://127.0.0.1:8765 --city Vienna --output /tmp/crawl-test/raw/run-2 --state-dir /tmp/crawl-test/state --delay 0
```

Lần đầu tải 70 bản ghi. Lần sau trả `no_new_data: true` và `fetched: 0`.
Đổi `/tmp/crawl-test` ở cả hai lệnh khi muốn thử lại từ đầu trong cùng container.

## Crawl và xử lý ngay trong một lệnh

Khi mock web đang chạy ở đợt 1, mở PowerShell ở gốc repo và dùng Python trong
`venv` để tải dữ liệu 2025 rồi dựng lại GeoJSON ngay trong cùng một lần chạy.
Lệnh `python -m fake_crawl crawl` chuyển sang CLI `traffic_crawl`, nên các
lệnh demo đã dùng trước đây vẫn chạy được. `parse` và `ack` cũng chuyển tiếp.

```powershell
.\venv\Scripts\python.exe -m fake_crawl crawl --base-url http://127.0.0.1:8765 --output tmp/crawl-test/raw/run-1 --state-dir tmp/crawl-test/state --treated-output tmp/crawl-test/workspace/datasets --delay 0
```

GeoJSON được ghi vào `tmp/crawl-test/workspace/datasets/`. Thêm `--city Vienna`
để thử nhanh với 70 bản ghi. Dùng `--all-years` nếu cần cả những năm trước 2025.

Để kiểm tra crawler có bỏ qua dữ liệu đã xử lý, giữ nguyên đợt công bố và
`--state-dir`, rồi chạy với thư mục `--output` mới. Nếu lần đầu có
`--city Vienna`, hãy dùng cùng bộ lọc cho lần hai.

```powershell
.\venv\Scripts\python.exe -m fake_crawl crawl --base-url http://127.0.0.1:8765 --output tmp/crawl-test/raw/run-2 --state-dir tmp/crawl-test/state --delay 0
```

Kết quả mong đợi là `"no_new_data": true` và `"fetched": 0`. Nếu các thư mục
`run-1` hoặc `run-2` đã được dùng cho một lần tải thành công, hãy chọn tên mới.
Để lặp lại bài thử từ đầu với checkpoint trống, dùng thư mục gốc mới thay cho
`tmp/crawl-test` trong cả hai lệnh.

## Nối vào pipeline nhóm

`fake_crawl` công bố lại các file GeoJSON `treated` đã chuẩn hóa của nhóm.
`traffic_crawl` lưu bản tải của từng lần chạy và dựng lại GeoJSON trong
workspace. Báo cáo và slide mô tả luồng tự động bắt đầu ở bước công bố dữ
liệu đã chuẩn hóa. Quá trình xử lý dữ liệu gốc từ nhà cung cấp chạy riêng.

Pipeline gọi `python -m traffic_crawl` trực tiếp. Giữ `parse --no-ack` để đợi
publish thành công trước khi chạy `ack`.

```powershell
python -m traffic_crawl crawl --base-url http://127.0.0.1:8765 --origin mock-web --output tmp/pipeline-check/raw/run-1 --state-dir tmp/pipeline-check/crawl --all-years --delay 0
python -m traffic_crawl parse --input tmp/pipeline-check/raw/run-1 --output tmp/pipeline-check/workspace/datasets --no-ack
# Chỉ chạy dòng dưới sau khi pipeline đã xuất bản release thành công:
python -m traffic_crawl ack --input tmp/pipeline-check/raw/run-1 --state-dir tmp/pipeline-check/crawl
```

Giữ `--origin mock-web` và cùng `--state-dir` khi đổi URL giữa máy và Docker.
Lần chạy lỗi chưa được ack sẽ được chọn lại từ cache. `ack --source <id>`
chỉ xác nhận một nguồn trong archive. Không ack khi quality gate hoặc bước sau lỗi.

Mỗi lần crawl thành công dùng thư mục `--output` mới, dùng tiếp `--state-dir`.
Parser chạy offline, kiểm checksum và chỉ ghi vào workspace, không ghi vào
`datasets/` của repo. Không commit dữ liệu thử, cache, checkpoint hoặc log.

## Kiểm tra và bàn giao MI-0.1

Bộ `tests/` tự chạy mock web thử, nên chạy được cả khi Docker đang tắt. Từ
gốc repo, chạy bộ kiểm thử mặc định bằng lệnh sau.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s fake_crawl/tests -v
```

Nếu `venv` có các thư viện GIS của repo, bật thêm bài kiểm thử Vienna trên
dữ liệu thật bằng `FAKE_CRAWL_REAL_DATA`.

```powershell
$env:FAKE_CRAWL_REAL_DATA = '1'
.\venv\Scripts\python.exe -m unittest discover -s fake_crawl/tests -v
Remove-Item Env:FAKE_CRAWL_REAL_DATA
```

Bài test Vienna xác nhận GeoJSON dựng lại khớp dữ liệu gốc và
`assets.check_treated` chặn cả hai chế độ cài lỗi.

Demo nhỏ và kiểm tra đủ các đợt (lệnh thứ hai crawl toàn bộ dữ liệu 2025):

```powershell
python -m fake_crawl demo --output tmp/fake-crawl-demo
python -m fake_crawl.verify_releases --output tmp/fake-crawl-releases --counts harmonized_traffic_data/traffic_paper_v2_counts.csv --quality
```

`demo` kiểm tra vòng tải và parse offline trên Vienna. `verify_releases` kiểm
tra đủ bốn lịch công bố và đối chiếu dữ liệu dựng lại với file gốc. Mỗi lần
chạy `verify_releases` dùng thư mục mới để tách kết quả và checkpoint cũ.

### Kết quả kiểm tra cục bộ ngày 23/11/2026

| Đợt công bố | Bản ghi mới | File được parse |
|---|---:|---:|
| `release_0` | 0 | 0 |
| `release_1` | 1.081 | 4 |
| `release_2` | 7.100 | 2 |
| `release_3` | 11.729 | 17 |

Khi chạy lại từng đợt 1–3, báo cáo crawler trả `no_new_data: true` và
`fetched: 0`. Bộ test của `fake_crawl` qua 18/18, gồm bài thử Vienna trên
dữ liệu thật. Bộ test của `traffic_crawl` qua 4/4.

`verify_releases --quality --counts ...` xác nhận 276 file `treated` của
35 thành phố khớp nội dung gốc và qua kiểm tra chất lượng. Bảng ghép lớp 1
có 158.278 dòng, khớp số đếm theo thành phố và năm trong
`harmonized_traffic_data/traffic_paper_v2_counts.csv`. Bước ghép áp dụng quy
tắc có sẵn và loại 8 dòng trùng hoàn toàn cùng 1 dòng có hình học lỗi.

Thử riêng cổng chất lượng từ nhánh `huy` với dữ liệu Vienna. Cả hai ca
`negative-aadt` và `missing-column` dừng ở `quality_gate` với mã lỗi,
`publish` có trạng thái `not_run` và `release_id` để trống.

Khi nghiệm thu pipeline chung với Khanh, Duy và Huy, chạy lần lượt đợt 0–3.
Thử cả hai chế độ cài lỗi và xác nhận quality gate chặn lần chạy,
`current.json` vẫn trỏ tới release đang phục vụ.

## Nghiệm thu đợt 2, đợt 3 và cài lỗi trên Compose (MI-2.1)

Compose ở gốc repo đã có `mock-web` và `pipeline`. Dùng tiếp thư mục `./data`
và MinIO của lượt chạy hợp lệ đến đợt 1. Container `pipeline` thấy thư mục
này ở `/app/data` và đọc mock web qua
`http://mock-web:8765` trong mạng Compose. Đổi đợt bằng `RELEASE_NAME`, kiểm
nhãn trên trang chủ rồi chạy pipeline. Thực hiện lần lượt đợt 2 và đợt 3.

```powershell
$env:RELEASE_NAME = 'release_2.json'
docker compose up -d --wait --force-recreate mock-web
docker compose --profile pipeline run --rm pipeline run --data-dir /app/data --tier 2b
```

Lặp lại với `release_3.json`. Kiểm lớp LISA 2025 của London, Madrid sau đợt 2.
Sau đợt 3, đối chiếu số dòng lớp 1 theo thành phố và năm với
`harmonized_traffic_data/traffic_paper_v2_counts.csv`.

Để cài lỗi, lưu cấu hình sau vào `tmp/mi21-fault.compose.yaml` và dùng chung
với `docker-compose.yml`. Compose sẽ truyền `--fault` vào lệnh `serve`.

```yaml
services:
  mock-web:
    command: ["python", "-m", "fake_crawl", "serve", "--host", "0.0.0.0", "--datasets", "/datasets", "--fault", "${MI21_FAULT:?choose a fault}"]
```

Đặt `MI21_FAULT` lần lượt thành `negative-aadt` và `missing-column`. Với mỗi
giá trị, tạo lại `mock-web` và chạy pipeline với cùng hai file Compose.

```powershell
$env:MI21_FAULT = 'negative-aadt'
docker compose -f docker-compose.yml -f tmp/mi21-fault.compose.yaml up -d --wait --force-recreate mock-web
docker compose -f docker-compose.yml -f tmp/mi21-fault.compose.yaml --profile pipeline run --rm pipeline run --data-dir /app/data --tier 2b
```

Mỗi ca lỗi phải trả mã khác 0, ghi `failed_step` là `quality_gate` và để
`publish` ở trạng thái `not_run`. Đối chiếu `current.json` trên MinIO trước
và sau mỗi ca để xác nhận vẫn trỏ tới cùng release. Sau khi thử, tạo lại
`mock-web` chỉ với `docker-compose.yml` để trở về chế độ phục vụ bình thường.

### Kết quả trên Docker Compose ngày 24/11/2026

Khởi tạo đợt 0 và chạy đợt 1 trên một stack thử riêng. Volume Linux chứa dữ
liệu pipeline, MinIO dùng bucket riêng của stack. Tiếp tục chạy nấc `2b` trên
cùng trạng thái.

| Ca kiểm | Kết quả |
|---|---|
| `release_2` | Xuất bản thêm 7.100 bản ghi. Lớp cụm và LISA năm 2025 trên MinIO có 1.939 điểm London và 4.402 điểm Madrid. |
| `release_3` | Xuất bản thêm 11.729 bản ghi. Lớp 1 có 158.278 dòng của 35 thành phố, khớp bảng đếm theo thành phố và năm. |
| `negative-aadt` | Mã thoát `1`. Cổng chất lượng từ chối 4 file có lưu lượng âm. |
| `missing-column` | Mã thoát `1`. Cổng chất lượng từ chối 4 file thiếu `osmid`. |

Ở cả hai ca lỗi, `publish` là `not_run` và `release_id` của lần chạy để
trống. Nội dung `current.json` và danh sách release trên MinIO giữ nguyên.
Con trỏ vẫn phục vụ đợt 3 với release `20261124T052259Z`.

Trong hai lần chạy `2b`, bước `graph` ghi `skipped` vì thiếu module
`assets.graph_features`. Bước `reload` ghi `skipped` và in lệnh khởi động lại
backend. Kết quả ở trên kiểm trực tiếp pipeline và dữ liệu đã xuất bản trên MinIO.

## Kết thúc buổi test

Nếu chạy mock web trực tiếp bằng `python -m fake_crawl serve`, nhấn `Ctrl+C`
trong cửa sổ PowerShell đang chạy server.

Nếu chạy bằng Docker, lệnh dưới dừng và gỡ container, mạng Compose và image
`fake_crawl-web:local`. Dữ liệu crawl trong `tmp/` vẫn có thể mở để xem kết quả.

```powershell
docker compose -f fake_crawl/compose.local.yaml down --rmi all
Remove-Item Env:RELEASE_NAME -ErrorAction SilentlyContinue
```

Nếu muốn tắt hẳn Docker Desktop sau khi dọn stack, chạy lệnh dưới. Lệnh này
cũng dừng các container Docker khác đang chạy trên máy.

```powershell
docker desktop stop
```
