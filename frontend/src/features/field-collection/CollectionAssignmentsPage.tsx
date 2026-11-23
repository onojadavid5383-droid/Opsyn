import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, RefreshCw } from 'lucide-react';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Input, Modal, Select, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionError } from './collection.api';
import { collectionAssignmentsApi as api, type AssignmentChoicePage, type AssignmentCollector, type CollectionAssignmentRecord, type FormAccessAction, type FormAccessOutcome,
  type FormAccessRecord, type IssueCollectionAssignment } from './collection.assignments.api';
import s from './CollectionWorkspace.module.css';

function useScope() {
  const tenant = useAuthStore(state => state.tenantId);
  const user = useAuthStore(state => state.user);
  return ['collection-assignments', tenant, user?.id] as const;
}

function Failure({ error, retry }: { error: unknown; retry: () => void }) {
  return <div role="alert" className={s.error}><p>{collectionError(error)}</p>
    <Button variant="secondary" onClick={retry}>Refresh access</Button></div>;
}

type ChoicePage<T, C> = Omit<AssignmentChoicePage<T>, 'next_cursor'> & { next_cursor: C | null };

function useChoices<T, C = string>(key: readonly unknown[], fetch: (cursor?: C) => Promise<ChoicePage<T, C>>, enabled = true) {
  return useInfiniteQuery({ queryKey: key, initialPageParam: undefined as C | undefined,
    // The infinite-query context types pageParam as unknown; it is always initialPageParam or getNextPageParam's C.
    queryFn: ({ pageParam }) => fetch(pageParam as C | undefined), enabled, retry: false, staleTime: 0,
    getNextPageParam: (last: ChoicePage<T, C>) => last.has_more ? last.next_cursor ?? undefined : undefined });
}

/** Authority loss clears the form; other failures (source unavailable, profile drift) stay inline. */
function isDenied(error: unknown) {
  return Boolean(error && typeof error === 'object' && 'status' in error && [401, 403, 404].includes(Number(error.status)));
}

function status(row: CollectionAssignmentRecord) {
  if (row.package_status !== 'IN_PROGRESS') return `Package ${row.package_status.toLowerCase().replaceAll('_', ' ')}`;
  if (row.target_changed) return 'Target updated since issuance';
  return row.active && row.transfer_active ? 'Active' : 'Collection paused';
}

function AssignmentList() {
  const scope = useScope();
  const navigate = useNavigate();
  const query = useChoices([...scope, 'issued'], api.issued);
  const columns: Column<CollectionAssignmentRecord>[] = [
    { key: 'target_code', header: 'Assigned asset', mobile: 'title' },
    { key: 'design_name', header: 'Design' },
    { key: 'collector_name', header: 'Collector' },
    { key: 'reviewer_name', header: 'Separate reviewer' },
    { key: 'package_status', header: 'Status', render: (_, row) => status(row) },
  ];
  return <Page><PageHeader title="Collection assignments" lede="Assign released assets to collectors and reviewers."
    secondary={query.isError ? [] : [{ id: 'refresh', label: 'Refresh assignments', icon: <RefreshCw size={16} aria-hidden="true" />,
      disabled: query.isFetching, onSelect: () => void query.refetch() }]}
    primary={query.isSuccess ? <Button variant="primary" leftIcon={<Plus size={16} aria-hidden="true" />}
      onClick={() => navigate('/field-collection/assignments/new')}>Create collection assignment</Button> : undefined} />
    {query.isError ? <Failure error={query.error} retry={() => void query.refetch()} /> : <>
      <DataTable caption="Issued collection assignments" columns={columns} data={query.data?.pages.flatMap(page => page.data) ?? []}
        rowKey={row => row.id} rowLabel={row => `${row.target_code}, ${row.design_name}`} isLoading={query.isPending}
        emptyTitle="No issued collection assignments" emptyMessage="Assignments for projects you coordinate appear here after issuance."
        onRowClick={row => navigate(`/field-collection/assignments/${row.id}`)} />
      {query.hasNextPage && <div className={s.actions}><Button variant="secondary" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Load more assignments</Button></div>}
    </>}</Page>;
}

const OUTCOME: Record<FormAccessOutcome, string> = {
  PENDING: 'Not yet applied', CONFIRMED: 'Confirmed on ODK Central', ALREADY: 'Already in place on ODK Central',
  UNCERTAIN: 'Not confirmed — reconcile with ODK Central', REFUSED: 'Refused by ODK Central',
};
const ACTION: Record<FormAccessAction, string> = { GRANT: 'Grant form access', REVOKE: 'Revoke form access' };

