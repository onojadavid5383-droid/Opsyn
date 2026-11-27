// ============================================================
// Chunk 5.3 — fibre and port paths in the inspector: a device's ports with the fibre on each (colour named, not only
// shown); a fibre connected from the cables that end here; Trace shows every path hop by hop (fibre colours, the
// splice and its loss, the splitter, the far port, free outputs, an end with nothing recorded); splices recorded
// between two cables that end here, and removed.
// ============================================================

import type { ReactNode } from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { NetPortList, NetPortPath, NetSpliceList } from '@shared';

vi.mock('../api/network.api', async orig => {
  const actual = await orig<typeof import('../api/network.api')>();
  return { ...actual, networkApi: { ports: vi.fn(), portClaims: vi.fn(), setPortFibre: vi.fn(), setPortPatch: vi.fn(),
    portPath: vi.fn(), splices: vi.fn(), addSplice: vi.fn(), removeSplice: vi.fn() } };
});

import { networkApi } from '../api/network.api';
import { PortsSection, SplicesSection } from '../features/network-map/FibrePathSections';

const api = vi.mocked(networkApi);
function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const FDR5 = { cable_id: 'fdr', cable_code: 'FDR-01', side: 'A' as const, fiber_no: 5, colour: 'Slate', colour_hex: '#708090', tube_no: 1, tube_colour: 'Blue', label: '' };
const PORTS: NetPortList = {
  ports: [
    { id: 'p1', label: 'PON 1', no: 1, type: 'PON', direction: 'OUT', status: 'FREE', fibre: null },
    { id: 'p3', label: 'PON 3', no: 3, type: 'PON', direction: 'OUT', status: 'USED', fibre: FDR5 },
  ],
  cables: [{ id: 'fdr', code: 'FDR-01', fiber_count: 24 }],
};
const PATH: NetPortPath = {
  port_id: 'p3', complete: false, loss_db: [0.08, 0.08],
  paths: [
    [{ kind: 'port', asset_id: 'o', asset_code: 'OLT-1', asset_type: 'OLT', port_id: 'p3', port: 'PON 3', port_type: 'PON' },
     { kind: 'fibre', cable_id: 'fdr', cable_code: 'FDR-01', from_side: 'A', to: 'CLS-1', fiber_no: 5, colour: 'Slate', colour_hex: '#708090', tube_no: 1, tube_colour: 'Blue', label: '' },
     { kind: 'splice', asset_code: 'CLS-1', splice_id: 's', loss_db: 0.08 },
     { kind: 'fibre', cable_id: 'dst', cable_code: 'DST-01', from_side: 'A', to: 'FAT-1', fiber_no: 2, colour: 'Orange', colour_hex: '#F28A1E', tube_no: 1, tube_colour: 'Blue', label: '' },
     { kind: 'port', asset_id: 'f', asset_code: 'FAT-1', asset_type: 'FAT', port_id: 'i', port: 'IN 1', port_type: 'SPLITTER_IN' },
     { kind: 'splitter', asset_code: 'FAT-1', detail: '1 to 2' },
     { kind: 'port', asset_id: 'f', asset_code: 'FAT-1', asset_type: 'FAT', port_id: 'o1', port: 'OUT 1', port_type: 'FAT_OUT' },
     { kind: 'free', detail: 'Free port: no fibre on it' }],
    [{ kind: 'port', asset_id: 'o', asset_code: 'OLT-1', asset_type: 'OLT', port_id: 'p3', port: 'PON 3', port_type: 'PON' },
     { kind: 'open', detail: 'Nothing recorded at CLS-1 for FDR-01 fibre 6' }],
  ],
};

beforeEach(() => { for (const f of Object.values(api)) (f as ReturnType<typeof vi.fn>).mockReset?.(); });

test('a cabinet exposes recorded ports and keeps uninstalled positions unavailable', async () => {
  const positions = [
    { id: 'p3', label: 'T01/P01', no: 1 },
    { id: 'p2', label: 'T01/P02', no: 2 },
  ];
  const data: NetPortList = {
    cabinet: { design_capacity: 144, module_size: 24, layout_recorded: true, modules: [{ label: 'T01', positions }] },
    cables: PORTS.cables,
    ports: [{ ...PORTS.ports[1], ...positions[0], type: 'CABINET', direction: 'BIDI',
      fibre: { ...FDR5, tube_group: 1, position: 5 } }],
  };
  api.ports.mockResolvedValue(data);
  api.portClaims.mockResolvedValue({});
  api.portPath.mockResolvedValue(PATH);
  wrap(<PortsSection assetId="cabinet" cabinet />);
  expect(await screen.findByRole('button', { name: 'P02 Uninstalled' })).toBeDisabled();
  const view = screen.getByRole('region', { name: 'Virtual cabinet' });
  await userEvent.click(within(view).getByRole('button', { name: 'P01 Occupied' }));
  expect(within(view).getByText(/tube 1, group 1, Blue; position 5, Slate/)).toBeInTheDocument();
  await userEvent.click(within(view).getByRole('button', { name: 'Trace upstream' }));
  await waitFor(() => expect(api.portPath).toHaveBeenCalledWith('p3', 'upstream'));
});

