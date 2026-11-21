// C.4: an engineering project's BOQ tab lists its chain in sequence (master first, children naming their parent),
// from the BOQ register filtered to the project; with none it says so. The As-built tab is honest about availability.
import { describe, it, expect, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { ProjectAsBuilt, ProjectBoqs, designPanelHref } from '../features/projects/ProjectWorkspace';

const { list, designs, deployment } = vi.hoisted(() => ({ list: vi.fn(), designs: vi.fn(), deployment: vi.fn() }));
vi.mock('../api/boq.api', () => ({ boqApi: { list } }));
vi.mock('../features/network-map/design/designQueries', () => ({ useProjectDesigns: designs, useDeployment: deployment }));

const row = (seq: number, role: 'master' | 'child', parent: string | null) => ({
  request_id: `r${seq}`, id: `b${seq}`, boq_number: `PRJ-1-${role === 'master' ? 'MBOQ' : 'BOQ'}-000${seq}`, revision: 1,
  status: 'approved', amount: '1000.00', currency: 'NGN', warnings: 0, origin: 'submitted', submitted_at: null, approved_at: null,
  design_id: 'd1', design_name: 'Design A', project_id: 'p1', project_name: 'P', version_no: seq,
  role, sequence: seq, parent_number: parent, released_at: null,
});

function renderBoqs() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><ProjectBoqs projectId="p1" /></MemoryRouter></QueryClientProvider>);
}

describe('project workspace (C.4)', () => {
  it('lists the chain in sequence for this project only', async () => {
    list.mockResolvedValueOnce([row(2, 'child', 'PRJ-1-MBOQ-0001'), row(1, 'master', null)]);
    renderBoqs();
    const table = await screen.findByRole('table', { name: 'Project BOQs' });
    expect(list).toHaveBeenCalledWith({ projectId: 'p1' });
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows[0]).toHaveTextContent('PRJ-1-MBOQ-0001');
    expect(rows[0]).toHaveTextContent('Master');
    expect(rows[1]).toHaveTextContent('Child of PRJ-1-MBOQ-0001');
    expect(within(rows[0]).getByRole('link', { name: 'PRJ-1-MBOQ-0001' })).toHaveAttribute('href', '/boqs/r1');
  });

  it('says so when the project has no BOQ yet', async () => {
    list.mockResolvedValueOnce([]);
    renderBoqs();
    expect(await screen.findByText('No BOQ has been submitted for this project yet.')).toBeInTheDocument();
  });

  it('As-built links the accepted revision to its child BOQ; designs open on a named panel', () => {
    designs.mockReturnValue({ data: [{ id: 'd1', name: 'Design A' }] });
    deployment.mockReturnValue({ data: { deployment: { asbuilt_version_no: 3, asbuilt_boq: {
      request_id: 'ab1', boq_number: 'P-BOQ-0002', status: 'submitted',
    } } } });
    render(<MemoryRouter><ProjectAsBuilt projectId="p1" /></MemoryRouter>);
    expect(screen.getByText('Version 3')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'P-BOQ-0002' })).toHaveAttribute('href', '/boqs/ab1');
    expect(designPanelHref('d1', 'auto')).toBe('/network?mode=design&design=d1&panel=auto');
  });
});
