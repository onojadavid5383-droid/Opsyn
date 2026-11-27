import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Input, Modal, Select, Textarea, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionApi, collectionError, type CollectionReceipt, type CollectionWork, type ReceiptMedia } from './collection.api';
import s from './CollectionWorkspace.module.css';
import CollectionBriefPanel from './CollectionBriefPanel';


/** Collector-supplied names are shown, never trusted: invisible and bidi characters (which can disguise
 * "photo\u202Egpj.exe" as a JPEG) are made visible, and downloads use a neutral name from the served type. */
const isHidden = (code: number) => code < 0x20 || (code >= 0x7f && code <= 0x9f) || code === 0xad || code === 0x61c
  || code === 0x180e || (code >= 0x200b && code <= 0x200f) || (code >= 0x202a && code <= 0x202e)
  || (code >= 0x2060 && code <= 0x206f) || code === 0xfeff || (code >= 0xfff9 && code <= 0xfffb);
const EXTENSION: Record<string, string> = { 'image/png': 'png', 'image/jpeg': 'jpg', 'application/pdf': 'pdf', 'text/plain': 'txt' };
function visibleName(name: string) { return Array.from(name, c => isHidden(c.codePointAt(0) ?? 0) ? '\ufffd' : c).join(''); }

function useScope() {
  const user = useAuthStore(state => state.user);
  const tenant = useAuthStore(state => state.tenantId);
  return ['field-collection', tenant, user?.id] as const;
}

function RequestError({ error, retry }: { error: unknown; retry: () => void }) {
  return <div role="alert" className={s.error}>
    <p>{collectionError(error)}</p>
    <Button variant="secondary" onClick={retry}>Try again</Button>
  </div>;
}

