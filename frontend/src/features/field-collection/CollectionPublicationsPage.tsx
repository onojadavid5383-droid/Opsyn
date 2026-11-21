import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Modal, Select, type Column } from '../../components/ui';
import { useAuthStore } from '../../store/auth.store';
import { collectionPublicationsApi as api, collectionError, type CollectionPublication } from './collection.api';
import s from './CollectionWorkspace.module.css';

function denied(error: unknown) {
  return typeof error === 'object' && error !== null && 'status' in error && (error.status === 401 || error.status === 403 || error.status === 404);
}
const path = '/field-collection/publications';

function Publications({ id, scope }: { id?: string; scope: readonly unknown[] }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [policyId, setPolicyId] = useState('');
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState('');
  const key = useRef<{ policy: string; value: string } | null>(null);
  const policies = useInfiniteQuery({ queryKey: [...scope, 'policies'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.policies(pageParam), getNextPageParam: last => last.has_more ? last.data.at(-1)?.policy_id : undefined,
    retry: false, staleTime: 0 });
  const attempts = useInfiniteQuery({ queryKey: [...scope, 'attempts'], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api.list(pageParam), getNextPageParam: last => last.has_more ? last.data.at(-1)?.id : undefined,
    retry: false, staleTime: 0 });
  const detail = useQuery({ queryKey: [...scope, 'attempt', id], queryFn: () => api.status(id!), enabled: Boolean(id), retry: false, staleTime: 0 });
  async function refresh() {
    setMessage(''); setConfirm(false); prepare.reset(); publish.reset();
    await client.invalidateQueries({ queryKey: scope });
  }
  const prepare = useMutation({ mutationFn: () => {
    if (key.current?.policy !== policyId) key.current = { policy: policyId, value: crypto.randomUUID() };
    return api.prepare(policyId, key.current.value);
  }, onSuccess: async result => { await client.invalidateQueries({ queryKey: scope }); navigate(`${path}/${result.id}`); } });
  const publish = useMutation({ mutationFn: () => api.publish(id!), onMutate: () => setMessage(''),
    onSuccess: async result => { await client.invalidateQueries({ queryKey: scope }); setConfirm(false);
      setMessage(result.status === 'CONFIRMED' ? 'Collection form publication confirmed.' : 'Publication remains prepared. Refresh its status before retrying.'); } });
  const mutationError = prepare.error ?? publish.error;
  const denial = [attempts.error, policies.error, detail.error, mutationError].find(denied);
  const blocked = attempts.isError || Boolean(denial);
  const error = denial ?? attempts.error ?? policies.error ?? detail.error ?? mutationError;
  const busy = prepare.isPending || publish.isPending;
  const options = policies.data?.pages.flatMap(page => page.data) ?? [];
  const selected = options.find(policy => policy.policy_id === policyId);
  const available = selected?.source_published && selected.transfer_active && selected.approved_connection;
  const data = detail.data;
  const columns: Column<CollectionPublication>[] = [
    { key: 'form_id', header: 'Form', mobile: 'title', render: value => <span className={s.connectionText}>{String(value)}</span> },
    { key: 'form_version', header: 'Version' },
    { key: 'status', header: 'Publication', render: value => value === 'CONFIRMED' ? 'Confirmed' : 'Prepared; awaiting publication' },
    { key: 'prepared_at', header: 'Prepared', render: value => new Date(String(value)).toLocaleString() },
  ];
  return <Page>
    <PageHeader title="Collection form publications" lede="Prepare an approved form export, then confirm its publication separately."
      primary={<Button variant="secondary" disabled={busy || policies.isFetching || attempts.isFetching || detail.isFetching} onClick={() => void refresh()}>Refresh publications</Button>} />
    <Link to="/field-collection">Back to assigned work</Link>
    {blocked ? <div role="alert" className={s.error}><p>{collectionError(error)}</p>
      <Button variant="secondary" onClick={() => void refresh()}>Try again</Button></div> : <>
      {message && <p role="status" className={s.success}>{message}</p>}
      {mutationError != null && <p role="alert" className={s.error}>{collectionError(mutationError)} Refresh this publication and retry the same prepared attempt if its outcome is unconfirmed.</p>}
      {!id ? <>
        {policies.isError ? <p role="alert" className={s.error}>{collectionError(policies.error)} Retained publication attempts remain listed below.</p> :
          <form className={s.capture} onSubmit={event => { event.preventDefault(); if (available) prepare.mutate(); }}>
            <h2>Prepare a collection form</h2>
            <Select label="Approved form export" value={policyId} onChange={setPolicyId} placeholder="Choose an approved form"
              disabled={busy || policies.isFetching} options={options.map(policy => ({ value: policy.policy_id,
                label: `${policy.form_name ?? 'Unavailable published form'} — version ${policy.form_version ?? '?'} (${policy.policy_id})` }))} />
            {selected && <>
              <p>{selected.connection_label ?? 'Approved connection unavailable'}</p>
              <p>Exported fields: {selected.allowed_field_keys.join(', ')}</p>
              {!available && <p>Published source or approved transfer is unavailable. Ask the form coordinator to reconcile it.</p>}
            </>}
            <Button type="submit" variant="primary" loading={prepare.isPending} disabled={busy || policies.isFetching || !available}>Prepare validated form</Button>
            <p className={s.muted}>Preparing validates the stored form version. It does not publish the form.</p>
          </form>}
        {policies.hasNextPage && <Button variant="secondary" loading={policies.isFetchingNextPage} onClick={() => void policies.fetchNextPage()}>Load more approved exports</Button>}
        <DataTable caption="Retained collection publications" columns={columns} data={attempts.data?.pages.flatMap(page => page.data) ?? []}
          rowKey={row => row.id} isLoading={attempts.isPending} emptyTitle="No publication attempts"
          emptyMessage="Prepare an approved form to create a recoverable publication attempt."
          onRowClick={row => navigate(`${path}/${row.id}`)} rowLabel={row => `${row.form_id}, ${row.status}`} />
        {attempts.hasNextPage && <Button variant="secondary" loading={attempts.isFetchingNextPage} onClick={() => void attempts.fetchNextPage()}>Load more publications</Button>}
      </> : <>
        <Link to={path}>All publication attempts</Link>
        {detail.isError ? <p role="alert" className={s.error}>{collectionError(detail.error)} Check the retained attempts list and current validator configuration.</p> : detail.isPending ?
          <p role="status">Loading publication…</p> : data && <>
            <h2>{data.status === 'CONFIRMED' ? 'Publication confirmed' : 'Prepared; awaiting publication'}</h2>
            <dl className={s.facts}>
              <div><dt>Form</dt><dd className={s.reference}>{data.form_id}</dd></div>
              <div><dt>Version</dt><dd>{data.form_version}</dd></div>
              <div><dt>Attempt ID</dt><dd className={s.reference}>{data.id}</dd></div>
              <div><dt>Prepared</dt><dd>{new Date(data.prepared_at).toLocaleString()}</dd></div>
              {data.confirmed_at && <div><dt>Confirmed</dt><dd>{new Date(data.confirmed_at).toLocaleString()}</dd></div>}
            </dl>
            {data.status === 'PREPARED' && <>
              <p>This exact validated form is retained. Publish this attempt to make it available on the approved collection server.</p>
              <Button variant="primary" disabled={busy || detail.isFetching} onClick={() => setConfirm(true)}>Publish prepared form</Button>
            </>}
            {confirm && data.status === 'PREPARED' && <Modal open title="Publish this prepared form?" onClose={() => { if (!busy) setConfirm(false); }} closeOnBackdrop={!busy}>
              <div className={s.evidence}><p>Publish form version {data.form_version} to its approved server. If an earlier response was lost, this same attempt will reconcile the existing publication.</p>
                {publish.error != null && <p role="alert">{collectionError(publish.error)} Retry this same prepared attempt to reconcile its outcome.</p>}
                <div className={s.actions}><Button variant="secondary" disabled={busy} onClick={() => setConfirm(false)}>Keep prepared</Button>
                  <Button variant="primary" loading={publish.isPending} disabled={busy} onClick={() => publish.mutate()}>Confirm publication</Button></div>
              </div>
            </Modal>}
          </>}
      </>}
    </>}
  </Page>;
}

export default function CollectionPublicationsPage() {
  const { publicationId } = useParams<{ publicationId: string }>();
  const actor = useAuthStore(state => state.user?.id);
  const tenant = useAuthStore(state => state.tenantId);
  const scope = ['field-collection-publications', tenant, actor] as const;
  return <Publications key={JSON.stringify([...scope, publicationId])} id={publicationId} scope={scope} />;
}
