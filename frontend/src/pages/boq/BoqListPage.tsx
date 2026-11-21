// ============================================================
// OPSYN — BOQ Manager: every submitted BOQ (chunk 2.5)
// Number, project, design and version, status, amount, named warnings.
// A row opens the BOQ (BoqDetailPage).
// ============================================================

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import type { BoqListRow } from '@shared';
import { boqApi } from '../../api/boq.api';
import { DataTable, Input, Select, type Column } from '../../components/ui';
import { Page, PageHeader } from '../../components/layout/Page';
import { BOQ_STATUS, money } from '../../features/network-map/design/boqFormat';
import s from './Boq.module.css';

const day = (v: string | null) => (v ? new Date(v).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—');

export default function BoqListPage() {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const list = useQuery({ queryKey: ['boqs', q, status], queryFn: () => boqApi.list({ q, status }) });
  const columns: Column<BoqListRow>[] = [
    { key: 'boq_number', header: 'BOQ', mono: true, mobile: 'title' },
    { key: 'role', header: 'Kind', render: (_, r) => r.role === 'master' ? 'Master'
        : r.role === 'child' ? <>Child<span className={s.muted}> of {r.parent_number}</span></> : '—' },
    { key: 'project_name', header: 'Project' },
    { key: 'design_name', header: 'Design', render: (_, r) => <>{r.design_name}{r.version_no != null && <span className={s.muted}> · v{r.version_no}</span>}</> },
    { key: 'status', header: 'Status', render: v => <span className={s.status} data-status={v}>{BOQ_STATUS[v as string] ?? v}</span> },
    { key: 'amount', header: 'Amount', numeric: true, render: (_, r) => money(r.amount, r.currency), sortValue: r => Number(r.amount ?? -1) },
    { key: 'warnings', header: 'Warnings', numeric: true, render: v => (v ? <span className={s.warn}>{v}</span> : '—') },
    { key: 'submitted_at', header: 'Submitted', render: v => day(v as string | null) },
  ];
  return (
    <Page>
      <PageHeader title="BOQs" lede="Every submitted bill of quantities: what was counted, priced and approved, version by version." />
      <div className={s.toolbar}>
        <Input ariaLabel="Search BOQs" placeholder="BOQ number, project or design" value={q} onChange={setQ} />
        <Select ariaLabel="Status" value={status} onChange={setStatus} placeholder="Any status"
          options={Object.entries(BOQ_STATUS).filter(([k]) => k !== 'draft').map(([value, label]) => ({ value, label }))} />
      </div>
      <DataTable caption="BOQs" columns={columns} data={list.data ?? []} rowKey={r => r.request_id} isLoading={list.isLoading}
        emptyTitle="No BOQs yet" emptyMessage="A BOQ appears here once it is submitted for review from a design."
        onRowClick={r => navigate(`/boqs/${r.request_id}`)} rowLabel={r => r.boq_number} />
    </Page>
  );
}
