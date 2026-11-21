// ============================================================
// Chunk 4.4 (DC-40..42) — several construction packages in the Deployment drawer:
//   - the release dialog offers everything not released yet, or a suggested package whose items can be adjusted and
//     which can be named; what is sent is exactly what is ticked
//   - the design's packages are listed with what each needs before handover; choosing one shows that package
//   - an accepted package that waits for another says so, and offers no handover
// ============================================================

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import type { DeploymentProgress, Design, PackageProposal } from '@shared';

const state = vi.hoisted(() => ({
  progress: undefined as unknown, asked: [] as (string | null | undefined)[], proposals: [] as unknown[],
}));
vi.mock('../api/design.api', () => ({ designApi: { deploy: vi.fn(), promote: vi.fn(), acceptAsBuilt: vi.fn() } }));
vi.mock('../features/network-map/design/designQueries', () => ({
  useDeployment: (_id: string, pkg?: string | null) => { state.asked.push(pkg); return { isLoading: false, isError: false, data: state.progress }; },
  useDeploymentAction: (_id: string, fn: (arg: unknown) => Promise<unknown>) => ({
    mutate: (arg: unknown) => { void fn(arg); }, isPending: false, isError: false, error: null }),
  useDesignFeatures: () => ({ data: undefined }),
  useDeploymentQuantities: () => ({ data: undefined }),
  usePackageProposals: () => ({ data: state.proposals }),
}));

import { designApi } from '../api/design.api';
import { DeploymentDrawer, ReleaseBox } from '../features/network-map/design/DeploymentDrawer';

const api = vi.mocked(designApi);
const DESIGN = { id: 'd1', project_id: 'p1', name: 'Estate', status: 'APPROVED', current_version: { id: 'v1', version_no: 1 } } as unknown as Design;
const BASE = { id: 'b1', boq_number: 'PRJ-1-MBOQ-0001', content_hash: 'abcdef0123456789', version_no: 1 };
const PROPOSALS: PackageProposal[] = [
  { label: 'Feeder side', counts: { asset: 0, cable: 2, change: 1 }, items: [
    { kind: 'cable', id: 'c1', code: 'CFD-0001', type: 'CLOSURE_FDT' }, { kind: 'cable', id: 'c2', code: 'CFD-0002', type: 'CLOSURE_FDT' },
    { kind: 'change', id: 'r1', code: 'POLE-EX1', type: 'REUSE' }] },
  { label: 'FDT-0001 area', counts: { asset: 2, cable: 1, change: 0 }, items: [
    { kind: 'asset', id: 'a1', code: 'FDT-0001', type: 'FDT' }, { kind: 'asset', id: 'a2', code: 'FAT-0001', type: 'FAT' },
    { kind: 'cable', id: 'c3', code: 'B2B-0001', type: 'BOX_TO_BOX' }] },
];

const progress = (over: Partial<DeploymentProgress>): DeploymentProgress => ({
  deployment: null, gate: { design_approved: true, boq_approved: true, can_deploy: true, reasons: [], baseline: BASE } as never,
  items: 5, states: {}, installed: 0, verified: 0, installed_pct: 0, verified_pct: 0, fats: { total: 0, installed: 0, verified: 0 },
  cable_m: { planned: 0, installed: 0 }, per_fdt: [], variance: [], ready_to_promote: false, not_verified: 0,
  release: { can_release: true, unreleased: 5, unreleased_changes: 1, reasons: [], version_id: 'v1', baseline: BASE }, packages: [], ...over,
});

beforeEach(() => { api.deploy.mockReset(); api.deploy.mockResolvedValue(progress({})); state.asked = []; state.proposals = PROPOSALS; });

test('the release dialog releases everything by default', async () => {
  render(<ReleaseBox design={DESIGN} p={progress({})} onReleased={() => {}} onCancel={() => {}} />);
  const box = screen.getByRole('dialog', { name: 'Release construction package' });
  expect(within(box).getByRole('radio', { name: 'Everything not released yet (5 devices and cables)' })).toBeChecked();
  expect(box).toHaveTextContent('Devices and cables5');
  await userEvent.click(within(box).getByRole('button', { name: 'Release package' }));
  expect(api.deploy).toHaveBeenCalledWith('d1', null, { version_id: 'v1', boq_id: 'b1' }, undefined);
});

