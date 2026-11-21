import pandas as pd
import plotly.express as px
import streamlit as st
import numpy as np


def _hist(df, t):
    """Histogram trên log10(AADT): tự chia bin, không dùng log-axis của plotly (dễ ra biểu đồ trống)."""
    v = pd.to_numeric(df["value"], errors="coerce")
    ok = v[v > 0]  # log không xác định với <=0; giá trị thiếu không bị đổi thành 0
    dropped = len(v) - len(ok)
    if ok.empty:
        st.info("Không có giá trị AADT dương để vẽ phân phối.")
        return
    counts, edges = np.histogram(np.log10(ok), bins=40)
    mid = (edges[:-1] + edges[1:]) / 2
    fig = px.bar(x=mid, y=counts, title=f"Phân phối AADT (thang log10) · {t}",
                 labels={"x": "AADT (xe/ngày)", "y": "Số bản ghi"})
    lo, hi = int(np.floor(edges[0])), int(np.ceil(edges[-1]))
    fig.update_xaxes(tickvals=list(range(lo, hi + 1)),
                     ticktext=[f"{10**k:,}" for k in range(lo, hi + 1)])
    fig.update_traces(width=float(edges[1] - edges[0]) * 0.95)
    st.plotly_chart(fig, width="stretch")
    if dropped:
        st.caption(
            f"Bỏ qua {dropped} bản ghi có AADT thiếu hoặc ≤ 0 (không vẽ được trên trục log).")


def _note(note, what):
    st.info(f"{what} chưa khả dụng: **{note[0]}** – {note[1]}")


def render(rows, eda, temporal, notes, f):
    df = pd.DataFrame(rows)
    st.caption(
        f"{f.label()} · metric_type={f.metric} · đơn vị vehicles_per_day")
    t = f"{f.city} {f.year} {f.metric}"
    a, b = st.columns(2)
    with a:
        _hist(df, t)
    b.plotly_chart(px.box(df, x="osm_type", y="value", log_y=True,
                   title=f"AADT theo osm_type · {t}"), width="stretch")
    c, d = st.columns(2)
    for col, name in zip((c, d), ("data_kind", "flow_scope")):
        counts = df[name].value_counts().reset_index()
        col.plotly_chart(px.bar(counts, x=name, y="count",
                         title=f"Breakdown {name}"), width="stretch")
    q = df["quality_flags"].explode().fillna("none").replace(
        "", "none").value_counts().reset_index()
    st.plotly_chart(px.bar(q, x="quality_flags", y="count",
                    title="Quality flags"), width="stretch")

    st.subheader("Thống kê EDA theo osm_type (Team 2)")
    if "eda" in notes:
        _note(notes["eda"], "EDA")
    else:
        e = pd.DataFrame(eda if isinstance(eda, list) else [
                         {"osm_type": k, **v} for k, v in eda.items()])
        st.dataframe(e.astype({c: "string" for c in e.columns if e[c].map(
            lambda x: isinstance(x, (dict, list))).any()}), width="stretch")

    st.subheader("Xu hướng theo năm (Team 3)")
    if "temporal" in notes:
        _note(notes["temporal"], "Temporal")
    elif temporal:
        tdf = pd.DataFrame(temporal)
        num = [c for c in tdf.columns if c !=
               "year" and pd.api.types.is_numeric_dtype(tdf[c])]
        if "year" in tdf and num:
            y = st.selectbox("Chỉ số hiển thị", num, index=num.index(
                "median_value") if "median_value" in num else 0)
            st.plotly_chart(px.line(tdf, x="year", y=y, markers=True,
                            title=f"{y} – {f.city} ({f.metric})"), width="stretch")
        st.dataframe(tdf, width="stretch")
    else:
        st.info("Không có chuỗi temporal cho bộ lọc này.")
