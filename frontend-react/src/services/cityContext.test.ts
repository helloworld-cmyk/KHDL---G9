import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient, clearCache } from './apiClient';

const reply = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));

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
