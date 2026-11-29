import React, { useId, useState } from 'react';
import { fmtInt } from '../../utils/formatters';
import { ScreenFrame } from '../Screen/ScreenFrame';
import { allocationRows } from './allocation';

const tierLabels: Record<string, string> = {
  motorway_trunk: 'Cao tốc và trục chính',
  primary: 'Đường cấp chính (primary)',
  secondary: 'Đường cấp hai (secondary)',
  tertiary: 'Đường cấp ba (tertiary)',
  residential: 'Đường khu dân cư',
  unclassified_living_street: 'Đường chưa phân cấp và đường sinh hoạt',
};

const cities = [...new Set(allocationRows.map((row) => row.city))];

export function PlacementScreen() {
  const [city, setCity] = useState(cities[0]);
  const cityInput = useId();
  const rows = allocationRows.filter((row) => row.city === city);
  const total = (field: 'existing' | 'added') =>
    rows.reduce<number | null>((sum, row) => {
      const count = row[field];
      return sum === null || count === null ? null : sum + count;
    }, 0);

  return (
    <ScreenFrame
      code="F2"
      title="Phân bổ máy đếm theo tầng đường"
      description="Bảng phân bổ 25 máy thêm mỗi thành phố, tính từ số liệu AADT năm 2025."
      actions={
        <div className="flex items-center gap-2">
          <label htmlFor={cityInput} className="text-sm font-semibold text-slate-700">Thành phố</label>
          <select
            id={cityInput}
            value={city}
            onChange={(event) => setCity(event.target.value)}
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600"
          >
            {cities.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </div>
      }
    >
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs">
        <table className="w-full min-w-[24rem] text-sm">
          <caption className="sr-only">Bảng phân bổ máy đếm cho {city}</caption>
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-700">
            <tr>
              <th scope="col" className="px-4 py-3 text-left font-semibold">Tầng đường</th>
              <th scope="col" className="px-4 py-3 text-right font-semibold">Máy hiện có</th>
              <th scope="col" className="px-4 py-3 text-right font-semibold">Máy nên thêm</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.tier}>
                <th scope="row" className="px-4 py-3 text-left font-medium text-slate-800">
                  {tierLabels[row.tier] ?? row.tier}
                </th>
                <td className="px-4 py-3 text-right tabular-nums text-slate-700">{fmtInt(row.existing)}</td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums text-blue-700">{fmtInt(row.added)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t border-slate-200 bg-slate-50 font-semibold text-slate-900">
            <tr>
              <th scope="row" className="px-4 py-3 text-left">Tổng</th>
              <td className="px-4 py-3 text-right tabular-nums">{fmtInt(total('existing'))}</td>
              <td className="px-4 py-3 text-right tabular-nums">{fmtInt(total('added'))}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="text-sm leading-relaxed text-slate-600">
        Phép thử cùng số máy chưa đạt ngưỡng hơn chọn ngẫu nhiên, nên F2 chỉ hiển thị bảng phân bổ.
        Tầng có ít máy dùng độ lệch chuẩn gộp, vì vậy mức phân bổ của tầng đó có độ bất định cao hơn.
      </p>
    </ScreenFrame>
  );
}
