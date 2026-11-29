import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import publishedCsv from '../../../../outputs/placement/allocation.csv?raw';
import { allocationRows } from './allocation';
import bundledCsv from './allocation.csv?raw';
import { PlacementScreen } from './PlacementScreen';

describe('F2 allocation screen', () => {
  it('ships the allocation snapshot delivered by F2', () => {
    expect(bundledCsv).toBe(publishedCsv);
  });

  it('has six unique road tiers and allocates 25 new counters in each city', () => {
    const cities = [...new Set(allocationRows.map((row) => row.city))];
    expect(cities).toEqual(['Vienna', 'Zurich', 'Hamburg', 'Oslo']);
    expect(new Set(allocationRows.map((row) => row.version)).size).toBe(1);

    for (const city of cities) {
      const rows = allocationRows.filter((row) => row.city === city);
      expect(rows).toHaveLength(6);
      expect(new Set(rows.map((row) => row.tier)).size).toBe(6);
      expect(rows.every((row) => Number.isInteger(row.existing) && Number.isInteger(row.added))).toBe(true);
      expect(rows.reduce((total, row) => total + (row.added ?? 0), 0)).toBe(25);
    }
  });

  it('renders the city selector, six table rows, and the F2 scope note', () => {
    const html = renderToStaticMarkup(<PlacementScreen />);
    expect(html).toContain('Phân bổ máy đếm theo tầng đường');
    expect(html).toContain('Bảng phân bổ máy đếm cho Vienna');
    expect(html.match(/<option /g)).toHaveLength(4);
    expect(html.match(/<tbody[^>]*>(.*?)<\/tbody>/)?.[1].match(/<tr>/g)).toHaveLength(6);
    expect(html).toContain('chưa đạt ngưỡng hơn chọn ngẫu nhiên');
  });
});
