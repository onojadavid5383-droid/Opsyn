// ============================================================
// Chunk 4.1 — the Deployment drawer's quantities against the released baseline: per line, what the field reported,
// what was verified and what was accepted as built, with the difference. Reused live plant is "existing, not built";
// a manual line's unattributed part is "not measured in the field"; before acceptance accepted/difference are blank.
// ============================================================

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { DeploymentQuantities, QuantityLine } from '@shared';

const state = vi.hoisted(() => ({ q: { data: undefined as unknown }, mutate: vi.fn() }));
vi.mock('../features/network-map/design/designQueries', () => ({
  useDeployment: () => ({ isLoading: false, data: undefined }),
  useDeploymentAction: () => ({ mutate: state.mutate, isPending: false, isError: false, error: null }),
  useDesignFeatures: () => ({ data: undefined }),
  useDeploymentQuantities: () => state.q,
}));

import { Materials, Quantities } from '../features/network-map/design/DeploymentDrawer';

const line = (over: Partial<QuantityLine>): QuantityLine => ({
  line_key: 'k', kind: 'engineering', item: 'Item', code: null, group: 'Devices', unit: 'each', rule: 'count', origin: 'derived',
  existing: false, sources: 1, removed_sources: 0, baseline: '1.000', unattributed: null, reported: '0.000', verified: '0.000',
  accepted: null, difference: null, id: 'l1', purchase: true, materials: null, ...over,
});

const data = (lines: QuantityLine[], accepted = false): DeploymentQuantities => ({
  package_number: 'PRJ-1-PKG-0001', baseline: { id: 'b', boq_number: 'PRJ-1-BOQ-0001' },
  as_built: accepted ? { id: 'a', boq_number: 'PRJ-1-BOQ-0002', status: 'submitted' } : null, lines, totals: [],
});

test('nothing is shown before a baseline is released', () => {
  state.q = { data: { package_number: null, baseline: null, as_built: null, lines: [], totals: [] } };
  const { container } = render(<Quantities designId="d1" />);
  expect(container).toBeEmptyDOMElement();
});

test('reported and verified per line; existing plant and unmeasured manual quantities are said so', () => {
  state.q = { data: data([
    line({ line_key: 'asset|FDT', item: 'FDT', reported: '1.000', verified: '0.000' }),
    line({ line_key: 'cable|BOX_TO_BOX|12', item: 'Box-to-box cable, 12 fibres', unit: 'm', rule: 'route_length',
           baseline: '88.470', reported: '90.220', verified: '90.220' }),
    line({ line_key: 'ref|REUSE|POLE', item: 'Pole (reused from the network)', rule: 'reference', existing: true,
           reported: null, verified: null }),
    line({ line_key: 'price|manual|p', kind: 'priced', code: 'PQ-PERMIT', item: 'Road permit', origin: 'manual', sources: 0,
           baseline: '2.000', unattributed: '2.000' }),
  ]) };
  render(<Quantities designId="d1" />);
  const table = screen.getByRole('table', { name: 'Quantities by BOQ line' });
  const cells = (name: string) => within(within(table).getByRole('row', { name })).getAllByRole('cell').map(c => c.textContent);
  expect(cells('FDT')).toEqual(['FDT', '1', '1', '0', '—', '—']);
  expect(cells('Box-to-box cable, 12 fibres')).toEqual(['Box-to-box cable, 12 fibres', '88.47 m', '90.22 m', '90.22 m', '—', '—']);
  expect(cells('Pole (reused from the network)')).toEqual(['Pole (reused from the network)', '1', 'existing, not built']);
  expect(within(table).getByRole('row', { name: 'PQ-PERMIT Road permit' })).toHaveTextContent('2 not measured in the field');
  expect(screen.getByText(/accepted quantities appear when the as-built is accepted/)).toBeInTheDocument();
});

test('after acceptance the accepted quantity and the signed difference are shown', () => {
  state.q = { data: data([
    line({ line_key: 'cable|BOX_TO_BOX|12', item: 'Box-to-box cable, 12 fibres', unit: 'm', baseline: '88.470',
           reported: '90.220', verified: '90.220', accepted: '90.220', difference: '1.750' }),
    line({ line_key: 'cable|DROP|1', item: 'Drop cable', unit: 'm', baseline: '0.000', reported: null, verified: null,
           accepted: '25.000', difference: '25.000', added: true, origin: 'as_built', sources: 0 }),
  ], true) };
  render(<Quantities designId="d1" />);
  const table = screen.getByRole('table', { name: 'Quantities by BOQ line' });
  expect(within(table).getByRole('row', { name: 'Box-to-box cable, 12 fibres' })).toHaveTextContent('90.22 m+1.75 m');
  expect(within(table).getByRole('row', { name: 'Drop cable' })).toHaveTextContent('added as built');
  expect(screen.getByText(/accepted as built in PRJ-1-BOQ-0002 \(submitted\)/)).toBeInTheDocument();
});

