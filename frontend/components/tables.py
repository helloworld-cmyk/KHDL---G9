import pandas as pd
import streamlit as st
from formatters import fmt

POPUP_FIELDS = ["city", "location_id", "year", "direction", "metric_type", "value", "unit", "data_kind", "flow_scope",
                "quality_flags", "ml_label_ok", "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "osm_match_status",
                "cluster_id", "cluster_method", "lisa_quadrant", "lisa_p_value", "lisa_q_value", "significance",
                "betweenness", "degree", "closeness", "density"]

PLAIN_INTEGER_FIELDS = {"year", "cluster_id", "degree"}


def popup(rec: dict):
    st.subheader(f"Chi tiết: {rec.get('location_id')}")
    st.table(pd.DataFrame({"Trường": POPUP_FIELDS, "Giá trị": [
             fmt(rec.get(k), group=(k not in PLAIN_INTEGER_FIELDS)) for k in POPUP_FIELDS]}).set_index("Trường"))
    st.caption("Cluster/LISA là kết quả mô tả/tương quan; HH ≠ ùn tắc; AADT ≠ congestion. Dự báo/ cluster không phải quan hệ nhân quả.")


def data_table(rows):
    df = pd.DataFrame(rows)
    df["quality_flags"] = df["quality_flags"].map(lambda x: ", ".join(x))
    st.dataframe(df, width="stretch")
