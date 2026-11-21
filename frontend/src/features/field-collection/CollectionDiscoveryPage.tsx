import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Modal, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionApi, collectionDiscoveryApi as api, collectionError, type DiscoveryJob, type DiscoveryState } from './collection.api';
import s from './CollectionWorkspace.module.css';

const terminal = new Set<DiscoveryState>(['SUCCEEDED', 'CANCELLED', 'PAUSED', 'EXPIRED']);
const labels: Record<DiscoveryState, string> = {
  READY: 'Ready for next step', RUNNING: 'Step claimed', RETRY: 'Waiting to retry', PAUSED: 'Scan paused',
  SUCCEEDED: 'Scan complete', CANCELLED: 'Scan cancelled', EXPIRED: 'Scan expired',
};
const reasons: Record<string, string> = {
  SOURCE_UNAVAILABLE: 'The collection server is unavailable. Retry after the displayed time.',
  EVIDENCE_BLOCKED: 'A receipt needs attention or attachments. Check received evidence before retrying.',
  SCOPE_CHANGED: 'The assignment, server or published form changed. Ask the assignment coordinator to check it.',
  LEASE_EXPIRED: 'Too many interrupted steps. Start a new scan after checking its evidence.',
  STEP_LIMIT: 'This scan reached its step limit. Check received evidence before starting another scan.',
};
function date(value: string) {
  const timestamp = Date.parse(value);
  return Number.isFinite(timestamp) ? new Date(timestamp).toLocaleString() : 'Not available';
}
function forbidden(error: unknown) {
  return typeof error === 'object' && error !== null && 'status' in error && (error.status === 401 || error.status === 403 || error.status === 404);
}