test('a cabinet without a recorded layout displays the maintenance entry point', async () => {
  api.ports.mockResolvedValue({ ports: [], cables: [], cabinet: { design_capacity: null, module_size: null, modules: [] } });
  api.portClaims.mockResolvedValue({});
  wrap(<PortsSection assetId="legacy-cabinet" cabinet />);
  expect(await screen.findByText(/No module layout recorded/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Connect fibre' })).not.toBeInTheDocument();
});

test('ports show their fibre, colour named; a fibre is connected from the cables ending here', async () => {
  api.ports.mockResolvedValue(PORTS);
  api.portClaims.mockResolvedValue({});
  api.setPortFibre.mockResolvedValue(PORTS);
  wrap(<PortsSection assetId="olt" />);
  const pon3 = await screen.findByRole('rowgroup', { name: 'Port PON 3' });
  expect(pon3).toHaveTextContent('FDR-01 fibre 5 (Blue tube, Slate)');
  expect(within(pon3).getByRole('img', { name: 'Slate' })).toBeInTheDocument();
  const status = screen.getByRole('combobox', { name: 'Port status' });
  await userEvent.selectOptions(status, 'Occupied');
  expect(screen.queryByRole('rowgroup', { name: 'Port PON 1' })).not.toBeInTheDocument();
  await userEvent.selectOptions(status, 'All');
  const pon1 = screen.getByRole('rowgroup', { name: 'Port PON 1' });
  expect(pon1).toHaveTextContent('No fibre');
  await userEvent.click(within(pon1).getByRole('button', { name: 'Connect' }));
  const form = screen.getByRole('form', { name: 'Connect a fibre to PON 1' });
  expect(within(form).getByLabelText('Cable')).toHaveValue('fdr');
  await userEvent.type(within(form).getByLabelText('Fibre'), '7');
  await userEvent.click(within(form).getByRole('button', { name: 'Connect' }));
  await waitFor(() => expect(api.setPortFibre).toHaveBeenCalledWith('p1', 'fdr', 7));
});

test('Trace shows every path hop by hop, and says where nothing is recorded', async () => {
  api.ports.mockResolvedValue(PORTS);
  api.portPath.mockResolvedValue(PATH);
  wrap(<PortsSection assetId="olt" />);
  await userEvent.click(within(await screen.findByRole('rowgroup', { name: 'Port PON 3' })).getByRole('button', { name: 'Trace' }));
  const box = await screen.findByRole('region', { name: 'Fibre path' });
  expect(await within(box).findByText('2 paths, some not recorded to the end')).toBeInTheDocument();
  const first = within(box).getByRole('list', { name: 'Path 1' });
  expect(within(first).getAllByRole('listitem').map(li => li.textContent)).toEqual([
    'OLT-1 PON 3', 'FDR-01 fibre 5 (Blue tube, Slate) → CLS-1', 'Splice in CLS-1 (0.08 dB)', 'DST-01 fibre 2 (Blue tube, Orange) → FAT-1',
    'FAT-1 IN 1', 'Splitter in FAT-1: 1 to 2', 'FAT-1 OUT 1', 'Free port: no fibre on it']);
  expect(within(box).getByText('Splice loss on path 1: 0.08 dB')).toBeInTheDocument();
  expect(within(box).getByRole('list', { name: 'Path 2' })).toHaveTextContent('Nothing recorded at CLS-1 for FDR-01 fibre 6');
  expect(api.portPath).toHaveBeenCalledWith('p3');
});

test('a splice is recorded between two cables ending here, and removed', async () => {
  const list: NetSpliceList = {
    splices: [{ id: 's1', loss_db: 0.08, note: null, ends: [FDR5, { ...FDR5, cable_id: 'dst', cable_code: 'DST-01', fiber_no: 2, colour: 'Orange', side: 'A' }] }],
    cables: [{ id: 'fdr', code: 'FDR-01', fiber_count: 24 }, { id: 'dst', code: 'DST-01', fiber_count: 12 }],
  };
  api.splices.mockResolvedValue(list);
  api.addSplice.mockResolvedValue(list);
  api.removeSplice.mockResolvedValue({ ...list, splices: [] });
  wrap(<SplicesSection assetId="cls" />);
  const shown = await screen.findByRole('list', { name: 'Splices in this device' });
  expect(shown).toHaveTextContent('FDR-01 fibre 5 (Blue tube, Slate) ↔ DST-01 fibre 2 (Blue tube, Orange) · 0.08 dB');
  await userEvent.click(screen.getByRole('button', { name: 'Record a splice' }));
  const form = screen.getByRole('form', { name: 'Record a splice' });
  await userEvent.selectOptions(within(form).getByLabelText('From cable'), 'fdr');
  await userEvent.type(within(form).getByLabelText('Fibre', { selector: '#sp-af' }), '6');
  await userEvent.selectOptions(within(form).getByLabelText('To cable'), 'dst');
  await userEvent.type(within(form).getByLabelText('Fibre', { selector: '#sp-bf' }), '3');
  await userEvent.type(within(form).getByLabelText('Measured loss (dB, optional)'), '0.05');
  await userEvent.click(within(form).getByRole('button', { name: 'Save splice' }));
  await waitFor(() => expect(api.addSplice).toHaveBeenCalledWith('cls', { a: { cable_id: 'fdr', fiber_no: 6 }, b: { cable_id: 'dst', fiber_no: 3 }, loss_db: 0.05 }));
  await userEvent.click(screen.getByRole('button', { name: /^Remove the splice FDR-01 fibre 5/ }));
  await waitFor(() => expect(api.removeSplice).toHaveBeenCalledWith('s1'));
});
