Frontend – Dashboard giao thông AADT (Team 8)

Giao diện Streamlit + PyDeck hiển thị dữ liệu lưu lượng giao thông, thống kê, các lớp phân tích GIS và dự báo AADT. Toàn bộ dữ liệu lấy từ API Team 7 (`/api/v1`).

## Yêu cầu

* Python ≥ 3.10, Streamlit ≥ 1.50
* Backend Team 7 đang chạy (xem README của backend)

## Cài đặt và chạy


### Chạy với API thật

#### Khởi động Backend

```bash
cd backend
pip install -r requirements.txt

python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Trở về thư mục gốc
cd .. 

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
