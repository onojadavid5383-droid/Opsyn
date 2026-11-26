import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { DataTable, type Column } from '../../components/ui';
import { collectionError, packageAssignmentsApi, type MyPackage } from './collection.api';
import s from './CollectionWorkspace.module.css';

/** Field collection phase 3: the construction packages a collector holds, across projects. */
export default function MyPackagesPage() {
  const q = useQuery({ queryKey: ['my-packages'], queryFn: () => packageAssignmentsApi.mine(), retry: false, staleTime: 0 });
  const columns: Column<MyPackage>[] = [
    { key: 'package_number', header: 'Package', mobile: 'title', render: (v, r) => `${String(v)}${r.label ? ` — ${r.label}` : ''}` },
    { key: 'project_name', header: 'Project' },
    { key: 'design_name', header: 'Design' },
    { key: 'captured', header: 'Captured', render: (_, r) => `${r.captured} / ${r.items}` },
    { key: 'standing', header: 'Access', render: (_, r) => r.standing === 'ASSIGNED' ? 'Assigned'
      : `Reassigned; open until ${new Date(r.grace_until!).toLocaleString()}` },
  ];
  return <Page>
    <PageHeader title="My field packages" lede="Each package is its own form in ODK Collect. Get blank forms there to update." />
    <Link to="/field-collection">Back to field collection</Link>
    {q.isError && <p role="alert" className={s.error}>{collectionError(q.error)}</p>}
    <DataTable caption="Packages assigned to you or your team" columns={columns} data={q.data ?? []} rowKey={r => r.package_id}
      isLoading={q.isPending} emptyTitle="No packages" emptyMessage="Nothing is assigned to you or your team right now." />
  </Page>;
}
