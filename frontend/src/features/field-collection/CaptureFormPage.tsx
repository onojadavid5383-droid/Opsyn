import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { Button, DataTable, Modal, Select, type Column } from '../../components/ui';
import { captureFormsApi, collectionConnectionsApi, collectionError, type CaptureFormPublished, type CaptureSource } from './collection.api';
import PackageAssignmentsPanel from './PackageAssignmentsPanel';
import s from './CollectionWorkspace.module.css';

const SOURCES: { value: CaptureSource; label: string }[] = [
  { value: 'entities', label: "ODK Central dataset (teams see each other's captures)" },
  { value: 'csv', label: 'CSV attachment (fixed when published)' },
];

export default function CaptureFormPage() {
  const { packageId = '' } = useParams<{ packageId: string }>();
  const client = useQueryClient();
  const [source, setSource] = useState<CaptureSource>('entities');
  const [connectionId, setConnectionId] = useState('');
  const [confirm, setConfirm] = useState(false);
  const scope = ['capture-form', packageId] as const;
  const preview = useQuery({ queryKey: [...scope, 'preview', source], queryFn: () => captureFormsApi.preview(packageId, source),
    enabled: Boolean(packageId), retry: false, staleTime: 0 });
  const published = useQuery({ queryKey: [...scope, 'published'], queryFn: () => captureFormsApi.published(packageId),
    enabled: Boolean(packageId), retry: false, staleTime: 0 });
  const connections = useQuery({ queryKey: ['collection-connections', 'capture'], queryFn: () => collectionConnectionsApi.list(), retry: false });
  const publish = useMutation({ mutationFn: () => captureFormsApi.publish(packageId, connectionId, source),
    onSuccess: async () => { setConfirm(false); await client.invalidateQueries({ queryKey: scope }); } });
  const active = (connections.data?.data ?? []).filter(c => c.active);
  const data = preview.data;
  const columns: Column<CaptureFormPublished>[] = [
    { key: 'version', header: 'Version', mobile: 'title' },
    { key: 'source', header: 'Item list', render: v => v === 'csv' ? 'CSV attachment' : 'Central dataset' },
    { key: 'items', header: 'Items' },
    { key: 'published_at', header: 'Published', render: v => new Date(String(v)).toLocaleString() },
  ];
  return <Page>
    <PageHeader title="Field capture" lede="Who holds this construction package, and its locked ODK form: street, item, installed, field ID and GPS." />
    <Link to="/field-collection">Back to field collection</Link>
    {packageId && <PackageAssignmentsPanel packageId={packageId} />}
    <form className={s.capture} onSubmit={event => { event.preventDefault(); if (connectionId && data) setConfirm(true); }}>
      <h2>Item list source</h2>
      <Select label="Where the street → item list comes from" value={source} onChange={v => setSource(v as CaptureSource)} options={SOURCES} />
      {data?.warning && <p role="note" className={s.error}>{data.warning}</p>}
      {preview.isError ? <p role="alert" className={s.error}>{collectionError(preview.error)}</p> : preview.isPending ?
        <p role="status">Building the form from the released design…</p> : data && <dl className={s.facts}>
          <div><dt>Package</dt><dd>{data.package_number}</dd></div>
          <div><dt>Form</dt><dd className={s.reference}>{data.form_id}</dd></div>
          <div><dt>Version</dt><dd>{data.version}</dd></div>
          <div><dt>Items</dt><dd>{data.items}{data.unnamed_items ? ` (${data.unnamed_items} on a street without a name)` : ''}</dd></div>
          <div><dt>Attachments</dt><dd>{data.attachments.join(', ')}</dd></div>
          {data.dataset && <div><dt>Dataset</dt><dd className={s.reference}>{data.dataset}</dd></div>}
        </dl>}
      <Select label="Collection server" value={connectionId} onChange={setConnectionId} placeholder="Choose a connection"
        options={active.map(c => ({ value: c.id, label: `${c.base_url} — project ${c.project_id}` }))} />
      <Button type="submit" variant="primary" disabled={!connectionId || !data || publish.isPending}>Publish capture form</Button>
      {publish.error != null && <p role="alert" className={s.error}>{collectionError(publish.error)}</p>}
      {publish.data && <p role="status" className={s.success}>
        {publish.data.reused ? 'Unchanged: the published form is already this version.' : `Published version ${publish.data.version}.`}
        {publish.data.entities && ` Dataset: ${publish.data.entities.created} created, ${publish.data.entities.updated} updated.`}
      </p>}
    </form>
    {confirm && data && <Modal open title="Publish this capture form?" onClose={() => { if (!publish.isPending) setConfirm(false); }}>
      <div className={s.evidence}><p>Publish version {data.version} of {data.package_number} with {data.items} items. Collectors update to it in ODK Collect.</p>
        <div className={s.actions}><Button variant="secondary" disabled={publish.isPending} onClick={() => setConfirm(false)}>Cancel</Button>
          <Button variant="primary" loading={publish.isPending} onClick={() => publish.mutate()}>Publish</Button></div></div>
    </Modal>}
    <DataTable caption="Published versions" columns={columns} data={published.data ?? []} rowKey={r => `${r.connection_id}:${r.version}`}
      isLoading={published.isPending} emptyTitle="Not published yet" emptyMessage="Publish the form to put this package on collectors' phones." />
  </Page>;
}
