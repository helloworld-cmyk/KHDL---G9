import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
import api_client
from api_client import ApiError

LISA_COLORS = {"HH": [215, 25, 28], "LL": [44, 123, 182], "HL": [
    253, 174, 97], "LH": [171, 217, 233], "Not Significant": [180, 180, 180]}
LISA_TEXT = {"HH": "HH – cao/cao", "LL": "LL – thấp/thấp", "HL": "HL – cao/thấp",
             "LH": "LH – thấp/cao", "Not Significant": "Không có ý nghĩa"}
CLUSTER_PAL = [[31, 119, 180], [255, 127, 14], [44, 160, 44],
               [214, 39, 40], [148, 103, 189], [140, 86, 75]]


def _color(df, mode):
    if mode == "Cluster" and "cluster_id" in df:
        return df["cluster_id"].apply(lambda c: [100, 100, 100] if pd.isna(c) else CLUSTER_PAL[int(c) % len(CLUSTER_PAL)])
    if mode == "LISA" and "lisa_quadrant" in df:
        return df["lisa_quadrant"].apply(lambda q: LISA_COLORS.get(q, [120, 120, 120]))
    lv = np.log10(df["value"].clip(lower=1))
    n = (lv - lv.min()) / (lv.max() - lv.min() + 1e-9)
    return n.apply(lambda x: [int(255 * x), int(80 * (1 - x)), int(255 * (1 - x))])


def _merge_layer(df, name, f):
    """Lấy layer theo cùng city/year, kiểm tra không lệch rồi ghép theo location_id."""
    try:
        recs = api_client.layer(name, f.api(), f.limit)
    except ApiError as e:
        # traffic layer vẫn giữ nguyên
        st.warning(f"Layer **{name}** không khả dụng ({e.code}): {e}")
        return df
    bad = [r for r in recs if (r.get("year") not in (None, f.year)) or (
        r.get("city") not in (None, f.city))]
    if bad:
        st.error(
            f"Layer {name} trả dữ liệu lệch city/year so với bộ lọc – bỏ qua layer này.")
        return df
    ldf = pd.DataFrame(recs)
    if ldf.empty or "location_id" not in ldf:
        st.info(f"Layer {name}: không có bản ghi cho bộ lọc này.")
        return df
    ldf["location_id"] = ldf["location_id"].astype(str)
    ldf = ldf.drop_duplicates("location_id")
    ldf = ldf[[c for c in ldf.columns if c ==
               "location_id" or c not in df.columns]]
    return df.merge(ldf, on="location_id", how="left")


def render(rows, f, center):
    df = pd.DataFrame(rows)
    df["location_id"] = df["location_id"].astype(str)
    st.subheader(f"Bản đồ — {f.label()}")
    on = [n for n, v in (("Cluster", f.show_cluster),
                         ("LISA", f.show_lisa)) if v]
    for name, v in (("clusters", f.show_cluster), ("lisa", f.show_lisa), ("graph", f.show_graph)):
        if v:
            df = _merge_layer(df, name, f)
    mode = st.radio("Tô màu theo", [
                    "Traffic (AADT)"] + [m for m in ("Cluster", "LISA") if m in on], horizontal=True)
    df["color"] = _color(df, mode)
    df["radius"] = (np.log10(df["value"].clip(lower=1)) * 25).clip(40, 160)
    df["tip"] = df.apply(
        lambda r: f"{r['location_id']} · {r['value']:,.0f} veh/day", axis=1)
    # NaN -> null để JSON hợp lệ; không đổi thành 0
    df = df.astype(object).where(df.notna(), None)
    layers = []
    if f.show_points:
        layers.append(pdk.Layer("ScatterplotLayer", df, id="traffic", get_position="[lon, lat]", get_fill_color="color",
                                get_radius="radius", pickable=True, opacity=.8, stroked=True,
                                get_line_color=[255, 255, 255], line_width_min_pixels=1))
    st.session_state.setdefault("map_nonce", 0)
    if st.button("Reset view"):
        st.session_state.map_nonce += 1
    # Team 7: center có thể null -> fit theo dữ liệu đã tải (không bịa center)
    if center is None:
        center = [float(df["lon"].astype(float).median()),
                  float(df["lat"].astype(float).median())]
    deck = pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(longitude=center[0], latitude=center[1], zoom=10),
                    map_style="light", tooltip={"text": "{tip}"})
    ev = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object",
                         key=f"map_{hash(f.key())}_{st.session_state.map_nonce}")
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
        st.markdown("".join(chip.format(tuple(c), f"Cluster {i}") for i, c in enumerate(
            CLUSTER_PAL[:5])), unsafe_allow_html=True)
    else:
        st.markdown(
            "Màu: xanh = AADT thấp → đỏ = AADT cao (thang log). Kích thước có giới hạn.")
