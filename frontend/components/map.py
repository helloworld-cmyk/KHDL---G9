import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
import api_client
import labels
import ui
from api_client import ApiError

LISA_COLORS = {"HH": [215, 25, 28], "LL": [44, 123, 182], "HL": [
    253, 174, 97], "LH": [171, 217, 233], "Not Significant": [180, 180, 180]}
LISA_TEXT = {"HH": "HH – cao/cao", "LL": "LL – thấp/thấp", "HL": "HL – cao/thấp",
             "LH": "LH – thấp/cao", "Not Significant": "Không có ý nghĩa"}
CLUSTER_PAL = [[31, 119, 180], [255, 127, 14], [44, 160, 44],
               [214, 39, 40], [148, 103, 189], [140, 86, 75]]


GRAPH_COLS = ["betweenness", "degree", "closeness", "density"]
GRAPH_LABELS = {"betweenness": "Betweenness (trung gian)",
                "degree": "Degree (bậc)", "closeness": "Closeness (gần)",
                "density": "Density (mật độ)"}
LAYER_LABELS = {"clusters": "Phân cụm", "lisa": "Điểm nóng LISA",
                "graph": "Trung tâm mạng lưới"}


def _color(df, mode, graph_col="betweenness"):
    if mode == "Graph" and graph_col in df:
        v = pd.to_numeric(df[graph_col], errors="coerce")
        n = (v - v.min()) / (v.max() - v.min() + 1e-9)
        return n.apply(lambda x: [150, 150, 150, 90] if pd.isna(x) else [int(255 * x), int(180 * (1 - x)), 120, 220])
    if mode == "Cluster" and "cluster_id" in df:
        return df["cluster_id"].apply(lambda c: [100, 100, 100] if pd.isna(c) else CLUSTER_PAL[int(c) % len(CLUSTER_PAL)])
    if mode == "LISA" and "lisa_quadrant" in df:
        # không có ý nghĩa: xám mờ; có ý nghĩa: màu đậm (tránh nhìn như "không có dữ liệu")
        return df["lisa_quadrant"].apply(lambda q: LISA_COLORS[q] + [255] if q in LISA_COLORS and q != "Not Significant"
                                         else [170, 170, 170, 70])
    lv = np.log10(df["value"].clip(lower=1))
    n = (lv - lv.min()) / (lv.max() - lv.min() + 1e-9)
    return n.apply(lambda x: [int(255 * x), int(80 * (1 - x)), int(255 * (1 - x))])


def _merge_layer(df, name, f):
    """Lấy layer theo cùng city/year, kiểm tra không lệch rồi ghép theo location_id."""
    try:
        recs = api_client.layer(name, f.api(), f.limit)
    except ApiError as e:
        # traffic layer vẫn giữ nguyên
        st.warning(f"Không tải được lớp **{LAYER_LABELS.get(name, name)}**: {e}")
        return df
    bad = [r for r in recs if (r.get("year") not in (None, f.year)) or (
        r.get("city") not in (None, f.city))]
    if bad:
        st.error(
            f"Lớp **{LAYER_LABELS.get(name, name)}** trả dữ liệu lệch thành phố/năm – bỏ qua lớp này.")
        return df
    ldf = pd.DataFrame(recs)
    if ldf.empty or "location_id" not in ldf:
        st.info(f"{LAYER_LABELS.get(name, name)}: không có dữ liệu cho bộ lọc này.")
        return df
    ldf["location_id"] = ldf["location_id"].astype(str)
    ldf = ldf.drop_duplicates("location_id")
    ldf = ldf[[c for c in ldf.columns if c ==
               "location_id" or c not in df.columns]]
    return df.merge(ldf, on="location_id", how="left")


