import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Modal, Select, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionConnectionsApi as api, collectionError, type CollectionConnection } from './collection.api';
import s from './CollectionWorkspace.module.css';

function denied(error: unknown) {
  return typeof error === 'object' && error !== null && 'status' in error && (error.status === 401 || error.status === 403);
}

function Connections({ scope }: { scope: readonly unknown[] }) {
  const client = useQueryClient();
  const [profileId, setProfileId] = useState('');
  const [confirmation, setConfirmation] = useState<CollectionConnection | null>(null);
  const [message, setMessage] = useState('');
  const profiles = useQuery({ queryKey: [...scope, 'profiles'], queryFn: api.profiles, staleTime: 0, retry: false });
  const connections = useInfiniteQuery({
    queryKey: [...scope, 'connections'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.list(pageParam),
    getNextPageParam: last => last.has_more ? last.data.at(-1)?.id : undefined,
    staleTime: 0, retry: false,
  });
  async function refresh() {
    setMessage('');
    create.reset(); transfer.reset(); setConfirmation(null);
    await Promise.all([profiles.refetch(), connections.refetch()]);
  }
  async function changed() {
    await client.invalidateQueries({ queryKey: scope });
    // Transfer changes affect capture/forward, while retained review remains available.
    await client.invalidateQueries({ queryKey: ['field-collection'] });
  }
  const create = useMutation({
    mutationFn: api.create,
    onMutate: () => setMessage(''),
    onSuccess: async result => { await changed(); setMessage(result.reused ? 'Existing connection reused. Transfer state is unchanged.' : 'Collection connection created.'); },
  });
  const transfer = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) => api.transfer(id, active),
    onMutate: () => setMessage(''),
    onSuccess: async result => { await changed(); setConfirmation(null); setMessage(result.active ? 'Collection transfer enabled.' : 'Collection transfer paused. Retained evidence remains available.'); },
  });
  const blocked = profiles.isError || connections.isError || denied(create.error) || denied(transfer.error);
  const error = profiles.error ?? connections.error ?? create.error ?? transfer.error;
  const busy = create.isPending || transfer.isPending;
  const approved = profiles.data ?? [];
  function matching(row: CollectionConnection) {
    return approved.find(profile => profile.profile_id === row.profile_id && profile.base_url === row.base_url && profile.project_id === row.project_id);
  }
  const columns: Column<CollectionConnection>[] = [
    { key: 'profile_id', header: 'Profile', mobile: 'title', render: (_, row) => <span className={s.connectionText}>{approved.find(profile => profile.profile_id === row.profile_id)?.label ?? row.profile_id}</span> },
    { key: 'base_url', header: 'Server', render: value => <span className={s.connectionText}>{value}</span> },
    { key: 'project_id', header: 'Server project' },
    { key: 'active', header: 'Transfer', render: (_, row) => row.active ? 'Active' : 'Paused' },
    { key: 'actions', header: 'Action', sortable: false, render: (_, row) => <div className={s.connectionAction}>
      <Button variant="secondary" disabled={busy || profiles.isFetching || (!row.active && !matching(row))}
        onClick={() => { transfer.reset(); setConfirmation(row); }}
        aria-label={`${row.active ? 'Pause' : 'Enable'} transfer for ${row.profile_id}`}>
        {row.active ? 'Pause transfer' : 'Enable transfer'}
      </Button>
      {!matching(row) && <p className={s.muted}>Approved profile unavailable or changed. Reconciliation is required before enabling.</p>}
    </div> },
  ];
  return <Page>
    <PageHeader title="Collection connections" lede="Choose an approved server and control collection transfer."
      primary={<Button variant="secondary" disabled={busy || profiles.isFetching || connections.isFetching} onClick={() => void refresh()}>Refresh connections</Button>} />
    <Link to="/field-collection">Back to assigned work</Link>
    {blocked ? <div role="alert" className={s.error}>
      <p>{collectionError(error)}</p>
      {denied(error) && <p>Connection administration requires permission from your administrator.</p>}
      <Button variant="secondary" onClick={() => void refresh()}>Try again</Button>
    </div> : profiles.isPending ? <p role="status">Loading approved profiles…</p> : <>
      {message && <p role="status" className={s.success}>{message}</p>}
      {error != null && <p role="alert" className={s.error}>{collectionError(error)} Refresh to check the current state before retrying.</p>}
      <form className={s.capture} onSubmit={event => { event.preventDefault(); if (approved.some(profile => profile.profile_id === profileId)) create.mutate(profileId); }}>
        <h2>Connect an approved server</h2>
        {approved.length === 0 ? <p>No approved collection profiles are available. Contact your administrator to configure a server.</p> : <>
          <Select label="Approved server profile" value={profileId} onChange={setProfileId} disabled={busy || profiles.isFetching}
            placeholder="Choose an approved profile" options={approved.map(profile => ({ value: profile.profile_id, label: `${profile.label} — project ${profile.project_id}` }))} />
          {approved.filter(profile => profile.profile_id === profileId).map(profile => <p key={profile.profile_id} className={s.reference}>{profile.base_url}</p>)}
          <Button type="submit" variant="primary" loading={create.isPending} disabled={busy || profiles.isFetching || !approved.some(profile => profile.profile_id === profileId)}>Create or reuse connection</Button>
          <p className={s.muted}>Reusing a connection keeps its current transfer state.</p>
        </>}
      </form>
      <DataTable caption="Collection connections" columns={columns} data={connections.data?.pages.flatMap(page => page.data) ?? []}
        rowKey={row => row.id} isLoading={connections.isPending} emptyTitle="No collection connections"
        emptyMessage="Select an approved server profile to create a connection." />
      {connections.hasNextPage && <Button variant="secondary" loading={connections.isFetchingNextPage} disabled={busy} onClick={() => void connections.fetchNextPage()}>Load more connections</Button>}
      {confirmation && <Modal open title={confirmation.active ? 'Pause collection transfer?' : 'Enable collection transfer?'} onClose={() => { if (!busy) setConfirmation(null); }} closeOnBackdrop={!busy}>
        <div className={s.evidence}>
          <p className={s.reference}>{confirmation.profile_id} · {confirmation.base_url} · project {confirmation.project_id}</p>
          <p>{confirmation.active ? 'New capture and forwarding will stop. Assigned staff can still view and review retained evidence.' : 'Capture and forwarding can resume for assigned staff. The server will verify the approved profile again.'}</p>
          {transfer.error != null && <p role="alert">{collectionError(transfer.error)}</p>}
          <div className={s.actions}>
            <Button variant="secondary" disabled={busy} onClick={() => setConfirmation(null)}>Cancel</Button>
            <Button loading={transfer.isPending} disabled={busy} onClick={() => transfer.mutate({ id: confirmation.id, active: !confirmation.active })}>
              {confirmation.active ? 'Confirm pause' : 'Confirm enable'}
            </Button>
          </div>
        </div>
      </Modal>}
    </>}
  </Page>;
}

export default function CollectionConnectionsPage() {
  const actor = useAuthStore(state => state.user?.id);
  const tenant = useAuthStore(state => state.tenantId);
  const scope = ['field-collection-connections', tenant, actor] as const;
  return <Connections key={JSON.stringify(scope)} scope={scope} />;
}
