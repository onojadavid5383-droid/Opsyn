import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionAssignmentsPage from './CollectionAssignmentsPage';
import { collectionAssignmentsApi, type CollectionAssignmentRecord, type FormAccessRecord } from './collection.assignments.api';

const session = vi.hoisted(() => ({ tenantId: 'tenant', user: { id: 'coordinator' }, roleLevel: 5 }));
vi.mock('../../store/auth.store', () => ({ useAuthStore: (select: (state: typeof session) => unknown) => select(session) }));
vi.mock('./collection.assignments.api', () => ({ collectionAssignmentsApi: {
  designs: vi.fn(), connections: vi.fn(), targets: vi.fn(), staff: vi.fn(), forms: vi.fn(), collectors: vi.fn(),
  issue: vi.fn(), issued: vi.fn(), assignment: vi.fn(), accessHistory: vi.fn(), requestAccess: vi.fn(), applyAccess: vi.fn(),
} }));
const api = vi.mocked(collectionAssignmentsApi);
let client: QueryClient;
const record: CollectionAssignmentRecord = { id: 'work-one', connection_id: 'connection', design_id: 'design', target_id: 'target',
  form_id: 'approved-position', form_version: '1', assigned_user_id: 'collector', reviewer_user_id: 'reviewer', active: true,
  issued_at: '2026-11-14T12:00:00Z', design_name: 'PCC migration', target_code: 'FAT-042', package_number: 'PKG-02',
  package_status: 'IN_PROGRESS', transfer_active: true, collector_name: 'Technician One', reviewer_name: 'Manager One',
  target_changed: false, can_open_work: false };

function access(outcome: FormAccessRecord['outcome'], extra: Partial<FormAccessRecord> = {}): FormAccessRecord {
  return { id: 'access-1', work_item_id: 'work-one', connection_id: 'connection', form_id: 'approved-position', form_version: '1',
    central_actor_id: 123, action: 'GRANT', outcome, requested_by: 'coordinator', created_at: '2026-11-18T10:00:00Z',
    resolved_at: outcome === 'PENDING' ? null : '2026-11-18T10:00:01Z', ...extra };
}
function page<T>(data: T[]) { return { success: true, data, has_more: false, next_cursor: null }; }
function mount(path = '/field-collection/assignments/new') {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/field-collection/assignments" element={<CollectionAssignmentsPage />} />
    <Route path="/field-collection/assignments/new" element={<CollectionAssignmentsPage />} />
    <Route path="/field-collection/assignments/:assignmentId" element={<CollectionAssignmentsPage />} />
  </Routes></MemoryRouter></QueryClientProvider>);
}
async function choose(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  const control = await screen.findByRole('combobox', { name: new RegExp(`^${label}`) });
  await waitFor(() => expect(control).toBeEnabled());
  await user.click(control);
  await user.click(await screen.findByRole('option', { name: option }));
}
async function fill(user: ReturnType<typeof userEvent.setup>) {
  await choose(user, 'Design', 'PCC migration');
  await choose(user, 'Collection connection', 'Approved ODK');
  await choose(user, 'Released asset', 'FAT-042 — PKG-02');
  await choose(user, 'Collector', 'Technician One');
  await choose(user, 'Separate reviewer', 'Manager One');
  await choose(user, 'Published form', 'Approved position — version 1');
  await choose(user, 'Central collector', 'Field crew 123 (#123)');
}

