// C.9 (user, 2026-11-21): a new engineering project may be given an abbreviation, which identifies its devices.
// It is optional, typed in any case and shown in capitals; while it is typed the server says whether it is valid and
// free in the organisation, and a held one says it already exists and can't be submitted.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import ProjectsPage from '../pages/projects/ProjectsPage';

const { list, create, abbreviationAvailable } = vi.hoisted(() => ({
  list: vi.fn(async () => ({ items: [
    { id: 'e1', name: 'Kokoro rollout', project_type: 'infrastructure', status: 'active', engineering: true,
      ticket_number: 'PRJ-2026-0001', abbreviation: 'KKO', abbreviation_released: false },
  ] })),
  create: vi.fn(async (p: Record<string, unknown>) => ({ id: 'new', ...p })),
  abbreviationAvailable: vi.fn(async (value: string) => value.toUpperCase() === 'KKO'
    ? { value: 'KKO', valid: true, available: false, message: 'The abbreviation KKO already exists in your organisation.' }
    : { value: value.toUpperCase(), valid: true, available: true, message: null }),
}));

vi.mock('../api/index', () => ({
  projectsApi: { list, create, abbreviationAvailable },
  orgApi: { getDepartments: vi.fn().mockResolvedValue([]) },
}));
vi.mock('../store/ui.store', () => ({ useUIStore: () => ({ addToast: vi.fn() }) }));
vi.mock('../pages/tasks/components/NewTaskModal', () => ({ default: () => null }));

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><ProjectsPage /></MemoryRouter></QueryClientProvider>);
}

describe('project abbreviation (C.9)', () => {
  beforeEach(() => { create.mockClear(); abbreviationAvailable.mockClear(); });

  it('shows a project\'s abbreviation next to its ticket number', async () => {
    renderPage();
    expect(await screen.findByLabelText('Abbreviation KKO')).toHaveTextContent('KKO');
  });

  it('warns while typing an abbreviation that already exists, and refuses to submit it', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: /New engineering project/ }));
    await userEvent.type(screen.getByLabelText('Project name'), 'Kokoro phase 2');
    await userEvent.type(screen.getByRole('textbox', { name: /Abbreviation \(optional\)/ }), 'kko');
    expect(screen.getByRole('textbox', { name: /Abbreviation \(optional\)/ })).toHaveValue('KKO');                  // shown in capitals
    expect(await screen.findByRole('alert')).toHaveTextContent('KKO already exists in your organisation');
    expect(screen.getByRole('button', { name: /Create project and open designs/ })).toBeDisabled();
    expect(abbreviationAvailable).toHaveBeenCalledWith('KKO');
  });

  it('creates the project with a free abbreviation, and without one when left empty', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: /New engineering project/ }));
    await userEvent.type(screen.getByLabelText('Project name'), 'Lekki rollout');
    await userEvent.type(screen.getByRole('textbox', { name: /Abbreviation \(optional\)/ }), 'lkt1');
    await waitFor(() => expect(abbreviationAvailable).toHaveBeenCalledWith('LKT1'));
    const submit = screen.getByRole('button', { name: /Create project and open designs/ });
    await waitFor(() => expect(submit).toBeEnabled());
    await userEvent.click(submit);
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ name: 'Lekki rollout', abbreviation: 'LKT1' }));
  });

  it('leaves the abbreviation out when none is typed', async () => {
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: /New engineering project/ }));
    await userEvent.type(screen.getByLabelText('Project name'), 'Plain project');
    await userEvent.click(screen.getByRole('button', { name: /Create project and open designs/ }));
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ name: 'Plain project', abbreviation: null }));
    expect(abbreviationAvailable).not.toHaveBeenCalled();
  });
});
