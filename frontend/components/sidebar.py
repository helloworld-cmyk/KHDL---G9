from collections import defaultdict

import streamlit as st
import config
from state import Filters
from formatters import capability_ok, data_fingerprint
from timeutil import fmt_vn

ALL = "(tất cả)"


def render(cities_meta, health) -> Filters:
    caps = health.get("capabilities", {})
    by_city = {c["city"]: c for c in cities_meta}
    st.sidebar.header("Bộ lọc")
    city = st.sidebar.selectbox("City", list(by_city), key="city")
    m = by_city[city]
    # key chứa city: đổi city thì các filter không còn hợp lệ tự reset
    years = list(range(m["year_max"], m["year_min"] - 1, -1))
    year = st.sidebar.selectbox("Year", years, key=f"year_{city}")
    metric = st.sidebar.selectbox(
        "metric_type", m["metric_types"], key=f"metric_{city}")
    flow = st.sidebar.selectbox(
        "flow_scope", [ALL] + config.FLOW_SCOPES, key=f"flow_{city}")
    ml_only = st.sidebar.checkbox("ml_label_ok only", key="ml_only")
    st.sidebar.subheader("Layer bản đồ")
    pts = st.sidebar.checkbox("Traffic points", True)
    sp, gr_ok = capability_ok(caps, "spatial"), capability_ok(caps, "graph")
    cl = st.sidebar.checkbox("Cluster (Team 5)", disabled=not sp,
                             help=None if sp else "capability spatial: unavailable")
    lisa = st.sidebar.checkbox("LISA (Team 5)", disabled=not sp,
                               help=None if sp else "capability spatial: unavailable")
    gr = st.sidebar.checkbox("Graph centrality (Team 4)", disabled=not gr_ok,
                             help=None if gr_ok else "capability graph: unavailable")
    limit = st.sidebar.slider("Giới hạn số điểm (tối đa 5000)",
                              500, config.HARD_LIMIT, config.DEFAULT_POINT_LIMIT, 500)
    if st.sidebar.button("Reset bộ lọc"):
        st.session_state.clear()
        st.rerun()
    return Filters(city, year, metric, None if flow == ALL else flow, ml_only, pts, cl and sp, lisa and sp, gr and gr_ok, limit)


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
