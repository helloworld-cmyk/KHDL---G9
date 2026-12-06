import { describe, expect, it } from 'vitest';
import { defaultMetric } from './formatters';

describe('defaultMetric', () => {
  it('prefers AADT even when another metric sorts first', () => {
    expect(defaultMetric(['2W_AADT', 'AADT', 'TR_AADT'])).toBe('AADT');
  });

  it('falls back to the first metric, then to AADT', () => {
    expect(defaultMetric(['AADT_modelled'])).toBe('AADT_modelled');
    expect(defaultMetric([])).toBe('AADT');
    expect(defaultMetric(undefined)).toBe('AADT');
  });
});