test('a suggested package can be named and adjusted; exactly the ticked items are released', async () => {
  render(<ReleaseBox design={DESIGN} p={progress({})} onReleased={() => {}} onCancel={() => {}} />);
  const box = screen.getByRole('dialog', { name: 'Release construction package' });
  await userEvent.click(within(box).getByRole('radio', { name: 'Feeder side — 2 cables, 1 live-asset change' }));
  expect(within(box).getByLabelText('Package name')).toHaveValue('Feeder side');
  expect(box).toHaveTextContent('Devices and cables2');
  await userEvent.click(within(box).getByText('Adjust its items (3 of 3)'));
  await userEvent.click(within(box).getByRole('checkbox', { name: /CFD-0002/ }));          // leave one cable for later
  expect(box).toHaveTextContent('Devices and cables1');
  await userEvent.clear(within(box).getByLabelText('Package name'));
  await userEvent.type(within(box).getByLabelText('Package name'), 'Feeder, phase 1');
  await userEvent.click(within(box).getByRole('button', { name: 'Release package' }));
  expect(api.deploy).toHaveBeenCalledWith('d1', null, { version_id: 'v1', boq_id: 'b1' },
    { items: [{ kind: 'cable', id: 'c1' }, { kind: 'change', id: 'r1' }], label: 'Feeder, phase 1' });
});

test('with a single suggestion there is nothing to choose', () => {
  state.proposals = [PROPOSALS[1]];
  render(<ReleaseBox design={DESIGN} p={progress({})} onReleased={() => {}} onCancel={() => {}} />);
  expect(screen.queryByRole('radio')).toBeNull();
  expect(screen.getByRole('dialog', { name: 'Release construction package' })).toHaveTextContent('Devices and cables5');
});

test('packages are listed with what they need; an accepted one that waits offers no handover', async () => {
  state.progress = progress({
    items: 3, ready_to_promote: false,
    deployment: { id: 'k2', package_number: 'PRJ-1-PKG-0002', label: 'FDT-0001 area', status: 'ACCEPTED', started_at: '2026-11-13T10:00:00Z',
                  note: null, promoted_at: null, summary: null, waiting_for: ['PRJ-1-PKG-0001'], asbuilt_version_no: null } as never,
    release: { can_release: true, unreleased: 3, unreleased_changes: 0, reasons: [], version_id: 'v1', baseline: BASE },
    packages: [
      { id: 'k1', package_number: 'PRJ-1-PKG-0001', label: 'Feeder side', status: 'IN_PROGRESS', items: 2, depends_on: [], waiting_for: [] },
      { id: 'k2', package_number: 'PRJ-1-PKG-0002', label: 'FDT-0001 area', status: 'ACCEPTED', items: 3, waiting_for: ['PRJ-1-PKG-0001'],
        depends_on: [{ package_id: 'k1', package_number: 'PRJ-1-PKG-0001', label: 'Feeder side', status: 'IN_PROGRESS', in_service: false,
                       origin: 'connectivity', reason: null }] },
    ],
  });
  render(<MemoryRouter><DeploymentDrawer design={DESIGN} onClose={() => {}} /></MemoryRouter>);
  const list = screen.getByRole('region', { name: 'Packages' });
  const second = within(list).getByRole('listitem', { name: 'Package PRJ-1-PKG-0002' });
  expect(second).toHaveTextContent('FDT-0001 area · accepted, awaiting handover · 3 devices and cables');
  expect(second).toHaveTextContent('Needs PRJ-1-PKG-0001 (not in service yet) before handover.');
  expect(within(second).getByRole('button', { name: 'PRJ-1-PKG-0002' })).toHaveAttribute('aria-pressed', 'true');
  const handover = screen.getByRole('region', { name: 'Promote' });
  expect(handover).toHaveTextContent("PRJ-1-PKG-0002 can't be handed over yet: it waits for PRJ-1-PKG-0001 to be in service first.");
  expect(within(handover).queryByRole('button')).toBeNull();
  expect(screen.getByRole('region', { name: 'More to release' })).toHaveTextContent('3 devices and cables of this design are not released yet.');
  await userEvent.click(within(list).getByRole('button', { name: 'PRJ-1-PKG-0001' }));
  expect(state.asked.at(-1)).toBe('k1');                                          // the other package is now asked for
});
