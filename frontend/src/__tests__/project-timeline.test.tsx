// ============================================================
// The project activity feed: GET /projects/{id}/timeline answers with a
// page ({items, total, page, size, total_pages}), unlike the task feed which
// answers with a plain list. Treating the page as a list crashed the project
// details page ("rawEntries.filter is not a function") once the feed loaded.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';

const get = vi.hoisted(() => vi.fn());
vi.mock('../api/client', () => ({ default: { get, post: vi.fn() } }));

import { ActivityTimeline } from '../components/timeline/ActivityTimeline';

const ENTRY = {
  id: 'e1', entity_type: 'project', entity_id: 'p1', event_type: 'user_comment', actor_id: null,
  body: 'Survey booked for Monday', from_state: null, to_state: null, meta: {}, created_at: new Date().toISOString(),
};

test('the project feed reads the items of the page the API returns', async () => {
  get.mockResolvedValue({ data: { success: true, data: { items: [ENTRY], total: 1, page: 1, size: 50, total_pages: 1 } } });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><ActivityTimeline entityType="project" entityId="p1" /></QueryClientProvider>);
  expect(await screen.findByText('Survey booked for Monday')).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith('/projects/p1/timeline', expect.anything());
});

test('an empty project page shows the empty feed, not a crash', async () => {
  get.mockResolvedValue({ data: { success: true, data: { items: [], total: 0, page: 1, size: 50, total_pages: 1 } } });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><ActivityTimeline entityType="project" entityId="p1" /></QueryClientProvider>);
  expect(await screen.findByText(/no activity/i)).toBeInTheDocument();
});
