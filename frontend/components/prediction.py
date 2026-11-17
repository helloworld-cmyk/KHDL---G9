import streamlit as st

import api_client
import config
import labels
from formatters import capability_ok, data_fingerprint, fmt


def _fallback(cities):
    """Dùng khi chưa đọc được cấu hình mô hình: chỉ gồm trường theo tài liệu API; server vẫn validate (422)."""
    return {"model_version": None, "target_unit": config.EXPECTED_UNIT, "fields": {
        "city": {"type": "str", "required": True, "allowed": [c["city"] for c in cities]},
        "year": {"type": "int", "required": True, "min": 2015, "max": 2025},
        "direction": {"type": "str", "required": False},
        "osm_type": {"type": "str", "required": True},
        "osm_lanes": {"type": "float", "required": False, "unit": "lanes"},
        "osm_maxspeed": {"type": "float", "required": False, "unit": "km/h"},
        "osm_oneway_implied": {"type": "bool", "required": False},
        "flow_scope": {"type": "str", "required": True, "allowed": config.FLOW_SCOPES},
        "lon": {"type": "float", "required": True, "min": -180, "max": 180, "unit": "°"},
        "lat": {"type": "float", "required": True, "min": -90, "max": 90, "unit": "°"}}}


def _validate(F, body):
    errs = {}
    for k, s in F.items():
        v = body.get(k)
        if v in (None, ""):
            if s.get("required"):
                errs[k] = "Bắt buộc"
            continue
        if "allowed" in s and v not in s["allowed"]:
            errs[k] = "Giá trị không hợp lệ"
        elif ("min" in s and v < s["min"]) or ("max" in s and v > s["max"]):
            errs[k] = f"Ngoài khoảng [{s.get('min')}, {s.get('max')}] {labels.unit_label(s.get('unit', ''))}"
    return errs


def _label(k, spec):
    text = labels.field_label(k)
    unit = labels.unit_label(spec.get("unit")) if spec.get("unit") else ""
    return f"{text} ({unit})" if unit else text


def render(cities, health):
    if not capability_ok(health.get("capabilities"), "predict") or not health.get("model_loaded", True):
        st.error("Mô hình dự báo chưa sẵn sàng. Vui lòng quay lại sau.")
        st.button("Dự báo", disabled=True)
        return
    try:
        schema = api_client.model_schema()
        if not isinstance(schema.get("fields"), dict):
            raise ValueError("cấu trúc không có 'fields'")
    except (api_client.ApiError, ValueError) as e:
        st.warning(
            f"Chưa tải được cấu hình mô hình ({e}). Dùng biểu mẫu tối thiểu; "
            "máy chủ vẫn kiểm tra giá trị nhập.")
        schema = _fallback(cities)
    F = schema["fields"]
    fp, sv = data_fingerprint(health), schema.get("data_version")
    if fp and sv and fp != sv:  # mô hình huấn luyện trên bản dữ liệu khác bản đang hiển thị
        st.warning(
            f"Mô hình được huấn luyện trên phiên bản dữ liệu `{sv}`, khác bản đang hiển thị `{fp}`.")
    st.info(f"Mô hình: **{schema.get('model_version') or 'chưa rõ phiên bản'}** · đầu ra: "
            f"{schema.get('target_unit', config.EXPECTED_UNIT)}. Chỉ áp dụng trong miền dữ liệu "
            "đã học; thay đổi giá trị nhập không phải tác động nhân quả của việc sửa đường.")
    center = {c["city"]: c.get("center") for c in cities}
    body, cols = {}, st.columns(2)
    for i, (k, s) in enumerate(F.items()):
        col = cols[i % 2]
        key = f"pred_{k}_{body.get('city')}"
        label = _label(k, s)
        if "allowed" in s:
            # trường không bắt buộc cho phép để trống
            none_label = "(chưa rõ)"
            opts = list(s["allowed"]) if s.get("required") else [
                none_label] + list(s["allowed"])
            fmt_opt = (lambda v: v if v == none_label else labels.flow_label(v)) if k == "flow_scope" else None
            v = col.selectbox(label, opts, format_func=fmt_opt, key=key)
            body[k] = None if v == none_label else v
        elif s.get("type") == "bool":
            body[k] = col.checkbox(label, key=key)
        elif s.get("type") in ("int", "float"):
            if not s.get("required") and col.checkbox(f"{label} chưa rõ", key=f"miss_{key}"):
                body[k] = None
                continue
            d = (center.get(body.get("city")) or [None, None])
            dv = {"lon": d[0], "lat": d[1]}.get(k)
            kw = {"step": 1} if s["type"] == "int" else {"format": "%.4f"}
            default = s["max"] if k == "year" and "max" in s else (
                dv if dv is not None else s.get("min", 0))  # năm mới nhất
            body[k] = col.number_input(label, value=int(
                default) if s["type"] == "int" else float(default), key=key, **kw)
        else:
            body[k] = col.text_input(label, key=key) or None
    if st.button("Dự báo", type="primary"):
        errs = _validate(F, body)
        if errs:
            for k, m in errs.items():
                st.error(f"**{labels.field_label(k)}**: {m}")
            return  # không gọi API khi giá trị nhập sai
        try:
            r = api_client.predict(body)
        except api_client.ApiError as e:
            st.error(f"Không dự báo được: {e}")
            return
        st.metric("Lưu lượng dự báo",
                  f"{r['predicted_aadt']:,.0f} {r.get('unit', config.EXPECTED_UNIT)}")
        st.write(
            f"Phiên bản mô hình: `{fmt(r.get('model_version'))}` · Khoảng tham chiếu: "
            f"{fmt(r.get('reference_interval'))}")
        for w in r.get("warnings") or []:
            st.warning(w)
        with st.expander("Dữ liệu trả về"):
            st.json(r)
