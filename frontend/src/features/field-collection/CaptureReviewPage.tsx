import { lazy, Suspense, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, type Column } from '../../components/ui';
import { captureIntakeApi, captureReviewApi, collectionError, type ReviewCapture } from './collection.api';
import AsBuiltApprovalPanel from './AsBuiltApprovalPanel';
import AsBuiltBoqPanel from './AsBuiltBoqPanel';
import s from './CollectionWorkspace.module.css';

const CaptureReviewMap = lazy(() => import('./CaptureReviewMap'));
const STATUS: Record<ReviewCapture['capture_status'], string> = {
  INSTALLED: 'Installed', ADJUSTED: 'Adjusted', ADDED: 'Added', NOT_INSTALLED: 'Not installed',
};

/** Field collection phase 5: review a package's captures on the map, as whole bundles. */
export default function CaptureReviewPage() {
  const { designId = '' } = useParams<{ designId: string }>();
  const [params] = useSearchParams();
  const pkg = params.get('package') ?? undefined;
  const client = useQueryClient();
  const scope = ['capture-review', designId, pkg] as const;
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [draft, setDraft] = useState<[number, number] | null>(null);
  const [message, setMessage] = useState('');
  const q = useQuery({ queryKey: scope, queryFn: () => captureReviewApi.queue(designId, pkg), enabled: Boolean(designId), retry: false, staleTime: 0 });
  const captures = q.data?.captures ?? [];
  const selected = captures.find(c => c.id === selectedId) ?? null;
  const rivals = selected?.item_id ? captures.filter(c => c.item_id === selected.item_id && ['SUBMITTED', 'ACCEPTED'].includes(c.review_status)) : [];
  const conflict = rivals.length > 1;
  const done = async (text: string) => { setMessage(text); setNote(''); setDraft(null); await client.invalidateQueries({ queryKey: scope }); };
  const decide = useMutation({ mutationFn: (action: 'accept' | 'reject' | 'pick') => captureReviewApi.decide(designId, selected!.id, action, note),
    onSuccess: (_, action) => done(action === 'reject' ? 'Rejected; the collector captures it again.' : action === 'pick' ? 'Picked; the other captures were rejected.' : 'Accepted.') });
  const move = useMutation({ mutationFn: () => captureReviewApi.move(designId, selected!.id, [draft![1], draft![0]], note),
    onSuccess: () => done('Point moved; the status was worked out again. The collector\'s point is kept.') });
  const reroute = useMutation({ mutationFn: (approved: boolean) => captureReviewApi.reroute(designId, selected!.id, approved),
    onSuccess: (_, approved) => done(approved ? 'Reroute approved.' : 'Cables stay as designed.') });
  const intake = useMutation({ mutationFn: () => captureIntakeApi.pull(pkg!),
    onSuccess: r => done(`${r.recorded} new capture(s) read, ${r.already} already here` +
      (r.refused.length ? `; ${r.refused.length} refused: ${r.refused.map(x => x.reason).join('; ')}` : '.')) });
  const error = q.error ?? decide.error ?? move.error ?? reroute.error ?? intake.error;
  const busy = decide.isPending || move.isPending || reroute.isPending || intake.isPending;
  const open = selected && ['SUBMITTED', 'ACCEPTED'].includes(selected.review_status);
  const point = selected?.moved ?? selected?.captured;
  const columns: Column<ReviewCapture>[] = [
    { key: 'code', header: 'Item', mobile: 'title', render: (_, r) => `${r.code ?? '—'}${r.field_id ? ` → ${r.field_id}` : ''}` },
    { key: 'capture_status', header: 'Status', render: (_, r) => `${STATUS[r.capture_status]}${r.measure.value != null ? ` (${r.measure.value} m)` : ''}` },
    { key: 'review_status', header: 'Review', render: v => String(v).toLowerCase() },
    { key: 'flags', header: 'Flags', render: (_, r) => r.flags.map(f => f.message).join('; ') || '—' },
    { key: 'collector', header: 'Collector' },
  ];
  return <Page>
    <PageHeader title="Review as-built captures" lede="Accept or reject each capture whole. Move a point on the map, pick between conflicting captures, approve a reroute within 7 m." />
    <Link to="/field-collection">Back to field collection</Link>
    {pkg && <Button variant="secondary" loading={intake.isPending} disabled={busy} onClick={() => intake.mutate()}>Read new ODK submissions</Button>}
    {message && <p role="status" className={s.success}>{message}</p>}
    {error != null && <p role="alert" className={s.error}>{collectionError(error)}</p>}
    {q.data && <p>{q.data.waiting} waiting for review{q.data.conflicts.length ? `, ${q.data.conflicts.length} item(s) with conflicting captures` : ''}.</p>}
    <DataTable caption="Captures" columns={columns} data={captures} rowKey={r => r.id} isLoading={q.isPending}
      emptyTitle="No captures yet" emptyMessage="Read the package's ODK submissions to fill this list."
      onRowClick={r => { setSelectedId(r.id); setDraft(null); setNote(''); }} rowLabel={r => `${r.code ?? 'Added item'}, ${r.review_status}`} />
    {pkg && <AsBuiltApprovalPanel designId={designId} packageId={pkg} />}
    {pkg && <AsBuiltBoqPanel designId={designId} packageId={pkg} />}
    {selected && <section aria-label="Selected capture" className={s.capture}>
      <h2>{selected.code ?? 'Added item'} — {STATUS[selected.capture_status]}</h2>
      <Suspense fallback={<p role="status">Loading map…</p>}>
        <CaptureReviewMap captures={conflict ? rivals : [selected]} selected={selected} draft={draft} onDraft={setDraft} />
      </Suspense>
      <dl className={s.facts}>
        <div><dt>Collector</dt><dd>{selected.collector ?? '—'}</dd></div>
        <div><dt>Captured</dt><dd>{selected.captured_at ? new Date(selected.captured_at).toLocaleString() : 'time not sent'}</dd></div>
        {selected.recapture_reason && <div><dt>Recapture reason</dt><dd>{selected.recapture_reason}</dd></div>}
        {selected.moves.length > 0 && <div><dt>Moves</dt><dd>{selected.moves.map(m => `${m.moved_by ?? 'reviewer'}: ${m.reason}`).join('; ')}</dd></div>}
      </dl>
      {open && <>
        <label>Note or reason<textarea value={note} onChange={e => setNote(e.target.value)} maxLength={1000} rows={2} /></label>
        <div className={s.actions}>
          {selected.review_status === 'SUBMITTED' && !conflict && <Button variant="primary" loading={decide.isPending} disabled={busy}
            onClick={() => decide.mutate('accept')}>Accept capture</Button>}
          {selected.review_status === 'SUBMITTED' && conflict && <Button variant="primary" loading={decide.isPending} disabled={busy}
            onClick={() => decide.mutate('pick')}>Pick this capture</Button>}
          {selected.review_status === 'SUBMITTED' && <Button variant="secondary" disabled={busy || !note.trim()}
            onClick={() => decide.mutate('reject')}>Reject (reason needed)</Button>}
          {point && !draft && <Button variant="secondary" disabled={busy}
            onClick={() => setDraft([point.coordinates[1], point.coordinates[0]])}>Move point</Button>}
          {draft && <Button variant="primary" loading={move.isPending} disabled={busy || !note.trim()}
            onClick={() => move.mutate()}>Save moved point (reason needed)</Button>}
          {selected.capture_status === 'INSTALLED' && <Button variant="secondary" disabled={busy}
            onClick={() => reroute.mutate(!selected.reroute_approved)}>{selected.reroute_approved ? 'Keep cables as designed' : 'Approve reroute'}</Button>}
        </div>
      </>}
    </section>}
  </Page>;
}