function AssignmentList() {
  const scope = useScope();
  const navigate = useNavigate();
  const query = useInfiniteQuery({
    queryKey: [...scope, 'work'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => collectionApi.list(pageParam),
    getNextPageParam: last => last.has_more ? last.data.at(-1)?.id : undefined,
    staleTime: 0, retry: false,
  });
  const columns: Column<CollectionWork>[] = [
    { key: 'target_code', header: 'Assigned asset', mobile: 'title' },
    { key: 'design_name', header: 'Design' },
    { key: 'form_version', header: 'Form version' },
    { key: 'transfer_active', header: 'Collection', render: (_, row) => row.active && row.transfer_active ? 'Active' : 'Paused' },
    { key: 'available_actions', header: 'Assignment', render: (_, row) => row.available_actions.includes('review') ? 'Separate reviewer' : 'Collector' },
  ];
  return <Page>
    <PageHeader title="Field collection" lede="Your assigned assets and the evidence received from the field."
      primary={<Button variant="secondary" disabled={query.isFetching} onClick={() => void query.refetch()}>Refresh assignments</Button>} />
    {query.isError ? <RequestError error={query.error} retry={() => void query.refetch()} /> : <>
      <DataTable caption="Assigned collection work" columns={columns} data={query.data?.pages.flatMap(page => page.data) ?? []}
        rowKey={row => row.id} rowLabel={row => `${row.target_code}, ${row.design_name}`} isLoading={query.isPending}
        emptyTitle="No collection assignments" emptyMessage="Work appears here when you are assigned to capture or separately review its evidence."
        onRowClick={row => navigate(`/field-collection/${row.id}`)} />
      {query.hasNextPage && <Button variant="secondary" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Load more assignments</Button>}
    </>}
  </Page>;
}

const readiness: Record<string, string> = {
  RECEIVED: 'Ready to forward', PENDING_MEDIA: 'Waiting for attachments',
  REVIEW_REQUIRED: 'Evidence needs attention', CONFLICT: 'Conflicting evidence',
};

function evidenceLabel(receipt: CollectionReceipt): string {
  return receipt.status === 'RECEIVED' && receipt.submission_id ? 'Evidence retained' : readiness[receipt.status] ?? receipt.status;
}

function position(value: { coordinates: number[] } | null): string {
  if (!value || value.coordinates.length < 2 || !value.coordinates.slice(0, 2).every(Number.isFinite)) return 'Not available';
  return `${value.coordinates[1].toFixed(6)}, ${value.coordinates[0].toFixed(6)} (latitude, longitude)`;
}

function Attachment({ workId, receiptId, media }: { workId: string; receiptId: string; media: ReceiptMedia }) {
  const [url, setUrl] = useState<string | null>(null);
  const [image, setImage] = useState(false);
  const [kind, setKind] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const live = useRef(true);
  const objectUrl = useRef<string | null>(null);
  useEffect(() => {
    live.current = true;
    return () => { live.current = false; if (objectUrl.current) URL.revokeObjectURL(objectUrl.current); };
  }, []);
  async function load() {
    setBusy(true); setError(null);
    try {
      const blob = await collectionApi.media(workId, receiptId, media);
      const next = URL.createObjectURL(blob);
      if (!live.current) { URL.revokeObjectURL(next); return; }
      objectUrl.current = next;
      setImage(blob.type === 'image/png' || blob.type === 'image/jpeg');
      setKind(blob.type);
      setUrl(next);
    } catch (failure) { if (live.current) setError(failure); }
    finally { if (live.current) setBusy(false); }
  }
  const shown = visibleName(media.name);
  return <div className={s.attachment}>
    <p className={s.fileName}><bdi>{shown}</bdi> <span className={s.muted}>({Math.ceil(media.bytes / 1024)} KB)</span></p>
    {error != null && <p role="alert">{collectionError(error)}</p>}
    {!url ? <Button variant="secondary" loading={busy} onClick={() => void load()}>View attachment {shown}</Button> : <>
      {image && <img src={url} alt={`Retained field attachment ${shown}`} className={s.photo} />}
      <a href={url} download={`field-evidence.${EXTENSION[kind] ?? 'bin'}`}>Download {shown}</a>
    </>}
  </div>;
}

function EvidenceDialog({ work, receiptId, close, changed }: {
  work: CollectionWork; receiptId: string; close: () => void; changed: (message: string) => Promise<void>;
}) {
  const scope = useScope();
  const preview = useQuery({ queryKey: [...scope, work.id, 'receipt', receiptId],
    queryFn: () => collectionApi.receipt(work.id, receiptId), staleTime: 0, retry: false });
  const [decision, setDecision] = useState('');
  const [note, setNote] = useState('');
  const review = useMutation({
    mutationFn: (choice: 'ACCEPT' | 'REJECT') => collectionApi.review(work.id, receiptId, choice, note),
    onSuccess: async (_, choice) => { await changed(choice === 'ACCEPT' ? 'Field position accepted.' : 'Field position rejected.'); close(); },
  });
  const data = preview.data;
  const canReview = work.available_actions.includes('review') && data?.review_status === 'SUBMITTED';
  return <Modal open onClose={() => { if (!review.isPending) close(); }} title={`Field evidence for ${work.target_code}`} size="lg" closeOnBackdrop={!review.isPending}>
    <div className={s.evidence}>
    {preview.isError ? <RequestError error={preview.error} retry={() => void preview.refetch()} /> : preview.isPending ?
      <p role="status">Loading retained evidence…</p> : data && <>
        <dl className={s.facts}>
          <div><dt>Submission</dt><dd className={s.reference}>{data.instance_id}</dd></div>
          <div><dt>Evidence</dt><dd>{evidenceLabel(data)}</dd></div>
          <div><dt>Current position</dt><dd>{position(data.current_position)}</dd></div>
          <div><dt>Reported position</dt><dd>{position(data.reported_position)}</dd></div>
        </dl>
        {data.previous_assignment && <p role="note">Filled under a previous assignment (<span className={s.reference}>{data.previous_assignment}</span>) before the collector&apos;s setup code was replaced. Check that it describes this box.</p>}
        {!data.reported_position && <p>Forward ready evidence to prepare the field position for review.</p>}
        <h3>Attachments</h3>
        <p>{data.media.length} of {data.expected_media.length} expected attachments retained.</p>
        {data.media.map(media => <Attachment key={`${media.observation_id}:${media.content_sha256}`} workId={work.id} receiptId={receiptId} media={media} />)}
        {canReview && <form className={s.review} onSubmit={event => {
          event.preventDefault();
          if ((decision === 'ACCEPT' && data.status === 'RECEIVED') || decision === 'REJECT') review.mutate(decision);
        }}>
          <h3>Review field position</h3>
          <p>Confirm whether this evidence should update the assigned asset.</p>
          <Select label="Review decision" value={decision} onChange={setDecision} disabled={review.isPending} placeholder="Choose a decision"
            options={[{ value: 'ACCEPT', label: 'Accept field position', disabled: data.status !== 'RECEIVED' }, { value: 'REJECT', label: 'Reject field position' }]} />
          <Textarea label="Review note" value={note} onChange={setNote} maxLength={2000} disabled={review.isPending} />
          {review.isError && <p role="alert">{collectionError(review.error)} Refresh the evidence before retrying.</p>}
          <Button type="submit" variant={decision === 'REJECT' ? 'danger' : 'primary'} loading={review.isPending}
            disabled={!decision || (decision === 'ACCEPT' && data.status !== 'RECEIVED')}>Confirm review</Button>
        </form>}
        <Button variant="secondary" disabled={preview.isFetching || review.isPending} onClick={() => void preview.refetch()}>Refresh evidence</Button>
      </>}
    </div>
  </Modal>;
}

function WorkDetail({ id }: { id: string }) {
  const scope = useScope();
  const client = useQueryClient();
  const work = useQuery({ queryKey: [...scope, id, 'work'], queryFn: () => collectionApi.work(id), staleTime: 0, retry: false });
  const receipts = useInfiniteQuery({ queryKey: [...scope, id, 'receipts'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => collectionApi.receipts(id, pageParam),
    getNextPageParam: last => last.has_more ? last.data.at(-1)?.id : undefined, staleTime: 0, retry: false,
    enabled: work.isSuccess });
  const [instance, setInstance] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  async function changed(value: string) {
    setMessage(value);
    await client.invalidateQueries({ queryKey: scope });
  }
  const capture = useMutation({ mutationFn: () => collectionApi.capture(id, instance.trim()),
    onSuccess: async () => { setInstance(''); await changed('Submission retrieved. Check its evidence readiness before forwarding.'); } });
  const forward = useMutation({ mutationFn: (receipt: string) => collectionApi.forward(id, receipt),
    onSuccess: async () => { await changed('Evidence forwarded for separate review.'); } });
  const data = work.data;
  const busy = capture.isPending || forward.isPending;
  const columns: Column<CollectionReceipt>[] = [
    { key: 'instance_id', header: 'Submission', mobile: 'title', render: value => <span className={s.reference}>{String(value)}</span> },
    { key: 'status', header: 'Evidence', render: (_, row) => evidenceLabel(row) },
    { key: 'review_status', header: 'Separate review', render: value => value === 'SUBMITTED' ? 'Awaiting separate review' : value ? String(value).toLowerCase() : 'Not forwarded' },
    { key: 'id', header: 'Actions', render: (_, row) => <div className={s.actions}>
      <Button variant="secondary" disabled={busy} onClick={() => setSelected(row.id)}>View evidence</Button>
      {data?.available_actions.includes('forward') && row.status === 'RECEIVED' && !row.submission_id &&
        <Button variant="primary" loading={forward.isPending && forward.variables === row.id} disabled={busy}
          onClick={() => { setMessage(''); forward.mutate(row.id); }}>Forward for review</Button>}
    </div> },
  ];
  const failure = work.isError ? work.error : receipts.isError ? receipts.error : null;
  return <Page>
    <PageHeader title={failure ? 'Assigned collection work' : data ? `Field collection: ${data.target_code}` : 'Assigned collection work'}
      lede={failure ? undefined : data?.design_name}
      primary={<Button variant="secondary" disabled={work.isFetching || receipts.isFetching || busy} onClick={() => void client.invalidateQueries({ queryKey: scope })}>Refresh work</Button>} />
    <Link to="/field-collection">Back to assignments</Link>
    {failure ? <RequestError error={failure} retry={() => void client.invalidateQueries({ queryKey: scope })} /> : work.isPending ?
      <p role="status">Loading assigned work…</p> : data && <>
        <dl className={s.facts}>
          <div><dt>Form</dt><dd className={s.reference}>{data.form_id}</dd></div>
          <div><dt>Version</dt><dd>{data.form_version}</dd></div>
          <div><dt>Collection</dt><dd>{data.active && data.transfer_active ? 'Active' : 'Paused'}</dd></div>
        </dl>
        {data.assigned_user_id === scope[2] && <Link to={`/field-collection/${encodeURIComponent(id)}/discovery`}>Find field submissions</Link>}
        {message && <p role="status" className={s.success}>{message}</p>}
        {data.available_actions.includes('capture') && <CollectionBriefPanel workId={id} />}
        {data.available_actions.includes('capture') && <form className={s.capture} onSubmit={event => { event.preventDefault(); setMessage(''); capture.mutate(); }}>
          <h2>Retrieve a field submission</h2>
          <Input label="Source submission ID" value={instance} onChange={setInstance} required disabled={busy} maxLength={128}
            hint="Copy the submission instance ID from your collection server. Attachments must finish uploading before evidence can be forwarded." />
          <Button type="submit" variant="primary" loading={capture.isPending} disabled={busy || !instance.trim()}>Retrieve submission</Button>
        </form>}
        {(!data.active || !data.transfer_active) && <p>Collection is paused. Assigned staff can still view retained evidence.</p>}
        {!data.intake_configured && data.available_actions.includes('forward') && <p>Ask the assignment coordinator to finish collection setup before retrieving new submissions. Existing evidence remains available.</p>}
        {capture.isError && <p role="alert" className={s.error}>{collectionError(capture.error)} Refresh to check the current receipt before retrying.</p>}
        {forward.isError && <p role="alert" className={s.error}>{collectionError(forward.error)} Refresh to check whether forwarding completed before retrying.</p>}
        <h2>Received evidence</h2>
        <DataTable caption="Received field evidence" columns={columns} data={receipts.data?.pages.flatMap(page => page.data) ?? []}
          rowKey={row => row.id} isLoading={receipts.isPending} emptyTitle="No received evidence"
          emptyMessage="Retrieved submissions appear here before they are forwarded for a separate review." />
        {receipts.hasNextPage && <Button variant="secondary" loading={receipts.isFetchingNextPage} onClick={() => void receipts.fetchNextPage()}>Load more receipts</Button>}
        {selected && <EvidenceDialog key={selected} work={data} receiptId={selected} close={() => setSelected(null)} changed={changed} />}
      </>}
  </Page>;
}

export default function CollectionWorkspacePage() {
  const { workId } = useParams<{ workId: string }>();
  const scope = useScope();
  return workId ? <WorkDetail key={`${scope.join(':')}:${workId}`} id={workId} /> : <AssignmentList />;
}
