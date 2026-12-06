export const API_URL = import.meta.env.VITE_TEAM7_API_URL || '/api/v1';
export const EXPECTED_UNIT = 'vehicles_per_day';
export const HARD_LIMIT = 5000;
export const DEFAULT_POINT_LIMIT = 5000;
// F1 /layers/network-aadt has its own cap (contract 1.8.0); the API sends main roads first.
export const NETWORK_EDGE_LIMIT = 30000;
export const MISSING_TEXT = 'Chưa rõ (Missing)';

export const FLOW_SCOPES = [
  'whole_road',
  'one_direction',
  'both_on_oneway_way',
  'unknown'
];

export const DATA_KIND_WARNINGS: Record<string, string> = {
  modelled: 'Có bản ghi modelled – kết quả mô hình, không phải số đếm thực địa.',
  proxy: 'Có bản ghi proxy (ví dụ Weekday Proxy) – giá trị đại diện, không phải AADT đo trực tiếp.',
  provider_estimated: 'Có bản ghi provider_estimated – ước tính của nhà cung cấp dữ liệu.'
};

export const QUALITY_FLAG_WARNINGS: Record<string, string> = {
  same_value_copies: 'Cờ same_value_copies: nhiều bản ghi trùng giá trị (cần kiểm tra).',
  station_moved: 'Cờ station_moved: trạm đo có thể đã di chuyển.'
};

export const CITY_WARNINGS: Record<string, string> = {
  Amsterdam: 'Modelled Traffic, không phải số đếm thực địa.',
  Marseille: 'Modelled Traffic, không phải số đếm thực địa.',
  Helsinki: 'Weekday Proxy.',
  'Malmö': 'Weekday Proxy.',
  London: 'Có thể có provider_estimated.',
  Madrid: 'Kiểm tra cờ same_value_copies/station_moved.'
};

export const ERR_HINT: Record<string, string> = {
  connection: 'Backend không phản hồi. Kiểm tra backend hoặc bật chế độ Mock Data.',
  artifact_unavailable: '503 artifact_unavailable – output của team trước chưa bàn giao',
  model_not_loaded: '503 model_not_loaded – model Team 6 chưa bàn giao',
  invalid_filter: 'Bộ lọc không hợp lệ',
  city_not_found: 'Không tìm thấy city',
  location_not_found: 'Không tìm thấy location',
  limit_too_large: 'Vượt giới hạn số bản ghi (tối đa 5000) – giảm slider giới hạn',
  invalid_prediction_input: 'Input dự báo sai schema',
  internal_error: 'Lỗi nội bộ backend (500)'
};

export const PIPELINE_STATUS_TEXT: Record<string, string> = {
  success: 'Thành công',
  failed: 'Lỗi',
  no_new_data: 'Không có dữ liệu mới'
};

export const STEP_TEXT: Record<string, string> = {
  success: 'Thành công',
  failed: 'Lỗi',
  skipped: 'Bỏ qua',
  not_run: 'Chưa chạy'
};

export const REASON_TEXT: Record<string, string> = {
  first_model: 'Chưa có model trước đó',
  better_mae: 'MAE tốt hơn model đang dùng',
  not_better: 'MAE không tốt hơn, giữ model cũ'
};
