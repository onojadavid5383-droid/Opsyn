import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Modal, Select, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionError } from './collection.api';
import { collectionAssignmentsApi as choices } from './collection.assignments.api';
import { onboardingApi as api, type CollectorIdentity, type CredentialAction, type IdentityState,
  type ReplaceResult } from './collection.onboarding.api';
import { SetupCodeView } from './SetupCodeView';
import s from './CollectionWorkspace.module.css';

const STATE: Record<IdentityState, string> = {
  PROVISIONING: 'Being created on ODK Central', ACTIVE: 'Active', REVOKING: 'Being revoked on ODK Central',
  REVOKED: 'Revoked', FAILED: 'Not created (refused by ODK Central)',
};
const OUTCOME: Record<string, string> = {
  RECORDED: 'Recorded', CONFIRMED: 'Confirmed on ODK Central', ALREADY: 'Already in place on ODK Central',
  UNCERTAIN: 'Not confirmed — reconcile with ODK Central', REFUSED: 'Refused',
};
const EVENT: Record<CredentialAction, string> = {
  PROVISION_REQUESTED: 'App User requested', PROVISION: 'App User created', SHOW_QR: 'Setup code shown by a coordinator',
  SELF_SHOW_QR: 'Setup code shown to the collector', SELF_SAVE_QR: 'Setup code image saved by the collector',
  REVOKE_REQUESTED: 'Revoke requested', REVOKE: 'Access revoked', REPLACE_REQUESTED: 'Replacement requested',
};

function useScope() {
  const tenant = useAuthStore(state => state.tenantId);
  const user = useAuthStore(state => state.user);
  return ['collector-setup', tenant, user?.id] as const;
}

function useCursor<T>(key: readonly unknown[], fetch: (cursor?: string) => Promise<{ data: T[]; has_more: boolean; next_cursor: string | null }>, enabled = true) {
  return useInfiniteQuery({ queryKey: key, initialPageParam: undefined as string | undefined, enabled, retry: false, staleTime: 0,
    queryFn: ({ pageParam }) => fetch(pageParam as string | undefined),
    getNextPageParam: last => last.has_more ? last.next_cursor ?? undefined : undefined });
}

type Pending = { kind: 'create'; key: string; user: string; name: string }
  | { kind: 'revoke' | 'replace'; key: string; identity: CollectorIdentity };

function History({ identity }: { identity: CollectorIdentity }) {
  const scope = useScope();
  const events = useQuery({ queryKey: [...scope, 'events', identity.id], queryFn: () => api.events(identity.id), retry: false, staleTime: 0 });
  if (events.isError) return <p role="alert" className={s.error}>{collectionError(events.error)}</p>;
  return <dl className={s.facts}>{(events.data ?? []).map(row => <div key={row.id}>
    <dt>{EVENT[row.action]} · {new Date(row.created_at).toLocaleString()}</dt><dd>{OUTCOME[row.outcome]}</dd></div>)}</dl>;
}

