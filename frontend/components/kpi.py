import pandas as pd
import streamlit as st
from formatters import fmt, pct


def render(rows, city_meta, f):
    """KPI tính trên các bản ghi đã tải (≤ limit) – ghi rõ để không nhầm với tổng toàn city."""
    df = pd.DataFrame(rows)
    n = len(df)
    if n >= f.limit:
        st.warning(
            f"Đã chạm giới hạn {f.limit} bản ghi: KPI chỉ tính trên phần đã tải, có thể chưa phải toàn bộ.")
    c = st.columns(4)
    c[0].metric("Số bản ghi đã tải", fmt(n))
    c[1].metric("Số location (đã tải)", fmt(int(df["location_id"].nunique())))
    c[2].metric("Median AADT", fmt(float(df["value"].median())))
    c[3].metric("Mean AADT", fmt(float(df["value"].mean())))
    c = st.columns(4)
    c[0].metric("Khoảng năm (city)",
                f"{city_meta['year_min']}–{city_meta['year_max']}")
    matched = (df["osm_match_status"] == "matched").mean(
    ) if "osm_match_status" in df and df["osm_match_status"].notna().any() else None
    c[1].metric("OSM matched", pct(matched))
    c[2].metric("ml_label_ok", pct(float(df["ml_label_ok"].mean())))
    c[3].metric("Missing lanes / maxspeed",
                f"{int(df['osm_lanes'].isna().sum())} / {int(df['osm_maxspeed'].isna().sum())}")
    kinds = df["data_kind"].value_counts(normalize=True)
    st.caption("Tỷ lệ data_kind: " + " · ".join(f"{k}: {v*100:.1f}%" for k, v in kinds.items())
               + f" · ml_label_ok toàn city (metadata): {pct(city_meta.get('ml_label_ok_rate'))}")
