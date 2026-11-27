import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Page, PageHeader } from '../../components/layout/Page';
import { DataTable, type Column } from '../../components/ui';
import { collectionError, fieldProgressApi, type ProgressCounts, type ProgressPackage } from './collection.api';
import s from './CollectionWorkspace.module.css';

type StreetRow = ProgressPackage['streets'][number];

function Meter({ counts, label }: { counts: ProgressCounts; label: string }) {
  const pct = counts.proposed ? Math.min(100, Math.round((100 * counts.captured) / counts.proposed)) : 0;
  return <div className={s.progressRow}>
    <span>{label}</span>
    <div className={s.meter} role="meter" aria-label={`${label}: captured`} aria-valuemin={0} aria-valuemax={counts.proposed}
      aria-valuenow={counts.captured} title={`${counts.captured} of ${counts.proposed} captured (${pct}%)`}>
      <div className={s.meterFill} style={{ width: `${pct}%` }} />
    </div>
    <span>{counts.captured} / {counts.proposed} captured{counts.waiting ? ` · ${counts.waiting} waiting for review` : ''}
      {counts.not_installed ? ` · ${counts.not_installed} not installed` : ''}{counts.added ? ` · ${counts.added} added` : ''}</span>
  </div>;
}

/** Field collection phase 10: captured vs proposed per project, package and street. */
export default function FieldProgressPage() {
  const q = useQuery({ queryKey: ['field-progress'], queryFn: fieldProgressApi.get, retry: false, staleTime: 0 });
  const columns: Column<StreetRow>[] = [
    { key: 'street', header: 'Street', mobile: 'title', render: v => (v as string | null) ?? 'Street without a name' },
    { key: 'proposed', header: 'Proposed' },
    { key: 'captured', header: 'Captured' },
    { key: 'waiting', header: 'Waiting for review' },
    { key: 'not_installed', header: 'Not installed' },
    { key: 'added', header: 'Added' },
  ];
  return <Page>
    <PageHeader title="Field progress" lede={q.data?.scope === 'teams' ? 'Packages assigned to the teams you lead, across projects.'
      : 'Every package in construction, across projects.'} />
    <Link to="/field-collection">Back to field collection</Link>
    {q.isError && <p role="alert" className={s.error}>{collectionError(q.error)}</p>}
    {q.isPending && <p role="status">Loading progress…</p>}
    {q.data && q.data.projects.length === 0 && <p>No packages in construction to show.</p>}
    {q.data?.projects.map(proj => <section key={proj.project_id} aria-label={proj.project_name} className={s.capture}>
      <h2>{proj.project_name}</h2>
      <Meter counts={proj.totals} label="Project" />
      {proj.packages.map(pkg => <details key={pkg.package_id}>
        <summary><Meter counts={pkg.totals} label={`${pkg.package_number}${pkg.label ? ` — ${pkg.label}` : ''} (${pkg.design_name})`} /></summary>
        <DataTable caption={`${pkg.package_number} per street`} columns={columns} data={pkg.streets} rowKey={r => r.street ?? '—'}
          emptyTitle="No boxes" emptyMessage="Nothing released in this package." />
        <Link to={`/field-collection/designs/${encodeURIComponent(pkg.design_id)}/review?package=${encodeURIComponent(pkg.package_id)}`}>Review captures</Link>
      </details>)}
    </section>)}
  </Page>;
}
