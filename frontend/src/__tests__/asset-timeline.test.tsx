// ============================================================
// Chunk 5.1 — a live asset's Timeline in the inspector: its life from the design it was drawn in to maintenance, in the
// order the server gives (oldest first), each step with who and when; the kind marks the step (handover, defect…);
// a step with nobody recorded says so; loading and a refused read are said in words, and an empty life too.
// ============================================================

import type { ReactNode } from 'react';
import { render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { NetTimeline } from '@shared';

vi.mock('../api/network.api', async orig => {
  const actual = await orig<typeof import('../api/network.api')>();
  return { ...actual, networkApi: { timeline: vi.fn() } };
});

import { networkApi } from '../api/network.api';
import { LifeTimelineSection } from '../features/network-map/LifeTimeline';

const api = vi.mocked(networkApi);

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const LIFE: NetTimeline = {
  kind: 'asset', id: 'a1', code: 'FAT-001', type: 'FAT', status: 'ACTIVE', live: true,
  events: [
    { at: '2026-03-01T09:00:00+00:00', kind: 'designed', title: 'Designed in Ikeja phase 1', actor: 'Ada Eze', detail: 'Ikeja FTTH' },
    { at: '2026-03-05T10:00:00+00:00', kind: 'released', title: 'Released in package PKG-0001', actor: 'Bola Ade', detail: null },
    { at: '2026-03-09T11:00:00+00:00', kind: 'installed', title: 'Installed', actor: 'Chidi Obi', detail: null },
    { at: '2026-03-09T12:00:00+00:00', kind: 'tested', title: 'Optical power test passed', actor: 'Chidi Obi', detail: '1 evidence' },
    { at: '2026-03-10T08:00:00+00:00', kind: 'defect', title: 'Blocking defect raised', actor: 'Dayo Inspector', detail: 'Lid cracked' },
    { at: '2026-03-12T08:00:00+00:00', kind: 'handover', title: 'Put in service by handover of PKG-0001', actor: 'Bola Ade', detail: null },
    { at: '2026-06-01T08:00:00+00:00', kind: 'maintenance', title: 'Changed by handover of PKG-0002', actor: null, detail: 'from Splitter upgrade' },
  ],
};

beforeEach(() => api.timeline.mockReset());

test('the life reads oldest first, each step with who and when', async () => {
  api.timeline.mockResolvedValue(LIFE);
  wrap(<LifeTimelineSection kind="asset" id="a1" />);
  const list = await screen.findByRole('list', { name: 'Life of this record, oldest first' });
  const steps = within(list).getAllByRole('listitem');
  expect(steps.map(s => s.querySelector('strong')!.textContent)).toEqual(LIFE.events.map(e => e.title));
  expect(steps[0]).toHaveTextContent('Designed in Ikeja phase 1 · Ikeja FTTH');
  expect(steps[0]).toHaveTextContent(/Ada Eze · 1 Mar 2026, \d\d:00/);
  expect(steps[5]).toHaveAttribute('data-kind', 'handover');
  expect(steps[4]).toHaveAttribute('data-kind', 'defect');
  expect(steps[6]).toHaveTextContent('Unknown person');                 // nobody recorded: said, not left blank
  expect(api.timeline).toHaveBeenCalledWith('asset', 'a1');
});

test('a cable asks for its own timeline', async () => {
  api.timeline.mockResolvedValue({ ...LIFE, kind: 'cable' });
  wrap(<LifeTimelineSection kind="cable" id="c9" />);
  await screen.findByRole('list', { name: 'Life of this record, oldest first' });
  expect(api.timeline).toHaveBeenCalledWith('cable', 'c9');
});

test('an empty life and a refused read are said in words', async () => {
  api.timeline.mockResolvedValueOnce({ ...LIFE, events: [] });
  const { unmount } = wrap(<LifeTimelineSection kind="asset" id="a1" />);
  expect(await screen.findByText('Nothing recorded about how this came into service.')).toBeInTheDocument();
  unmount();
  api.timeline.mockRejectedValueOnce(new Error('403'));
  wrap(<LifeTimelineSection kind="asset" id="a2" />);
  expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load the timeline.");
});
