import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionWorkspacePage from './CollectionWorkspacePage';
import { collectionApi, type CollectionReceipt, type CollectionWork } from './collection.api';

const session = vi.hoisted(() => ({ user: { id: 'actor' }, tenantId: 'tenant', roleLevel: 5 }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (selector: (value: typeof session) => unknown) => selector(session) }));
vi.mock('./collection.api', async original => {
  const actual = await original<typeof import('./collection.api')>();
  return { ...actual, collectionApi: { list: vi.fn(), work: vi.fn(), receipts: vi.fn(), receipt: vi.fn(), media: vi.fn(), capture: vi.fn(), forward: vi.fn(), review: vi.fn() } };
});

let client: QueryClient;
let work: CollectionWork;
let receipt: CollectionReceipt;
const api = vi.mocked(collectionApi);

function mount() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/field-collection/work-one']}>
    <Routes><Route path="/field-collection/:workId" element={<CollectionWorkspacePage />} /></Routes>
  </MemoryRouter></QueryClientProvider>);
}

beforeEach(() => {
  vi.clearAllMocks();
  session.roleLevel = 5;
  work = { id: 'work-one', connection_id: 'connection', design_id: 'design', target_id: 'target',
    form_id: 'published-position-form', form_version: '1', assigned_user_id: 'collector', reviewer_user_id: 'reviewer',
    active: true, design_name: 'PCC migration: Market Street', target_code: 'FAT-042', transfer_active: true,
    intake_configured: true, available_actions: ['capture', 'forward'] };
  receipt = { id: 'receipt-one', instance_id: 'uuid:00000000-0000-4000-8000-000000000001', revision_id: 'revision',
    created_at: '2026-11-13T12:00:00Z', status: 'RECEIVED', issues: [], submission_id: 'submission-one', review_status: 'SUBMITTED' };
  api.work.mockImplementation(async () => structuredClone(work));
  api.receipts.mockImplementation(async () => ({ success: true, data: [structuredClone(receipt)], has_more: false }));
  api.receipt.mockImplementation(async () => ({ ...structuredClone(receipt), expected_media: [], media: [],
    current_position: { type: 'Point', coordinates: [3.4, 6.5] }, reported_position: { type: 'Point', coordinates: [3.40001, 6.50001] } }));
  api.capture.mockResolvedValue(undefined);
  api.forward.mockResolvedValue(undefined);
  api.review.mockResolvedValue(undefined);
});
afterEach(() => { cleanup(); client?.clear(); });

describe('assigned collection workspace', () => {
  it('shows evidence without granting review to a collector even at admin role level', async () => {
    const user = userEvent.setup(); mount();
    await user.click(await screen.findByRole('button', { name: 'View evidence' }));
    await screen.findByText('6.500010, 3.400010 (latitude, longitude)');
    expect(screen.queryByRole('button', { name: 'Confirm review' })).not.toBeInTheDocument();
    expect(screen.queryByText('Review field position')).not.toBeInTheDocument();
    expect(api.review).not.toHaveBeenCalled();
    expect(screen.queryByText(/Filled under a previous assignment/)).not.toBeInTheDocument();
  });

  it('tells the reviewer when evidence named the assignment this one replaced', async () => {
    const user = userEvent.setup();
    api.receipt.mockImplementation(async () => ({ ...structuredClone(receipt), expected_media: [], media: [],
      current_position: null, reported_position: null, previous_assignment: 'work-before-reissue' }));
    mount();
    await user.click(await screen.findByRole('button', { name: 'View evidence' }));
    const note = await screen.findByRole('note');
    expect(note).toHaveTextContent('Filled under a previous assignment (work-before-reissue)');
    expect(note).toHaveTextContent('Check that it describes this box.');
  });

  it('shows a disguised attachment name visibly and downloads it under a neutral name', async () => {
    const user = userEvent.setup();
    const disguised = 'photo\u202egpj.exe';  // renders as "photoexe.jpg" without protection
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:evidence'), revokeObjectURL: vi.fn() });
    api.receipt.mockImplementation(async () => ({ ...structuredClone(receipt), expected_media: [disguised],
      media: [{ observation_id: 'observation', name: disguised, bytes: 2048, content_sha256: 'a'.repeat(64) }],
      current_position: null, reported_position: null }));
    api.media.mockResolvedValue(new Blob(['jpeg'], { type: 'image/jpeg' }));
    mount();
    await user.click(await screen.findByRole('button', { name: 'View evidence' }));
    const shown = 'photo\ufffdgpj.exe';
    expect(await screen.findByText(shown)).toBeInTheDocument();
    expect(screen.queryByText(disguised)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: `View attachment ${shown}` }));
    const link = await screen.findByRole('link', { name: `Download ${shown}` });
    expect(link).toHaveAttribute('download', 'field-evidence.jpg');
  });

  it('allows a server-authorized reviewer at staff level and waits for persisted acceptance', async () => {
    session.roleLevel = 1;
    work.available_actions = ['review'];
    let finish!: () => void;
    api.review.mockImplementation(() => new Promise<void>(resolve => { finish = resolve; }));
    const user = userEvent.setup(); mount();
    expect(await screen.findByRole('heading', { name: 'Field collection: FAT-042' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retrieve submission' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Get collection instructions' })).not.toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'View evidence' }));
    const confirm = await screen.findByRole('button', { name: 'Confirm review' });
    expect(confirm).toBeDisabled();
    await user.click(screen.getByRole('combobox', { name: /^Review decision/ }));
    await user.click(await screen.findByRole('option', { name: 'Accept field position' }));
    await user.click(confirm);
    await waitFor(() => expect(api.review).toHaveBeenCalledWith('work-one', 'receipt-one', 'ACCEPT', ''));
    expect(confirm).toBeDisabled();
    expect(screen.queryByText('Field position accepted.')).not.toBeInTheDocument();
    await act(async () => { receipt.review_status = 'ACCEPTED'; finish(); });
    expect(await screen.findByText('Field position accepted.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('accepted')).toBeInTheDocument();
  });

  it('removes previously visible assignment data after a denied refresh', async () => {
    const user = userEvent.setup(); mount();
    await screen.findByRole('button', { name: 'View evidence' });
    api.work.mockRejectedValue(new Error('Assigned collection work item not found.'));
    await user.click(screen.getByRole('button', { name: 'Refresh work' }));
    expect(await screen.findByText('Assigned collection work item not found.')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Field collection: FAT-042' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'View evidence' })).not.toBeInTheDocument();
    expect(screen.queryByText('PCC migration: Market Street')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Get collection instructions' })).not.toBeInTheDocument();
  });

  it('retains separate review controls when collection transfer is paused', async () => {
    work.transfer_active = false; work.available_actions = ['review'];
    const user = userEvent.setup(); mount();
    expect(await screen.findByText('Collection is paused. Assigned staff can still view retained evidence.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Get collection instructions' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retrieve submission' })).not.toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'View evidence' }));
    expect(await screen.findByRole('button', { name: 'Confirm review' })).toBeInTheDocument();
  });

  it('does not report successful capture after provider failure', async () => {
    api.capture.mockRejectedValue(new Error('Collection provider is unavailable.'));
    const user = userEvent.setup(); mount();
    const input = await screen.findByRole('textbox', { name: 'Source submission ID' });
    await user.type(input, 'uuid:00000000-0000-4000-8000-000000000009');
    await user.click(screen.getByRole('button', { name: 'Retrieve submission' }));
    expect(await screen.findByText(/Collection provider is unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/Submission retrieved/)).not.toBeInTheDocument();
    expect(api.forward).not.toHaveBeenCalled();
  });
});
