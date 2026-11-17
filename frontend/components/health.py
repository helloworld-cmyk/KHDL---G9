"""Sức khỏe trạm.

Phát hiện trạm có biến động năm-qua-năm bất thường so với chính thành phố:
z-score của Δlog(AADT) so với trung vị/MAD của thành phố, kèm các cờ chất
lượng từ bước kiểm toán dữ liệu. Đây là danh sách *cần kiểm tra*, không phải kết luận
trạm sai: AADT ≠ ùn tắc và bất thường thống kê ≠ lỗi dữ liệu.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import api_client
import labels
import ui
from api_client import ApiError
from formatters import fmt

KEYS = ["location_id", "direction", "metric_type"]

FLAG_TEXT = {
    "carried_forward": "mang số liệu sang",
    "same_value_copies": "bản sao cùng giá trị",
    "station_moved": "trạm có thể đã di chuyển",
    "single_day_count_expanded": "đếm 1 ngày rồi mở rộng",
    "derived_from_neighbour": "suy ra từ trạm lân cận",
    "multi_geometry_id": "nhiều geometry",
    "duplicate_key": "trùng khoá",
}


def flag_text(flag: str) -> str:
    return FLAG_TEXT.get(flag, flag)


def _to_frame(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows or [])
    if df.empty:
        return pd.DataFrame(columns=[*KEYS, "value", "quality_flags", "osm_name",
                                     "osm_type", "lon", "lat"])
    for col in ("osm_name", "osm_type", "quality_flags", "lon", "lat"):
        if col not in df.columns:
            df[col] = None
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    df = df[df["value"] > 0]
    df = df.drop_duplicates(KEYS)
    return df


def compute(cur_rows, prev_rows, threshold: float = 3.5) -> pd.DataFrame:
    """Ghép hai năm và tính Δlog, z-score, cờ. Trả DataFrame rỗng nếu thiếu khóa."""
    cur, prev = _to_frame(cur_rows), _to_frame(prev_rows)
    if prev.empty:
        return pd.DataFrame()
    merged = cur.merge(prev[KEYS + ["value"]], on=KEYS, how="inner",
                       suffixes=("", "_prev"))
    merged = merged[(merged["value"] > 0) & (merged["value_prev"] > 0)].copy()
    if merged.empty:
        return merged
    merged["delta_log"] = np.log1p(merged["value"]) - np.log1p(merged["value_prev"])
    median = float(merged["delta_log"].median())
    mad = float((merged["delta_log"] - median).abs().median())
    # MAD is collapsed by carried_forward rows (Δlog = 0) in UK cities, which makes
    # z explode. Floor the scale at ~3% log change so a z of 3.5 means a real move.
    scale = max(0.6745 * mad, 0.03)
    merged["z"] = (merged["delta_log"] - median) / scale
    merged["pct_change"] = np.expm1(merged["delta_log"]) * 100.0
    merged["flagged"] = merged["z"].abs() >= threshold
    merged["flags"] = merged["quality_flags"].apply(
        lambda v: list(v) if isinstance(v, (list, tuple)) else [])
    merged["signal"] = np.where(merged["z"] >= threshold, "Tăng",
                                np.where(merged["z"] <= -threshold, "Giảm", "—"))
    return merged


@st.cache_data(ttl=600, show_spinner=False)
def load_pair(city: str, year: int, metric: str, flow, ml_only: bool, limit: int):
    def fetch(y):
        rows, _ = api_client.traffic(
            {"city": city, "year": y, "metric_type": metric,
             "flow_scope": flow, "ml_only": ml_only}, limit=limit)
        return rows
    return fetch(year), (fetch(year - 1) if year > 1900 else [])


def _scatter(df: pd.DataFrame) -> go.Figure:
    normal, flagged = df[~df["flagged"]], df[df["flagged"]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=normal["value_prev"], y=normal["value"], mode="markers", name="Ổn định",
        marker=dict(size=7, color="rgba(30, 64, 175, .38)", line=dict(width=0)),
        customdata=np.stack([normal["location_id"], normal["osm_name"].fillna(""),
                             normal["pct_change"]], axis=-1),
        hovertemplate="<b>%{customdata[0]}</b> %{customdata[1]}<br>"
                      "%{x:,.0f} → %{y:,.0f} xe/ngày<br>Δ %{customdata[2]:+.1f}%<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=flagged["value_prev"], y=flagged["value"], mode="markers",
        name="Cần kiểm tra",
        marker=dict(size=11, color=ui.ACCENT, symbol="diamond",
                    line=dict(width=1.2, color="#FFFFFF")),
        customdata=np.stack([flagged["location_id"], flagged["osm_name"].fillna(""),
                             flagged["pct_change"], flagged["z"]], axis=-1),
        hovertemplate="<b>%{customdata[0]}</b> %{customdata[1]}<br>"
                      "%{x:,.0f} → %{y:,.0f} xe/ngày<br>Δ %{customdata[2]:+.1f}% · z=%{customdata[3]:.1f}"
                      "<extra></extra>",
    ))
    lo = float(min(df["value_prev"].min(), df["value"].min()))
    hi = float(max(df["value_prev"].max(), df["value"].max()))
    fig.add_trace(go.Scatter(
        x=[lo, hi], y=[lo, hi], mode="lines", name="Không đổi",
        line=dict(color="#94A3B8", width=1, dash="dash"), hoverinfo="skip",
    ))
    lo_exp = int(np.floor(np.log10(max(lo, 1))))
    hi_exp = int(np.ceil(np.log10(max(hi, 10))))
    ticks = [10 ** k for k in range(lo_exp, hi_exp + 1)]
    labels = [f"{v/1_000_000:.0f}M" if v >= 1_000_000 else
              (f"{v/1_000:.0f}k" if v >= 1_000 else f"{v:.0f}") for v in ticks]
    for axis in (fig.update_xaxes, fig.update_yaxes):
        axis(type="log", tickvals=ticks, ticktext=labels,
             minor=dict(ticks="", showgrid=False))
    fig.update_xaxes(title="Năm trước · xe/ngày")
    fig.update_yaxes(title="Năm nay · xe/ngày")
    fig.update_layout(
        title="AADT năm trước và năm nay (thang log)", showlegend=True,
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
        margin=dict(l=8, r=8, t=44, b=52),
    )
    return fig


def _signals_html(df: pd.DataFrame) -> str:
    top = df[df["flagged"]].sort_values("z", key=lambda s: s.abs(), ascending=False).head(6)
    if top.empty:
        return ('<div class="card"><p class="section-sub" style="margin:0">'
                "Không có trạm nào vượt ngưỡng ở bộ lọc hiện tại.</p></div>")
    items = []
    for _, r in top.iterrows():
        name = r["osm_name"] if isinstance(r["osm_name"], str) and r["osm_name"] else r["location_id"]
        meta = labels.osm_type_label(r["osm_type"]) if isinstance(r["osm_type"], str) and r["osm_type"] else ""
        cls = "up" if r["z"] > 0 else "down"
        items.append(
            f'<li><span class="signal-name">{ui.esc(name)}'
            f'{" · " + ui.esc(meta) if meta else ""}</span>'
            f'<span class="signal-meta"><span class="signal-delta {cls}">'
            f'{r["pct_change"]:+.1f}%</span> · z {r["z"]:+.1f}</span></li>'
        )
    return f'<div class="card"><ul class="signal-list">{"".join(items)}</ul>' \
           f'<p class="section-sub" style="margin:.6rem 0 0">Xếp theo |z| · {len(df[df["flagged"]])} trạm cần kiểm tra</p></div>'


def _table(df: pd.DataFrame) -> None:
    show = df.assign(
        Trạm=df["location_id"].astype(str),
        **{"Loại đường": df.apply(
            lambda r: r["osm_name"] if isinstance(r["osm_name"], str) and r["osm_name"]
            else labels.osm_type_label(r["osm_type"]) if isinstance(r["osm_type"], str)
            else "—", axis=1)},
        **{"Năm trước": df["value_prev"].round(0),
           "Năm nay": df["value"].round(0),
           "Δ %": df["pct_change"].round(1),
           "z-score": df["z"].round(1),
           "Tín hiệu": df["signal"],
           "Cờ chất lượng": df["flags"].apply(
               lambda f: ", ".join(flag_text(x) for x in f) if f else "—")},
    )
    cols = ["Trạm", "Loại đường", "Năm trước", "Năm nay", "Δ %", "z-score", "Tín hiệu", "Cờ chất lượng"]
    event = st.dataframe(
        show[cols], hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-row", key="health_table",
        column_config={
            "Năm trước": st.column_config.NumberColumn(format="%.0f"),
            "Năm nay": st.column_config.NumberColumn(format="%.0f"),
            "Δ %": st.column_config.NumberColumn(format="%.1f"),
            "z-score": st.column_config.NumberColumn(format="%.1f"),
        },
    )
    try:
        picked = (event.selection or {}).get("rows", []) if event else []
    except AttributeError:
        picked = []
    if picked:
        row = show.iloc[picked[0]]
        flags = row["Cờ chất lượng"]
        chips = ui.chip(flags) if flags != "—" else ui.chip("không có cờ", "good")
        ui.card(
            f'<div class="kpi-label">Chi tiết trạm</div>'
            f'<div style="font-family:var(--mono);font-size:1.1rem;margin:.15rem 0 .35rem">'
            f'{ui.esc(row["Trạm"])} · {ui.esc(row["Loại đường"])}</div>'
            f'<div style="color:var(--muted);font-size:.86rem;line-height:1.6">'
            f'Năm trước <b>{row["Năm trước"]:,.0f}</b> → năm nay <b>{row["Năm nay"]:,.0f}</b> xe/ngày '
            f'({row["Δ %"]:+.1f}%, z-score={row["z"]:+.1f}).</div>'
            f'<div style="margin-top:.5rem">{chips}</div>',
        )
    else:
        st.caption("Chọn một dòng trong bảng để xem chi tiết trạm.")


def render(f, city_meta) -> None:
    ui.section(
        "Sức khỏe trạm",
        "Trạm nào thay đổi bất thường so với chính thành phố? So sánh mức thay đổi "
        "của từng trạm với mức thay đổi điển hình của thành phố, kèm các cờ chất lượng.",
    )
    if f.year <= int(city_meta.get("year_min", 0)):
        ui.empty("Không có năm trước để so sánh",
                 f"{f.city} bắt đầu từ {city_meta.get('year_min')}; hãy chọn năm lớn hơn.")
        return

    try:
        cur_rows, prev_rows = load_pair(f.city, f.year, f.metric, f.flow, f.ml_only, f.limit)
    except ApiError as e:
        st.error(f"**{e.code}** – {e}")
        return

    if len(cur_rows) >= f.limit or len(prev_rows) >= f.limit:
        st.warning(f"Đã chạm giới hạn {f.limit} bản ghi: danh sách có thể chưa đủ toàn thành phố.")

    threshold = st.slider("Ngưỡng |z| để gắn cờ", 2.0, 5.0, 3.5, 0.25,
                          help="Càng nhỏ càng nhạy; mặc định 3.5 tương đương ~3 độ lệch chuẩn.")
    df = compute(cur_rows, prev_rows, threshold)
    if df.empty:
        ui.empty("Không ghép được hai năm",
                 f"Không có trạm nào xuất hiện ở cả {f.year - 1} và {f.year} với bộ lọc hiện tại.")
        return

    n = len(df)
    flagged = int(df["flagged"].sum())
    share = flagged / n if n else 0.0
    median_pct = float(df["pct_change"].median())
    kinds = pd.Series([r.get("data_kind") for r in cur_rows]).value_counts(normalize=True)
    parts = []
    if kinds.get("provider_estimated", 0) > 0.2:
        parts.append(f"{kinds['provider_estimated'] * 100:.0f}% là ước tính của nhà cung cấp")
    if kinds.get("modelled", 0) > 0.2:
        parts.append(f"{kinds['modelled'] * 100:.0f}% là số liệu mô hình")
    if parts:
        st.caption("Lưu ý: " + " và ".join(parts) +
                   " — biến động có thể phản ánh cách ước tính, không chỉ giao thông thực tế.")
    ui.kpis([
        {"label": "Trạm so sánh được", "value": fmt(n), "note": f"{f.year - 1} → {f.year}"},
        {"label": "Trạm cần kiểm tra", "value": fmt(flagged), "tone": "accent",
         "note": f"|z| ≥ {threshold:.2f}"},
        {"label": "Tỷ lệ cần kiểm tra", "value": f"{share * 100:.1f}%",
         "tone": "bad" if share >= 0.1 else "good",
         "note": "trong số trạm so sánh được"},
        {"label": "Thay đổi trung vị", "value": f"{median_pct:+.1f}%",
         "note": "so với năm trước"},
    ])

    left, right = st.columns([1.65, 1], gap="medium")
    with left:
        ui.section("Phân tán năm trước → năm nay")
        ui.chart(_scatter(df), height=380)
        st.caption("Mỗi điểm là một trạm. Càng xa đường chéo, mức thay đổi càng lớn; "
                   "hình thoi là trạm cần kiểm tra.")
    with right:
        ui.section("Tín hiệu nổi bật")
        st.markdown(_signals_html(df), unsafe_allow_html=True)

    ui.section("Danh sách trạm", "Bảng đầy đủ của bộ lọc; chọn một dòng để xem chi tiết.")
    c1, c2, c3 = st.columns([1.2, 1, 1])
    only_flagged = c1.checkbox("Chỉ hiện trạm cần kiểm tra", value=True,
                               help="Bỏ chọn để xem toàn bộ trạm so sánh được.")
    direction = c2.selectbox("Hướng thay đổi", ["Tất cả", "Tăng", "Giảm"],
                             help="Lọc theo dấu của Δlog.")
    has_flag = c3.checkbox("Chỉ trạm có cờ chất lượng", value=False,
                           help="carried_forward, same_value_copies, station_moved…")

    view = df
    if only_flagged:
        view = view[view["flagged"]]
    if direction != "Tất cả":
        view = view[view["signal"] == direction]
    if has_flag:
        view = view[view["flags"].map(bool)]
    view = view.sort_values("z", key=lambda s: s.abs(), ascending=False)

    if view.empty:
        ui.empty("Không có trạm phù hợp",
                 "Thử giảm ngưỡng |z|, bỏ lọc 'chỉ trạm cần kiểm tra' hoặc đổi hướng thay đổi.")
    else:
        _table(view.head(500))

    with st.expander("Cách tính và cách đọc"):
        st.markdown(
            "**Công thức.** Δlog = log(1 + AADT năm nay) − log(1 + AADT năm trước). "
            "Mỗi trạm được so với **trung vị và MAD** của Δlog trong cùng thành phố, cùng năm: "
            "`z = (Δlog − median) / scale`; scale = max(0,6745 × MAD, 0,03). "
            "Sàn 0,03 giữ z không bùng nổ khi phần lớn Δlog = 0 do `carried_forward`. "
            "|z| ≥ ngưỡng thì gắn cờ.\n\n"
            "**Cờ chất lượng** được gắn trong bước kiểm toán dữ liệu: `carried_forward` (số liệu mang sang từ năm trước), "
            "`same_value_copies` (nhiều bản ghi cùng giá trị), `station_moved` (trạm có thể đã di chuyển), "
            "`single_day_count_expanded` (đếm một ngày rồi mở rộng), `derived_from_neighbour` (suy ra từ trạm lân cận).\n\n"
            "**Cách đọc.** Đây là danh sách *cần kiểm tra*, không phải kết luận trạm sai: biến động lớn có thể do "
            "thi công, thay đổi đếm, hoặc lỗi dữ liệu. AADT là lưu lượng trung bình ngày — không phải ùn tắc, "
            "và một trạm bất thường không suy ra được quan hệ nhân quả."
        )
