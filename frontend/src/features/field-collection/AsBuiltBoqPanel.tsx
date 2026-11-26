import { useQuery } from '@tanstack/react-query';
import { DataTable, type Column } from '../../components/ui';
import { asBuiltBoqApi, collectionError, type BoqComparison, type BoqComparisonLine } from './collection.api';
import s from './CollectionWorkspace.module.css';

type StreetRow = BoqComparison['streets'][number];
const signed = (n: number) => (n > 0 ? `+${n}` : String(n));

/** Field collection phase 8: the package's BOQ as proposed, as built, and the difference. */
export default function AsBuiltBoqPanel({ designId, packageId }: { designId: string; packageId: string }) {
  const q = useQuery({ queryKey: ['asbuilt-boq', designId, packageId], queryFn: () => asBuiltBoqApi.comparison(designId, packageId),
    retry: false, staleTime: 0 });
  const data = q.data;
  const lines: Column<BoqComparisonLine>[] = [
    { key: 'item', header: 'Item', mobile: 'title' },
    { key: 'proposed', header: 'Proposed', render: (v, r) => `${String(v)} ${r.unit}` },
    { key: 'as_built', header: 'As built', render: (v, r) => `${String(v)} ${r.unit}` },
    { key: 'difference', header: 'Difference', render: v => signed(Number(v)) },
  ];
  const streets: Column<StreetRow>[] = [
    { key: 'street', header: 'Street', mobile: 'title', render: v => (v as string | null) ?? 'Street without a name' },
    { key: 'type', header: 'Type' },
    { key: 'proposed', header: 'Proposed' },
    { key: 'as_built', header: 'As built', render: (v, r) => `${String(v)}${r.borrowed ? ` (${r.borrowed} borrowed)` : ''}` },
    { key: 'difference', header: 'Difference', render: v => signed(Number(v)) },
  ];
  return <section aria-label="As-built BOQ" className={s.capture}>
    <h2>As-built BOQ</h2>
    {q.isError && <p role="alert" className={s.error}>{collectionError(q.error)}</p>}
    {data && <>
      <p>{data.not_installed.length} proposed but not built{data.not_installed.length ? `: ${data.not_installed.map(x => x.code).join(', ')}` : ''}.
        {' '}{data.added.length} built but not proposed{data.added.length ? `: ${data.added.map(x => x.code).join(', ')}` : ''}.</p>
      <DataTable caption="Quantities" columns={lines} data={data.lines} rowKey={r => r.key} emptyTitle="No quantities" emptyMessage="Nothing is released in this package." />
      <DataTable caption="Boxes per street (where they sit)" columns={streets} data={data.streets} rowKey={r => `${r.street}|${r.type}`}
        emptyTitle="No boxes" emptyMessage="No boxes in this package." />
      {data.cables.length > 0 && <ul aria-label="Cables that changed">
        {data.cables.map(c => <li key={c.code}>{c.code}: {c.why}{c.proposed_m != null ? `, designed ${c.proposed_m} m` : ''}{c.as_built_m != null ? `, as built ${c.as_built_m} m` : ''}</li>)}
      </ul>}
    </>}
  </section>;
}