/** IF-4B.26: explicit, audited form access for the assigned App User. Intent first, then apply. */
function FormAccessPanel({ id, formId, version }: { id: string; formId: string; version: string }) {
  const scope = useScope();
  const client = useQueryClient();
  const history = useQuery({ queryKey: [...scope, 'issued', id, 'access'], queryFn: () => api.accessHistory(id), retry: false, staleTime: 0 });
  const [attempt, setAttempt] = useState<{ idempotency_key: string; action: FormAccessAction } | null>(null);
  const [result, setResult] = useState<FormAccessRecord | null>(null);
  const [open, setOpen] = useState(false);
  const change = useMutation({
    mutationFn: async (body: { idempotency_key: string; action: FormAccessAction }) => {
      const intent = await api.requestAccess(id, body);
      return api.applyAccess(id, intent.id);
    },
    onSuccess: async data => {
      setResult(data); setAttempt(null); setOpen(false);
      await client.invalidateQueries({ queryKey: [...scope, 'issued', id, 'access'] });
    },
  });
  const reconcile = useMutation({
    mutationFn: (access: string) => api.applyAccess(id, access),
    onSuccess: async data => { setResult(data); await client.invalidateQueries({ queryKey: [...scope, 'issued', id, 'access'] }); },
  });
  if (history.isError && isDenied(history.error)) return null;
  const busy = change.isPending || reconcile.isPending;
  function close() {
    if (busy) return;
    setOpen(false);
    if (change.isIdle) setAttempt(null);  // after a failure the attempt stays frozen for an exact retry
  }
  const rows = history.data ?? [];
  return <section aria-labelledby={`access-${id}`} className={s.evidence}>
    <h2 id={`access-${id}`}>Collector form access</h2>
    <p>Access applies only to this form ({formId}, version {version}) for the assigned ODK App User. Each change is confirmed and recorded.</p>
    {history.isError && <p role="alert" className={s.error}>{collectionError(history.error)}</p>}
    <div>
      {attempt ? <Button variant="secondary" disabled={busy} onClick={() => setOpen(true)}>Resume same request</Button>
        : (['GRANT', 'REVOKE'] as const).map(action => <Button key={action} variant={action === 'GRANT' ? 'primary' : 'secondary'}
          disabled={busy} onClick={() => { setResult(null); change.reset(); setAttempt({ idempotency_key: crypto.randomUUID(), action }); setOpen(true); }}>
          {ACTION[action]}</Button>)}
    </div>
    {result && <p role="status">{ACTION[result.action]}: {OUTCOME[result.outcome]}.{result.reason ? ` ${result.reason}` : ''}</p>}
    {result?.outcome === 'UNCERTAIN' && <Button variant="secondary" loading={reconcile.isPending} onClick={() => reconcile.mutate(result.id)}>Reconcile with ODK Central</Button>}
    {reconcile.isError && <p role="alert" className={s.error}>{collectionError(reconcile.error)}</p>}
    {rows.length > 0 && <dl className={s.facts}>{rows.map(row => <div key={row.id}>
      <dt>{ACTION[row.action]} · {new Date(row.created_at).toLocaleString()}</dt><dd>{OUTCOME[row.outcome]}</dd></div>)}</dl>}
    <Modal open={open && Boolean(attempt)} onClose={close} title={attempt ? `${ACTION[attempt.action]}?` : ''} closeOnBackdrop={!busy}>
      {attempt && <div className={s.evidence}>
        <p>{attempt.action === 'GRANT'
          ? `The assigned ODK App User will be able to submit form ${formId} version ${version}. No other form or account changes.`
          : `The assigned ODK App User will no longer be able to submit form ${formId}. Access shared with another active assignment is kept.`}</p>
        {change.isError && <p role="alert" className={s.error}>{collectionError(change.error)} Retry this same request; it will not be applied twice.</p>}
        <Button loading={change.isPending} disabled={change.isPending} onClick={() => change.mutate(attempt)}>
          {change.isError ? 'Retry same request' : `Confirm: ${ACTION[attempt.action].toLowerCase()}`}</Button>
        <Button variant="secondary" disabled={change.isPending} onClick={close}>{change.isError ? 'Not now' : 'Cancel'}</Button>
      </div>}
    </Modal>
  </section>;
}

