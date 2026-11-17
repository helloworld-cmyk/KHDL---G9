"""Cấu hình tập trung: không hard-code URL ở nơi khác."""
import os

API_URL = os.getenv("TEAM7_API_URL", "http://127.0.0.1:8000/api/v1")
USE_MOCK = os.getenv("USE_MOCK", "0") == "1"
MODEL_SCHEMA_PATH = os.getenv(
    "MODEL_SCHEMA_PATH", "outputs/ml/model_schema.json")
TIMEOUT_S = float(os.getenv("API_TIMEOUT", "15"))
HARD_LIMIT = 5000            # mặc định 5000, giới hạn cứng
DEFAULT_POINT_LIMIT = 5000
EXPECTED_UNIT = "vehicles_per_day"
MISSING_TEXT = "Chưa rõ (Missing)"

# Giá trị flow_scope theo hợp đồng API
FLOW_SCOPES = ["whole_road", "one_direction", "both_on_oneway_way", "unknown"]

DATA_KIND_WARNINGS = {
    "modelled": "Có dữ liệu **mô hình** (modelled) – không phải số đếm thực địa.",
    "proxy": "Có dữ liệu **đại diện** (proxy, ví dụ ngày làm việc) – không phải AADT đo trực tiếp.",
    "provider_estimated": "Có dữ liệu **ước tính của nhà cung cấp** (provider-estimated).",
}
QUALITY_FLAG_WARNINGS = {
    "same_value_copies": "Nhiều bản ghi trùng giá trị (same_value_copies) – cần kiểm tra.",
    "station_moved": "Trạm đo có thể đã di chuyển (station_moved).",
}
# Dự phòng khi API trả warning = null
CITY_WARNINGS = {
    "Amsterdam": "Dữ liệu lưu lượng mô hình, không phải số đếm thực địa.",
    "Marseille": "Dữ liệu lưu lượng mô hình, không phải số đếm thực địa.",
    "Helsinki": "Dữ liệu ngày đại diện, không phải AADT đo trực tiếp.",
    "Malmö": "Dữ liệu ngày đại diện, không phải AADT đo trực tiếp.",
    "London": "Một phần dữ liệu là ước tính của nhà cung cấp.",
    "Madrid": "Cần kiểm tra các bản ghi trùng giá trị hoặc trạm đã di chuyển.",
}
