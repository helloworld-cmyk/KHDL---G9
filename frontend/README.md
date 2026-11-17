Frontend – Dashboard giao thông AADT

Giao diện Streamlit + PyDeck hiển thị dữ liệu lưu lượng giao thông, thống kê, các lớp phân tích GIS và dự báo AADT. Toàn bộ dữ liệu lấy từ API nội bộ (`/api/v1`).

## Yêu cầu

* Python ≥ 3.10, Streamlit ≥ 1.50
* Backend đang chạy (xem README của backend)

## Cài đặt và chạy

### Chạy với API thật

#### Khởi động Backend

```bash
cd backend
pip install -r requirements.txt
cd ..

python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

```

#### Khởi động Frontend

```bash
cd frontend
pip install -r requirements.txt

export TEAM7_API_URL=http://127.0.0.1:8000/api/v1
export MODEL_SCHEMA_PATH=outputs/ml/model_schema.json
streamlit run app.py          # mở http://localhost:8501
```

### Chế độ mock (chỉ để phát triển giao diện, không dùng cho demo cuối):

```bash
USE_MOCK=1 streamlit run app.py
```

## Giao diện

Giao diện dùng design system riêng trong `ui.py` + `assets/style.css`: nền sáng, sidebar tối,
font Fira Sans/Fira Code, token màu trong `:root` (`--primary` xanh #1E40AF, `--accent` hổ phách
#D97706). Theme Streamlit đặt trong `.streamlit/config.toml` để các widget và biểu đồ đồng bộ.
KPI card, hero, section, empty state là các khối HTML dùng lại từ `ui.py`.

## Tab "Sức khỏe trạm"

Trả lời câu hỏi *trạm nào thay đổi bất thường so với chính thành phố?*

* Dữ liệu: gọi `/api/v1/traffic` cho năm đang chọn và năm trước, ghép theo
  `(location_id, direction, metric_type)`.
* Δlog = log(1 + AADT năm nay) − log(1 + AADT năm trước); mỗi trạm được chuẩn hoá theo
  trung vị và MAD của thành phố: `z = (Δlog − median) / max(0,6745 × MAD, 0,03)`.
  Sàn 0,03 tránh z bùng nổ khi phần lớn Δlog = 0 do `carried_forward` (các thành phố Anh).
* `|z| ≥ ngưỡng` (mặc định 3,5, chỉnh được trên UI) thì đưa vào danh sách **cần kiểm tra**;
  cờ chất lượng từ bước kiểm toán (`carried_forward`, `same_value_copies`, `station_moved`, …)
  hiển thị kèm để giải thích.
* Đây là danh sách cần kiểm tra, **không phải kết luận trạm sai**: AADT ≠ ùn tắc và
  bất thường thống kê ≠ lỗi dữ liệu.

Thành phố mặc định là London, chỉ tiêu mặc định là AADT; đổi được ở sidebar. Tab cần backend
đang chạy (dữ liệu traffic), không phụ thuộc artifact EDA/temporal/graph.

## Lớp bản đồ

Các lớp **Điểm đo / Phân cụm không gian / Điểm nóng LISA / Trung tâm mạng lưới** được bật
ngay trong tab **Bản đồ** (không còn ở sidebar). Sidebar chỉ còn bộ lọc thành phố, năm,
chỉ tiêu, phạm vi đo, nhãn sạch và số điểm tối đa.

## Tab So sánh

Chọn hai thành phố, một năm và một chỉ tiêu; tab này độc lập với bộ lọc bên trái.

* Chỉ hiện các năm và chỉ tiêu mà **cả hai** thành phố đều có. Mặc định là London – Madrid 2025.
* So sánh số điểm đo, trung vị, trung bình, P10/P90, tỷ lệ khớp OSM, tỷ lệ thiếu số làn,
  và (khi tắt lọc nhãn sạch) tỷ lệ nhãn sạch / dữ liệu ước tính.
* Hai biểu đồ: phân bố lưu lượng (overlay, thang log) và trung vị theo loại đường
  (chỉ loại đường có ≥ 5 điểm ở cả hai thành phố); bảng chi tiết trong mục mở rộng.
* "Chỉ so sánh nhãn sạch" bật mặc định để tránh trộn dữ liệu ước tính/mô hình.
* Chênh lệch có thể phản ánh chương trình đếm khác nhau, không chỉ giao thông; AADT không phải ùn tắc.
