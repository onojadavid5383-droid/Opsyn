// ============================================================
// Chunk 3.6 — the Deployment drawer must not claim "Not released" while the
// deployment read is still in flight: a released or accepted package showed
// that false status for seconds on a loaded stack.
// ============================================================

import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import type { Design } from '@shared';

const state = vi.hoisted(() => ({ deployment: { isLoading: true, data: undefined as unknown } }));

vi.mock('../features/network-map/design/designQueries', () => ({
  useDeployment: () => state.deployment,
  useDeploymentAction: () => ({ mutate: vi.fn(), isPending: false, error: null }),
  useDesignFeatures: () => ({ data: undefined }),
}));

import { DeploymentDrawer } from '../features/network-map/design/DeploymentDrawer';

const DESIGN = { id: 'd1', project_id: 'p1', name: 'Drawer', status: 'APPROVED', current_version: null } as unknown as Design;

const show = () => render(<MemoryRouter><DeploymentDrawer design={DESIGN} onClose={() => {}} /></MemoryRouter>);

test('while the deployment is loading the drawer says so, not "Not released"', () => {
  state.deployment = { isLoading: true, data: undefined };
  show();
  const drawer = screen.getByRole('complementary', { name: 'Deployment' });
  expect(drawer).toHaveTextContent('Loading…');
  expect(drawer).not.toHaveTextContent('Not released');
});

test('a loaded design without a deployment says "Not released"', () => {
  state.deployment = { isLoading: false, data: { deployment: null, gate: { can_deploy: false, reasons: [], baseline: null }, items: [] } };
  show();
  expect(screen.getByRole('complementary', { name: 'Deployment' })).toHaveTextContent('Not released');
});