// ── Chunk 4.2: materials issued and returned ─────────────────

const drum = (m: QuantityLine['materials']) => line({ id: 'bulk', line_key: 'price|derived|p', kind: 'priced', code: 'PM-B2B-BULK',
  item: 'B2B 12f drum', unit: 'm', rule: 'length_class:bulk', baseline: '108.470', materials: m });

test('materials per line: issued, returned, installed and what is unaccounted', () => {
  state.q = { data: data([
    drum({ issued: '120.000', returned: '10.000', installed: '88.470', unaccounted: '21.530' }),
    line({ line_key: 'ref|REUSE|POLE', item: 'Pole (reused from the network)', rule: 'reference', existing: true, purchase: false }),
  ]) };
  render(<Materials designId="d1" open />);
  const table = screen.getByRole('table', { name: 'Materials by BOQ line' });
  expect(within(table).getAllByRole('row')).toHaveLength(2);                     // header + the drum; the pole isn't issued
  const cells = within(within(table).getByRole('row', { name: 'PM-B2B-BULK B2B 12f drum' })).getAllByRole('cell').map(c => c.textContent);
  expect(cells).toEqual(['PM-B2B-BULK B2B 12f drum', '120 m', '10 m', '88.47 m', '21.53 m']);
});

test('a retried submission keeps its operation id; after acceptance only returns are offered', async () => {
  state.mutate = vi.fn();
  state.q = { data: data([drum({ issued: '0.000', returned: '0.000', installed: '0.000', unaccounted: '0.000' })]) };
  const { unmount } = render(<Materials designId="d1" open />);
  const form = screen.getByRole('form', { name: 'Record material' });
  expect(within(form).getByRole('button', { name: 'Record' })).toBeDisabled();            // no line chosen yet
  await userEvent.selectOptions(within(form).getByLabelText('BOQ line'), 'PM-B2B-BULK B2B 12f drum (m)');
  await userEvent.type(within(form).getByLabelText('Quantity (m)'), '120');
  await userEvent.click(within(form).getByRole('button', { name: 'Record' }));
  await userEvent.click(within(form).getByRole('button', { name: 'Record' }));          // the first one didn't come back
  const [first, second] = state.mutate.mock.calls.map(c => c[0]);
  expect(first).toMatchObject({ boq_item_id: 'bulk', kind: 'ISSUE', quantity: '120' });
  expect(second.client_op_id).toBe(first.client_op_id);
  unmount();
  render(<Materials designId="d1" open={false} />);
  const kinds = within(screen.getByLabelText('Movement')).getAllByRole('option').map(o => o.textContent);
  expect(kinds).toEqual(['Returned to stores']);
});

test('the movement is recorded against the line chosen in the form', async () => {
  state.mutate = vi.fn();
  const empty = { issued: '0.000', returned: '0.000', installed: '0.000', unaccounted: '0.000' };
  state.q = { data: data([
    line({ id: 'b2b', line_key: 'cable|BOX_TO_BOX|12', item: 'Box to box cable, 12 fibres', unit: 'm', materials: empty }),
    line({ id: 'cfd', line_key: 'cable|CLOSURE_FDT|24', item: 'Closure to FDT cable, 24 fibres', unit: 'm', materials: empty }),
  ]) };
  render(<Materials designId="d1" open />);
  const form = screen.getByRole('form', { name: 'Record material' });
  await userEvent.selectOptions(within(form).getByLabelText('BOQ line'), 'Closure to FDT cable, 24 fibres (m)');
  await userEvent.type(within(form).getByLabelText('Quantity (m)'), '150');
  await userEvent.click(within(form).getByRole('button', { name: 'Record' }));
  expect(state.mutate.mock.calls[0][0]).toMatchObject({ boq_item_id: 'cfd', quantity: '150' });
});

test('nothing is recorded until a line is chosen', async () => {
  state.mutate = vi.fn();
  state.q = { data: data([drum({ issued: '0.000', returned: '0.000', installed: '0.000', unaccounted: '0.000' })]) };
  render(<Materials designId="d1" open />);
  const form = screen.getByRole('form', { name: 'Record material' });
  expect(within(form).getByLabelText('BOQ line')).toHaveValue('');
  await userEvent.type(within(form).getByLabelText('Quantity'), '5');
  expect(within(form).getByRole('button', { name: 'Record' })).toBeDisabled();
  expect(state.mutate).not.toHaveBeenCalled();
});
