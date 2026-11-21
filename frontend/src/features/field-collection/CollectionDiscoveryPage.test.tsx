import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionDiscoveryPage from './CollectionDiscoveryPage';
import { collectionApi, collectionDiscoveryApi, type CollectionWork, type DiscoveryJob } from './collection.api';

const session = vi.hoisted(() => ({ user: { id: 'collector' }, tenantId: 'tenant' }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (select: (value: typeof session) => unknown) => select(session) }));
vi.mock('./collection.api', async original => {
  const actual = await original<typeof import('./collection.api')>();
  return { ...actual, collectionApi: { work: vi.fn() }, collectionDiscoveryApi: {
    list: vi.fn(), status: vi.fn(), create: vi.fn(), cancel: vi.fn(), runStep: vi.fn(),
  } };
});
const api = vi.mocked(collectionDiscoveryApi);
const workApi = vi.mocked(collectionApi);
let client: QueryClient;
let work: CollectionWork;
let job: DiscoveryJob;
let records: DiscoveryJob[];
function mount(detail = true) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/field-collection/work/discovery' + (detail ? '/job-one' : '')]}>
    <Routes><Route path="/field-collection/:workId/discovery/:jobId?" element={<CollectionDiscoveryPage />} /></Routes>
  </MemoryRouter></QueryClientProvider>);
}
beforeEach(() => {
  vi.clearAllMocks();
  work = { id: 'work', connection_id: 'connection', design_id: 'design', target_id: 'target', form_id: 'form', form_version: '1',
    assigned_user_id: 'collector', reviewer_user_id: 'reviewer', active: true, design_name: 'Market Street migration',
    target_code: 'FAT-042', transfer_active: true, intake_configured: true, available_actions: ['capture', 'forward'] };
  job = { id: 'job-one', work_item_id: 'work', state: 'READY', revision: 0, claims: 0, steps: 0, failures: 0, code: null,
    next_attempt_at: '2026-11-14T08:00:00Z', expires_at: '2026-11-14T09:00:00Z', created_at: '2026-11-14T08:00:00Z', updated_at: '2026-11-14T08:00:00Z', reused: false, events: [] };
  records = [job];
  workApi.work.mockImplementation(async () => structuredClone(work));
  api.list.mockImplementation(async () => ({ success: true, data: structuredClone(records), has_more: false }));
  api.status.mockImplementation(async () => structuredClone(job));
  api.create.mockImplementation(async () => structuredClone(job));
  api.cancel.mockImplementation(async () => { job.state = 'CANCELLED'; return structuredClone(job); });
  api.runStep.mockImplementation(async () => { job.steps++; return structuredClone(job); });
});
afterEach(() => { cleanup(); client?.clear(); });

describe('assigned finite submission scans', () => {
  it('performs one user-requested step, waits for persistence and never equates scan completion with approval', async () => {
    let finish!: (value: DiscoveryJob) => void;
    api.runStep.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Run one retrieval step' }));
    expect(api.runStep.mock.calls).toEqual([['work', 'job-one']]);
    expect(screen.getByRole('button', { name: 'Run one retrieval step' })).toBeDisabled();
    expect(screen.queryByRole('heading', { name: 'Scan complete' })).not.toBeInTheDocument();
    await act(async () => { job.state = 'SUCCEEDED'; job.steps = 2; finish(structuredClone(job)); });
    expect(await screen.findByRole('heading', { name: 'Scan complete' })).toBeInTheDocument();
    expect(screen.getByText(/it has not been approved by completing this scan/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Run one retrieval step' })).not.toBeInTheDocument();
    expect(api.runStep).toHaveBeenCalledTimes(1);
  });
  it('retains the same creation key after an uncertain response and opens a stable job route', async () => {
    records = [];
    api.create.mockRejectedValueOnce(new Error('Connection interrupted.'));
    const user = userEvent.setup(); mount(false);
    await user.click(await screen.findByRole('button', { name: 'Start a submission scan' }));
    await screen.findByText(/Connection interrupted/);
    await user.click(screen.getByRole('button', { name: 'Start a submission scan' }));
    expect(await screen.findByRole('heading', { name: 'Ready for next step' })).toBeInTheDocument();
    expect(api.create.mock.calls).toHaveLength(2);
    expect(api.create.mock.calls[0]).toEqual(api.create.mock.calls[1]);
    expect(api.create.mock.calls[0][1]).toMatch(/^[0-9a-f-]{36}$/);
    expect(api.status.mock.calls[0]).toEqual(['work', 'job-one']);
  });
  it('keeps retained status and explicit cancellation available while transfer is paused', async () => {
    work.transfer_active = false; work.available_actions = [];
    const user = userEvent.setup(); mount();
    expect(await screen.findByRole('button', { name: 'Run one retrieval step' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Cancel scan' }));
    expect(api.cancel).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Keep scan' }));
    expect(api.cancel).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Cancel scan' }));
    await user.click(screen.getByRole('button', { name: 'Confirm cancellation' }));
    expect(await screen.findByRole('heading', { name: 'Scan cancelled' })).toBeInTheDocument();
    expect(api.cancel).toHaveBeenCalledTimes(1);
    expect(api.runStep).not.toHaveBeenCalled();
  });
  it('hides cached assignment/job details and controls after a denied refresh', async () => {
    const user = userEvent.setup(); mount();
    await screen.findByRole('heading', { name: 'Ready for next step' });
    api.status.mockRejectedValue({ status: 403, message: 'Assignment permission revoked.' });
    await user.click(screen.getByRole('button', { name: 'Refresh scans' }));
    expect(await screen.findByText('Assignment permission revoked.')).toBeInTheDocument();
    expect(screen.queryByText('Market Street migration')).not.toBeInTheDocument();
    expect(screen.queryByText('job-one')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Run one retrieval step' })).not.toBeInTheDocument();
  });
  it('shows retry state as a server outcome and does not repeat the step automatically', async () => {
    api.runStep.mockImplementation(async () => { job.state = 'RETRY'; job.failures = 1; job.code = 'SOURCE_UNAVAILABLE'; return structuredClone(job); });
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Run one retrieval step' }));
    expect(await screen.findByRole('heading', { name: 'Waiting to retry' })).toBeInTheDocument();
    expect(screen.getByText('Retry after')).toBeInTheDocument();
    expect(screen.getByText(/collection server is unavailable/)).toBeInTheDocument();
    expect(api.runStep).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('heading', { name: 'Scan complete' })).not.toBeInTheDocument();
  });
  it('hides a denied mutation without falsely reporting a completed step', async () => {
    api.runStep.mockRejectedValue({ status: 403, message: 'Capturer changed.' });
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Run one retrieval step' }));
    expect(await screen.findByText('Capturer changed.')).toBeInTheDocument();
    expect(screen.queryByText('Market Street migration')).not.toBeInTheDocument();
    expect(screen.queryByText('Step recorded. Check the current scan state before continuing.')).not.toBeInTheDocument();
  });
  it('lists an active scan after reload and prevents a second creation', async () => {
    job.state = 'RUNNING'; mount(false);
    expect(await screen.findByRole('button', { name: 'Start a submission scan' })).toBeDisabled();
    expect(await screen.findByText('Step claimed')).toBeInTheDocument();
    expect(api.create).not.toHaveBeenCalled();
    await waitFor(() => expect(api.list).toHaveBeenCalledWith('work', undefined));
  });
});
