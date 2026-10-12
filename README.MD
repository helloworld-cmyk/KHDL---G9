# KHDL — Khoa học dữ liệu (Nhóm 9)

Dự án xử lý & phân tích dữ liệu giao thông (AADT/AAWT) của Vienna, Áo.
Hiện tại dùng **Python 3.11** với môi trường ảo `venv` và code bằng **Jupyter Notebook**.

---

## 1. Yêu cầu trước khi cài

| Thành phần | Phiên bản khuyến nghị | Ghi chú |
|---|---|---|
| **Python** | **3.11.x** (bắt buộc dùng 3.11) | Một số gói địa không gian (fiona, cartopy…) chỉ có wheel ổn định cho 3.11. Dùng 3.12/3.13 rất dễ lỗi build. |
| **Git** | bản mới nhất | để clone repo |
| **pip** | `>= 24.0` | sẽ được nâng cấp tự động ở bước dưới |

Kiểm tra phiên bản Python trên máy:

```bash
python3 --version        # macOS / Linux
python --version         # Windows
```

Nếu chưa có Python 3.11, cài từ <https://www.python.org/downloads/> (chọn bản **3.11.x**).

---

## 2. Cài đặt nhanh (dùng cho mọi thành viên)

Làm tuần tự 5 bước sau là chạy được.

### Bước 1 — Clone repo (nếu chưa có)

```bash
git clone https://github.com/helloworld-cmyk/KHDL---G9.git
cd KHDL---G9
```

### Bước 2 — Tạo môi trường ảo `venv`

```bash
python3 -m venv venv
```

> Trên Windows, nếu gặp lỗi khi tạo venv, dùng:
> ```bash
> py -3.11 -m venv venv
> ```

### Bước 3 — Kích hoạt `venv`

**Linux / macOS:**
```bash
source venv/bin/activate
```

