import re

import streamlit as st

import api_client
import config
import labels
import ui
from api_client import ApiError
from components import (charts, compare, health, kpi, map as map_c, pipeline,
                        prediction, sidebar, tables)
from formatters import data_fingerprint
from timeutil import fmt_vn

st.set_page_config(page_title="AADT · 35 thành phố châu Âu", layout="wide")
ui.inject_css()

ERR_HINT = {
    "connection": "Không kết nối được máy chủ dữ liệu. Kiểm tra kết nối rồi thử lại.",
    "artifact_unavailable": "Dữ liệu phân tích cho mục này chưa sẵn sàng.",
    "model_not_loaded": "Mô hình dự báo chưa sẵn sàng.",
    "invalid_filter": "Bộ lọc chưa hợp lệ.",
    "city_not_found": "Không tìm thấy thành phố.",
    "location_not_found": "Không tìm thấy điểm đo.",
    "limit_too_large": "Số điểm vượt giới hạn cho phép.",
    "invalid_prediction_input": "Thông tin dự báo chưa hợp lệ.",
    "internal_error": "Máy chủ gặp lỗi. Vui lòng thử lại.",
}

ANALYTIC_LABELS = {
    "eda": "thống kê mô tả",
    "temporal": "xu hướng theo năm",
    "spatial": "lớp không gian",
    "graph": "mạng lưới đường",
    "predict": "dự báo",
}


def show_error(e: ApiError):
    st.error(f"**{ERR_HINT.get(e.code, 'Không tải được dữ liệu')}**")
    detail = re.sub(r"\bTeam\s+\d+\b", "mô-đun dữ liệu", str(e), flags=re.I).strip()
    if detail:
        with st.expander("Chi tiết kỹ thuật"):
            st.code(detail)


@st.cache_data(ttl=600, show_spinner="Đang nạp danh sách thành phố...")
def load_meta(api_url, mock, fingerprint):  # fingerprint đổi (dữ liệu đổi) thì tự tải lại
    return api_client.cities()


@st.cache_data(ttl=300, show_spinner="Đang tải dữ liệu...")
def load_data(key, fingerprint, _f):  # key = toàn bộ filter -> cache key
    rows, meta = api_client.traffic(_f.api(), limit=_f.limit)
    out, notes = {"rows": rows, "meta": meta}, {}
    for name, fn in (("eda", api_client.eda), ("temporal", api_client.temporal)):
        try:
            out[name] = fn(_f.api())
        except ApiError as e:  # một mô-đun thiếu không làm sập cả dashboard
            out[name], notes[name] = None, (e.code, str(e))
    out["notes"] = notes
    return out


if config.USE_MOCK:
    st.warning("Đang chạy dữ liệu mô phỏng – chỉ dùng khi phát triển giao diện.")
try:
    h = api_client.health()
    cities = load_meta(config.API_URL, config.USE_MOCK, data_fingerprint(h))
except ApiError as e:
    show_error(e)
    st.stop()

status = str(h.get("status", "unknown"))
predict_ok = bool(h.get("capabilities", {}).get("predict")) and bool(h.get("model_loaded"))
year_min = min(int(c.get("year_min", 0)) for c in cities)
year_max = max(int(c.get("year_max", 0)) for c in cities)
ui.hero(
    "Web GIS · Giao thông đô thị",
    "Lưu lượng AADT trên 35 thành phố châu Âu",
    "Dữ liệu lưu lượng theo ngày cho 35 thành phố, 2015–2025. Bản đồ, thống kê và "
    "kiểm toán chất lượng"
    + (" cùng dự báo" if predict_ok else "")
    + " trong cùng một giao diện.",
    [
        {"label": "Thành phố", "value": str(h.get("cities_loaded") or len(cities))},
        {"label": "Giai đoạn", "value": f"{year_min}–{year_max}"},
        {"label": "Bản ghi", "value": f"{int(h.get('rows_loaded') or 0):,}"},
        {"label": "Đơn vị", "value": "xe/ngày"},
    ],
)

if status != "ok":
    missing = h.get("missing_artifacts") or []
    caps = sorted({ANALYTIC_LABELS.get(m.get("capability"), m.get("capability"))
                   for m in missing if isinstance(m, dict) and m.get("capability")})
    st.warning(
        "Một số phân tích chưa sẵn sàng"
        + (f": {', '.join(caps)}." if caps else ".")
        + " Dữ liệu lưu lượng và sức khỏe trạm vẫn dùng bình thường.")
if h.get("pipeline_status") == "failed":
    st.warning(f"Lần chạy pipeline gần nhất **bị lỗi**. Dashboard đang hiển thị dữ liệu của lần chạy thành công gần nhất "
               f"({fmt_vn(h.get('last_updated'))}). Chi tiết ở tab **Tình trạng pipeline**.")
st.sidebar.caption(
    f"API {h.get('status')} · data_version {h.get('data_version')} · {h.get('rows_loaded')} rows")

f = sidebar.render(cities, h)
sidebar.render_freshness(h)
cm = next(c for c in cities if c["city"] == f.city)
tab_names = ["Tổng quan", "Bản đồ", "So sánh", "Sức khỏe trạm", "Tình trạng pipeline"] + (
    ["Dự báo"] if predict_ok else [])
tab_objs = st.tabs(tab_names)
tab1, tab2, tab3, tab4, tab5 = tab_objs[:5]
with tab5:  # đặt trước bước tải dữ liệu để vẫn xem được khi bộ lọc hiện tại không có dữ liệu
    pipeline.render(h)

try:
    d = load_data(f.key(), data_fingerprint(h), f)
except ApiError as e:
    show_error(e)
    st.stop()
rows = d["rows"]
if not rows:
    st.info("Không có dữ liệu với bộ lọc này.")
    if st.button("Đặt lại bộ lọc"):
        st.session_state.clear()
        st.rerun()
    st.stop()
if d["meta"].get("unit") != config.EXPECTED_UNIT:
    st.warning(
        f"Dữ liệu trả về dùng đơn vị '{d['meta'].get('unit')}', khác đơn vị chuẩn "
        f"{config.EXPECTED_UNIT}.")
if any(r["city"] != f.city or r["year"] != f.year or r["metric_type"] != f.metric
       or (f.flow and r["flow_scope"] != f.flow) for r in rows):
    st.error("Dữ liệu trả về không khớp bộ lọc. Dừng hiển thị để tránh trộn số liệu.")
    st.stop()

with tab1:
    ui.section(
        f"{f.city} · {f.year}",
        f"{labels.metric_label(f.metric)} · "
        f"{labels.flow_label(f.flow) if f.flow else 'Mọi phạm vi đo'}. "
        "Quy mô mẫu, phân bố lưu lượng và chất lượng ghép OpenStreetMap.",
    )
    msgs = [w for k, w in config.DATA_KIND_WARNINGS.items()
            if any(r["data_kind"] == k for r in rows)]
    flags = {x for r in rows for x in r["quality_flags"]}
    msgs += [w for k, w in config.QUALITY_FLAG_WARNINGS.items() if k in flags]
    notes = list(dict.fromkeys(x for x in msgs if x))
    if notes:
        st.warning("  \n".join(f"- {m}" for m in notes))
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
    selected = map_c.render(rows, f, cm.get("center"), h.get("capabilities", {}))
    if selected:
        tables.popup(selected)
    else:
        st.caption("Nhấn vào một điểm trên bản đồ để xem chi tiết.")
with tab3:
    compare.render(cities)
with tab4:
    health.render(f, cm)
if predict_ok:
    with tab_objs[5]:
        prediction.render(cities, h)
