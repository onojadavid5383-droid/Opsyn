// C.2 (classification addendum): Internal and External task views under Tasks show only tasks of their stored scope,
// each task carries its scope as text, and the routes resolve under Operate › Tasks.
import { describe, it, expect, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import TasksPage, { scopeTasks } from '../pages/tasks/TasksPage';
import { resolveNav } from '../layouts/navigation';

const { INTERNAL, EXTERNAL, LEGACY } = vi.hoisted(() => {
  const task = (id: string, title: string, task_scope: 'internal' | 'external' | undefined) => ({
    id, title, task_scope, status: 'new', priority: 'medium', tags: [], ticket_number: `TSK-${id}`, deadline_bucket: 'no_deadline',
  });
  return {
    INTERNAL: task('1', 'Splice the OLT patch panel', 'internal'),
    EXTERNAL: task('2', 'Survey request from Sales', 'external'),
    LEGACY: task('3', 'Old task without a scope field', undefined),
  };
});

vi.mock('../api/tasks.api', () => ({
  tasksApi: {
    getBoard: vi.fn().mockResolvedValue({
      pending_approval: [], completed: [], overdue: [], today: [], this_week: [], next_week: [], backlog: [],
      no_deadline: [INTERNAL, EXTERNAL, LEGACY], total: 3,
    }),
    getStatusBoard: vi.fn().mockResolvedValue({ new: [], assigned: [], in_progress: [], review: [], blocked: [], done: [], archived: [], total: 0 }),
    getPipelineBoard: vi.fn().mockResolvedValue([]),
    getDeptStaff: vi.fn().mockResolvedValue([]),
  },
}));
vi.mock('../api/index', () => ({ orgApi: { getDepartments: vi.fn().mockResolvedValue([]) } }));
vi.mock('../store/ui.store', () => ({ useUIStore: () => ({ addToast: vi.fn() }) }));

function renderAt(scope?: 'internal' | 'external') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><MemoryRouter><TasksPage scope={scope} /></MemoryRouter></QueryClientProvider>,
  );
}

describe('task scope views (C.2)', () => {
  it('filters by the stored scope only; a task without the field counts as internal (the column default)', () => {
    const all = [INTERNAL, EXTERNAL, LEGACY];
    expect(scopeTasks(all, 'internal')!.map(t => t.id)).toEqual(['1', '3']);
    expect(scopeTasks(all, 'external')!.map(t => t.id)).toEqual(['2']);
    expect(scopeTasks(all, undefined)).toBe(all);
  });

  it('External tasks shows only external work, with its scope as text', async () => {
    renderAt('external');
    expect(await screen.findByText('Survey request from Sales')).toBeInTheDocument();
    expect(screen.queryByText('Splice the OLT patch panel')).not.toBeInTheDocument();
    expect(screen.queryByText('Old task without a scope field')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'External tasks' })).toBeInTheDocument();
  });

  it('Internal tasks shows only internal work', async () => {
    renderAt('internal');
    expect(await screen.findByText('Splice the OLT patch panel')).toBeInTheDocument();
    expect(screen.queryByText('Survey request from Sales')).not.toBeInTheDocument();
  });

  it('All tasks keeps both, each labelled', async () => {
    const { container } = renderAt();
    expect(await screen.findByText('Survey request from Sales')).toBeInTheDocument();
    expect(screen.getByText('Splice the OLT patch panel')).toBeInTheDocument();
    expect(within(container).getAllByText('External')).toHaveLength(1);
    expect(within(container).getAllByText('Internal').length).toBeGreaterThanOrEqual(2);
  });

  it('routes resolve under Operate › Tasks', () => {
    expect(resolveNav('/tasks/internal', '').crumbs.map(c => c.label)).toEqual(['Operate', 'Tasks', 'Internal tasks']);
    expect(resolveNav('/tasks/external', '').crumbs.map(c => c.label)).toEqual(['Operate', 'Tasks', 'External tasks']);
    expect(resolveNav('/tasks/external', '').page?.id).toBe('tasks-external');
  });
});
