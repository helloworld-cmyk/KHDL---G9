import pandas as pd
import streamlit as st

import labels
from formatters import fmt

POPUP_FIELDS = ["city", "location_id", "year", "direction", "metric_type", "value", "unit", "data_kind", "flow_scope",
                "quality_flags", "ml_label_ok", "osm_type", "osm_lanes", "osm_maxspeed", "osm_oneway_implied", "osm_match_status",
                "cluster_id", "cluster_method", "lisa_quadrant", "lisa_p_value", "lisa_q_value", "significance",
                "betweenness", "degree", "closeness", "density"]

POPUP_LABELS = {
    "city": "Thành phố", "location_id": "Mã điểm đo", "year": "Năm",
    "direction": "Chiều", "metric_type": "Chỉ tiêu", "value": "Giá trị",
    "unit": "Đơn vị", "data_kind": "Nguồn dữ liệu", "flow_scope": "Phạm vi đo",
    "quality_flags": "Cờ chất lượng", "ml_label_ok": "Nhãn sạch",
    "osm_type": "Loại đường", "osm_lanes": "Số làn", "osm_maxspeed": "Tốc độ tối đa",
    "osm_oneway_implied": "Một chiều (OSM)", "osm_match_status": "Ghép OSM",
    "cluster_id": "Nhóm", "cluster_method": "Cách phân nhóm",
    "lisa_quadrant": "Vùng LISA", "lisa_p_value": "p-value LISA",
    "lisa_q_value": "q-value LISA", "significance": "Ý nghĩa thống kê",
    "betweenness": "Betweenness", "degree": "Bậc", "closeness": "Closeness",
    "density": "Mật độ",
}

PLAIN_INTEGER_FIELDS = {"year", "cluster_id", "degree"}


def _display(field, value):
    if value is None:
        return value
    if field == "data_kind":
        return labels.data_kind_label(value)
    if field == "flow_scope":
        return labels.flow_label(value)
    if field == "metric_type":
        return labels.metric_label(value)
    return value


def popup(rec: dict):
    st.subheader(f"Chi tiết điểm đo · {rec.get('location_id')}")
    st.table(pd.DataFrame({
        "Trường": [POPUP_LABELS.get(k, k) for k in POPUP_FIELDS],
        "Giá trị": [fmt(_display(k, rec.get(k)), group=(k not in PLAIN_INTEGER_FIELDS))
                    for k in POPUP_FIELDS],
    }).set_index("Trường"))
    st.caption("Phân cụm và LISA là kết quả mô tả/tương quan; HH không phải ùn tắc. "
               "AADT không phải mức ùn tắc và không suy ra quan hệ nhân quả.")


def data_table(rows):
    df = pd.DataFrame(rows)
    df["quality_flags"] = df["quality_flags"].map(lambda x: ", ".join(x))
    st.dataframe(df, width="stretch")
