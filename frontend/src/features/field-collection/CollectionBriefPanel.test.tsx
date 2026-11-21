import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CollectionBriefPanel from './CollectionBriefPanel';
import { collectionApi, type CollectionBrief } from './collection.api';

vi.mock('./collection.api', async original => ({
  ...await original<typeof import('./collection.api')>(),
  collectionApi: { delivery: vi.fn() },
}));
const api = vi.mocked(collectionApi);
let client: QueryClient;
const brief: CollectionBrief = {
  id: 'brief-one', work_item_id: 'work-one', issued_at: '2026-11-14T12:00:00Z', packet_sha256: 'digest', reused: false,
  packet: { format: 'opsyn.collection-assignment.v1', entry_method: 'manual', work_item_id: 'work-one',
    form: { id: 'approved-field-form', title: 'Field position', version: '3', xml_sha256: 'xml-digest' },
    entry_values: { assignment_reference: 'work-one', box_identifier: 'FAT-042' },
    capture: { position_field: 'survey_position', max_accuracy_m: 10 } },
};

function mount() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><CollectionBriefPanel workId="work-one" /></QueryClientProvider>);
}
beforeEach(() => { vi.clearAllMocks(); api.delivery.mockResolvedValue(structuredClone(brief)); });
afterEach(() => { cleanup(); client?.clear(); });

describe('assigned collection instructions', () => {
  it('requests explicitly and displays exact server-approved form and field values', async () => {
    const user = userEvent.setup(); mount();
    expect(api.delivery).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Get collection instructions' }));
    await screen.findByText('Collection instructions checked.');
    expect(screen.getByText('approved-field-form')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByText('assignment_reference')).toBeInTheDocument();
    expect(screen.getByText('work-one')).toBeInTheDocument();
    expect(screen.getByText('box_identifier')).toBeInTheDocument();
    expect(screen.getByText('FAT-042')).toBeInTheDocument();
    expect(screen.getByText('Capture survey_position within 10 m accuracy.')).toBeInTheDocument();
    expect(api.delivery.mock.calls[0][0]).toBe('work-one');
  });

  it('does not show instructions or success while the server is checking', async () => {
    let finish!: (value: CollectionBrief) => void;
    api.delivery.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const user = userEvent.setup(); mount();
    await user.click(screen.getByRole('button', { name: 'Get collection instructions' }));
    expect(await screen.findByText('Checking the form and your collection access…')).toBeInTheDocument();
    expect(screen.getByRole('button')).toBeDisabled();
    expect(screen.queryByText('FAT-042')).not.toBeInTheDocument();
    expect(screen.queryByText('Collection instructions checked.')).not.toBeInTheDocument();
    await act(async () => finish(structuredClone(brief)));
    await screen.findByText('FAT-042');
  });

  it('retries an uncertain response with the same audit key', async () => {
    api.delivery.mockRejectedValueOnce(new Error('The response was interrupted.'));
    const user = userEvent.setup(); mount();
    await user.click(screen.getByRole('button', { name: 'Get collection instructions' }));
    await screen.findByRole('alert');
    expect(screen.queryByText('Collection instructions checked.')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Retry collection instructions' }));
    await screen.findByText('FAT-042');
    expect(api.delivery).toHaveBeenCalledTimes(2);
    const key = api.delivery.mock.calls[0][1];
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
    expect(api.delivery.mock.calls[1]).toEqual(['work-one', key]);
  });

  it('hides previously displayed instructions when current source access is refused', async () => {
    const user = userEvent.setup(); mount();
    await user.click(screen.getByRole('button', { name: 'Get collection instructions' }));
    await screen.findByText('FAT-042');
    api.delivery.mockRejectedValue(new Error('Current collection access is refused.'));
    await user.click(screen.getByRole('button', { name: 'Refresh collection instructions' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Current collection access is refused.'));
    expect(screen.queryByText('FAT-042')).not.toBeInTheDocument();
    expect(screen.queryByText('work-one')).not.toBeInTheDocument();
    expect(screen.queryByText('approved-field-form')).not.toBeInTheDocument();
  });
});
