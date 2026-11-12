"""Cấu hình tập trung: không hard-code URL ở nơi khác."""
import os

API_URL = os.getenv("TEAM7_API_URL", "http://127.0.0.1:8000/api/v1")
USE_MOCK = os.getenv("USE_MOCK", "0") == "1"
MODEL_SCHEMA_PATH = os.getenv(
    "MODEL_SCHEMA_PATH", "outputs/ml/model_schema.json")
TIMEOUT_S = float(os.getenv("API_TIMEOUT", "15"))
HARD_LIMIT = 5000            # Team 7: mặc định 5000, giới hạn cứng
DEFAULT_POINT_LIMIT = 5000
EXPECTED_UNIT = "vehicles_per_day"
MISSING_TEXT = "Chưa rõ (Missing)"

# Giá trị flow_scope theo tài liệu Team 7 (mục 5.3)
FLOW_SCOPES = ["whole_road", "one_direction", "both_on_oneway_way", "unknown"]

DATA_KIND_WARNINGS = {
    "modelled": "Có bản ghi **modelled** – kết quả mô hình, không phải số đếm thực địa.",
    "proxy": "Có bản ghi **proxy** (ví dụ Weekday Proxy) – giá trị đại diện, không phải AADT đo trực tiếp.",
    "provider_estimated": "Có bản ghi **provider_estimated** – ước tính của nhà cung cấp dữ liệu.",
}
QUALITY_FLAG_WARNINGS = {
    "same_value_copies": "Cờ same_value_copies: nhiều bản ghi trùng giá trị (cần kiểm tra).",
    "station_moved": "Cờ station_moved: trạm đo có thể đã di chuyển.",
}
# Dự phòng khi API trả warning = null (theo tài liệu Team 8)
CITY_WARNINGS = {
    "Amsterdam": "Modelled Traffic, không phải số đếm thực địa.",
    "Marseille": "Modelled Traffic, không phải số đếm thực địa.",
    "Helsinki": "Weekday Proxy.", "Malmö": "Weekday Proxy.",
    "London": "Có thể có provider_estimated.", "Madrid": "Kiểm tra cờ same_value_copies/station_moved.",
}
