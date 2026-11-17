import streamlit as st
import api_client
import config
from api_client import ApiError
from components import sidebar, kpi, charts, map as map_c, tables, prediction, pipeline
from formatters import data_fingerprint
from timeutil import fmt_vn

st.set_page_config(page_title="Traffic AADT – Web GIS", layout="wide")
with open("assets/style.css", encoding="utf-8") as fh:
    st.markdown(f"<style>{fh.read()}</style>", unsafe_allow_html=True)

ERR_HINT = {
    "connection": "Backend không phản hồi. Kiểm tra: `curl {url}/health`",
    "artifact_unavailable": "503 artifact_unavailable – output của team trước chưa bàn giao",
    "model_not_loaded": "503 model_not_loaded – model Team 6 chưa bàn giao",
    "invalid_filter": "Bộ lọc không hợp lệ",
    "city_not_found": "Không tìm thấy city",
    "location_not_found": "Không tìm thấy location",
    "limit_too_large": "Vượt giới hạn số bản ghi (tối đa 5000) – giảm slider giới hạn",
    "invalid_prediction_input": "Input dự báo sai schema",
    "internal_error": "Lỗi nội bộ backend (500)",
}


def show_error(e: ApiError):
    st.error(
        f"**{ERR_HINT.get(e.code, e.code).format(url=config.API_URL)}**\n\n{e}")


@st.cache_data(ttl=600, show_spinner="Đang nạp metadata...")
def load_meta(api_url, mock, fingerprint):  # fingerprint đổi (dữ liệu đổi) thì tự tải lại
    return api_client.cities()


@st.cache_data(ttl=300, show_spinner="Đang tải dữ liệu...")
def load_data(key, fingerprint, _f):  # key = toàn bộ filter -> cache key
    rows, meta = api_client.traffic(_f.api(), limit=_f.limit)
    out, notes = {"rows": rows, "meta": meta}, {}
    for name, fn in (("eda", api_client.eda), ("temporal", api_client.temporal)):
        try:
            out[name] = fn(_f.api())
        except ApiError as e:  # 503 một artifact không làm sập cả dashboard
            out[name], notes[name] = None, (e.code, str(e))
    out["notes"] = notes
    return out


st.title("Dashboard giao thông AADT")
if config.USE_MOCK:
    st.warning("⚠ Đang chạy MOCK DATA (USE_MOCK=1) – không dùng cho demo cuối.")
try:
    h = api_client.health()
    cities = load_meta(config.API_URL, config.USE_MOCK, data_fingerprint(h))
except ApiError as e:
    show_error(e)
    st.stop()
if h.get("status") != "ok":
    st.warning(
        f"Backend ở trạng thái **{h.get('status')}** – artifact thiếu: {h.get('missing_artifacts')}")
if h.get("pipeline_status") == "failed":
    st.warning(f"Lần chạy pipeline gần nhất **bị lỗi**. Dashboard đang hiển thị dữ liệu của lần chạy thành công gần nhất "
               f"({fmt_vn(h.get('last_updated'))}). Chi tiết ở tab **Tình trạng pipeline**.")
st.sidebar.caption(
    f"API {h.get('status')} · data_version {h.get('data_version')} · {h.get('rows_loaded')} rows")

f = sidebar.render(cities, h)
sidebar.render_freshness(h)
cm = next(c for c in cities if c["city"] == f.city)
tab1, tab2, tab3, tab4 = st.tabs(
    ["Tổng quan & EDA", "Bản đồ", "Dự báo AADT", "Tình trạng pipeline"])
with tab4:  # đặt trước bước tải dữ liệu để vẫn xem được khi bộ lọc hiện tại không có dữ liệu
    pipeline.render(h)

try:
    d = load_data(f.key(), data_fingerprint(h), f)
except ApiError as e:
    show_error(e)
    st.stop()
rows = d["rows"]
if not rows:
    st.info("Không có dữ liệu với bộ lọc này.")
    if st.button("Reset bộ lọc"):
        st.session_state.clear()
        st.rerun()
    st.stop()
if d["meta"].get("unit") != config.EXPECTED_UNIT:
    st.warning(
        f"Đơn vị response là '{d['meta'].get('unit')}', khác {config.EXPECTED_UNIT}.")
if any(r["city"] != f.city or r["year"] != f.year or r["metric_type"] != f.metric or (f.flow and r["flow_scope"] != f.flow) for r in rows):
    st.error(
        "Response không khớp filter (city/năm/metric/flow). Dừng render để tránh trộn dữ liệu.")
    st.stop()

with tab1:
    st.subheader(f.label())
    msgs = [cm.get("warning") or config.CITY_WARNINGS.get(f.city)]
    msgs += [w for k, w in config.DATA_KIND_WARNINGS.items()
             if any(r["data_kind"] == k for r in rows)]
    flags = {x for r in rows for x in r["quality_flags"]}
    msgs += [w for k, w in config.QUALITY_FLAG_WARNINGS.items() if k in flags]
    for m in filter(None, msgs):
        st.warning(m)
    kpi.render(rows, cm, f)
    charts.render(rows, d["eda"], d["temporal"], d["notes"], f)
    with st.expander("Bảng dữ liệu"):
        tables.data_table(rows)
    with st.expander("Chẩn đoán dữ liệu (dùng khi biểu đồ trống)"):
        import pandas as pd
        dd = pd.DataFrame(rows)
        st.write(
            f"Số bản ghi nhận từ API: **{len(dd)}** · nguồn: {'MOCK' if config.USE_MOCK else config.API_URL}")
        st.write("Tham số gửi lên:", f.api() | {"limit": f.limit})
        st.write("Kiểu dữ liệu và số giá trị null mỗi cột:")
        st.dataframe(pd.DataFrame({"dtype": dd.dtypes.astype(
            str), "null": dd.isna().sum(), "mẫu": dd.iloc[0].astype(str)}))
        v = pd.to_numeric(dd["value"], errors="coerce")
        st.write(
            f"`value`: null/không phải số = {int(v.isna().sum())}, ≤ 0 = {int((v <= 0).sum())}, > 0 = {int((v > 0).sum())}")
        st.write("Bản ghi thô đầu tiên từ API:")
        st.json(rows[0])
with tab2:
    selected = map_c.render(rows, f, cm.get("center"))
    if selected:
        tables.popup(selected)
    else:
        st.caption("Click một điểm để xem popup chi tiết.")
with tab3:
    prediction.render(cities, h)