function Discovery({ workId, jobId, scope }: { workId: string; jobId?: string; scope: readonly unknown[] }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const createKey = useRef<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState('');
  const work = useQuery({ queryKey: [...scope, 'work'], queryFn: () => collectionApi.work(workId), retry: false, staleTime: 0 });
  const jobs = useInfiniteQuery({ queryKey: [...scope, 'jobs'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.list(workId, pageParam),
    getNextPageParam: last => last.has_more ? last.data.at(-1)?.id : undefined, retry: false, staleTime: 0, enabled: work.isSuccess });
  const selected = useQuery({ queryKey: [...scope, 'job', jobId], queryFn: () => api.status(workId, jobId!),
    enabled: Boolean(jobId) && work.isSuccess, retry: false, staleTime: 0 });
  const path = `/field-collection/${encodeURIComponent(workId)}/discovery`;
  async function refresh() {
    setMessage(''); setConfirm(false); create.reset(); step.reset(); cancel.reset();
    await client.invalidateQueries({ queryKey: scope });
  }
  async function changed() {
    await client.invalidateQueries({ queryKey: scope });
    await client.invalidateQueries({ queryKey: ['field-collection'] });
  }
  const create = useMutation({ mutationFn: () => {
    createKey.current ??= crypto.randomUUID();
    return api.create(workId, createKey.current);
  }, onSuccess: async result => { createKey.current = null; await changed(); navigate(`${path}/${result.id}`); } });
  const step = useMutation({ mutationFn: () => api.runStep(workId, jobId!),
    onMutate: () => setMessage(''),
    onSuccess: async result => { await changed(); setMessage(result.state === 'SUCCEEDED' ? 'Scan complete. Check received evidence before forwarding for separate review.' : 'Step recorded. Check the current scan state before continuing.'); } });
  const cancel = useMutation({ mutationFn: () => api.cancel(workId, jobId!),
    onSuccess: async result => { await changed(); setConfirm(false); setMessage(result.state === 'CANCELLED' ? 'Scan cancelled.' : 'The scan has already stopped. Refresh to check its final state.'); } });
  const mutationError = create.error ?? step.error ?? cancel.error;
  const failure = work.error ?? jobs.error ?? selected.error ?? (forbidden(mutationError) ? mutationError : null);
  const busy = create.isPending || step.isPending || cancel.isPending;
  const records = jobs.data?.pages.flatMap(page => page.data) ?? [];
  const active = records.some(row => !terminal.has(row.state));
  const canTransfer = work.data?.available_actions.includes('capture') === true;
  const job = selected.data;
  const columns: Column<DiscoveryJob>[] = [
    { key: 'id', header: 'Scan', mobile: 'title', render: value => <span className={s.connectionText}>{String(value)}</span> },
    { key: 'state', header: 'State', render: value => labels[value as DiscoveryState] ?? String(value) },
    { key: 'steps', header: 'Recorded steps', numeric: true },
    { key: 'created_at', header: 'Created', render: value => date(String(value)) },
  ];
  return <Page>
    <PageHeader title={failure ? 'Submission scans' : work.data ? `Submission scans: ${work.data.target_code}` : 'Submission scans'}
      lede={failure ? undefined : work.data?.design_name}
      primary={<Button variant="secondary" disabled={busy || work.isFetching || jobs.isFetching || selected.isFetching} onClick={() => void refresh()}>Refresh scans</Button>} />
    <Link to={`/field-collection/${encodeURIComponent(workId)}`}>Back to received evidence</Link>
    {failure ? <div role="alert" className={s.error}><p>{collectionError(failure)}</p>
      <Button variant="secondary" onClick={() => void refresh()}>Try again</Button></div> : work.isPending || jobs.isPending ?
      <p role="status">Loading assigned scans…</p> : <>
        <p>A scan finds submissions and retrieves their evidence. Forwarding and approval remain separate actions.</p>
        {!canTransfer && <p>Collection transfer is unavailable. You can still check and cancel your retained scans.</p>}
        {message && <p role="status" className={s.success}>{message}</p>}
        {mutationError != null && <p role="alert" className={s.error}>{collectionError(mutationError)} Refresh the scan before retrying; a step may have committed.</p>}
        {!jobId ? <>
          <Button variant="primary" loading={create.isPending} disabled={busy || active || !canTransfer || jobs.isFetching} onClick={() => create.mutate()}>Start a submission scan</Button>
          {active && <p>Open the active scan to continue or cancel it.</p>}
          <DataTable caption="Assigned submission scans" columns={columns} data={records} rowKey={row => row.id} isLoading={jobs.isPending}
            emptyTitle="No submission scans" emptyMessage="Start a scan to find evidence submitted for this assignment."
            onRowClick={row => navigate(`${path}/${row.id}`)} rowLabel={row => `${labels[row.state]}, ${row.id}`} />
          {jobs.hasNextPage && <Button variant="secondary" loading={jobs.isFetchingNextPage} onClick={() => void jobs.fetchNextPage()}>Load more scans</Button>}
        </> : selected.isPending ? <p role="status">Loading scan…</p> : job && <>
          <Link to={path}>All scans for this assignment</Link>
          <h2>{labels[job.state]}</h2>
          <dl className={s.facts}>
            <div><dt>Scan ID</dt><dd className={s.reference}>{job.id}</dd></div>
            <div><dt>Recorded steps</dt><dd>{job.steps} of at most 50</dd></div>
            <div><dt>Consecutive failures</dt><dd>{job.failures} of at most 3</dd></div>
            <div><dt>Scan expires</dt><dd>{date(job.expires_at)}</dd></div>
            {job.state === 'RETRY' && <div><dt>Retry after</dt><dd>{date(job.next_attempt_at)}</dd></div>}
          </dl>
          {job.code && <p>{reasons[job.code] ?? 'The scan needs attention. Ask the assignment coordinator to check it.'}</p>}
          {job.state === 'RUNNING' && <p>A step has been claimed. Refresh to check its result, or wait for the server to release an interrupted claim before retrying.</p>}
          {job.state === 'SUCCEEDED' && <p>This collection scan finished. Review received evidence; it has not been approved by completing this scan.</p>}
          <div className={s.actions}>
            {!terminal.has(job.state) && <Button variant="primary" loading={step.isPending} disabled={busy || !canTransfer || selected.isFetching}
              onClick={() => step.mutate()}>Run one retrieval step</Button>}
            {!terminal.has(job.state) && <Button variant="secondary" disabled={busy} onClick={() => setConfirm(true)}>Cancel scan</Button>}
          </div>
          <h3>Recent scan activity</h3>
          <ol>{job.events?.map(event => <li key={event.revision}>{labels[event.state]} · {date(event.recorded_at)}</li>)}</ol>
          {confirm && <Modal open title="Cancel this submission scan?" onClose={() => { if (!busy) setConfirm(false); }} closeOnBackdrop={!busy}>
            <div className={s.evidence}><p>Further steps will stop. Received evidence remains available for separate review.</p>
              <div className={s.actions}><Button variant="secondary" disabled={busy} onClick={() => setConfirm(false)}>Keep scan</Button>
                <Button variant="danger" loading={cancel.isPending} disabled={busy} onClick={() => cancel.mutate()}>Confirm cancellation</Button></div>
            </div>
          </Modal>}
        </>}
      </>}
  </Page>;
}

export default function CollectionDiscoveryPage() {
  const { workId = '', jobId } = useParams<{ workId: string; jobId: string }>();
  const actor = useAuthStore(state => state.user?.id);
  const tenant = useAuthStore(state => state.tenantId);
  const scope = ['field-collection-discovery', tenant, actor, workId] as const;
  return <Discovery key={JSON.stringify([...scope, jobId])} workId={workId} jobId={jobId} scope={scope} />;
}
