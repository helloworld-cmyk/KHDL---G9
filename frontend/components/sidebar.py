import streamlit as st

import config
import labels
from state import Filters

ALL = "(tất cả)"


def render(cities_meta, health) -> Filters:
    by_city = {c["city"]: c for c in cities_meta}
    st.sidebar.header("Bộ lọc")
    names = list(by_city)
    default = names.index("London") if "London" in names else 0
    city = st.sidebar.selectbox("Thành phố", names, index=default, key="city")
    m = by_city[city]
    # key chứa city: đổi city thì các filter không còn hợp lệ tự reset
    years = list(range(m["year_max"], m["year_min"] - 1, -1))
    year = st.sidebar.selectbox("Năm", years, key=f"year_{city}")
    metrics = list(m["metric_types"])
    metric = st.sidebar.selectbox(
        "Chỉ tiêu", metrics,
        index=metrics.index("AADT") if "AADT" in metrics else 0,
        format_func=labels.metric_label, key=f"metric_{city}")
    flow = st.sidebar.selectbox(
        "Phạm vi đo", [ALL] + config.FLOW_SCOPES,
        format_func=lambda v: v if v == ALL else labels.flow_label(v),
        key=f"flow_{city}")
    ml_only = st.sidebar.checkbox(
        "Chỉ dùng nhãn sạch", key="ml_only",
        help="Loại số liệu mô hình, số liệu nhà cung cấp ước tính và giá trị ngoài miền.")
    st.sidebar.caption("Các lớp bản đồ được bật trong tab Bản đồ.")
    limit = st.sidebar.slider(
        "Số điểm tối đa", 500, config.HARD_LIMIT, config.DEFAULT_POINT_LIMIT, 500,
        help="Giới hạn số bản ghi tải về để bản đồ và bảng phản hồi nhanh.")
    if st.sidebar.button("Đặt lại bộ lọc"):
        st.session_state.clear()
        st.rerun()
    return Filters(city, year, metric, None if flow == ALL else flow, ml_only,
                   True, False, False, False, limit)
