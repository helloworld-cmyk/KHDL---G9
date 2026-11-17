from collections import defaultdict

import streamlit as st

import config
import labels
from state import Filters
from formatters import data_fingerprint
from timeutil import fmt_vn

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


PIPELINE_STATUS_TEXT = {"success": "Thành công",
                        "failed": "Lỗi", "no_new_data": "Không có dữ liệu mới"}


def render_new_data(new_data):
    """Danh sách thành phố/năm vừa thêm (từ /health.new_data), gom theo thành phố."""
    if new_data is None:
        st.sidebar.caption("Chưa có thông tin về dữ liệu vừa thêm.")
        return
    if not new_data:
        st.sidebar.caption("Lần cập nhật gần nhất không thêm dữ liệu mới.")
        return
    by_city = defaultdict(list)
    for item in new_data:
        by_city[item["city"]].append(item)
    with st.sidebar.expander(f"Dữ liệu vừa thêm · {len(by_city)} thành phố", expanded=True):
        box = st.container(height=240) if len(
            by_city) > 6 else st.container()  # danh sách dài thì cuộn
        with box:
            for city, items in sorted(by_city.items()):
                parts = []
                for it in sorted(items, key=lambda x: x["year"]):
                    rows = it.get("layer1_rows")
                    parts.append(f"{it['year']} ({rows:,} dòng)" if isinstance(
                        rows, int) else f"{it['year']}")
                st.markdown(f"**{city}**  \n{' · '.join(parts)}")


def render_freshness(health):
    """Khối 'Độ mới dữ liệu': mốc cập nhật (giờ VN), trạng thái pipeline, dữ liệu vừa thêm."""
    st.sidebar.subheader("Độ mới dữ liệu")
    st.sidebar.caption(
        f"Cập nhật lần cuối: {fmt_vn(health.get('last_updated'))}")
    status = health.get("pipeline_status")
    if status:
        st.sidebar.caption(
            f"Lần chạy pipeline gần nhất: {PIPELINE_STATUS_TEXT.get(status, status)}")
    else:
        st.sidebar.caption("Chưa có thông tin lần chạy pipeline.")
    fp = data_fingerprint(health)
    if fp:
        st.sidebar.caption(f"Phiên bản dữ liệu: `{fp}`")
    render_new_data(health.get("new_data"))
    # Xóa cache dữ liệu để lấy lại từ API; KHÔNG xóa bộ lọc đang chọn (khác với "Reset bộ lọc")
    if st.sidebar.button("Làm mới dữ liệu", key="refresh_data"):
        st.cache_data.clear()
        st.rerun()
