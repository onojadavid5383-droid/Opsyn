import { beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient from '../../api/client';
import { collectionDiscoveryApi, type DiscoveryJob } from './collection.api';

vi.mock('../../api/client', () => ({ default: { post: vi.fn() } }));
const post = vi.mocked(apiClient.post);
beforeEach(() => { vi.clearAllMocks(); });

describe('discovery claim/step transport', () => {
  it('awaits a committed claim before stepping and returns no lease in public state', async () => {
    const state = { id: 'job', state: 'READY', steps: 1 } as DiscoveryJob;
    const lease = { token: 'private-lease', until: '2026-11-14T09:00:00Z' };
    post.mockResolvedValueOnce({ data: { data: { ...state, state: 'RUNNING', lease } } }).mockResolvedValueOnce({ data: { data: state } });
    const result = await collectionDiscoveryApi.runStep('work', 'job');
    expect(post.mock.calls).toEqual([
      ['/field-collection/work-items/work/discovery-jobs/job/claim', {}],
      ['/field-collection/work-items/work/discovery-jobs/job/step', { lease_token: 'private-lease' }],
    ]);
    expect(result).toEqual(state);
    expect(JSON.stringify(result)).not.toContain('private-lease');
  });
  it('does not step after a claim denial or an already terminal claim', async () => {
    post.mockRejectedValueOnce(new Error('Live lease conflict.'));
    await expect(collectionDiscoveryApi.runStep('work', 'job')).rejects.toThrow('Live lease conflict.');
    expect(post).toHaveBeenCalledTimes(1);
    post.mockResolvedValueOnce({ data: { data: { id: 'job', state: 'CANCELLED', lease: null } } });
    expect(await collectionDiscoveryApi.runStep('work', 'job')).toEqual({ id: 'job', state: 'CANCELLED' });
    expect(post).toHaveBeenCalledTimes(2);
  });
});
