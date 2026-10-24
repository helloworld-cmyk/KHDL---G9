# Madrid — đã gỡ khỏi bộ dữ liệu (24/10/2026)

Dữ liệu Madrid trước đây **không** lấy từ cổng chính phủ `datos.madrid.es` như tài liệu cũ ghi.
Toàn bộ raw lấy từ Mendeley Data `697ht4f65b` v4 — "Enriched Traffic Datasets for Madrid"
(Gomez Pascual & Ilarri, gắn với bài báo IEEE OJITS, DOI 10.1109/OJITS.2025.3637305).
Đây là tập dữ liệu nghiên cứu đã tuyển chọn, không đạt tiêu chí "nguồn tổ chức/chính phủ" của nhóm.

Đã gỡ raw, treated, reports, notebook và 1.659 bản ghi Madrid khỏi gói bàn giao.
Bản cách ly nằm local tại `_local_only/quarantine_madrid_mendeley_20261024/` (không đưa lên Git).

Nếu cần Madrid, phải thu thập lại từ nguồn chính thức:
[Ayuntamiento de Madrid — Tráfico. Histórico de datos del tráfico desde 2013](https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico).

## Thu thập lại từ nguồn chính phủ

[official_download_list.csv](official_download_list.csv) gồm 98 file, khoảng 4,03 GB. Danh sách lấy từ catalog quốc gia datos.gob.es, mã cơ quan L01280796:

- `historico/YYYY_MM.zip`: 48 tháng dữ liệu 15 phút từ 2022 đến 2025 (bộ 208627).
- `ubicacion/YYYY_MM.csv`: 48 file vị trí điểm đo cùng tháng (bộ 202468).
- `docs/*.pdf`: tài liệu cấu trúc của hai bộ trên.

datos.madrid.es chặn IP Việt Nam (lỗi 403), nên cần VPN có IP châu Âu.

**Cách 1 — VPN là extension của Chrome (ví dụ Urban VPN):**

1. Bật VPN và chọn Spain hoặc một nước EU. Mở `https://datos.madrid.es/` và đợi trang hiện bình thường.
2. Nhấn F12, mở tab Console, dán toàn bộ [chrome_download.js](chrome_download.js) rồi nhấn Enter. Nếu Chrome chặn dán, gõ `allow pasting` trước.
3. Khi Chrome hỏi có cho tải nhiều tệp không, chọn Allow. Giữ tab mở cho tới khi Console in `Xong`.
4. Chạy lệnh sau từ gốc repo:

   ```powershell
   .\.venv-traffic\Scripts\python.exe datasets\Spain\Madrid\import_chrome_downloads.py
   ```

   Lệnh này chuyển file từ Downloads vào `raw/`, kiểm tra và ghi `.metadata.json`. Nếu còn thiếu file, lệnh in ra dòng `window.MADRID_ONLY = [...]`. Dán dòng đó vào Console rồi dán lại script để chỉ tải phần còn thiếu.

**Cách 2 — VPN cho toàn máy:** chạy `.\.venv-traffic\Scripts\python.exe datasets\Spain\Madrid\download_official.py`.

Cả hai cách đều bỏ qua những file đã có trong `raw/`, nên bị ngắt thì chạy lại.