beforeEach(() => {
  vi.clearAllMocks();
  api.designs.mockResolvedValue(page([{ id: 'design', name: 'PCC migration' }, { id: 'expansion', name: 'Expansion' }]));
  api.connections.mockResolvedValue(page([{ id: 'connection', label: 'Approved ODK', transfer_active: true }]));
  api.targets.mockResolvedValue(page([{ id: 'target', asset_code: 'FAT-042', asset_type: 'FAT', deployment_id: 'package', package_number: 'PKG-02' }]));
  api.staff.mockResolvedValue(page([{ id: 'collector', username: 'Technician One', can_capture: true, can_review: true },
    { id: 'reviewer', username: 'Manager One', can_capture: false, can_review: true }]));
  api.forms.mockResolvedValue(page([{ id: 'version', title: 'Approved position', form_id: 'approved-position', form_version: '1', transfer_active: true,
    fields: [{ key: 'position', label: 'GPS position', type: 'coordinates', required: true },
      { key: 'box_id', label: 'Box identifier', type: 'string', required: true },
      { key: 'work_item_ref', label: 'Work reference', type: 'string', required: true }] }]));
  api.collectors.mockResolvedValue({ success: true, data: [{ id: 123, display_name: 'Field crew 123', active: true },
    { id: 300, display_name: 'Retired crew', active: false }], has_more: false, next_cursor: null });
  api.issue.mockResolvedValue(structuredClone(record));
  api.assignment.mockImplementation(async () => structuredClone(record));
  api.issued.mockResolvedValue(page([structuredClone(record)]));
  api.accessHistory.mockResolvedValue([]);
  api.requestAccess.mockResolvedValue(access('PENDING'));
  api.applyAccess.mockResolvedValue(access('CONFIRMED'));
});
async function openAccess(user: ReturnType<typeof userEvent.setup>, action: 'Grant form access' | 'Revoke form access' = 'Grant form access') {
  mount('/field-collection/assignments/work-one');
  await screen.findByRole('heading', { name: 'Collector form access' });
  await user.click(screen.getByRole('button', { name: action }));
  return screen.findByRole('dialog', { name: `${action}?` });
}
afterEach(() => { cleanup(); client?.clear(); });

