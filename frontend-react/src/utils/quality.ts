import type { MucTinCay, QualityStationFeature } from '../types';

/** Thứ tự mức tin cậy theo PREREG_F5 mục 2.3, từ nặng tới nhẹ. */
export const MUC_TIN_CAY_ORDER: MucTinCay[] = [
  'khong_nen_dung',
  'dung_duoc_co_ghi_chu',
  'chua_du_thong_tin',
  'tin_cay'
];

export const MUC_TIN_CAY_LABELS: Record<MucTinCay, string> = {
  khong_nen_dung: 'Không nên dùng',
  dung_duoc_co_ghi_chu: 'Dùng được, có ghi chú',
  chua_du_thong_tin: 'Chưa đủ thông tin',
  tin_cay: 'Tin cậy'
};

export const MUC_TIN_CAY_COLORS: Record<MucTinCay, string> = {
  khong_nen_dung: '#dc2626',
  dung_duoc_co_ghi_chu: '#f59e0b',
  chua_du_thong_tin: '#94a3b8',
  tin_cay: '#16a34a'
};

export const SIGNAL_LABELS: Record<string, string> = {
  thieu_do_phu: 'Thiếu độ phủ',
  khong_do_truc_tiep: 'Không đo trực tiếp',
  doi_vi_tri: 'Đổi vị trí',
  nhieu_vi_tri: 'Nhiều vị trí',
  lech_nam_truoc: 'Lệch năm trước',
  xuat_hien_bien_mat: 'Xuất hiện/biến mất',
  gia_tri_bat_thuong: 'Giá trị bất thường'
};

export const signalLabel = (value: string): string => SIGNAL_LABELS[value] ?? value;

/** `signals_checked` của city_review.csv là chuỗi nối bằng dấu chấm phẩy. */
export function splitSignals(value: unknown): string[] {
  if (Array.isArray(value)) return value.map(String).filter(Boolean);
  if (typeof value !== 'string') return [];
  return value
    .split(';')
    .map((item) => item.trim())
    .filter(Boolean);
}

/** Đếm trạm theo mức tin cậy và số trạm cần kiểm tra. */
export function qualityCounts(features: QualityStationFeature[]): {
  total: number;
  byLevel: Record<MucTinCay, number>;
  canKiemTra: number;
} {
  const byLevel: Record<MucTinCay, number> = {
    khong_nen_dung: 0,
    dung_duoc_co_ghi_chu: 0,
    chua_du_thong_tin: 0,
    tin_cay: 0
  };
  let canKiemTra = 0;
  for (const f of features) {
    const level = f.properties.muc_tin_cay;
    if (level in byLevel) byLevel[level] += 1;
    if (f.properties.can_kiem_tra) canKiemTra += 1;
  }
  return { total: features.length, byLevel, canKiemTra };
}

/** Thứ tự bảng: trạm cần kiểm tra trước, rồi mức nặng hơn, rồi |z| lớn hơn. */
export function sortForReview(features: QualityStationFeature[]): QualityStationFeature[] {
  const rank = (level: MucTinCay) => {
    const i = MUC_TIN_CAY_ORDER.indexOf(level);
    return i < 0 ? MUC_TIN_CAY_ORDER.length : i;
  };
  return [...features].sort((a, b) => {
    const pa = a.properties;
    const pb = b.properties;
    if (pa.can_kiem_tra !== pb.can_kiem_tra) return pa.can_kiem_tra ? -1 : 1;
    const levelDiff = rank(pa.muc_tin_cay) - rank(pb.muc_tin_cay);
    if (levelDiff !== 0) return levelDiff;
    const za = Math.abs(pa.yoy_robust_z ?? 0);
    const zb = Math.abs(pb.yoy_robust_z ?? 0);
    if (zb !== za) return zb - za;
    return pa.location_id.localeCompare(pb.location_id);
  });
}
