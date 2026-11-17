import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import labels
import ui

TREND_LABELS = {
    "median_value": "Trung vị AADT",
    "mean_value": "Trung bình AADT",
    "n_locations": "Số điểm đo",
    "n_observations": "Số quan sát",
    "mean": "Trung bình",
    "median": "Trung vị",
}


def _hist(df, t):
    """Histogram trên log10(AADT): tự chia bin, không dùng log-axis của plotly (dễ ra biểu đồ trống)."""
    v = pd.to_numeric(df["value"], errors="coerce")
    ok = v[v > 0]  # log không xác định với <=0; giá trị thiếu không bị đổi thành 0
    dropped = len(v) - len(ok)
    if ok.empty:
        st.info("Không có giá trị lưu lượng dương để vẽ phân phối.")
        return
    counts, edges = np.histogram(np.log10(ok), bins=40)
    mid = (edges[:-1] + edges[1:]) / 2
    fig = px.bar(x=mid, y=counts, title=f"Phân phối lưu lượng (thang log10) · {t}",
                 labels={"x": "Lưu lượng (xe/ngày)", "y": "Số điểm đo"})
    lo, hi = int(np.floor(edges[0])), int(np.ceil(edges[-1]))
    fig.update_xaxes(tickvals=list(range(lo, hi + 1)),
                     ticktext=[f"{10**k:,}" for k in range(lo, hi + 1)])
    fig.update_traces(width=float(edges[1] - edges[0]) * 0.95,
                      marker_color=ui.PRIMARY, marker_line_width=0)
    ui.chart(fig, height=330)
    if dropped:
        st.caption(
            f"Bỏ qua {dropped} bản ghi thiếu hoặc có lưu lượng ≤ 0 (không vẽ được trên trục log).")


def _note(note, what):
    st.info(f"{what} chưa khả dụng cho bộ lọc này.")


def render(rows, eda, temporal, notes, f):
    df = pd.DataFrame(rows)
    st.caption(f"{f.city} · {f.year} · {labels.metric_label(f.metric)} · xe/ngày")
    t = f"{f.city} {f.year}"
    a, b = st.columns(2)
    with a:
        _hist(df, t)
    top = df["osm_type"].value_counts().head(6).index
    box_df = df.assign(road=[
        labels.osm_type_label(v) if v in top else "Khác" for v in df["osm_type"]])
    order = [labels.osm_type_label(v) for v in top] + ["Khác"]
    fig = px.box(box_df, x="road", y="value", log_y=True,
                 title=f"Lưu lượng theo loại đường · {t}",
                 labels={"road": "Loại đường OSM", "value": "Lưu lượng (xe/ngày)"},
                 color_discrete_sequence=[ui.PRIMARY])
    fig.update_xaxes(categoryorder="array", categoryarray=order)
    ticks = [10 ** k for k in range(0, 7)]
    labels_ticks = ["1", "10", "100", "1k", "10k", "100k", "1M"]
    fig.update_yaxes(type="log", tickvals=ticks, ticktext=labels_ticks,
                     minor=dict(ticks="", showgrid=False))
    with b:
        ui.chart(fig, height=330)
        st.caption("6 loại đường phổ biến nhất; các loại còn lại gộp vào “Khác”.")

    c, d = st.columns(2)
    for col, name, title in ((c, "data_kind", "Cơ cấu nguồn dữ liệu"),
                             (d, "flow_scope", "Cơ cấu phạm vi đo")):
        counts = df[name].value_counts().reset_index()
        fn = labels.data_kind_label if name == "data_kind" else labels.flow_label
        counts[name] = counts[name].map(fn)
        fig = px.bar(counts, x=name, y="count", title=title,
                     labels={"count": "Số bản ghi"},
                     color_discrete_sequence=[ui.PRIMARY])
        with col:
            ui.chart(fig, height=300)

    q = df["quality_flags"].explode().fillna("none").replace(
        "", "none").value_counts().reset_index()
    fig = px.bar(q, x="quality_flags", y="count", title="Cờ chất lượng",
                 labels={"count": "Số bản ghi", "quality_flags": "Loại cờ"},
                 color_discrete_sequence=[ui.ACCENT])
    ui.chart(fig, height=280)

    st.subheader("Phân bố theo loại đường")
    if "eda" in notes:
        _note(notes["eda"], "Thống kê mô tả")
    else:
        e = pd.DataFrame(eda if isinstance(eda, list) else [
                         {"osm_type": k, **v} for k, v in eda.items()])
        st.dataframe(e.astype({c: "string" for c in e.columns if e[c].map(
            lambda x: isinstance(x, (dict, list))).any()}), width="stretch")

    st.subheader("Xu hướng theo năm")
    if "temporal" in notes:
        _note(notes["temporal"], "Dữ liệu xu hướng")
    elif temporal:
        tdf = pd.DataFrame(temporal)
        num = [c for c in tdf.columns if c !=
               "year" and pd.api.types.is_numeric_dtype(tdf[c])]
        if "year" in tdf and num:
            y = st.selectbox("Chỉ số hiển thị", num,
                             index=num.index("median_value") if "median_value" in num else 0,
                             format_func=lambda v: TREND_LABELS.get(v, v))
            fig = px.line(tdf, x="year", y=y, markers=True,
                          title=f"{TREND_LABELS.get(y, y)} theo năm · {f.city}",
                          color_discrete_sequence=[ui.PRIMARY])
            fig.update_traces(line=dict(width=2.5), marker=dict(size=6))
            ui.chart(fig, height=320)
        st.dataframe(tdf, width="stretch")
    else:
        st.info("Không có dữ liệu xu hướng cho bộ lọc này.")