function AssignmentDetail({ id }: { id: string }) {
  const scope = useScope();
  const query = useQuery({ queryKey: [...scope, 'issued', id], queryFn: () => api.assignment(id), retry: false, staleTime: 0 });
  const row = query.isError ? undefined : query.data;
  return <Page><PageHeader title={row ? `Collection assignment: ${row.target_code}` : 'Collection assignment'}
    lede={row?.design_name} primary={<Button variant="secondary" disabled={query.isFetching} onClick={() => void query.refetch()}>Refresh assignment</Button>} />
    <Link to="/field-collection/assignments">Back to collection assignments</Link>
    {query.isError ? <Failure error={query.error} retry={() => void query.refetch()} /> : query.isPending ?
      <p role="status">Loading retained assignment…</p> : row && <>
        <p role="status">Assignment issued. {status(row)}.</p>
        <dl className={s.facts}>
          <div><dt>Collector</dt><dd>{row.collector_name}</dd></div>
          <div><dt>Separate reviewer</dt><dd>{row.reviewer_name}</dd></div>
          <div><dt>Construction package</dt><dd>{row.package_number}</dd></div>
          <div><dt>Form version</dt><dd>{row.form_version}</dd></div>
          <div><dt>Form ID</dt><dd className={s.reference}>{row.form_id}</dd></div>
          <div><dt>Assignment reference</dt><dd className={s.reference}>{row.id}</dd></div>
        </dl>
        <p>The collector obtains collection instructions from their assigned work. Evidence requires its separately assigned reviewer.</p>
        <FormAccessPanel id={row.id} formId={row.form_id} version={row.form_version} />
        {row.can_open_work && <Link to={`/field-collection/${row.id}`}>Open your assigned work</Link>}
        <p><Link to="/field-collection/assignments/new">Create another assignment</Link></p>
      </>}
  </Page>;
}