export default function CollectorSetupPage() {
  const scope = useScope();
  const client = useQueryClient();
  const [design, setDesign] = useState('');
  const [connection, setConnection] = useState('');
  const [collector, setCollector] = useState('');
  const [pending, setPending] = useState<Pending | null>(null);
  const [open, setOpen] = useState(false);
  const [showing, setShowing] = useState<CollectorIdentity | null>(null);
  const [history, setHistory] = useState<CollectorIdentity | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reissue, setReissue] = useState<string[]>([]);
  const designs = useCursor([...scope, 'designs'], choices.designs);
  const connections = useCursor([...scope, design, 'connections'], cursor => choices.connections(design, cursor), Boolean(design));
  const staff = useCursor([...scope, design, 'staff'], cursor => choices.staff(design, cursor), Boolean(design));
  const identities = useCursor([...scope, design, connection, 'identities'], cursor => api.list(design, connection, cursor), Boolean(design && connection));
  const rows = identities.data?.pages.flatMap(page => page.data) ?? [];
  const current = new Set(rows.filter(row => row.state === 'PROVISIONING' || row.state === 'ACTIVE').map(row => row.user_id));
  const staffRows = (staff.data?.pages.flatMap(page => page.data) ?? []).filter(row => row.can_capture);
  const refresh = () => client.invalidateQueries({ queryKey: [...scope, design, connection, 'identities'] });

  function report(row: CollectorIdentity) {
    const verb = row.outcome === 'UNCERTAIN' ? 'Not confirmed — use Reconcile to check ODK Central again.'
      : row.outcome === 'REFUSED' ? `Refused by ODK Central.${row.reason ? ` ${row.reason}` : ''}` : STATE[row.state] + '.';
    setNotice(`${row.username}: ${verb}`);
  }
  // Intent first, then apply; a failed attempt keeps its key so a retry never creates or revokes twice.
  const act = useMutation({
    mutationFn: async (job: Pending): Promise<CollectorIdentity | ReplaceResult> => {
      if (job.kind === 'create') {
        const intent = await api.request({ idempotency_key: job.key, design_id: design, connection_id: connection, user_id: job.user });
        return api.apply(intent.id);
      }
      if (job.kind === 'revoke') return api.apply((await api.revoke(job.identity.id)).id);
      const result = await api.replace(job.identity.id, { idempotency_key: job.key });
      const created = await api.apply(result.replacement.id);
      const revoked = await api.apply(result.previous.id);
      return { ...result, replacement: created, previous: revoked };
    },
    onSuccess: async result => {
      setPending(null); setOpen(false); setCollector('');
      if ('replacement' in result) {
        setReissue(result.reissue);
        setNotice(`${result.replacement.username}: new App User ${STATE[result.replacement.state].toLowerCase()}; previous App User ${STATE[result.previous.state].toLowerCase()}.`);
      } else report(result);
      await refresh();
    },
  });
  const reconcile = useMutation({ mutationFn: (id: string) => api.apply(id), onSuccess: async row => { report(row); await refresh(); } });
  const busy = act.isPending || reconcile.isPending;

  function start(job: Pending) { act.reset(); setNotice(null); setReissue([]); setPending(job); setOpen(true); }
  function close() {
    if (busy) return;
    setOpen(false);
    if (act.isIdle) setPending(null);  // after a failure the attempt stays frozen for an exact retry
  }
  const frozen = Boolean(pending && act.isError);

  const columns: Column<CollectorIdentity>[] = [
    { key: 'username', header: 'Collector', mobile: 'title' },
    { key: 'central_actor_id', header: 'ODK App User', render: value => value ? `#${value}` : '—' },
    { key: 'state', header: 'Status', render: (_, row) => STATE[row.state] },
    { key: 'id', header: 'Actions', render: (_, row) => <div>
      {row.state === 'ACTIVE' && <>
        <Button size="sm" disabled={busy} onClick={() => setShowing(row)}>Show setup code</Button>
        <Button size="sm" variant="secondary" disabled={busy || frozen} onClick={() => start({ kind: 'replace', key: crypto.randomUUID(), identity: row })}>Replace</Button>
        <Button size="sm" variant="secondary" disabled={busy || frozen} onClick={() => start({ kind: 'revoke', key: crypto.randomUUID(), identity: row })}>Revoke</Button>
      </>}
      {(row.state === 'PROVISIONING' || row.state === 'REVOKING') &&
        <Button size="sm" variant="secondary" loading={reconcile.isPending} disabled={busy} onClick={() => reconcile.mutate(row.id)}>Reconcile with ODK Central</Button>}
      <Button size="sm" variant="secondary" onClick={() => setHistory(row)}>History</Button>
    </div> },
  ];
  const failure = [designs, connections, staff, identities].find(query => query.isError)?.error;
  const pendingName = pending ? (pending.kind === 'create' ? pending.name : pending.identity.username) : '';

  return <Page><PageHeader title="Collector setup" lede="Create each collector's ODK App User and give them a setup code for ODK Collect." />
    <p>Setup codes are live sign-ins. Each view is recorded, expires from the screen after a minute and is never stored by Opsyn.
      Collectors can also open <Link to="/field-collection/my-setup">My ODK setup</Link> themselves.</p>
    <div className={s.capture}>
      <Select label="Design" value={design} onChange={id => { setDesign(id); setConnection(''); setCollector(''); }} disabled={busy || designs.isPending}
        placeholder="Choose a project design" options={(designs.data?.pages.flatMap(page => page.data) ?? []).map(row => ({ value: row.id, label: row.name }))} />
      {design && <Select label="Collection connection" value={connection} onChange={setConnection} disabled={busy || connections.isPending}
        placeholder="Choose an approved connection" options={(connections.data?.pages.flatMap(page => page.data) ?? []).map(row => ({ value: row.id, label: row.label, disabled: !row.transfer_active }))} />}
    </div>
    {failure ? <div role="alert" className={s.error}><p>{collectionError(failure)}</p>
      <Button variant="secondary" onClick={() => void client.invalidateQueries({ queryKey: scope })}>Refresh access</Button></div> : connection && <>
      {notice && <p role="status">{notice}</p>}
      {frozen && !open && <div role="alert" className={s.error}><p>An earlier request did not finish. Resume it before starting another.</p>
        <Button variant="secondary" onClick={() => setOpen(true)}>Resume same request</Button></div>}
      {reissue.length > 0 && <div role="status"><p>Reissue these assignments to the new App User (the old one no longer works):</p>
        <ul>{reissue.map(id => <li key={id}><Link to={`/field-collection/assignments/${id}`}>Assignment {id.slice(0, 8)}</Link></li>)}</ul></div>}
      {reconcile.isError && <p role="alert" className={s.error}>{collectionError(reconcile.error)}</p>}
      <form className={s.capture} onSubmit={event => { event.preventDefault();
        const person = staffRows.find(row => row.id === collector);
        if (person) start({ kind: 'create', key: crypto.randomUUID(), user: person.id, name: person.username }); }}>
        <Select label="Collector" value={collector} onChange={setCollector} disabled={busy || staff.isPending}
          placeholder="Choose a collector without an App User"
          options={staffRows.map(row => ({ value: row.id, label: row.username + (current.has(row.id) ? ' — already set up' : ''), disabled: current.has(row.id) }))} />
        <Button type="submit" variant="primary" disabled={!collector || busy || frozen}>Create ODK App User</Button>
      </form>
      <DataTable caption="Collector App Users on this connection" columns={columns} data={rows} rowKey={row => row.id}
        rowLabel={row => `${row.username}, ${STATE[row.state]}`} isLoading={identities.isPending}
        emptyTitle="No collector App Users yet" emptyMessage="Create one for each collector who uses ODK Collect on this connection." />
      {identities.hasNextPage && <Button variant="secondary" loading={identities.isFetchingNextPage} onClick={() => void identities.fetchNextPage()}>Load more</Button>}
    </>}
    <Modal open={open && Boolean(pending)} onClose={close} title={pending ? { create: 'Create ODK App User?', revoke: 'Revoke this App User?', replace: 'Replace this App User?' }[pending.kind] : ''} closeOnBackdrop={!busy}>
      {pending && <div className={s.evidence}>
        <p>{pending.kind === 'create' ? `A new ODK App User will be created on ODK Central for ${pendingName}. Grant it form access from each assignment.`
          : pending.kind === 'revoke' ? `${pendingName}'s ODK Collect will stop working on this connection. This cannot be undone; a new App User would be needed.`
          : `${pendingName}'s current App User is revoked now (use this for a lost phone or an exposed code) and a new one is created. Their active assignments must be reissued to the new App User.`}</p>
        {act.isError && <p role="alert" className={s.error}>{collectionError(act.error)} Retry this same request; it will not be applied twice.</p>}
        <Button loading={act.isPending} disabled={act.isPending} onClick={() => act.mutate(pending)}>
          {act.isError ? 'Retry same request' : { create: 'Create App User', revoke: 'Revoke access', replace: 'Replace App User' }[pending.kind]}</Button>
        <Button variant="secondary" disabled={act.isPending} onClick={close}>{act.isError ? 'Not now' : 'Cancel'}</Button>
      </div>}
    </Modal>
    {showing && <SetupCodeView title={`Setup code for ${showing.username}`} load={() => api.setupCode(showing.id)}
      onClose={() => { setShowing(null); void client.invalidateQueries({ queryKey: [...scope, 'events', showing.id] }); }} />}
    <Modal open={Boolean(history)} onClose={() => setHistory(null)} title={history ? `History: ${history.username}` : ''}>
      {history && <History identity={history} />}
    </Modal>
  </Page>;
}
