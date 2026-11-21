// C.3 (classification addendum, DC-28): Engineering › Projects lists engineering projects and creates them with an
// engineering type; Tasks › Task projects lists task-workflow projects and starts External Tasks. The server decides
// membership (category filter); the page asks for its own category.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import ProjectsPage from '../pages/projects/ProjectsPage';
import { resolveNav } from '../layouts/navigation';

const { list, create } = vi.hoisted(() => ({
  list: vi.fn(async (params?: { category?: string }) => ({
    items: params?.category === 'tasks'
      ? [{ id: 't1', name: 'Survey request from Sales', project_type: 'external', status: 'active', engineering: false }]
      : [{ id: 'e1', name: 'Ikeja Phase 1 rollout', project_type: 'infrastructure', status: 'active', engineering: true }],
  })),
  create: vi.fn(async (p: { name: string; project_type: string }) => ({ id: 'new', ...p })),
}));

vi.mock('../api/index', () => ({
  projectsApi: { list, create },
  orgApi: { getDepartments: vi.fn().mockResolvedValue([]) },
}));
vi.mock('../store/ui.store', () => ({ useUIStore: () => ({ addToast: vi.fn() }) }));
vi.mock('../pages/tasks/components/NewTaskModal', () => ({
  default: ({ open }: { open: boolean }) => (open ? <div role="dialog" aria-label="Create new task" /> : null),
}));

function renderPage(category?: 'engineering' | 'tasks') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><ProjectsPage category={category} /></MemoryRouter></QueryClientProvider>);
}

describe('project collections (C.3)', () => {
  beforeEach(() => { list.mockClear(); create.mockClear(); });

  it('Engineering projects asks the server for engineering projects and creates one with an engineering type', async () => {
    renderPage();
    expect(await screen.findByText('Ikeja Phase 1 rollout')).toBeInTheDocument();
    expect(list).toHaveBeenCalledWith({ category: 'engineering' });
    expect(screen.getByRole('heading', { name: 'Engineering projects' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Create External Task/ })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /New engineering project/ }));
    const form = screen.getByRole('form', { name: 'New engineering project' });
    await userEvent.selectOptions(screen.getByLabelText('Kind of project'), 'OLT installation');
    await userEvent.type(screen.getByLabelText('Project name'), 'Lekki OLT site');
    await userEvent.click(screen.getByRole('button', { name: /Create project and open designs/ }));
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ name: 'Lekki OLT site', project_type: 'olt_installation' }));
    expect(form).toBeTruthy();
  });

  it('Task projects asks for task-workflow projects and starts an External Task instead', async () => {
    renderPage('tasks');
    expect(await screen.findByText('Survey request from Sales')).toBeInTheDocument();
    expect(list).toHaveBeenCalledWith({ category: 'tasks' });
    expect(screen.getByRole('heading', { name: 'Task projects' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /New engineering project/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Create External Task/ }));
    expect(screen.getByRole('dialog', { name: 'Create new task' })).toBeInTheDocument();
  });

  it('routes: Projects under Engineering, Task projects under Operate › Tasks', () => {
    expect(resolveNav('/projects', '').crumbs.map(c => c.label)).toEqual(['Engineering', 'Projects']);
    expect(resolveNav('/tasks/projects', '').crumbs.map(c => c.label)).toEqual(['Operate', 'Tasks', 'Task projects']);
    expect(resolveNav('/tasks/projects/p1/pipeline', '').crumbs.map(c => c.label)).toEqual(['Operate', 'Tasks', 'Task projects', 'Details', 'Pipeline']);
  });
});
