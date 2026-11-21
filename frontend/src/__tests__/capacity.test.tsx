// ============================================================
// Chunk 5.4 — capacity in the inspector: the five measures apart, each with its source; an observation recorded with
// its source; a port reserved for someone until a date, then allocated to them (owner carried over), then released;
// someone else's claim refused by the server and said in words.
// ============================================================

import type { ReactNode } from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { NetCapacity, NetClaim } from '@shared';

vi.mock('../api/network.api', async orig => {
  const actual = await orig<typeof import('../api/network.api')>();
  return { ...actual, networkApi: { capacity: vi.fn(), claim: vi.fn(), releaseClaim: vi.fn(), observe: vi.fn() } };
});

import { networkApi } from '../api/network.api';
import { CapacityMeasuresSection, ClaimBox } from '../features/network-map/CapacitySections';

const api = vi.mocked(networkApi);
function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
beforeEach(() => { for (const f of Object.values(api)) (f as ReturnType<typeof vi.fn>).mockReset?.(); });

const CAP: NetCapacity = { unit: 'ports', measures: [
  { measure: 'design', value: 16, source: 'Changed on the live record by Ada Eze, 12 Nov 2026' },
  { measure: 'installed', value: 8, source: '9 ports recorded on the device' },
  { measure: 'reserved', value: 1, source: 'Active reservations on its ports' },
  { measure: 'allocated', value: 2, source: 'Allocations on its ports' },
  { measure: 'observed', value: 6, source: 'NMS, observed 15 Nov 2026 09:00, recorded by Bola Ade', kind: 'nms' },
] };

test('the five measures read apart, each with its source; an observation is recorded with its source', async () => {
  api.capacity.mockResolvedValue(CAP);
  api.observe.mockResolvedValue(undefined);
  wrap(<CapacityMeasuresSection kind="asset" id="f1" />);
  const table = await screen.findByRole('table', { name: 'Capacity in ports' });
  expect(within(table).getAllByRole('row').map(r => r.textContent)).toEqual([
    'Design16Changed on the live record by Ada Eze, 12 Nov 2026', 'Installed89 ports recorded on the device',
    'Reserved1Active reservations on its ports', 'Allocated2Allocations on its ports',
    'Observed in use6NMS, observed 15 Nov 2026 09:00, recorded by Bola Ade']);
  await userEvent.click(screen.getByRole('button', { name: 'Record an observation' }));
  const form = screen.getByRole('form', { name: 'Record an observation' });
  await userEvent.type(within(form).getByLabelText('Ports in use'), '7');
  await userEvent.selectOptions(within(form).getByLabelText('Source'), 'nms');
  await userEvent.click(within(form).getByRole('button', { name: 'Save observation' }));
  await waitFor(() => expect(api.observe).toHaveBeenCalledWith('asset', 'f1', { value: 7, source: 'nms', note: null }));
});

test('reserve until a date, allocate to the same owner, release', async () => {
  api.claim.mockResolvedValue({} as NetClaim);
  api.releaseClaim.mockResolvedValue(undefined);
  const { rerender } = wrap(<ClaimBox target={{ port_id: 'p3' }} label="OUT 3" claim={undefined} />);
  expect(screen.getByText('Free: not reserved or allocated')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Reserve' }));
  const form = screen.getByRole('form', { name: 'Reserve OUT 3' });
  await userEvent.type(within(form).getByLabelText('For whom'), 'Customer 4471');
  const until = within(form).getByLabelText('Held until');
  await userEvent.clear(until);
  await userEvent.type(until, '2026-12-01');
  await userEvent.click(within(form).getByRole('button', { name: 'Reserve' }));
  await waitFor(() => expect(api.claim).toHaveBeenCalledWith({ port_id: 'p3', kind: 'RESERVED', owner: 'Customer 4471', purpose: null,
    expires_at: new Date('2026-12-01T23:59:00').toISOString() }));

  const held: NetClaim = { id: 'c1', kind: 'RESERVED', owner: 'Customer 4471', purpose: null, expires_at: '2026-12-01T22:59:00Z',
    source: 'manual', by: 'Ada Eze', at: '2026-11-15T09:00:00Z' };
  const qc = new QueryClient();
  rerender(<QueryClientProvider client={qc}><ClaimBox target={{ port_id: 'p3' }} label="OUT 3" claim={held} /></QueryClientProvider>);
  expect(screen.getByText(/^Reserved for Customer 4471 until \d+ Dec 2026 \(by Ada Eze\)$/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Reserve' })).toBeNull();
  await userEvent.click(screen.getByRole('button', { name: 'Allocate' }));
  expect(screen.getByLabelText('For whom')).toHaveValue('Customer 4471');            // the reservation's owner
  expect(screen.queryByLabelText('Held until')).toBeNull();                          // an allocation has no expiry
  await userEvent.click(within(screen.getByRole('form', { name: 'Allocate OUT 3' })).getByRole('button', { name: 'Allocate' }));
  await waitFor(() => expect(api.claim).toHaveBeenLastCalledWith({ port_id: 'p3', kind: 'ALLOCATED', owner: 'Customer 4471', purpose: null, expires_at: null }));
  await userEvent.click(screen.getByRole('button', { name: 'Release' }));
  await waitFor(() => expect(api.releaseClaim).toHaveBeenCalledWith('c1'));
});

test("someone else's claim is refused by the server and said in words", async () => {
  api.claim.mockRejectedValue(Object.assign(new Error('409'), { status: 409, detail: 'OUT 3 is already reserved for Customer 9 until 1 Dec 2026' }));
  wrap(<ClaimBox target={{ cable_id: 'c', fiber_no: 4 }} label="fibre 4" claim={undefined} />);
  await userEvent.click(screen.getByRole('button', { name: 'Allocate' }));
  await userEvent.type(screen.getByLabelText('For whom'), 'Backhaul');
  await userEvent.click(within(screen.getByRole('form', { name: 'Allocate fibre 4' })).getByRole('button', { name: 'Allocate' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('OUT 3 is already reserved for Customer 9 until 1 Dec 2026');
  expect(api.claim).toHaveBeenCalledWith({ cable_id: 'c', fiber_no: 4, kind: 'ALLOCATED', owner: 'Backhaul', purpose: null, expires_at: null });
});
