// ============================================================
// Chunk 5.2 (DC-43) — containment and support, recorded and never inferred.
//   editor:    a duct between two structures (not a FAT); a box mounted on a pole (a box of the design first, then
//              a pole); a cable run through ducts in order, finished by the user (a duct listed once)
//   inspector: a box records its pole by code (a code that isn't a live pole is said, nothing is sent); a cable
//              records its ducts in order with sub-ducts; a duct shows its ends, its cables and its free sub-ducts
// ============================================================

import type { ReactNode } from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { NetDuct } from '@shared';

vi.mock('../api/network.api', async orig => {
  const actual = await orig<typeof import('../api/network.api')>();
  return { ...actual, networkApi: {
    assetSupport: vi.fn(), setMount: vi.fn(), cableDucts: vi.fn(), setCableDucts: vi.fn(), searchDucts: vi.fn(),
    search: vi.fn(), timeline: vi.fn().mockResolvedValue({ kind: 'duct', id: 'u1', code: 'DCT-0001', type: 'DUCT', status: 'ACTIVE', live: true, events: [] }),
  } };
});
vi.mock('../api/design.api', () => ({ designApi: { entityHistory: vi.fn().mockResolvedValue([]) } }));

import { networkApi } from '../api/network.api';
import { CableDuctsSection, DuctBody, SupportSection } from '../features/network-map/ContainmentSections';
import { INITIAL, reduce, type EditState, type EditTarget } from '../features/network-map/design/editMachine';

const api = vi.mocked(networkApi);

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const asset = (id: string, assetType: string, live = false): EditTarget => ({ kind: 'asset', id, code: `${assetType}-${id}`, assetType, lng: 3, lat: 6, live });
const tool = (t: EditState['tool']) => reduce(INITIAL, { type: 'TOOL', tool: t }).state;

describe('the editor records containment only by clicks', () => {
  test('a duct runs between two structures, not from a FAT', () => {
    let s = tool('duct');
    expect(reduce(s, { type: 'CLICK', target: asset('f', 'FAT') }).error).toMatch(/chambers, handholes/);
    s = reduce(s, { type: 'CLICK', target: asset('m1', 'MANHOLE') }).state;
    expect(reduce(s, { type: 'CLICK', target: asset('m1', 'MANHOLE') }).error).toMatch(/two different/);
    expect(reduce(s, { type: 'CLICK', target: asset('p9', 'POLE', true) }).op)
      .toEqual({ op: 'ADD_DUCT', from: { asset_id: 'm1' }, to: { asset_id: 'p9' }, route: 'road' });
  });

  test('a box of the design is mounted on a pole', () => {
    let s = tool('mount');
    expect(reduce(s, { type: 'CLICK', target: asset('p', 'POLE') }).error).toMatch(/FAT, FDT, closure or cabinet/);
    expect(reduce(s, { type: 'CLICK', target: asset('lf', 'FAT', true) }).error).toMatch(/of this design/);
    s = reduce(s, { type: 'CLICK', target: asset('f', 'FAT') }).state;
    expect(reduce(s, { type: 'CLICK', target: asset('m', 'MANHOLE') }).error).toMatch(/the pole/);
    expect(reduce(s, { type: 'CLICK', target: asset('p9', 'POLE', true) }).op).toEqual({ op: 'MOUNT', asset_id: 'f', host_id: 'p9' });
  });

  test('a cable runs through ducts in the order clicked, saved on Finish', () => {
    let s = tool('ducts');
    expect(reduce(s, { type: 'CLICK', target: asset('m', 'MANHOLE') }).error).toMatch(/cable/);
    s = reduce(s, { type: 'CLICK', target: { kind: 'cable', id: 'c1', code: 'CBL-1', category: 'FEEDER', lng: 3, lat: 6 } }).state;
    const duct = (id: string): EditTarget => ({ kind: 'duct', id, code: `DCT-${id}`, lng: 3, lat: 6 });
    s = reduce(s, { type: 'CLICK', target: duct('2') }).state;
    s = reduce(s, { type: 'CLICK', target: duct('1') }).state;
    expect(reduce(s, { type: 'CLICK', target: duct('2') }).error).toMatch(/already in the list/);
    expect(reduce(s, { type: 'FINISH' }).op).toEqual({ op: 'ROUTE_IN_DUCTS', cable_id: 'c1', ducts: [{ duct_id: '2' }, { duct_id: '1' }] });
  });
});