def render(rows, f, center, caps=None):
    caps = caps or {}
    df = pd.DataFrame(rows)
    df["location_id"] = df["location_id"].astype(str)
    ui.section("Bản đồ", "Bật lớp phân tích để đổi cách tô màu; lớp chưa có dữ liệu sẽ được ẩn.")
    sp = bool(caps.get("spatial", True))
    gr_ok = bool(caps.get("graph", True))
    c1, c2, c3, c4 = st.columns(4)
    pts = c1.checkbox("Điểm đo", True, key="map_points",
                      help="Các trạm đo có toạ độ trên bản đồ.")
    cl = c2.checkbox("Phân cụm không gian", False, disabled=not sp, key="map_cluster",
                     help="Nhóm các trạm có đặc điểm lưu lượng tương tự."
                     if sp else "Lớp này chưa sẵn sàng cho dữ liệu hiện tại.")
    lisa = c3.checkbox("Điểm nóng LISA", False, disabled=not sp, key="map_lisa",
                       help="Cụm không gian có ý nghĩa thống kê (cao/cao, thấp/thấp…)."
                       if sp else "Lớp này chưa sẵn sàng cho dữ liệu hiện tại.")
    gr = c4.checkbox("Trung tâm mạng lưới", False, disabled=not gr_ok, key="map_graph",
                     help="Betweenness, degree, closeness trên mạng đường OSM."
                     if gr_ok else "Lớp này chưa sẵn sàng cho dữ liệu hiện tại.")
    on = [n for n, v in (("Cluster", cl), ("LISA", lisa), ("Graph", gr)) if v]
    for name, v in (("clusters", cl), ("lisa", lisa), ("graph", gr)):
        if v:
            df = _merge_layer(df, name, f)
    modes = ["AADT"] + on
    # mặc định chọn lớp phân tích đang bật (không để mặc định Traffic làm người dùng tưởng layer không có dữ liệu)
    mode_labels = {"AADT": "Lưu lượng", "Cluster": "Phân cụm",
                   "LISA": "Điểm nóng LISA", "Graph": "Trung tâm mạng lưới"}
    mode = st.radio("Tô màu theo", modes, index=len(modes) - 1,
                    format_func=lambda m: mode_labels.get(m, m),
                    horizontal=True,
                    key=f"colormode_{hash(f.key())}_{int(pts)}{int(cl)}{int(lisa)}{int(gr)}")
    graph_col = "betweenness"
    if mode == "Graph":
        cols = [c for c in GRAPH_COLS if c in df]
        graph_col = st.selectbox("Chỉ số mạng lưới", cols,
                                 format_func=lambda c: GRAPH_LABELS.get(c, c)) if cols else None
    needed = {"Cluster": "cluster_id",
              "LISA": "lisa_quadrant", "Graph": graph_col}.get(mode)
    if needed and needed not in df:
        st.warning(
            f"Chưa có dữ liệu cho lớp {mode_labels.get(mode, mode)} – đang tô theo lưu lượng.")
    df["color"] = _color(df, mode, graph_col or "betweenness")
    df["radius"] = (np.log10(df["value"].clip(lower=1)) * 25).clip(40, 160)
    if mode == "LISA" and "lisa_quadrant" in df:
        df.loc[df["lisa_quadrant"].isin(LISA_COLORS) & (
            df["lisa_quadrant"] != "Not Significant"), "radius"] *= 1.8
    df["tip"] = df.apply(
        lambda r: f"{r['location_id']} · {r['value']:,.0f} xe/ngày", axis=1)
    # NaN -> null để JSON hợp lệ; không đổi thành 0
    df = df.astype(object).where(df.notna(), None)
    # Cluster/LISA/Graph là cách tô màu cho các điểm traffic, nên cần lớp điểm để vẽ ngay cả khi "Traffic points" tắt
    if not (pts or on):
        st.info(
            "Chưa bật lớp nào. Hãy bật **Điểm đo** hoặc một lớp phân tích ở phía trên.")
        return None
    if not pts:
        st.caption(
            "Điểm đo đang tắt – các điểm hiển thị được tô màu theo lớp phân tích đã bật.")
    layers = [pdk.Layer("ScatterplotLayer", df, id="traffic", get_position="[lon, lat]", get_fill_color="color",
                        get_radius="radius", pickable=True, opacity=.8, stroked=True,
                        get_line_color=[255, 255, 255], line_width_min_pixels=1)]
    st.session_state.setdefault("map_nonce", 0)
    if st.button("Đặt lại góc nhìn"):
        st.session_state.map_nonce += 1
    # center có thể null -> fit theo dữ liệu đã tải (không bịa center)
    if center is None:
        center = [float(df["lon"].astype(float).median()),
                  float(df["lat"].astype(float).median())]
    deck = pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(longitude=center[0], latitude=center[1], zoom=10),
                    map_style="light", tooltip={"text": "{tip}"})
    ev = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object",
                         # đổi chế độ màu thì dựng lại bản đồ
                         key=f"map_{hash(f.key())}_{mode}_{graph_col}_{int(pts)}{int(cl)}{int(lisa)}{int(gr)}_{st.session_state.map_nonce}")
    _legend(mode)
    st.caption(
        "Nền: © OpenStreetMap contributors / CARTO. Nếu tile lỗi, điểm vẫn hiển thị trên nền trắng.")
    sel = ((ev.selection or {}).get("objects", {})
           or {}).get("traffic") if ev else None
    return sel[0] if sel else None


def _legend(mode):
    chip = "<span style='background:rgb{};padding:2px 8px;border-radius:4px;color:#fff;margin-right:4px'>{}</span>"
    if mode == "LISA":
        st.markdown("".join(chip.format(
            tuple(c), LISA_TEXT[k]) for k, c in LISA_COLORS.items()), unsafe_allow_html=True)
    elif mode == "Cluster":
        st.markdown("".join(chip.format(tuple(c), f"Nhóm {i}") for i, c in enumerate(
            CLUSTER_PAL[:5])), unsafe_allow_html=True)
    elif mode == "Graph":
        st.markdown(
            "Màu: xanh lục = chỉ số thấp → đỏ = cao. Xám mờ = thiếu giá trị (không phải 0).")
    else:
        st.markdown(
            "Màu: xanh = lưu lượng thấp → đỏ = cao (thang log). Kích thước có giới hạn.")
