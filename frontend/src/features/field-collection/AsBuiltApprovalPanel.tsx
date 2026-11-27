import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, DataTable, type Column } from '../../components/ui';
import { asBuiltApprovalApi, collectionError, type AsBuiltApproval } from './collection.api';
import s from './CollectionWorkspace.module.css';

const STATE: Record<AsBuiltApproval['status'], string> = {
  PENDING: 'Waiting for approval', APPROVED: 'Approved', REJECTED: 'Sent back', WITHDRAWN: 'Withdrawn', REVOKED: 'Revoked',
};

/** Field collection phase 7: submit the package's as-built design, approve it then its BOQ, revoke with a reason. */
export default function AsBuiltApprovalPanel({ designId, packageId }: { designId: string; packageId: string }) {
  const client = useQueryClient();
  const scope = ['asbuilt-approvals', designId, packageId] as const;
  const [text, setText] = useState('');
  const [message, setMessage] = useState('');
  const q = useQuery({ queryKey: scope, queryFn: () => asBuiltApprovalApi.history(designId, packageId), retry: false, staleTime: 0 });
  const refresh = async (m: string) => {
    setMessage(m); setText('');
    await client.invalidateQueries({ queryKey: scope });
    await client.invalidateQueries({ queryKey: ['capture-review', designId] });
  };
  const submit = useMutation({ mutationFn: () => asBuiltApprovalApi.submit(designId, packageId, text),
    onSuccess: () => refresh('Submitted for as-built design approval.') });
  const decide = useMutation({ mutationFn: (v: { id: string; decision: 'APPROVE' | 'REJECT' }) => asBuiltApprovalApi.decide(v.id, v.decision, text),
    onSuccess: (_, v) => refresh(v.decision === 'APPROVE' ? 'Approved.' : 'Sent back for review.') });
  const revoke = useMutation({ mutationFn: (id: string) => asBuiltApprovalApi.revoke(designId, id, text),
    onSuccess: () => refresh('Approval revoked; it stays in the history.') });
  const resubmit = useMutation({ mutationFn: () => asBuiltApprovalApi.resubmitBoq(designId, packageId, text),
    onSuccess: () => refresh('As-built BOQ submitted again.') });
  const busy = submit.isPending || decide.isPending || revoke.isPending || resubmit.isPending;
  const error = q.error ?? submit.error ?? decide.error ?? revoke.error ?? resubmit.error;
  const rows = q.data ?? [];
  const designOpen = rows.some(r => r.kind === 'design' && ['PENDING', 'APPROVED'].includes(r.status));
  const designApproved = rows.some(r => r.kind === 'design' && r.status === 'APPROVED');
  const boqLive = rows.some(r => r.kind === 'boq' && ['PENDING', 'APPROVED'].includes(r.status));
  const columns: Column<AsBuiltApproval>[] = [
    { key: 'kind', header: 'Approval', mobile: 'title', render: (_, r) => `As-built ${r.kind === 'design' ? 'design' : 'BOQ'} ${r.revision}` },
    { key: 'status', header: 'State', render: (_, r) => STATE[r.status] + (r.revoke_reason ? `: ${r.revoke_reason}` : '') },
    { key: 'submitted_at', header: 'Submitted', render: v => new Date(String(v)).toLocaleString() },
    { key: 'id', header: '', render: (_, r) => r.status === 'PENDING' ? <span className={s.actions}>
        <Button size="sm" variant="primary" disabled={busy} onClick={() => decide.mutate({ id: r.id, decision: 'APPROVE' })}>Approve</Button>
        <Button size="sm" variant="secondary" disabled={busy || !text.trim()} onClick={() => decide.mutate({ id: r.id, decision: 'REJECT' })}>Send back</Button>
      </span> : r.status === 'APPROVED' ? <Button size="sm" variant="secondary" disabled={busy || !text.trim()}
        onClick={() => revoke.mutate(r.id)}>Revoke</Button> : null },
  ];
  return <section aria-label="As-built approval" className={s.capture}>
    <h2>As-built approval</h2>
    <p className={s.muted}>The design is approved first: captured points are applied, added boxes placed and cables rerouted. The BOQ follows for its own approval. Revoking the design also revokes its BOQ.</p>
    {message && <p role="status" className={s.success}>{message}</p>}
    {error != null && <p role="alert" className={s.error}>{collectionError(error)}</p>}
    <label>Note, or the reason to send back or revoke<textarea value={text} onChange={e => setText(e.target.value)} maxLength={2000} rows={2} /></label>
    <div className={s.actions}>
      {!designOpen && <Button variant="primary" loading={submit.isPending} disabled={busy} onClick={() => submit.mutate()}>Submit as-built design</Button>}
      {designApproved && !boqLive && <Button variant="secondary" loading={resubmit.isPending} disabled={busy}
        onClick={() => resubmit.mutate()}>Submit as-built BOQ again</Button>}
    </div>
    <DataTable caption="Approval history" columns={columns} data={rows} rowKey={r => r.id} isLoading={q.isPending}
      emptyTitle="Not submitted yet" emptyMessage="Submit once every item has a reviewed capture." />
  </section>;
}