**Windows (PowerShell):**
```powershell
venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```bat
venv\Scripts\activate.bat
```

> Khi kích hoạt thành công, dòng lệnh sẽ có tiền tố `(venv)` ở đầu.

### Bước 4 — Nâng cấp `pip` rồi cài dependencies

```bash
python -m pip install --upgrade pip
pip install -r dependencies.txt
```

Toàn bộ thư viện (kể cả nhóm Jupyter) đã được ghim phiên bản trong `dependencies.txt`,
nên chỉ cần **một lệnh** duy nhất ở trên là đủ. Không cần cài từng gói nữa.

### Bước 5 — Kiểm tra cài thành công

```bash
python -c "import numpy, pandas, geopandas, osmnx, contextily, cartopy, matplotlib, shapely, pyproj, fiona, pyogrio, openpyxl, tqdm; print('OK - moi thu da san sang')"
```

Nếu in ra `OK - moi thu da san sang` là môi trường đã hoạt động đúng.

---

## 3. Chạy Jupyter để code notebook

> **Quan trọng:** Luôn dùng `python -m notebook` / `python -m jupyterlab` thay vì gõ `jupyter` / `notebook` trực tiếp. Cách này tránh lỗi "shebang gãy" khi chạy trong venv và đảm bảo dùng đúng kernel của `venv` này.

### Mở giao diện web

**Cách A — Jupyter Notebook (classic, nhẹ):**
```bash
python -m notebook --port=8888 --no-browser
```

**Cách B — JupyterLab (nhiều tính năng hơn):**
```bash
python -m jupyterlab --port=8888 --no-browser
```

Cờ `--no-browser` để server không tự bật trình duyệt; bạn tự mở link. Bỏ cờ này nếu muốn tự động mở.

### Mở trên trình duyệt

Nhìn vào dòng log in ra ở terminal, tìm URL dạng:

```
http://localhost:8888/?token=xxxxxxxx
```

Copy nguyên URL (kèm `?token=...`) dán vào trình duyệt là vào được. Nếu không có token (do bạn đã đặt mật khẩu), nhập mật khẩu đã cấu hình.

> Port `8888` đang bận? Đổi sang port khác, ví dụ `--port=8899`.

### Chọn kernel đúng

Khi mở notebook, kiểm tra kernel đang dùng trỏ tới `venv` này (menu: **Kernel → Change kernel**).

Nếu muốn đặt tên kernel rõ ràng hơn cho đúng project:

```bash
python -m ipykernel install --user --name khdl --display-name "Python (KHDL venv)"
```

Sau đó chọn kernel **Python (KHDL venv)** trong giao diện web.

### Tắt server

Trong terminal đang chạy server, nhấn `Ctrl + C` (nhấn 2 lần nếu nó hỏi xác nhận) để dừng.

---

## 4. Cấu trúc thư mục

```
KHDL---G9/
├── datasets/                       # Dữ liệu theo quốc gia / thành phố
│   └── Austria/
│       └── Vienna/
│           ├── raw/                # Dữ liệu thô (CSV, dauerzaehlstellen…)
│           ├── treated/            # Dữ liệu đã xử lý (GeoJSON AADT/AAWT theo năm)
│           ├── source.txt          # Link nguồn dữ liệu gốc
│           └── vienna.ipynb        # Notebook phân tích Vienna
├── dependencies.txt                # Danh sách thư viện + phiên bản đã kiểm chứng
├── venv/                           # Môi trường ảo (KHÔNG commit lên git)
└── README.MD
```

> ⚠️ `venv/` đã được thêm vào `.gitignore` — mỗi người tự tạo venv ở máy mình, không đẩy lên repo.

---

## 5. Lưu ý khi chạy notebook Vienna

Trong `datasets/Austria/Vienna/vienna.ipynb` có 3 cell import các **module tùy chỉnh** sau:

```python
from map_matching_OSM import points_matching
from validate_dataset import validate_dataset
```

> ⚠️ **Các file `map_matching_OSM.py`, `points_matching.py`, `validate_dataset.py` hiện CHƯA có trong repo.**
> Nếu chạy các cell đó sẽ báo lỗi `ModuleNotFoundError`. Cần bổ sung các file Python này
> (đặt cùng cấp với notebook, hoặc cấu hình `PYTHONPATH`) trước khi chạy phần xử lý.
> Các cell dùng thư viện chuẩn (pandas, geopandas, osmnx…) vẫn chạy bình thường.

---

## 6. Gỡ lỗi thường gặp

| Lỗi | Cách xử lý |
|---|---|
| `ModuleNotFoundError` khi import thư viện | Bạn chưa kích hoạt `venv`. Chạy lại Bước 3, hoặc dùng `python -m notebook` để chắc chắn dùng đúng interpreter của venv. |
| Lỗi khi cài `fiona` / `cartopy` / `pyproj` | Gần như chắc chắn do **không dùng Python 3.11**. Tạo lại venv bằng Python 3.11 (Bước 2) rồi cài lại. |
| `cartopy` báo lỗi tương thích với `matplotlib` | Mở `dependencies.txt`, đổi `matplotlib==3.10.0` thành `matplotlib==3.9.2` rồi `pip install -r dependencies.txt`. |
| Port `8888` bị chiếm | Đổi port: `python -m notebook --port=8899 --no-browser`. |
| Cài xong vẫn không import được | Thoát và kích hoạt lại venv: chạy `deactivate` rồi `source venv/bin/activate` (hoặc `venv\Scripts\activate`). |

---

## 7. Hủy kích hoạt venv

```bash
deactivate
```

---

## Tóm tắt các lệnh (copy/paste nguyên khối)

**macOS / Linux:**
```bash
git clone https://github.com/helloworld-cmyk/KHDL---G9.git
cd KHDL---G9
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r dependencies.txt
python -m notebook --port=8888 --no-browser
```

**Windows:**
```bat
git clone https://github.com/helloworld-cmyk/KHDL---G9.git
cd KHDL---G9
py -3.11 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r dependencies.txt
python -m notebook --port=8888 --no-browser
```
