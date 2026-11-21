// ============================================================
// Chunk 4.3 — the Deployment drawer's inspections and defects (DC-38, DC-39): what still stops acceptance is said in
// words; a fixed defect offers "Verify fix"; recording a fix needs a note AND evidence; after acceptance nothing can be
// recorded any more.
// ============================================================

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { FieldDefect, InspectionOverview } from '@shared';

const state = vi.hoisted(() => ({ mutate: vi.fn() }));
vi.mock('../features/network-map/design/designQueries', () => ({
  useDeployment: () => ({ isLoading: false, data: undefined }),
  useDeploymentAction: () => ({ mutate: state.mutate, isPending: false, isError: false, error: null }),
  useDesignFeatures: () => ({ data: undefined }),
  useDeploymentQuantities: () => ({ data: undefined }),
}));

import { InspectionsAndDefects } from '../features/network-map/design/DeploymentDrawer';

const defect = (over: Partial<FieldDefect>): FieldDefect => ({
  id: 'd1', severity: 'BLOCKING', status: 'OPEN', description: 'FAT lid cracked', target_kind: 'asset', target_code: 'FAT-0001',
  raised_at: '2026-11-11T10:00:00Z', raised_by: 'E2E Engineer', fix_note: null, fixed_at: null, fixed_by: null, fixed_by_id: null,
  verified_at: null, verified_by: null, waive_reason: null, waived_at: null, waived_by: null, evidence: 0, ...over,
});

const overview = (over: Partial<InspectionOverview> = {}): InspectionOverview => ({
  required: ['FINAL'], inspections: [], defects: [], missing: ['no FINAL inspection'], open_blocking: 0, ...over,
});

test('what still stops acceptance is said in words', () => {
  render(<InspectionsAndDefects designId="x" open data={overview({ open_blocking: 1, defects: [defect({})] })} />);
  const box = screen.getByRole('region', { name: 'Inspections and defects' });
  expect(box).toHaveTextContent('Still needed: no FINAL inspection.');
  expect(box).toHaveTextContent('1 blocking defect open or not verified.');
  expect(box).toHaveTextContent("Whoever accepts can't be the one who recorded the inspection.");
});

test('an open defect offers a fix, which needs a note and evidence; a fixed one offers verification', async () => {
  state.mutate = vi.fn();
  const { unmount } = render(<InspectionsAndDefects designId="x" open data={overview({ defects: [defect({})] })} />);
  const item = screen.getByRole('listitem', { name: 'Blocking defect: FAT lid cracked' });
  expect(within(item).queryByRole('button', { name: 'Verify fix' })).toBeNull();
  await userEvent.click(within(item).getByRole('button', { name: 'Record fix…' }));
  const form = within(item).getByRole('form', { name: 'Record fix' });
  await userEvent.type(within(form).getByLabelText('How was it fixed?'), 'Lid replaced');
  expect(within(form).getByRole('button', { name: 'Save fix' })).toBeDisabled();             // no evidence yet
  await userEvent.upload(within(form).getByLabelText('Evidence of the fix'), new File(['photo'], 'lid.jpg', { type: 'image/jpeg' }));
  expect(within(form).getByRole('button', { name: 'Save fix' })).toBeEnabled();
  unmount();
  render(<InspectionsAndDefects designId="x" open data={overview({ defects: [defect({ status: 'FIXED', fix_note: 'Lid replaced', fixed_by: 'E2E Engineer', evidence: 1 })] })} />);
  const fixed = screen.getByRole('listitem', { name: 'Blocking defect: FAT lid cracked' });
  expect(fixed).toHaveTextContent('fixed, to verify · raised by E2E Engineer · fix: Lid replaced (E2E Engineer, 1 evidence)');
  await userEvent.click(within(fixed).getByRole('button', { name: 'Verify fix' }));
  expect(state.mutate.mock.calls[0][0]).toEqual({ id: 'd1', action: 'verify' });
});

test('a failed inspection needs to say what failed', async () => {
  render(<InspectionsAndDefects designId="x" open data={overview()} />);
  const form = screen.getByRole('form', { name: 'Record an inspection' });
  await userEvent.selectOptions(within(form).getByLabelText('Result'), 'FAIL');
  expect(within(form).getByRole('button', { name: 'Record inspection' })).toBeDisabled();
  await userEvent.type(within(form).getByLabelText('What failed?'), 'Door will not lock');
  expect(within(form).getByRole('button', { name: 'Record inspection' })).toBeEnabled();
});

test('after acceptance the record is read only', () => {
  render(<InspectionsAndDefects designId="x" open={false} data={overview({
    missing: [], inspections: [{ id: 'i1', kind: 'FINAL', result: 'PASS', note: null, inspected_at: '2026-11-11T10:00:00Z',
      inspected_by: 'E2E Inspector', inspected_by_id: 'u2', evidence: 1 }],
    defects: [defect({ status: 'WAIVED', waive_reason: 'Owner seals it next week', waived_by: 'E2E Engineer' })] })} />);
  const box = screen.getByRole('region', { name: 'Inspections and defects' });
  expect(within(box).queryByRole('form')).toBeNull();
  expect(within(box).queryAllByRole('button')).toHaveLength(0);
  expect(box).toHaveTextContent('FINAL · passed · E2E Inspector');
  expect(box).toHaveTextContent('waived by E2E Engineer: Owner seals it next week');
});