// U30: each case drives 7+ real listbox selections; under main's full parallel run (50 files) that
// exceeded Vitest's 5 s default intermittently, while passing alone. The timeout reflects that load.
describe('coordinator collection assignments', { timeout: 20000 }, () => {
  it('requires an explicit confirmation and shows retained server identity', async () => {
    const user = userEvent.setup(); mount();
    await fill(user);
    await user.click(screen.getByRole('button', { name: 'Review assignment' }));
    const dialog = await screen.findByRole('dialog', { name: 'Issue this collection assignment?' });
    expect(within(dialog).getByText('Field crew 123 (#123)')).toBeInTheDocument();
    expect(api.collectors).toHaveBeenCalledWith('design', 'connection', undefined);
    expect(api.issue).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Issue collection assignment' }));
    await screen.findByRole('heading', { name: 'Collection assignment: FAT-042' });
    expect(api.issue).toHaveBeenCalledTimes(1);
    expect(api.issue.mock.calls[0][0]).toMatchObject({ design_id: 'design', target_id: 'target', connection_id: 'connection',
      schema_version_id: 'version', assigned_user_id: 'collector', reviewer_user_id: 'reviewer', central_actor_id: 123,
      max_accuracy_m: 10, position_field: 'position', code_field: 'box_id', reference_field: 'work_item_ref' });
    expect(screen.getByText('work-one', { exact: true })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Open your assigned work' })).not.toBeInTheDocument();
  });

  it('retries the exact frozen body and key after an uncertain response', async () => {
    api.issue.mockRejectedValueOnce(new Error('The response was uncertain.'));
    const user = userEvent.setup(); mount(); await fill(user);
    await user.click(screen.getByRole('button', { name: 'Review assignment' }));
    await user.click(await screen.findByRole('button', { name: 'Issue collection assignment' }));
    await screen.findByRole('alert');
    expect(screen.queryByRole('heading', { name: 'Collection assignment: FAT-042' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Back to assignment' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('combobox', { name: /^Design/ })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Resume same assignment' }));
    await user.click(await screen.findByRole('button', { name: 'Retry same assignment' }));
    await screen.findByRole('heading', { name: 'Collection assignment: FAT-042' });
    expect(api.issue).toHaveBeenCalledTimes(2);
    expect(api.issue.mock.calls[1][0]).toEqual(api.issue.mock.calls[0][0]);
  }); // Includes selection, two dialogs, dismissal and same-request recovery (suite timeout).

  it('never offers the selected collector as their own separate reviewer', async () => {
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await choose(user, 'Collector', 'Technician One');
    await user.click(screen.getByRole('combobox', { name: /^Separate reviewer/ }));
    const list = within(await screen.findByRole('listbox', { name: /^Separate reviewer/ }));
    expect(list.queryByRole('option', { name: 'Technician One' })).not.toBeInTheDocument();
    expect(list.getByRole('option', { name: 'Manager One' })).toBeInTheDocument();
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('offers no creation controls after server denial even at admin role level', async () => {
    api.designs.mockRejectedValue(Object.assign(new Error('Coordination access denied.'), { status: 403 }));
    mount();
    await screen.findByText('Coordination access denied.');
    expect(screen.queryByRole('combobox', { name: /^Design/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Review assignment' })).not.toBeInTheDocument();
  });

  it('hides retained metadata after a denied refresh', async () => {
    const user = userEvent.setup(); mount('/field-collection/assignments/work-one');
    await screen.findByRole('heading', { name: 'Collection assignment: FAT-042' });
    api.assignment.mockRejectedValue(Object.assign(new Error('Project ownership changed.'), { status: 403 }));
    await user.click(screen.getByRole('button', { name: 'Refresh assignment' }));
    await screen.findByText('Project ownership changed.');
    expect(screen.queryByText('Technician One')).not.toBeInTheDocument();
    expect(screen.queryByText('work-one', { exact: true })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Collection assignment: FAT-042' })).not.toBeInTheDocument();
  });

  it('reports a changed target as an update without claiming deployment completion', async () => {
    api.assignment.mockResolvedValue({ ...record, target_changed: true });
    mount('/field-collection/assignments/work-one');
    await screen.findByText('Assignment issued. Target updated since issuance.');
    expect(screen.queryByText(/deployment completed/i)).not.toBeInTheDocument();
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('uses the scanned cursor when a filtered connection page has no choices', async () => {
    api.connections.mockResolvedValueOnce({ success: true, data: [], has_more: true, next_cursor: 'scanned-cursor' });
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await user.click(await screen.findByRole('button', { name: 'Load more connections' }));
    await waitFor(() => expect(api.connections).toHaveBeenCalledWith('design', 'scanned-cursor'));
    await choose(user, 'Collection connection', 'Approved ODK');
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('clears dependent selections when the project design changes', async () => {
    const user = userEvent.setup(); mount(); await fill(user);
    await choose(user, 'Design', 'Expansion');
    expect(screen.queryByRole('combobox', { name: /^Central collector/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review assignment' })).toBeDisabled();
    expect(screen.getByRole('combobox', { name: /^Collector/ })).toHaveTextContent('Choose a capable collector');
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('allows cancellation before issuing without creating work', async () => {
    const user = userEvent.setup(); mount(); await fill(user);
    await user.click(screen.getByRole('button', { name: 'Review assignment' }));
    await user.click(await screen.findByRole('button', { name: 'Back to assignment' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('combobox', { name: /^Design/ })).toBeEnabled();
    expect(api.issue).not.toHaveBeenCalled();
  });
  it('offers directory App Users by name and ID, never an inactive one, with no manual ID entry', async () => {
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await choose(user, 'Collection connection', 'Approved ODK');
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument();
    const control = await screen.findByRole('combobox', { name: /^Central collector/ });
    await waitFor(() => expect(control).toBeEnabled());
    await user.click(control);
    const list = within(await screen.findByRole('listbox', { name: /^Central collector/ }));
    expect(list.getByRole('option', { name: 'Field crew 123 (#123)' })).not.toHaveAttribute('aria-disabled');
    expect(list.getByRole('option', { name: 'Retired crew (#300) — inactive' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByText(/not linked to staff accounts/)).toBeInTheDocument();
  });

  it('pages the collector directory with its numeric cursor', async () => {
    api.collectors.mockResolvedValueOnce({ success: true, data: [{ id: 123, display_name: 'Field crew 123', active: true }], has_more: true, next_cursor: 123 })
      .mockResolvedValueOnce({ success: true, data: [{ id: 200, display_name: 'Field crew 200', active: true }], has_more: false, next_cursor: null });
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await choose(user, 'Collection connection', 'Approved ODK');
    await user.click(await screen.findByRole('button', { name: 'Load more collectors' }));
    await waitFor(() => expect(api.collectors).toHaveBeenCalledWith('design', 'connection', 123));
    await choose(user, 'Central collector', 'Field crew 200 (#200)');
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('keeps other choices when the directory is unavailable, blocks review, and recovers on retry', async () => {
    api.collectors.mockRejectedValueOnce(Object.assign(new Error('Collection provider is unavailable.'), { status: 502 }));
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await choose(user, 'Collection connection', 'Approved ODK');
    await choose(user, 'Released asset', 'FAT-042 — PKG-02');
    await screen.findByText(/collector directory could not be read/);
    expect(screen.getByRole('combobox', { name: /^Released asset/ })).toHaveTextContent('FAT-042 — PKG-02');
    expect(screen.getByRole('combobox', { name: /^Central collector/ })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Review assignment' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Retry collector directory' }));
    await choose(user, 'Central collector', 'Field crew 123 (#123)');
    expect(screen.queryByText(/collector directory could not be read/)).not.toBeInTheDocument();
    expect(api.issue).not.toHaveBeenCalled();
  });

  it('clears the whole form when the directory read is denied', async () => {
    api.collectors.mockRejectedValue(Object.assign(new Error('Project ownership changed.'), { status: 403 }));
    const user = userEvent.setup(); mount(); await choose(user, 'Design', 'PCC migration');
    await choose(user, 'Collection connection', 'Approved ODK');
    await screen.findByText('Project ownership changed.');
    expect(screen.queryByRole('combobox', { name: /^Design/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Field crew/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Review assignment' })).not.toBeInTheDocument();
  });
  it('grants form access only after confirmation, as one recorded intent then one apply', async () => {
    const user = userEvent.setup();
    const dialog = await openAccess(user);
    expect(within(dialog).getByText(/approved-position version 1/)).toBeInTheDocument();
    expect(api.requestAccess).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole('button', { name: 'Confirm: grant form access' }));
    await screen.findByText('Grant form access: Confirmed on ODK Central.');
    expect(api.requestAccess).toHaveBeenCalledWith('work-one', { idempotency_key: expect.any(String), action: 'GRANT' });
    expect(api.applyAccess).toHaveBeenCalledWith('work-one', 'access-1');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('retries a failed change with the exact same key, never a new request', async () => {
    api.applyAccess.mockRejectedValueOnce(new Error('The response was interrupted.'));
    const user = userEvent.setup();
    const dialog = await openAccess(user, 'Revoke form access');
    await user.click(within(dialog).getByRole('button', { name: 'Confirm: revoke form access' }));
    await within(dialog).findByRole('alert');
    await user.click(within(dialog).getByRole('button', { name: 'Not now' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await user.click(await screen.findByRole('button', { name: 'Resume same request' }));
    await user.click(await screen.findByRole('button', { name: 'Retry same request' }));
    await screen.findByText('Grant form access: Confirmed on ODK Central.');
    expect(api.requestAccess).toHaveBeenCalledTimes(2);
    expect(api.requestAccess.mock.calls[1][1]).toEqual(api.requestAccess.mock.calls[0][1]);
    expect(api.requestAccess.mock.calls[0][1].action).toBe('REVOKE');
  });

  it('offers reconciliation of the same intent when Central did not confirm', async () => {
    api.applyAccess.mockResolvedValueOnce(access('UNCERTAIN', { reason: 'Central did not confirm the change.' }));
    const user = userEvent.setup();
    const dialog = await openAccess(user);
    await user.click(within(dialog).getByRole('button', { name: 'Confirm: grant form access' }));
    await screen.findByText(/Not confirmed — reconcile with ODK Central/);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await user.click(await screen.findByRole('button', { name: 'Reconcile with ODK Central' }));
    await screen.findByText('Grant form access: Confirmed on ODK Central.');
    expect(api.applyAccess).toHaveBeenNthCalledWith(2, 'work-one', 'access-1');
    expect(api.requestAccess).toHaveBeenCalledTimes(1);
  });

  it('shows a provider refusal with its reason and records history', async () => {
    api.applyAccess.mockResolvedValueOnce(access('REFUSED', { reason: 'Central refused the access change (HTTP 403).' }));
    api.accessHistory.mockResolvedValueOnce([]).mockResolvedValue([access('REFUSED')]);
    const user = userEvent.setup();
    const dialog = await openAccess(user);
    await user.click(within(dialog).getByRole('button', { name: 'Confirm: grant form access' }));
    await screen.findByText(/Refused by ODK Central\. Central refused the access change \(HTTP 403\)\./);
    await waitFor(() => expect(screen.getAllByText('Refused by ODK Central')).not.toHaveLength(0));
  });

  it('shows no access controls when the access history is denied', async () => {
    api.accessHistory.mockRejectedValue(Object.assign(new Error('Project ownership changed.'), { status: 403 }));
    mount('/field-collection/assignments/work-one');
    await screen.findByRole('heading', { name: 'Collection assignment: FAT-042' });
    await waitFor(() => expect(api.accessHistory).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Collector form access' })).not.toBeInTheDocument());
    expect(screen.queryByRole('button', { name: 'Grant form access' })).not.toBeInTheDocument();
  });
});
