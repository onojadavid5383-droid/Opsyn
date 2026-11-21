import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionConnectionsPage from './CollectionConnectionsPage';
import { collectionConnectionsApi, type CollectionConnection } from './collection.api';

const session = vi.hoisted(() => ({ user: { id: 'actor-one' }, tenantId: 'tenant-one', roleLevel: 1 }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (selector: (value: typeof session) => unknown) => selector(session) }));
vi.mock('./collection.api', async original => {
  const actual = await original<typeof import('./collection.api')>();
  return { ...actual, collectionConnectionsApi: { profiles: vi.fn(), list: vi.fn(), create: vi.fn(), transfer: vi.fn() } };
});
const api = vi.mocked(collectionConnectionsApi);
let client: QueryClient;
let row: CollectionConnection;
let rows: CollectionConnection[];
const profile = { profile_id: 'central-approved', label: 'Engineering field server', base_url: 'https://central.test', project_id: 7 };
function mount() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = () => <QueryClientProvider client={client}><MemoryRouter><CollectionConnectionsPage /></MemoryRouter></QueryClientProvider>;
  return { ...render(view()), view };
}
beforeEach(() => {
  vi.clearAllMocks();
  session.user = { id: 'actor-one' }; session.tenantId = 'tenant-one'; session.roleLevel = 1;
  row = { id: 'connection-one', profile_id: profile.profile_id, base_url: profile.base_url, project_id: 7, active: true, created_at: '2026-11-14T08:00:00Z' };
  rows = [row];
  api.profiles.mockResolvedValue([profile]);
  api.list.mockImplementation(async () => ({ success: true, data: structuredClone(rows), has_more: false }));
  api.create.mockImplementation(async () => ({ ...structuredClone(row), reused: true }));
  api.transfer.mockImplementation(async (_, active) => { row.active = active; return structuredClone(row); });
});
afterEach(() => { cleanup(); client?.clear(); });
async function choose(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('combobox', { name: /^Approved server profile/ }));
  await user.click(await screen.findByRole('option', { name: 'Engineering field server — project 7' }));
}

describe('approved collection connection administration', () => {
  it('uses server permission at staff level, waits for persisted creation and submits only the approved profile id', async () => {
    rows = [];
    let finish!: (value: CollectionConnection & { reused: boolean }) => void;
    api.create.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const user = userEvent.setup(); mount(); await choose(user);
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create or reuse connection' }));
    await waitFor(() => expect(api.create.mock.calls[0][0]).toBe('central-approved'));
    expect(screen.queryByText('Collection connection created.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create or reuse connection' })).toBeDisabled();
    await act(async () => { rows = [row]; finish({ ...row, reused: false }); });
    expect(await screen.findByText('Collection connection created.')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Pause transfer for central-approved' })).toBeInTheDocument();
  });
  it('requires explicit pause/enable confirmation and preserves paused state on reuse', async () => {
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Pause transfer for central-approved' }));
    expect(api.transfer).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(api.transfer).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Pause transfer for central-approved' }));
    await user.click(screen.getByRole('button', { name: 'Confirm pause' }));
    expect(await screen.findByText('Collection transfer paused. Retained evidence remains available.')).toBeInTheDocument();
    expect(row.active).toBe(false);
    await choose(user);
    await user.click(screen.getByRole('button', { name: 'Create or reuse connection' }));
    expect(await screen.findByText('Existing connection reused. Transfer state is unchanged.')).toBeInTheDocument();
    expect(row.active).toBe(false);
    await user.click(screen.getByRole('button', { name: 'Enable transfer for central-approved' }));
    await user.click(screen.getByRole('button', { name: 'Confirm enable' }));
    expect(await screen.findByText('Collection transfer enabled.')).toBeInTheDocument();
    expect(row.active).toBe(true);
  });
  it('hides previously authorized data after denied refresh even at admin role level', async () => {
    session.roleLevel = 5;
    const user = userEvent.setup(); mount();
    await screen.findByRole('button', { name: 'Pause transfer for central-approved' });
    api.profiles.mockRejectedValue({ status: 403, message: 'Permission revoked.' });
    await user.click(screen.getByRole('button', { name: 'Refresh connections' }));
    expect(await screen.findByText('Permission revoked.')).toBeInTheDocument();
    expect(screen.queryByText('Engineering field server')).not.toBeInTheDocument();
    expect(screen.queryByText('https://central.test')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Pause transfer for central-approved' })).not.toBeInTheDocument();
  });
  it('hides metadata immediately after a mutation denial and does not report success', async () => {
    api.transfer.mockRejectedValue({ status: 403, message: 'Administration is no longer granted.' });
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Pause transfer for central-approved' }));
    await user.click(screen.getByRole('button', { name: 'Confirm pause' }));
    expect(await screen.findByText('Administration is no longer granted.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByText('Engineering field server')).not.toBeInTheDocument();
    expect(screen.queryByText('Collection transfer paused. Retained evidence remains available.')).not.toBeInTheDocument();
  });
  it('allows pause but prevents enable for an unavailable or changed approved mapping', async () => {
    row.base_url = 'https://retired.test';
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Pause transfer for central-approved' }));
    await user.click(screen.getByRole('button', { name: 'Confirm pause' }));
    expect(await screen.findByRole('button', { name: 'Enable transfer for central-approved' })).toBeDisabled();
    expect(screen.getByText(/Approved profile unavailable or changed/)).toBeInTheDocument();
  });
  it('supports cursor pagination and isolates cached data when the actor and tenant change', async () => {
    const second = { ...row, id: 'connection-two', profile_id: 'second-approved' };
    api.list.mockImplementation(async after => ({ success: true, data: [structuredClone(after ? second : row)], has_more: !after }));
    const user = userEvent.setup(); const mounted = mount();
    await user.click(await screen.findByRole('button', { name: 'Load more connections' }));
    expect(await screen.findByRole('button', { name: 'Pause transfer for second-approved' })).toBeInTheDocument();
    expect(api.list.mock.calls.map(call => call[0])).toEqual([undefined, 'connection-one']);
    api.profiles.mockRejectedValue({ status: 403, message: 'Other tenant denied.' });
    api.list.mockRejectedValue({ status: 403, message: 'Other tenant denied.' });
    session.user = { id: 'actor-two' }; session.tenantId = 'tenant-two';
    mounted.rerender(mounted.view());
    expect(screen.queryByText('Engineering field server')).not.toBeInTheDocument();
    await screen.findByText('Other tenant denied.');
    expect(screen.queryByRole('button', { name: 'Pause transfer for second-approved' })).not.toBeInTheDocument();
  });
  it('keeps the confirmed transfer state and offers retry after a server conflict', async () => {
    api.transfer.mockRejectedValue({ status: 409, message: 'Approved profile changed; reconcile before enabling transfer.' });
    row.active = false;
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'Enable transfer for central-approved' }));
    await user.click(screen.getByRole('button', { name: 'Confirm enable' }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText(/Approved profile changed; reconcile/)).toHaveLength(2));
    expect(row.active).toBe(false);
    expect(screen.queryByText('Collection transfer enabled.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm enable' })).toBeEnabled();
  });
});
