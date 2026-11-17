"""So sánh hai thành phố trong cùng một năm.

Chỉ so sánh khi hai thành phố có cùng năm và cùng chỉ tiêu. Mọi con số đều
kèm số điểm đo để người xem thấy độ tin cậy; chênh lệch có thể phản ánh cách
thu thập dữ liệu khác nhau, không chỉ giao thông khác nhau.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import api_client
import config
import labels
import ui
from api_client import ApiError

MAX_POINTS = config.HARD_LIMIT


@st.cache_data(ttl=600, show_spinner=False)
def _load(city: str, year: int, metric: str, clean: bool) -> pd.DataFrame:
    rows, _ = api_client.traffic(
        {"city": city, "year": year, "metric_type": metric, "ml_only": clean},
        limit=MAX_POINTS)
    df = pd.DataFrame(rows or [])
    if df.empty:
        return df
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df[df["value"] > 0].copy()


def _stats(df: pd.DataFrame) -> dict:
    v = df["value"]
    matched = (df["osm_match_status"] == "matched").mean() if "osm_match_status" in df else np.nan
    observed = (df["data_kind"] == "observed").mean() if "data_kind" in df else np.nan
    return {
        "n": int(len(df)),
        "median": float(v.median()),
        "mean": float(v.mean()),
        "p10": float(v.quantile(0.10)),
        "p90": float(v.quantile(0.90)),
        "osm": float(matched),
        "clean": float(df["ml_label_ok"].mean()) if "ml_label_ok" in df else np.nan,
        "lanes_missing": float(df["osm_lanes"].isna().mean()) if "osm_lanes" in df else np.nan,
        "speed_missing": float(df["osm_maxspeed"].isna().mean()) if "osm_maxspeed" in df else np.nan,
        "estimated": float(1 - observed),
    }


def _fmt_num(v) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:,.0f}"


def _fmt_pct(v) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v * 100:.1f}%"


def _rel(a, b):
    if a in (None, 0) or (isinstance(a, float) and np.isnan(a)):
        return None
    return (b - a) / a * 100


def _delta_html(value, suffix="%") -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return '<span class="cmp-delta muted">—</span>'
    return f'<span class="cmp-delta">{value:+.1f}{suffix}</span>'


def _row(label, a, b, delta) -> str:
    return (f'<tr><td class="cmp-label">{ui.esc(label)}</td>'
            f'<td class="num a">{a}</td><td class="num b">{b}</td>'
            f'<td class="num">{delta}</td></tr>')


def _city_card(name: str, meta: dict, which: str) -> str:
    return (
        f'<div class="cmp-city {which}">'
        f'<div class="cmp-kicker">Thành phố {"A" if which == "a" else "B"}</div>'
        f'<div class="cmp-name">{ui.esc(name)}</div>'
        f'<div class="cmp-meta">{_fmt_num(meta["n"])} điểm đo · trung vị '
        f'{_fmt_num(meta["median"])} xe/ngày</div></div>'
    )


def _dist_chart(dfa, dfb, name_a, name_b) -> go.Figure:
    lo = np.floor(min(dfa["value"].min(), dfb["value"].min()))
    hi = np.ceil(max(dfa["value"].max(), dfb["value"].max()))
    lo, hi = max(lo, 1), max(hi, 10)
    step = (np.log10(hi) - np.log10(lo)) / 36 or 0.2
    fig = go.Figure()
    for df, name, color in ((dfa, name_a, ui.PRIMARY), (dfb, name_b, ui.ACCENT)):
        fig.add_trace(go.Histogram(
            x=np.log10(df["value"]), name=name, histnorm="percent",
            marker_color=color, opacity=0.55,
            xbins=dict(start=np.log10(lo), end=np.log10(hi), size=step),
        ))
        fig.add_vline(x=np.log10(df["value"].median()), line_dash="dash",
                      line_color=color, line_width=1.5, opacity=0.8)
    lo_k = int(np.floor(np.log10(lo)))
    hi_k = int(np.ceil(np.log10(hi)))
    fig.update_xaxes(tickvals=list(range(lo_k, hi_k + 1)),
                     ticktext=[f"{10 ** k:,}" for k in range(lo_k, hi_k + 1)],
                     title="Lưu lượng (xe/ngày, thang log)")
    fig.update_yaxes(title="% số điểm")
    fig.update_layout(barmode="overlay", title="Phân bố lưu lượng")
    return fig


def _road_chart(dfa, dfb, name_a, name_b, top_types):
    med_a = dfa[dfa["osm_type"].isin(top_types)].groupby("osm_type")["value"].median()
    med_b = dfb[dfb["osm_type"].isin(top_types)].groupby("osm_type")["value"].median()
    x = [labels.osm_type_label(t) for t in top_types]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=[med_a.get(t, np.nan) for t in top_types],
                         name=name_a, marker_color=ui.PRIMARY))
    fig.add_trace(go.Bar(x=x, y=[med_b.get(t, np.nan) for t in top_types],
                         name=name_b, marker_color=ui.ACCENT))
    fig.update_yaxes(title="Trung vị (xe/ngày)", tickformat="~s")
    fig.update_layout(barmode="group", title="Trung vị theo loại đường")
    return fig


def _common_road_table(dfa, dfb, name_a, name_b) -> pd.DataFrame:
    ga = dfa.groupby("osm_type")["value"].agg(n="size", median="median")
    gb = dfb.groupby("osm_type")["value"].agg(n="size", median="median")
    m = ga.join(gb, lsuffix="_a", rsuffix="_b", how="inner")
    m = m[(m["n_a"] >= 5) & (m["n_b"] >= 5)].copy()
    m["Loại đường"] = [labels.osm_type_label(i) for i in m.index]
    m["Chênh"] = (m["median_b"] / m["median_a"] - 1) * 100
    m = m.sort_values(["n_a", "n_b"], ascending=False).head(8)
    out = pd.DataFrame({
        "Loại đường": m["Loại đường"],
        f"{name_a} · n": m["n_a"],
        f"{name_a} · trung vị": m["median_a"].round(0),
        f"{name_b} · n": m["n_b"],
        f"{name_b} · trung vị": m["median_b"].round(0),
        "Chênh": m["Chênh"].round(1),
    })
    return out


def render(cities_meta) -> None:
    ui.section(
        "So sánh thành phố",
        "Chọn hai thành phố và một năm; mục này độc lập với bộ lọc bên trái. "
        "Chỉ so sánh khi hai thành phố có cùng năm và cùng chỉ tiêu; mọi chỉ số đi kèm số điểm đo.",
    )
    by_city = {c["city"]: c for c in cities_meta}
    names = list(by_city)

    def common_years(a, b):
        ra = range(int(by_city[a]["year_min"]), int(by_city[a]["year_max"]) + 1)
        rb = range(int(by_city[b]["year_min"]), int(by_city[b]["year_max"]) + 1)
        return sorted(set(ra) & set(rb), reverse=True)

    # Mặc định London–Madrid nếu có năm chung; nếu không, cặp đầu tiên ghép được.
    default_a, default_b = names[0], names[1] if len(names) > 1 else names[0]
    if "London" in by_city and "Madrid" in by_city and common_years("London", "Madrid"):
        default_a, default_b = "London", "Madrid"
    else:
        found = False
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if common_years(a, b):
                    default_a, default_b = a, b
                    found = True
                    break
            if found:
                break

    c1, c2, c3, c4 = st.columns([1.1, 1.1, 0.8, 1.1])
    city_a = c1.selectbox("Thành phố A", names,
                          index=names.index(default_a), key="cmp_a")
    b_names = [n for n in names if n != city_a]
    b_index = b_names.index(default_b) if default_b in b_names else 0
    city_b = c2.selectbox("Thành phố B", b_names, index=b_index, key="cmp_b")

    years = common_years(city_a, city_b)
    if not years:
        ui.empty(
            "Không có năm chung",
            f"{city_a} ({by_city[city_a]['year_min']}–{by_city[city_a]['year_max']}) và "
            f"{city_b} ({by_city[city_b]['year_min']}–{by_city[city_b]['year_max']}) "
            "không có năm nào cùng có dữ liệu. Hãy chọn cặp thành phố khác.")
        return
    year = c3.selectbox("Năm", years, index=0, key="cmp_year")

    common_metrics = sorted(set(by_city[city_a]["metric_types"])
                            & set(by_city[city_b]["metric_types"]))
    if not common_metrics:
        ui.empty("Không có chỉ tiêu chung",
                 "Hai thành phố không có chỉ tiêu nào trùng nhau. Hãy chọn cặp khác.")
        return
    metric = c4.selectbox("Chỉ tiêu", common_metrics,
                          index=common_metrics.index("AADT") if "AADT" in common_metrics else 0,
                          format_func=labels.metric_label, key="cmp_metric")

    clean = st.checkbox("Chỉ so sánh nhãn sạch", value=True,
                        help="Bỏ số liệu mô hình và ước tính của nhà cung cấp để so sánh công bằng hơn.")
    try:
        dfa = _load(city_a, year, metric, clean)
        dfb = _load(city_b, year, metric, clean)
    except ApiError as e:
        st.error(f"Không tải được dữ liệu so sánh: {e}")
        return
    if len(dfa) >= MAX_POINTS or len(dfb) >= MAX_POINTS:
        st.warning(f"Đã chạm giới hạn {MAX_POINTS} bản ghi mỗi thành phố; "
                   "các chỉ số có thể chưa phủ toàn bộ.")
    if dfa.empty or dfb.empty:
        ui.empty(
            "Không đủ dữ liệu để so sánh",
            "Một trong hai thành phố không có điểm đo phù hợp với năm, chỉ tiêu và bộ lọc. "
            "Thử bỏ chọn “Chỉ so sánh nhãn sạch” hoặc đổi năm.")
        return

    sa, sb = _stats(dfa), _stats(dfb)
    st.markdown(
        f'<div class="cmp-cities">{_city_card(city_a, sa, "a")}'
        f'<div class="cmp-vs">so với</div>{_city_card(city_b, sb, "b")}</div>',
        unsafe_allow_html=True)

    rows = [
        ("Số điểm đo", _fmt_num(sa["n"]), _fmt_num(sb["n"]), _delta_html(_rel(sa["n"], sb["n"]))),
        ("Trung vị (xe/ngày)", _fmt_num(sa["median"]), _fmt_num(sb["median"]),
         _delta_html(_rel(sa["median"], sb["median"]))),
        ("Trung bình (xe/ngày)", _fmt_num(sa["mean"]), _fmt_num(sb["mean"]),
         _delta_html(_rel(sa["mean"], sb["mean"]))),
        ("P10 (xe/ngày)", _fmt_num(sa["p10"]), _fmt_num(sb["p10"]),
         _delta_html(_rel(sa["p10"], sb["p10"]))),
        ("P90 (xe/ngày)", _fmt_num(sa["p90"]), _fmt_num(sb["p90"]),
         _delta_html(_rel(sa["p90"], sb["p90"]))),
        ("Khớp OSM", _fmt_pct(sa["osm"]), _fmt_pct(sb["osm"]),
         _delta_html((sb["osm"] - sa["osm"]) * 100, " điểm %")),
        ("Thiếu số làn", _fmt_pct(sa["lanes_missing"]), _fmt_pct(sb["lanes_missing"]),
         _delta_html((sb["lanes_missing"] - sa["lanes_missing"]) * 100, " điểm %")),
    ]
    if not clean:
        rows.extend([
            ("Nhãn sạch", _fmt_pct(sa["clean"]), _fmt_pct(sb["clean"]),
             _delta_html((sb["clean"] - sa["clean"]) * 100, " điểm %")),
            ("Dữ liệu ước tính / mô hình", _fmt_pct(sa["estimated"]), _fmt_pct(sb["estimated"]),
             _delta_html((sb["estimated"] - sa["estimated"]) * 100, " điểm %")),
        ])
    body = "".join(_row(*r) for r in rows)
    st.markdown(
        f'<table class="cmp-table"><thead><tr><th>Chỉ số</th>'
        f'<th class="num">{ui.esc(city_a)}</th><th class="num">{ui.esc(city_b)}</th>'
        f'<th class="num">Chênh</th></tr></thead><tbody>{body}</tbody></table>',
        unsafe_allow_html=True)

    if clean:
        st.caption("Đang chỉ dùng nhãn sạch: dữ liệu ước tính/mô hình đã bị loại. "
                   "Bỏ chọn “Chỉ so sánh nhãn sạch” để xem cả phần dữ liệu đó.")
    if sa["estimated"] > 0.2 or sb["estimated"] > 0.2:
        st.warning("Một trong hai thành phố có nhiều dữ liệu ước tính/mô hình; "
                   "chênh lệch có thể phản ánh cách ước tính, không chỉ giao thông.")

    left, right = st.columns(2)
    with left:
        ui.section("Phân bố")
        ui.chart(_dist_chart(dfa, dfb, city_a, city_b), height=360)
    with right:
        ui.section("Theo loại đường")
        ga = dfa.groupby("osm_type").size()
        gb = dfb.groupby("osm_type").size()
        common = ga.index.intersection(gb.index)
        common = [t for t in common
                  if (ga.get(t, 0) >= 5 and gb.get(t, 0) >= 5)]
        if not common:
            st.info("Không có loại đường nào đủ 5 điểm ở cả hai thành phố.")
        else:
            top = sorted(common, key=lambda t: ga.get(t, 0) + gb.get(t, 0), reverse=True)[:6]
            ui.chart(_road_chart(dfa, dfb, city_a, city_b, top), height=360)

    with st.expander("Chi tiết theo loại đường"):
        table = _common_road_table(dfa, dfb, city_a, city_b)
        if table.empty:
            st.info("Không có loại đường nào đủ 5 điểm ở cả hai thành phố.")
        else:
            st.dataframe(table, hide_index=True, width="stretch")
            st.caption("Chỉ gồm loại đường có ít nhất 5 điểm ở cả hai thành phố; "
                       "tối đa 8 loại nhiều điểm nhất.")

    st.caption(
        "Cùng năm và cùng chỉ tiêu; phạm vi đo gồm mọi flow_scope. Số điểm và cách thu thập "
        "khác nhau nên chênh lệch có thể phản ánh chương trình đếm, không chỉ giao thông. "
        "AADT là lưu lượng trung bình ngày, không phải mức ùn tắc.")
