import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient, clearCache } from './apiClient';

const reply = (status: number, body: unknown) =>
  vi.fn().mockImplementation(async () => new Response(JSON.stringify(body), { status }));

describe('apiClient.cityContext with the real backend', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    clearCache();
  });

  it('returns no data, not sample numbers, when the API fails', async () => {
    vi.stubGlobal('fetch', reply(503, { error: { code: 'artifact_unavailable', message: 'no context' } }));
    const result = await apiClient.cityContext('London');
    expect(result).toEqual({ data: null, usedFallback: true, fallbackReason: 'api_503' });
  });

  it('returns no data when the backend cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    const result = await apiClient.cityContext('London');
    expect(result.data).toBeNull();
    expect(result.fallbackReason).toBe('network_error');
  });
});

describe('apiClient stats requests', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    clearCache();
  });

  it('send the selected metric_type and flow_scope', async () => {
    const fetchMock = reply(200, { data: [] });
    vi.stubGlobal('fetch', fetchMock);
    const filters = { city: 'London', year: 2025, metric_type: 'TR_AADT', flow_scope: 'whole_road' };
    await apiClient.eda(filters);
    expect(await apiClient.temporal(filters)).toEqual([]);
    const urls = fetchMock.mock.calls.map((call: any[]) => String(call[0]));
    expect(urls[0]).toContain('metric_type=TR_AADT');
    expect(urls[0]).toContain('flow_scope=whole_road');
    expect(urls[1]).toContain('metric_type=TR_AADT');
  });
});
