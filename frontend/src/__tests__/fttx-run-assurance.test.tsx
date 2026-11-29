// ============================================================
// FTTx run assurance panel (underground plan Phase 9, jsdom):
//   - approval is offered only when the server says the run is approvable, never to the run's creator, and the
//     reasons are shown (P9-E03 / P9-S02: the server re-checks; the UI only mirrors it)
//   - the decision posts only the reviewed approval_version and the note
//   - findings, alternatives and criticals are rendered as text: markup in run data never becomes elements (P9-S01)
//   - report downloads ask for the CSV of each kind
// Mocked FTTx API; the browser journeys (two users, reload, Playwright) are the testing session's.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import type { FttxDesignRun, FttxRunValidation } from '../api/fttx-designer.api';

vi.mock('../api/fttx-designer.api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../api/fttx-designer.api')>();
  return { ...real, fttxDesignerApi: { getValidation: vi.fn(), getReport: vi.fn(), decideRun: vi.fn(), downloadReportCsv: vi.fn() } };
});

import { fttxDesignerApi } from '../api/fttx-designer.api';
import { RunAssurancePanel } from '../components/fttx/RunAssurancePanel';
import { useAuthStore } from '../store/auth.store';

const api = vi.mocked(fttxDesignerApi);
const XSS = '<img src=x onerror="window.__pwned=1">';

function run(overrides: Partial<FttxDesignRun> = {}): FttxDesignRun {
  return {
    id: 'run1', tenant_id: 't', name: 'UG', status: 'completed', config: { deployment_type: 'underground' },
    progress_pct: 100, progress_message: null, error_message: null, celery_task_id: null, result_summary: null,
    created_by: 'designer', created_at: '', updated_at: '', started_at: null, completed_at: null, uploaded_layer_keys: [],
    approval_status: 'none', approval_version: 3, ...overrides,
  };
}

function validation(over: Partial<FttxRunValidation> = {}): FttxRunValidation {
  return { summary: { optical_mode: 'final', criticals: [], optical: {} }, summary_hash: 'h', approval_status: 'none',
           approval_version: 3, approvable: true, ...over };
}

function report(kind: string) {
  if (kind === 'validation') return { run_id: 'run1', report: kind, headers: ['Source', 'Severity', 'Code', 'Message'],
    rows: [['underground', 'warning', 'CAPACITY_ASSUMED', XSS]] };
  if (kind === 'alternatives') return { run_id: 'run1', report: kind,
    headers: ['Rank', 'Alternative', 'Selected', 'Feasible', 'Total', 'Currency', 'New_Duct_m', 'Crossings', 'Reused_Duct_m', 'Violations'],
    rows: [[1, 'shared_crossings', true, true, '100.00', 'NGN', 10, 1, 0, ''], [2, XSS, false, false, '90.00', 'NGN', 9, 2, 0, 'NO_DUCT_PATH']] };
  return { run_id: 'run1', report: kind, headers: ['Item', 'Total', 'Currency', 'Description'],
    rows: [['TOTAL', '100.00', 'NGN', 'Total deployment cost'], ['PER_HOMEPASS', '10.00', 'NGN', '']] };
}

function renderPanel(r: FttxDesignRun) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<MemoryRouter><QueryClientProvider client={qc}><RunAssurancePanel run={r} onError={() => {}} /></QueryClientProvider></MemoryRouter>);
}

function signIn(id: string) {
  useAuthStore.setState({ user: { id } as never, isAuth: true });
}

beforeEach(() => {
  vi.clearAllMocks();
  api.getReport.mockImplementation((_id, kind) => Promise.resolve(report(kind) as never));
});

it('links a survey finding with coordinates to the run map', async () => {
  api.getValidation.mockResolvedValue(validation());
  api.getReport.mockImplementation((_id, kind) => Promise.resolve(kind === 'validation' ? {
    run_id: 'run1', report: kind, headers: ['Source', 'Severity', 'Code', 'Message', 'Longitude', 'Latitude'],
    rows: [['underground', 'warning', 'MISSING_SEQUENCE', 'Missing chamber', 3.4, 6.5]],
  } : report(kind) as never));
  renderPanel(run());
  expect(await screen.findByRole('link', { name: /MISSING_SEQUENCE/ }))
    .toHaveAttribute('href', '/network?fttxRun=run1&findingLng=3.4&findingLat=6.5');
});

describe('approval', () => {
  it('lets another user approve an approvable run, sending only the version and note', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation());
    api.decideRun.mockResolvedValue({});
    renderPanel(run());
    const approve = await screen.findByRole('button', { name: 'Approve' });
    await waitFor(() => expect(approve).toBeEnabled());
    await userEvent.type(screen.getByLabelText('Decision note'), 'checked');
    await userEvent.click(approve);
    await waitFor(() => expect(api.decideRun).toHaveBeenCalledWith('run1', 'approve', 3, 'checked'));
  });

  it('never offers approval to the run creator, and says why', async () => {
    signIn('designer');
    api.getValidation.mockResolvedValue(validation());
    renderPanel(run());
    await screen.findByText(/You created this run/);
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled();
  });

  it('blocks approval while preliminary or with criticals, listing them as text', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation({ approvable: false,
      summary: { optical_mode: 'preliminary', criticals: [`DROP_ROAD_CROSSING: ${XSS}`], optical: {} } }));
    renderPanel(run());
    await screen.findByText(/Optical results are preliminary/);
    expect(screen.getByText(/1 unresolved critical finding/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Reject' })).toBeEnabled();      // rejecting is always possible
  });

  it('shows an approved run as read-only', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation({ approval_status: 'approved' }));
    renderPanel(run({ approval_status: 'approved', approved_at: '2026-11-29T10:00:00Z' }));
    await screen.findByText(/The run is now read-only/);
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
  });
});

describe('rendering run data', () => {
  it('renders findings, alternatives and criticals as text, never as markup (P9-S01)', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation({ approvable: false,
      summary: { optical_mode: 'final', criticals: [XSS], optical: {} } }));
    const { container } = renderPanel(run());
    await screen.findByRole('table', { name: 'Network alternatives' });
    await waitFor(() => expect(container.textContent).toContain('onerror'));
    expect(container.querySelector('img')).toBeNull();
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined();
  });

  it('marks the selected alternative and shows the cost', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation());
    renderPanel(run());
    expect(await screen.findByText(/shared_crossings \(selected\)/)).toBeInTheDocument();
    expect(screen.getByText(/per served homepass: 10.00/)).toBeInTheDocument();
    expect(screen.getByText(/not a proven optimum/)).toBeInTheDocument();
  });

  it('downloads each report as CSV', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation());
    api.downloadReportCsv.mockResolvedValue(new Blob(['a,b']));
    URL.createObjectURL = vi.fn(() => 'blob:x');
    URL.revokeObjectURL = vi.fn();
    renderPanel(run());
    await userEvent.click(await screen.findByRole('button', { name: 'BOQ (CSV)' }));
    await waitFor(() => expect(api.downloadReportCsv).toHaveBeenCalledWith('run1', 'boq'));
  });

  it('aerial runs get validation and approval, without the underground tables', async () => {
    signIn('approver');
    api.getValidation.mockResolvedValue(validation());
    renderPanel(run({ config: { deployment_type: 'aerial' } }));
    await screen.findByRole('heading', { name: 'Approval' });
    expect(screen.queryByRole('table', { name: 'Network alternatives' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'BOQ (CSV)' })).toBeNull();
  });
});
