export const FLOW_LABELS: Record<string, string> = {
  whole_road: 'Toàn tuyến',
  one_direction: 'Một chiều',
  both_on_oneway_way: 'Hai chiều trên đường một chiều',
  unknown: 'Chưa rõ',
}

export const METRIC_LABELS: Record<string, string> = {
  AADT: 'AADT (tất cả xe)',
  AAWT: 'AAWT (ngày làm việc)',
  TR_AADT: 'TR_AADT (xe tải)',
  TR_AAWT: 'TR_AAWT (xe tải, ngày làm việc)',
  '2W_AADT': '2W_AADT (xe hai bánh)',
  AADT_modelled: 'AADT mô hình',
  AADT_weekday_proxy: 'AADT proxy ngày làm việc',
  AAWT_as_AADT: 'AAWT dùng như AADT',
  TR_AADT_modelled: 'TR_AADT mô hình',
  TR_AADT_weekday_proxy: 'TR_AADT proxy',
  TR_AAWT_as_AADT: 'TR_AAWT dùng như AADT',
  '2W_AADT_modelled': '2W_AADT mô hình',
}

export const DATA_KIND_LABELS: Record<string, string> = {
  observed: 'Đo trực tiếp',
  provider_estimated: 'Ước tính nhà cung cấp',
  modelled: 'Mô hình',
  proxy: 'Đại diện',
}

export const OSM_TYPE_LABELS: Record<string, string> = {
  motorway: 'cao tốc',
  trunk: 'quốc lộ',
  primary: 'trục chính',
  secondary: 'trục phụ',
  tertiary: 'cấp 3',
  residential: 'khu dân cư',
  living_street: 'đường sống',
  service: 'đường nhánh',
  unclassified: 'chưa phân loại',
  motorway_link: 'nhánh cao tốc',
  trunk_link: 'nhánh quốc lộ',
  primary_link: 'nhánh trục chính',
  secondary_link: 'nhánh trục phụ',
  tertiary_link: 'nhánh cấp 3',
}

export const FLAG_LABELS: Record<string, string> = {
  carried_forward: 'mang số liệu sang',
  same_value_copies: 'bản sao cùng giá trị',
  station_moved: 'trạm có thể đã di chuyển',
  single_day_count_expanded: 'đếm 1 ngày rồi mở rộng',
  derived_from_neighbour: 'suy ra từ trạm lân cận',
  multi_geometry_id: 'nhiều geometry',
  duplicate_key: 'trùng khoá',
}

export const CAPABILITY_LABELS: Record<string, string> = {
  eda: 'thống kê mô tả',
  temporal: 'xu hướng theo năm',
  spatial: 'lớp không gian',
  graph: 'mạng lưới đường',
  predict: 'dự báo',
}

export const flowLabel = (value: string) => FLOW_LABELS[value] ?? value
export const metricLabel = (value: string) => METRIC_LABELS[value] ?? value
export const dataKindLabel = (value: string) => DATA_KIND_LABELS[value] ?? value
export const osmTypeLabel = (value: string | null | undefined) =>
  value ? OSM_TYPE_LABELS[value] ?? value : '—'
export const flagLabel = (value: string) => FLAG_LABELS[value] ?? value
export const capabilityLabel = (value: string) => CAPABILITY_LABELS[value] ?? value

export const ALL_FLOWS = '(tất cả)'
