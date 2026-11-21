// ============================================================
// OPSYN NETWORK MAP — a live asset's or cable's life, from the design it was drawn in to its maintenance (chunk 5.1):
// released in which package, installed, tested and verified by whom, defects and field corrections, accepted as
// built, put in service by which handover, and later changes (maintenance designs, direct edits). Oldest first.
// ============================================================

import { format } from 'date-fns';
import type { NetTimelineEvent } from '@shared';
import { useTimeline } from './queries';
import d from './design/Design.module.css';
import s from './NetworkMap.module.css';

function when(iso: string | null): string {
  if (!iso) return 'Date not recorded';
  try { return format(new Date(iso), 'd MMM yyyy, HH:mm'); } catch { return iso; }
}

export function TimelineList({ events }: { events: NetTimelineEvent[] }) {
  return (
    <ol className={d.history} aria-label="Life of this record, oldest first">
      {events.map((e, i) => (
        <li key={`${e.kind}:${e.at}:${i}`} data-kind={e.kind}>
          <p className={d.historyWhat}>
            <strong>{e.title}</strong>
            {e.detail && <span className={d.historyDetail}> · {e.detail}</span>}
          </p>
          <p className={d.historyMeta}>{e.actor ?? 'Unknown person'} · {when(e.at)}</p>
        </li>
      ))}
    </ol>
  );
}

export function LifeTimelineSection({ kind, id }: { kind: 'asset' | 'cable' | 'duct'; id: string }) {
  const q = useTimeline(kind, id);
  return (
    <section className={s.section} aria-labelledby="insp-timeline">
      <h3 id="insp-timeline" className={s.sectionTitle}>Timeline</h3>
      {q.isLoading ? <div className={d.skel} />
        : q.error ? <p className={d.err} role="alert">Couldn't load the timeline.</p>
        : !q.data?.events.length ? <p className={d.blockNote}>Nothing recorded about how this came into service.</p>
        : <TimelineList events={q.data.events} />}
    </section>
  );
}
