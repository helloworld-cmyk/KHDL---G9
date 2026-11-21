// Nhãn tiếng Việt cho các giá trị kỹ thuật xuất hiện ở tab "Sức khỏe trạm".
// Giữ nguyên mã gốc nếu gặp giá trị lạ để không che mất dữ liệu.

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
  tertiary_link: 'nhánh cấp 3'
};

export const FLAG_LABELS: Record<string, string> = {
  carried_forward: 'mang số liệu sang',
  same_value_copies: 'bản sao cùng giá trị',
  station_moved: 'trạm có thể đã di chuyển',
  single_day_count_expanded: 'đếm 1 ngày rồi mở rộng',
  derived_from_neighbour: 'suy ra từ trạm lân cận',
  multi_geometry_id: 'nhiều geometry',
  duplicate_key: 'trùng khoá'
};

export const osmTypeLabel = (value: string | null | undefined): string =>
  value ? OSM_TYPE_LABELS[value] ?? value : '—';

export const flagLabel = (value: string): string => FLAG_LABELS[value] ?? value;
