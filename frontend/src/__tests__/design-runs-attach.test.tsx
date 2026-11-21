// C.5 (DC-30, DC-31): the former FTTx Designer lists design runs with the project they belong to. A completed run not in
// a project is attached by creating a design in a chosen engineering project from it (the existing import), never in bulk.
import { describe, it, expect, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import FttxDesignerListPage from '../pages/fttx-designer/FttxDesignerListPage';

const { listRuns, createDesign, importRun, listProjects } = vi.hoisted(() => {
  const base = { tenant_id: 't', config: {}, progress_pct: 100, progress_message: null, error_message: null, celery_task_id: null,
    result_summary: null, created_by: null, created_at: '2026-11-01T10:00:00Z', updated_at: '2026-11-01T10:00:00Z',
    started_at: null, completed_at: '2026-11-01T11:00:00Z', uploaded_layer_keys: [] };
  return {
    listRuns: vi.fn().mockResolvedValue([
      { ...base, id: 'run-linked', name: 'Ikeja run', status: 'completed', design_id: 'd1', design_name: 'Ikeja A',
        project_id: 'p1', project_name: 'Ikeja rollout' },
      { ...base, id: 'run-loose', name: 'Lekki run', status: 'completed', design_id: null, design_name: null, project_id: null, project_name: null },
      { ...base, id: 'run-draft', name: 'Draft run', status: 'draft', design_id: null, design_name: null, project_id: null, project_name: null },
    ]),
    createDesign: vi.fn().mockResolvedValue({ id: 'new-design' }),
    importRun: vi.fn().mockResolvedValue({}),
    listProjects: vi.fn().mockResolvedValue({ items: [{ id: 'p2', name: 'Lekki rollout' }] }),
  };
});
vi.mock('../api/fttx-designer.api', () => ({ fttxDesignerApi: { listRuns, createRun: vi.fn(), deleteRun: vi.fn() } }));
vi.mock('../api/design.api', () => ({ designApi: { create: createDesign, importRun } }));
vi.mock('../api/index', () => ({ projectsApi: { list: listProjects } }));
vi.mock('../store/ui.store', () => ({ useUIStore: () => ({ addToast: vi.fn() }) }));

function renderPage(path = '/fttx-designer') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter initialEntries={[path]}><FttxDesignerListPage /></MemoryRouter></QueryClientProvider>);
}

describe('design runs belong to projects (C.5)', () => {
  it('names each run\'s project and design; completed loose runs can be attached, drafts cannot', async () => {
    renderPage();
    expect(await screen.findByRole('heading', { level: 1, name: 'Design runs' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Ikeja rollout › Ikeja A' })).toHaveAttribute('href', '/projects/p1?tab=design');
    expect(screen.getByRole('button', { name: 'Attach Lekki run to a project' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Attach Draft run to a project' })).not.toBeInTheDocument();
  });

  it('"Not in a project" shows only runs without a project', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Not in a project (2)' }));
    expect(screen.queryByText('Ikeja run')).not.toBeInTheDocument();
    expect(screen.getByText('Lekki run')).toBeInTheDocument();
  });

  it('attaching creates a design in the chosen engineering project from the run', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Attach Lekki run to a project' }));
    const form = screen.getByRole('form', { name: 'Attach Lekki run to a project' });
    expect(listProjects).toHaveBeenCalledWith({ category: 'engineering' });
    await userEvent.selectOptions(within(form).getByLabelText('Project'), await within(form).findByRole('option', { name: 'Lekki rollout' }));
    await userEvent.click(within(form).getByRole('button', { name: 'Attach' }));
    await vi.waitFor(() => expect(importRun).toHaveBeenCalledWith('new-design', 'run-loose', false));
    expect(createDesign).toHaveBeenCalledWith('p2', { name: 'Lekki run', method: 'auto' });
  });
});
