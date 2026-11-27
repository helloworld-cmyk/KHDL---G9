import React from 'react';
import type { CityMeta, FilterState, HealthResponse } from '../../types';
import { ScreenFrame } from '../Screen/ScreenFrame';
import { HealthTab } from './HealthTab';

interface QualityScreenProps {
  health: HealthResponse | null;
  cityMeta: CityMeta;
  filters: FilterState;
  refreshKey: number;
}

/**
 * LA-3.1: F5 dùng khung chung. Nội dung so sánh hai năm vẫn là HealthTab hiện có
 * (F5 M1 mở rộng ở việc khác); ở đây chỉ thêm tiêu đề, mã F5 và trạng thái capability.
 */
export const QualityScreen: React.FC<QualityScreenProps> = ({
  health,
  cityMeta,
  filters,
  refreshKey
}) => (
  <ScreenFrame
    code="F5"
    title="Rà soát chất lượng trạm"
    description="Trạm nào thay đổi bất thường so với chính thành phố? So sánh mức thay đổi của từng trạm với mức điển hình của thành phố, kèm cờ chất lượng và gợi ý ngưỡng."
    capability={{ health, name: 'quality', label: 'Dữ liệu F5' }}
  >
    <HealthTab
      cityMeta={cityMeta}
      filters={filters}
      refreshKey={refreshKey}
      embedded
    />
  </ScreenFrame>
);
