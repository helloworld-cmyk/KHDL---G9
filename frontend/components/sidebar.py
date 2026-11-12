import streamlit as st
import config
from state import Filters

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
    sp, gr_ok = caps.get("spatial", True), caps.get("graph", True)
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
