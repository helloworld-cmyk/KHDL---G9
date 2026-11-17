"""Nhãn hiển thị tiếng Việt cho các giá trị kỹ thuật của API.

Giá trị gốc vẫn được gửi nguyên trong request; chỉ phần hiển thị được dịch để
người xem không phải đọc mã trường.
"""

FLOW_LABELS = {
    "whole_road": "Toàn tuyến",
    "one_direction": "Một chiều",
    "both_on_oneway_way": "Hai chiều trên đường một chiều",
    "unknown": "Chưa rõ",
}

METRIC_LABELS = {
    "AADT": "AADT (tất cả xe)",
    "AAWT": "AAWT (ngày làm việc)",
    "TR_AADT": "TR_AADT (xe tải)",
    "TR_AAWT": "TR_AAWT (xe tải, ngày làm việc)",
    "2W_AADT": "2W_AADT (xe hai bánh)",
    "AADT_modelled": "AADT mô hình",
    "AADT_weekday_proxy": "AADT proxy ngày làm việc",
    "AAWT_as_AADT": "AAWT dùng như AADT",
    "TR_AADT_modelled": "TR_AADT mô hình",
    "TR_AADT_weekday_proxy": "TR_AADT proxy",
    "TR_AAWT_as_AADT": "TR_AAWT dùng như AADT",
    "2W_AADT_modelled": "2W_AADT mô hình",
}

DATA_KIND_LABELS = {
    "observed": "Đo trực tiếp",
    "provider_estimated": "Ước tính nhà cung cấp",
    "modelled": "Mô hình",
    "proxy": "Đại diện",
}

FIELD_LABELS = {
    "city": "Thành phố",
    "osm_type": "Loại đường",
    "osm_lanes": "Số làn",
    "osm_maxspeed": "Tốc độ tối đa",
    "osm_oneway_implied": "Đường một chiều",
    "flow_scope": "Phạm vi đo",
    "lon": "Kinh độ",
    "lat": "Vĩ độ",
}

UNIT_LABELS = {"lanes": "làn", "km/h": "km/h", "°": "độ"}


def flow_label(value):
    return FLOW_LABELS.get(value, value)


def metric_label(value):
    return METRIC_LABELS.get(value, value)


def data_kind_label(value):
    return DATA_KIND_LABELS.get(value, value)


def field_label(value):
    return FIELD_LABELS.get(value, value)


def unit_label(value):
    return UNIT_LABELS.get(value, value)

OSM_TYPE_LABELS = {
    "motorway": "cao tốc", "trunk": "quốc lộ", "primary": "trục chính",
    "secondary": "trục phụ", "tertiary": "cấp 3", "residential": "khu dân cư",
    "living_street": "đường sống", "service": "đường nhánh",
    "unclassified": "chưa phân loại", "motorway_link": "nhánh cao tốc",
    "trunk_link": "nhánh quốc lộ", "primary_link": "nhánh trục chính",
    "secondary_link": "nhánh trục phụ", "tertiary_link": "nhánh cấp 3",
}


def osm_type_label(value):
    return OSM_TYPE_LABELS.get(value, value)