function NewAssignment() {
  const scope = useScope();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [design, setDesign] = useState('');
  const [connection, setConnection] = useState('');
  const [target, setTarget] = useState('');
  const [formId, setForm] = useState('');
  const [collector, setCollector] = useState('');
  const [reviewer, setReviewer] = useState('');
  const [actor, setActor] = useState('');
  const [accuracy, setAccuracy] = useState('10');
  const [position, setPosition] = useState('');
  const [code, setCode] = useState('');
  const [reference, setReference] = useState('');
  const [attempt, setAttempt] = useState<IssueCollectionAssignment | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [snapshot, setSnapshot] = useState<Record<string, string>>({});
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const designs = useChoices([...scope, 'designs'], api.designs);
  const connections = useChoices([...scope, design, 'connections'], cursor => api.connections(design, cursor), Boolean(design));
  const targets = useChoices([...scope, design, 'targets'], cursor => api.targets(design, cursor), Boolean(design));
  const staff = useChoices([...scope, design, 'staff'], cursor => api.staff(design, cursor), Boolean(design));
  const forms = useChoices([...scope, design, connection, 'forms'], cursor => api.forms(design, connection, cursor), Boolean(design && connection));
  const collectors = useChoices<AssignmentCollector, number>([...scope, design, connection, 'collectors'],
    cursor => api.collectors(design, connection, cursor), Boolean(design && connection));
  const designRows = designs.data?.pages.flatMap(page => page.data) ?? [];
  const connectionRows = connections.data?.pages.flatMap(page => page.data) ?? [];
  const targetRows = targets.data?.pages.flatMap(page => page.data) ?? [];
  const staffRows = staff.data?.pages.flatMap(page => page.data) ?? [];
  const formRows = forms.data?.pages.flatMap(page => page.data) ?? [];
  const collectorRows = collectors.data?.pages.flatMap(page => page.data) ?? [];
  const chosenCollector = collectorRows.find(row => String(row.id) === actor);
  const form = formRows.find(row => row.id === formId);
  const issue = useMutation({ mutationFn: (body: IssueCollectionAssignment) => api.issue(body),
    onSuccess: async data => {
      await client.invalidateQueries({ queryKey: scope });
      if (live.current) navigate(`/field-collection/assignments/${data.id}`);
    } });
  const queryFailure = [designs, connections, targets, staff, forms].find(query => query.isError)?.error
    ?? (collectors.isError && isDenied(collectors.error) ? collectors.error : undefined);
  const directoryFailure = collectors.isError && !isDenied(collectors.error) ? collectors.error : null;
  const denied = isDenied(issue.error) ? issue.error : null;
  const failure = denied ?? queryFailure;
  const frozen = Boolean(attempt);
  const valid = Boolean(design && connection && target && form && collector && reviewer && collector !== reviewer &&
    position && code && reference && code !== reference && chosenCollector?.active && !directoryFailure &&
    Number.isFinite(Number(accuracy)) && Number(accuracy) > 0 && connectionRows.find(row => row.id === connection)?.transfer_active && form.transfer_active);

  function chooseDesign(id: string) {
    setDesign(id); setConnection(''); setTarget(''); setForm(''); setCollector(''); setReviewer(''); setActor('');
  }
  function chooseForm(id: string) {
    setForm(id);
    const fields = formRows.find(row => row.id === id)?.fields ?? [];
    setPosition(fields.some(field => field.key === 'position' && field.type === 'coordinates') ? 'position' : '');
    setCode(fields.some(field => field.key === 'box_id' && field.type !== 'coordinates') ? 'box_id' : '');
    setReference(fields.some(field => field.key === 'work_item_ref' && field.type !== 'coordinates' && field.required) ? 'work_item_ref' : '');
  }
  function review() {
    if (!attempt && valid) {
      setAttempt({ idempotency_key: crypto.randomUUID(), design_id: design, connection_id: connection,
        target_id: target, schema_version_id: formId, assigned_user_id: collector, reviewer_user_id: reviewer,
        central_actor_id: Number(actor), max_accuracy_m: Number(accuracy), position_field: position, code_field: code, reference_field: reference });
      setSnapshot({ Design: designRows.find(row => row.id === design)?.name ?? '',
        Asset: targetRows.find(row => row.id === target)?.asset_code ?? '',
        Collector: staffRows.find(row => row.id === collector)?.username ?? '',
        Reviewer: staffRows.find(row => row.id === reviewer)?.username ?? '', Form: form?.title ?? '', Version: form?.form_version ?? '',
        Connection: connectionRows.find(row => row.id === connection)?.label ?? '', Package: targetRows.find(row => row.id === target)?.package_number ?? '',
        'Central collector': chosenCollector ? `${chosenCollector.display_name} (#${chosenCollector.id})` : '', 'Position accuracy': `${accuracy} m`, 'Position field': position, 'Asset code field': code, 'Reference field': reference });
    }
    setConfirm(true);
  }
  function close() {
    if (issue.isPending) return;
    if (issue.isIdle) setAttempt(null);
    setConfirm(false);
  }
  const fields = form?.fields ?? [];
  return <Page><PageHeader title="Create collection assignment" lede="Assign one collector and a different reviewer to a released asset." />
    <Link to="/field-collection/assignments">Check issued assignments</Link>
    {failure ? <Failure error={failure} retry={() => void client.invalidateQueries({ queryKey: scope })} /> : <>
      <form className={s.capture} onSubmit={event => { event.preventDefault(); if (valid || attempt) review(); }}>
        <Select label="Design" value={design} onChange={chooseDesign} disabled={frozen || designs.isPending} required
          placeholder="Choose a project design" options={designRows.map(row => ({ value: row.id, label: row.name }))} />
        {designs.hasNextPage && <Button type="button" variant="secondary" loading={designs.isFetchingNextPage} onClick={() => void designs.fetchNextPage()}>Load more designs</Button>}
        {design && <>
          <Select label="Collection connection" value={connection} onChange={id => { setConnection(id); setForm(''); setActor(''); }} disabled={frozen || connections.isPending} required
            placeholder="Choose an approved connection" options={connectionRows.map(row => ({ value: row.id, label: row.label, disabled: !row.transfer_active }))} />
          {connections.hasNextPage && <Button type="button" variant="secondary" loading={connections.isFetchingNextPage} onClick={() => void connections.fetchNextPage()}>Load more connections</Button>}
          <Select label="Released asset" value={target} onChange={setTarget} disabled={frozen || targets.isPending} required placeholder="Choose a released asset"
            options={targetRows.map(row => ({ value: row.id, label: `${row.asset_code} — ${row.package_number}` }))} />
          {targets.hasNextPage && <Button type="button" variant="secondary" loading={targets.isFetchingNextPage} onClick={() => void targets.fetchNextPage()}>Load more assets</Button>}
          <Select label="Collector" value={collector} onChange={id => { setCollector(id); setActor(''); if (id === reviewer) setReviewer(''); }} disabled={frozen || staff.isPending} required
            placeholder="Choose a capable collector" options={staffRows.filter(row => row.can_capture).map(row => ({ value: row.id, label: row.username }))} />
          <Select label="Separate reviewer" value={reviewer} onChange={setReviewer} disabled={frozen || staff.isPending} required
            placeholder="Choose a different reviewer" options={staffRows.filter(row => row.can_review && row.id !== collector).map(row => ({ value: row.id, label: row.username }))} />
          {staff.hasNextPage && <Button type="button" variant="secondary" loading={staff.isFetchingNextPage} onClick={() => void staff.fetchNextPage()}>Load more staff</Button>}
        </>}
        {connection && <>
          <Select label="Published form" value={formId} onChange={chooseForm} disabled={frozen || forms.isPending} required placeholder="Choose the registered form version"
            options={formRows.map(row => ({ value: row.id, label: `${row.title} — version ${row.form_version}`, disabled: !row.transfer_active }))} />
          {forms.hasNextPage && <Button type="button" variant="secondary" loading={forms.isFetchingNextPage} onClick={() => void forms.fetchNextPage()}>Load more forms</Button>}
          <Select label="Central collector" value={actor} onChange={setActor} disabled={frozen || collectors.isPending || Boolean(directoryFailure)} required
            placeholder="Choose the collector's ODK App User" hint="Names come from ODK Central and are not linked to staff accounts. Choose the App User this collector signs in with."
            options={collectorRows.map(row => ({ value: String(row.id), label: `${row.display_name} (#${row.id})${row.active ? '' : ' — inactive'}`, disabled: !row.active }))} />
          {collectors.hasNextPage && !directoryFailure && <Button type="button" variant="secondary" loading={collectors.isFetchingNextPage} onClick={() => void collectors.fetchNextPage()}>Load more collectors</Button>}
          {directoryFailure && <div role="alert" className={s.error}><p>{collectionError(directoryFailure)} The collector directory could not be read; no assignment can be reviewed until it loads.</p>
            <Button type="button" variant="secondary" disabled={frozen} onClick={() => { setActor(''); void collectors.refetch(); }}>Retry collector directory</Button></div>}
        </>}
        {form && <>
          <Select label="Position field" value={position} onChange={setPosition} disabled={frozen} required options={fields.filter(field => field.type === 'coordinates').map(field => ({ value: field.key, label: field.label }))} />
          <Select label="Asset code field" value={code} onChange={setCode} disabled={frozen} required options={fields.filter(field => field.type !== 'coordinates' && field.key !== reference).map(field => ({ value: field.key, label: field.label }))} />
          <Select label="Assignment reference field" value={reference} onChange={setReference} disabled={frozen} required options={fields.filter(field => field.type !== 'coordinates' && field.required && field.key !== code).map(field => ({ value: field.key, label: field.label }))} />
          <Input label="Maximum position accuracy" value={accuracy} onChange={setAccuracy} disabled={frozen} required unit="m" inputMode="decimal" />
        </>}
        {attempt && <p>Keep this request for retry if its response is uncertain. Check issued assignments before starting another.</p>}
        <Button type="submit" variant="primary" disabled={!valid && !attempt}>{attempt ? 'Resume same assignment' : 'Review assignment'}</Button>
      </form>
      <Modal open={confirm} onClose={close} title="Issue this collection assignment?" closeOnBackdrop={!issue.isPending}>
        <div className={s.evidence}>
          <dl className={s.facts}>{Object.entries(snapshot).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <p>This assigns collection work. Field evidence still requires its separately assigned reviewer.</p>
          {issue.isError && <p role="alert" className={s.error}>{collectionError(issue.error)} Retry this same request or check issued assignments.</p>}
          <div className={s.actions}>
            <Button variant="primary" loading={issue.isPending} disabled={!attempt || issue.isPending} onClick={() => { if (attempt) issue.mutate(attempt); }}>
              {issue.isError ? 'Retry same assignment' : 'Issue collection assignment'}
            </Button>
            <Button variant="secondary" disabled={issue.isPending} onClick={close}>Back to assignment</Button>
          </div>
        </div>
      </Modal>
    </>}
  </Page>;
}

export default function CollectionAssignmentsPage() {
  const { assignmentId } = useParams<{ assignmentId: string }>();
  const location = useLocation();
  const scope = useScope();
  if (assignmentId) return <AssignmentDetail key={`${scope.join(':')}:${assignmentId}`} id={assignmentId} />;
  return location.pathname.endsWith('/new') ? <NewAssignment key={scope.join(':')} /> : <AssignmentList key={scope.join(':')} />;
}
