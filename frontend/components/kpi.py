import pandas as pd
import streamlit as st

import labels
import ui
from formatters import fmt, pct


def render(rows, city_meta, f):
    """KPI tính trên các bản ghi đã tải (≤ limit) – ghi rõ để không nhầm với tổng toàn city."""
    df = pd.DataFrame(rows)
    n = len(df)
    if n >= f.limit:
        st.warning(
            f"Đã chạm giới hạn {f.limit} bản ghi: các chỉ số dưới đây chỉ tính trên phần đã tải.")

    matched = (df["osm_match_status"] == "matched").mean() \
        if "osm_match_status" in df and df["osm_match_status"].notna().any() else None
    missing_lanes = int(df["osm_lanes"].isna().sum()) if "osm_lanes" in df else 0
    missing_speed = int(df["osm_maxspeed"].isna().sum()) if "osm_maxspeed" in df else 0

    ui.kpis([
        {"label": "Bản ghi đang xem", "value": fmt(n),
         "tone": "warn" if n >= f.limit else "",
         "note": f"tối đa {fmt(f.limit)}"},
        {"label": "Điểm đo", "value": fmt(int(df["location_id"].nunique())),
         "note": "vị trí duy nhất"},
        {"label": "Trung vị", "value": f"{float(df['value'].median()):,.0f}",
         "unit": "xe/ngày", "note": "50% điểm đo thấp hơn mức này"},
        {"label": "Trung bình", "value": f"{float(df['value'].mean()):,.0f}",
         "unit": "xe/ngày", "note": "nhạy với điểm lưu lượng lớn"},
        {"label": "Khớp OSM", "value": pct(matched),
         "tone": "good" if matched is not None and matched >= 0.9 else "accent",
         "note": "điểm ghép được với OpenStreetMap"},
        {"label": "Nhãn sạch", "value": pct(float(df["ml_label_ok"].mean())),
         "note": "dùng được cho phân tích"},
        {"label": "Thiếu số làn / tốc độ", "value": f"{missing_lanes:,} / {missing_speed:,}",
         "note": "thuộc tính OSM còn thiếu"},
        {"label": "Giai đoạn dữ liệu", "value": f"{city_meta['year_min']}–{city_meta['year_max']}",
         "note": "toàn bộ dữ liệu thành phố"},
    ])

    kinds = df["data_kind"].value_counts(normalize=True)
    summary = " · ".join(f"{labels.data_kind_label(k)}: {v * 100:.1f}%" for k, v in kinds.items())
    st.caption(f"Nguồn dữ liệu: {summary} · Nhãn sạch toàn thành phố: "
               f"{pct(city_meta.get('ml_label_ok_rate'))}")
