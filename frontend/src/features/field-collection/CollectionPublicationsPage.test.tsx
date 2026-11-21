import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionPublicationsPage from './CollectionPublicationsPage';
import { collectionPublicationsApi, type CollectionPublication, type PublicationPolicy } from './collection.api';

const session = vi.hoisted(() => ({ user: { id: 'publisher' }, tenantId: 'tenant' }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (select: (value: typeof session) => unknown) => select(session) }));
vi.mock('./collection.api', async original => {
  const actual = await original<typeof import('./collection.api')>();
  return { ...actual, collectionPublicationsApi: { policies: vi.fn(), list: vi.fn(), status: vi.fn(), prepare: vi.fn(), publish: vi.fn() } };
});
const api = vi.mocked(collectionPublicationsApi);
let client: QueryClient;
let policy: PublicationPolicy;
let attempt: CollectionPublication;
function mount(detail = false) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/field-collection/publications'+(detail ? '/attempt' : '')]}>
    <Routes><Route path="/field-collection/publications/:publicationId?" element={<CollectionPublicationsPage />} /></Routes>
  </MemoryRouter></QueryClientProvider>);
}
beforeEach(() => {
  vi.clearAllMocks();
  policy = { policy_id: 'pcc-approved', connection_id: 'connection', schema_version_id: 'version', allowed_field_keys: ['box_id', 'position', 'photo'],
    form_name: 'PCC deployment verification', form_version: 1, source_published: true, transfer_active: true, approved_connection: true, connection_label: 'Engineering field server' };
  attempt = { id: 'attempt', policy_id: policy.policy_id, connection_id: 'connection', schema_version_id: 'version', form_id: 'published-pcc-form',
    form_version: '1', prepared_at: '2026-11-14T10:00:00Z', confirmed_at: null, status: 'PREPARED' };
  api.policies.mockImplementation(async () => ({ success: true, data: [structuredClone(policy)], has_more: false }));
  api.list.mockImplementation(async () => ({ success: true, data: [structuredClone(attempt)], has_more: false }));
  api.status.mockImplementation(async () => structuredClone(attempt));
  api.prepare.mockImplementation(async () => structuredClone(attempt));
  api.publish.mockImplementation(async () => { attempt.status = 'CONFIRMED'; attempt.confirmed_at = '2026-11-14T10:01:00Z'; return structuredClone(attempt); });
});
afterEach(() => { cleanup(); client?.clear(); });
async function choose(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('combobox', { name: /^Approved form export/ }));
  await user.click(await screen.findByRole('option', { name: 'PCC deployment verification — version 1 (pcc-approved)' }));
}
describe('approved collection publication administration', () => {
  it('prepares only a selected policy with stable retry key, shows field scope and never publishes automatically', async () => {
    api.prepare.mockRejectedValueOnce(new Error('Response interrupted.'));
    const user = userEvent.setup(); mount(); await choose(user);
    expect(screen.getByText('Exported fields: box_id, position, photo')).toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Prepare validated form' }));
    await screen.findByText(/Response interrupted/);
    await user.click(screen.getByRole('button', { name: 'Prepare validated form' }));
    expect(await screen.findByRole('heading', { name: 'Prepared; awaiting publication' })).toBeInTheDocument();
    expect(api.prepare.mock.calls).toHaveLength(2);
    expect(api.prepare.mock.calls[0]).toEqual(api.prepare.mock.calls[1]);
    expect(api.prepare.mock.calls[0][0]).toBe('pcc-approved');
    expect(api.publish).not.toHaveBeenCalled();
  });
  it('requires confirmation and waits for persisted publication', async () => {
    let finish!: (value: CollectionPublication) => void;
    api.publish.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const user = userEvent.setup(); mount(true);
    await user.click(await screen.findByRole('button', { name: 'Publish prepared form' }));
    expect(api.publish).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Confirm publication' }));
    await waitFor(() => expect(api.publish).toHaveBeenCalledWith('attempt'));
    expect(screen.queryByRole('heading', { name: 'Publication confirmed' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm publication' })).toBeDisabled();
    await act(async () => { attempt.status = 'CONFIRMED'; finish(structuredClone(attempt)); });
    expect(await screen.findByRole('heading', { name: 'Publication confirmed' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Publish prepared form' })).not.toBeInTheDocument();
  });
  it('retries the same prepared attempt after an unconfirmed provider response', async () => {
    api.publish.mockRejectedValueOnce(new Error('Central outcome is unconfirmed.'));
    const user = userEvent.setup(); mount(true);
    await user.click(await screen.findByRole('button', { name: 'Publish prepared form' }));
    await user.click(screen.getByRole('button', { name: 'Confirm publication' }));
    await waitFor(() => expect(screen.getAllByText(/Central outcome is unconfirmed/)).toHaveLength(2));
    expect(screen.queryByRole('heading', { name: 'Publication confirmed' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Confirm publication' }));
    expect(await screen.findByRole('heading', { name: 'Publication confirmed' })).toBeInTheDocument();
    expect(api.publish.mock.calls).toEqual([['attempt'], ['attempt']]);
  });
  it('hides previously visible publication metadata and controls after revocation', async () => {
    const user = userEvent.setup(); mount(true);
    await screen.findByText('published-pcc-form');
    api.status.mockRejectedValue({ status: 403, message: 'Form administration revoked.' });
    await user.click(screen.getByRole('button', { name: 'Refresh publications' }));
    expect(await screen.findByText('Form administration revoked.')).toBeInTheDocument();
    expect(screen.queryByText('published-pcc-form')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Publish prepared form' })).not.toBeInTheDocument();
  });
  it('retains the history list when the approved export runtime is unavailable', async () => {
    api.policies.mockRejectedValue({ status: 503, message: 'Pinned validator is unavailable.' });
    mount();
    expect(await screen.findByText('published-pcc-form')).toBeInTheDocument();
    expect(await screen.findByText(/Retained publication attempts remain listed below/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Prepare validated form' })).not.toBeInTheDocument();
  });
  it('prevents preparation when the selected source or approved connection is unavailable', async () => {
    policy.approved_connection = false;
    const user = userEvent.setup(); mount(); await choose(user);
    expect(screen.getByRole('button', { name: 'Prepare validated form' })).toBeDisabled();
    expect(api.prepare).not.toHaveBeenCalled();
  });
  it('prioritizes a publish permission denial over an unrelated policy outage and hides retained metadata', async () => {
    api.policies.mockRejectedValue({ status: 503, message: 'Export runtime unavailable.' });
    api.publish.mockRejectedValue({ status: 403, message: 'Publication permission revoked.' });
    const user = userEvent.setup(); mount(true);
    await user.click(await screen.findByRole('button', { name: 'Publish prepared form' }));
    await user.click(screen.getByRole('button', { name: 'Confirm publication' }));
    expect(await screen.findByText('Publication permission revoked.')).toBeInTheDocument();
    expect(screen.queryByText('published-pcc-form')).not.toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Publish prepared form' })).not.toBeInTheDocument();
  });
});
