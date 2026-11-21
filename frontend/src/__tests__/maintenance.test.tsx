// ============================================================
// Chunk 5.5 — maintenance change sets in the inspector: a fault is proposed from a ticket (a new change set) with a
// reason; the set is opened in place and submitted, approved (the author's own approval is refused by the server and
// said in words), rejected with a reason, published; an item whose record changed since says publishing will refuse.
// ============================================================

import type { ReactNode } from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { NetChangeSet } from '@shared';

vi.mock('../api/network.api', async orig => {
  const actual = await orig<typeof import('../api/network.api')>();
  return { ...actual, networkApi: { changeSets: vi.fn(), changeSet: vi.fn(), openChangeSet: vi.fn(), addChangeItem: vi.fn(),
                                    removeChangeItem: vi.fn(), changeSetStep: vi.fn() } };
});

import { networkApi } from '../api/network.api';
import { MaintenanceSection } from '../features/network-map/MaintenanceSections';

const api = vi.mocked(networkApi);
function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
beforeEach(() => { for (const f of Object.values(api)) (f as ReturnType<typeof vi.fn>).mockReset?.(); });

const SET: NetChangeSet = {
  id: 'cs1', status: 'SUBMITTED', title: 'Water ingress at the clinic', task_id: 't1', ticket: 'TSK-0042', task_title: 'Fault',
  author: 'Ada Eze', author_id: 'u1', created_at: '2026-11-16T08:00:00Z', submitted: { by: 'Ada Eze', at: '2026-11-16T08:10:00Z' },
  decided: null, published: null,
  items: [{ id: 'i1', kind: 'STATUS', target: 'asset', target_id: 'f1', code: 'FAT-0001', type: 'FAT', state: 'ACTIVE',
            proposed: { to: 'FAULTY' }, reason: 'Water in the box', by: 'Ada Eze', stale: false }],
};
const PROPS = { target: 'asset' as const, id: 'f1', status: 'ACTIVE' as const, capacityLabel: 'Customer ports',
                types: [{ code: 'CABINET', label: 'Cabinet' }], point: { lng: 3.4, lat: 6.44 } };

test('a fault is proposed from a ticket, as a new change set, with its reason', async () => {
  api.changeSets.mockResolvedValue([]);
  api.openChangeSet.mockResolvedValue({ ...SET, id: 'new1', status: 'DRAFT', items: [] });
  api.addChangeItem.mockResolvedValue(SET);
  wrap(<MaintenanceSection {...PROPS} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Propose a change' }));
  const form = screen.getByRole('form', { name: 'Propose a change' });
  expect(within(within(form).getByLabelText('Change')).getAllByRole('option').map(o => o.textContent)).toEqual([
    'Faulty (a fault)', 'New customer ports', 'Replace with another type', 'Move', 'Retire (out of service)']);
  await userEvent.type(within(form).getByLabelText('Ticket number'), 'TSK-0042');
  await userEvent.type(within(form).getByLabelText('Title'), 'Water ingress at the clinic');
  await userEvent.type(within(form).getByLabelText('Reason'), 'Water in the box');
  await userEvent.click(within(form).getByRole('button', { name: 'Add to the change set' }));
  await waitFor(() => expect(api.addChangeItem).toHaveBeenCalledWith('new1',
    { target: 'asset', id: 'f1', kind: 'STATUS', proposed: { to: 'FAULTY' }, reason: 'Water in the box' }));
  expect(api.openChangeSet).toHaveBeenCalledWith('TSK-0042', 'Water ingress at the clinic');
});

test('opened in place: approved by someone else, the author refused in words; rejected with a reason; published', async () => {
  api.changeSets.mockResolvedValue([{ id: 'cs1', status: 'SUBMITTED', title: SET.title, ticket: 'TSK-0042', author: 'Ada Eze', created_at: SET.created_at, items: 1 }]);
  api.changeSet.mockResolvedValue(SET);
  api.changeSetStep.mockRejectedValueOnce(Object.assign(new Error('403'), { status: 403,
    detail: 'You opened this change set, so someone else has to approve or reject it' }));
  wrap(<MaintenanceSection {...PROPS} />);
  await userEvent.click(await screen.findByRole('button', { name: 'TSK-0042: Water ingress at the clinic' }));
  const view = await screen.findByRole('region', { name: 'Change set Water ingress at the clinic' });
  expect(within(view).getByRole('list', { name: 'Changes in this set' })).toHaveTextContent('FAT-0001: faulty — Water in the box');
  await userEvent.click(within(view).getByRole('button', { name: 'Approve' }));
  expect(await within(view).findByRole('alert')).toHaveTextContent('someone else has to approve or reject it');
  api.changeSetStep.mockResolvedValue(SET);
  await userEvent.click(within(view).getByRole('button', { name: 'Reject…' }));
  const rej = within(view).getByRole('form', { name: 'Reject the change set' });
  expect(within(rej).getByRole('button', { name: 'Reject' })).toBeDisabled();             // a rejection needs a reason
  await userEvent.type(within(rej).getByLabelText('Why it is rejected'), 'Wrong box');
  await userEvent.click(within(rej).getByRole('button', { name: 'Reject' }));
  await waitFor(() => expect(api.changeSetStep).toHaveBeenLastCalledWith('cs1', 'decide', { decision: 'REJECT', note: 'Wrong box' }));
});

test('an approved set is published; a stale item says publishing will refuse', async () => {
  const approved: NetChangeSet = { ...SET, status: 'APPROVED', decided: { by: 'Bola Ade', at: SET.created_at, note: null },
    items: [{ ...SET.items[0], stale: true }] };
  api.changeSets.mockResolvedValue([{ id: 'cs1', status: 'APPROVED', title: SET.title, ticket: 'TSK-0042', author: 'Ada Eze', created_at: SET.created_at, items: 1 }]);
  api.changeSet.mockResolvedValue(approved);
  api.changeSetStep.mockResolvedValue({ ...approved, status: 'PUBLISHED' });
  wrap(<MaintenanceSection {...PROPS} />);
  await userEvent.click(await screen.findByRole('button', { name: 'TSK-0042: Water ingress at the clinic' }));
  const view = await screen.findByRole('region', { name: 'Change set Water ingress at the clinic' });
  expect(view).toHaveTextContent('Approved, not published · ticket TSK-0042 · opened by Ada Eze · approved by Bola Ade');
  expect(view).toHaveTextContent('Changed since proposed: publishing will be refused');
  await userEvent.click(within(view).getByRole('button', { name: 'Publish to the live network' }));
  await waitFor(() => expect(api.changeSetStep).toHaveBeenCalledWith('cs1', 'publish', undefined));
});