describe('the inspector records containment for live plant', () => {
  beforeEach(() => { for (const f of Object.values(api)) (f as ReturnType<typeof vi.fn>).mockReset?.(); });

  test('a box records its pole by code; a code that is not a live pole is said and nothing is sent', async () => {
    api.assetSupport.mockResolvedValue({ mounted_on: null, carries: [], ducts: [] });
    api.search.mockResolvedValueOnce([]).mockResolvedValueOnce([{ id: 'p1', asset_code: 'POLE-0342' } as never]);
    api.setMount.mockResolvedValue({ mounted_on: { id: 'p1', code: 'POLE-0342', type: 'POLE' }, carries: [], ducts: [] });
    wrap(<SupportSection assetId="f1" assetType="FAT" onOpen={vi.fn()} />);
    expect(await screen.findByText('Not recorded')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Record pole' }));
    await userEvent.type(screen.getByLabelText('Pole code'), 'POLE-9999');
    await userEvent.click(screen.getByRole('button', { name: 'Save pole' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No pole in the live network has the code POLE-9999.');
    expect(api.setMount).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText('Pole code'));
    await userEvent.type(screen.getByLabelText('Pole code'), 'pole-0342');
    await userEvent.click(screen.getByRole('button', { name: 'Save pole' }));
    await waitFor(() => expect(api.setMount).toHaveBeenCalledWith('f1', 'p1'));
    expect(api.search).toHaveBeenLastCalledWith('pole-0342', 'code', 'POLE');
  });

  test('a pole lists what it carries, and a manhole the ducts that end at it', async () => {
    const onOpen = vi.fn();
    api.assetSupport.mockResolvedValue({ mounted_on: null, carries: [{ id: 'f1', code: 'FAT-0001', type: 'FAT', live: true }],
      ducts: [{ id: 'u1', code: 'DCT-0001', side: 'from' }] });
    wrap(<SupportSection assetId="p1" assetType="POLE" onOpen={onOpen} />);
    await userEvent.click(await screen.findByRole('button', { name: 'FAT-0001' }));
    await userEvent.click(screen.getByRole('button', { name: 'DCT-0001' }));
    expect(onOpen.mock.calls).toEqual([['asset', 'f1'], ['duct', 'u1']]);
    expect(screen.queryByRole('button', { name: 'Record pole' })).toBeNull();       // a pole isn't mounted
  });

  test('a cable records its ducts in order, with sub-ducts', async () => {
    api.cableDucts.mockResolvedValue([]);
    api.searchDucts.mockImplementation(async (q: string) => [{ id: q === 'DCT-0012' ? 'u12' : 'u13', code: q, size_mm: 110, subduct_count: 4 }]);
    api.setCableDucts.mockResolvedValue([]);
    wrap(<CableDuctsSection cableId="c1" onOpen={vi.fn()} />);
    expect(await screen.findByText('No ducts recorded for this cable.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Record ducts' }));
    await userEvent.type(screen.getByLabelText('Duct 1'), 'DCT-0012');
    await userEvent.type(screen.getByLabelText('Sub-duct', { selector: '#insp-sub-0' }), '2');
    await userEvent.click(screen.getByRole('button', { name: 'Add a duct' }));
    await userEvent.type(screen.getByLabelText('Duct 2'), 'DCT-0013');
    await userEvent.click(screen.getByRole('button', { name: 'Save ducts' }));
    await waitFor(() => expect(api.setCableDucts).toHaveBeenCalledWith('c1', [{ duct_id: 'u12', subduct: 2 }, { duct_id: 'u13', subduct: null }]));
  });

  test('a duct shows its ends, the cables in it by sub-duct, and its free sub-ducts', async () => {
    const onOpen = vi.fn();
    const duct: NetDuct = { id: 'u1', code: 'DCT-0001', name: null, size_mm: 110, subduct_count: 4, ownership: 'LEASED', status: 'ACTIVE',
      length_m: 104.2, created_at: '2026-11-01T00:00:00Z', updated_at: '2026-11-01T00:00:00Z', bbox: [3, 6, 3.1, 6.1],
      from: { id: 'm1', code: 'MH-0001', type: 'MANHOLE' }, to: { id: 'm2', code: 'MH-0002', type: 'MANHOLE' },
      cables: [{ id: 'c1', code: 'CBL-0031', category: 'FEEDER', fibres: 24, subduct: 1, live: true }] };
    wrap(<DuctBody duct={duct} onOpen={onOpen} onFitBounds={vi.fn()} />);
    expect(screen.getByText('Leased')).toBeInTheDocument();
    const list = screen.getByRole('list', { name: 'Cables in this duct' });
    expect(within(list).getByRole('listitem')).toHaveTextContent('Sub-duct 1: CBL-0031 · 24 fibres');
    expect(screen.getByText('3 of 4 sub-ducts without a recorded cable.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'MH-0002' }));
    await userEvent.click(within(list).getByRole('button', { name: 'CBL-0031' }));
    expect(onOpen.mock.calls).toEqual([['asset', 'm2'], ['cable', 'c1']]);
  });
});
