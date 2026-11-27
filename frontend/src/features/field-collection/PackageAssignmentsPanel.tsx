import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, DataTable, Modal, Select, type Column } from '../../components/ui';
import { orgApi } from '../../api';
import { staffApi } from '../../api/staff.api';
import { collectionError, packageAssignmentsApi, type AccessOutcome, type PackageAssignment } from './collection.api';
import s from './CollectionWorkspace.module.css';

function accessNote(access: AccessOutcome | undefined): string {
  if (!access) return '';
  if (access.error) return ` ODK access was not updated: ${access.error} Retry from this page once Central is reachable.`;
  const synced = access.synced ?? [];
  if (!synced.length) return ' The ODK form is not published yet; access follows when it is.';
  const missing = synced.reduce((n, f) => n + f.without_app_user, 0);
  return ` ODK access updated.${missing ? ` ${missing} collector(s) have no ODK app user yet.` : ''}`;
}

/** Field collection phase 3: who holds a construction package (a team or one collector), and reassignment. */
export default function PackageAssignmentsPanel({ packageId }: { packageId: string }) {
  const client = useQueryClient();
  const scope = ['package-assignments', packageId] as const;
  const [kind, setKind] = useState<'team' | 'user'>('team');
  const [holder, setHolder] = useState('');
  const [ending, setEnding] = useState<PackageAssignment | null>(null);
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');
  const list = useQuery({ queryKey: scope, queryFn: () => packageAssignmentsApi.list(packageId), retry: false, staleTime: 0 });
  const teams = useQuery({ queryKey: ['org-teams'], queryFn: () => orgApi.getTeams(), enabled: kind === 'team', retry: false });
  const staff = useQuery({ queryKey: ['staff', 'collectors'], queryFn: () => staffApi.list({ size: 200, status: 'active' }),
    enabled: kind === 'user', retry: false });
  const assign = useMutation({
    mutationFn: () => packageAssignmentsApi.assign(packageId, kind === 'team' ? { team_id: holder } : { user_id: holder }),
    onSuccess: async r => { setHolder(''); setMessage((r.reused ? 'Already assigned.' : 'Assigned.') + accessNote(r.access));
      await client.invalidateQueries({ queryKey: scope }); } });
  const end = useMutation({
    mutationFn: () => packageAssignmentsApi.end(ending!.id, reason.trim()),
    onSuccess: async r => { setEnding(null); setReason('');
      setMessage(`Ended. Access stays open until ${new Date(r.grace_until!).toLocaleString()}.` + accessNote(r.access));
      await client.invalidateQueries({ queryKey: scope }); } });
  // /staff returns users with their staff profile nested (its declared StaffProfile type doesn't match): the
  // assignment needs the user's id (found in the Nov 26 E2E run, where every entry showed "undefined")
  type StaffUser = { id: string; username: string; staff_profile?: { full_name?: string; first_name?: string; last_name?: string } | null };
  const staffUsers = (staff.data?.items ?? []) as unknown as StaffUser[];
  const options = kind === 'team'
    ? (teams.data ?? []).map(t => ({ value: t.id, label: t.name }))
    : staffUsers.map(u => {
      const p = u.staff_profile;
      const name = p?.full_name || [p?.first_name, p?.last_name].filter(Boolean).join(' ');
      return { value: u.id, label: name ? `${name} (${u.username})` : u.username };
    });
  const columns: Column<PackageAssignment>[] = [
    { key: 'id', header: 'Holder', mobile: 'title', render: (_, r) => r.team_name ? `Team ${r.team_name}` : r.user_name ?? 'Collector' },
    { key: 'assigned_at', header: 'Assigned', render: v => new Date(String(v)).toLocaleString() },
    { key: 'ended_at', header: 'State', render: (_, r) => !r.ended_at ? 'Active'
      : new Date(r.grace_until!) > new Date() ? `Ended; access open until ${new Date(r.grace_until!).toLocaleString()}` : 'Ended' },
    { key: 'end_reason', header: '', render: (_, r) => !r.ended_at
      ? <Button variant="secondary" size="sm" onClick={() => setEnding(r)}>End</Button> : r.end_reason },
  ];
  return <section aria-label="Package assignments">
    <h2>Assigned to</h2>
    {message && <p role="status" className={s.success}>{message}</p>}
    {(list.error ?? assign.error) != null && <p role="alert" className={s.error}>{collectionError(list.error ?? assign.error)}</p>}
    <DataTable caption="Assignments" columns={columns} data={list.data ?? []} rowKey={r => r.id} isLoading={list.isPending}
      emptyTitle="Not assigned" emptyMessage="Assign a team or a collector; the package then appears as a form on their phones." />
    <form className={s.capture} onSubmit={event => { event.preventDefault(); if (holder) assign.mutate(); }}>
      <Select label="Assign to" value={kind} onChange={v => { setKind(v as 'team' | 'user'); setHolder(''); }}
        options={[{ value: 'team', label: 'A field team' }, { value: 'user', label: 'One collector' }]} />
      <Select label={kind === 'team' ? 'Team' : 'Collector'} value={holder} onChange={setHolder} placeholder="Choose" options={options} />
      <Button type="submit" variant="primary" loading={assign.isPending} disabled={!holder}>Assign</Button>
    </form>
    {ending && <Modal open title="End this assignment?" onClose={() => { if (!end.isPending) setEnding(null); }}>
      <div className={s.evidence}>
        <p>Their ODK access stays open for 48 hours. Captures made before now are accepted; anything arriving later goes to the reviewer marked "submitted after reassignment".</p>
        <label>Reason<textarea value={reason} onChange={e => setReason(e.target.value)} maxLength={1000} rows={3} /></label>
        {end.error != null && <p role="alert">{collectionError(end.error)}</p>}
        <div className={s.actions}><Button variant="secondary" disabled={end.isPending} onClick={() => setEnding(null)}>Keep</Button>
          <Button variant="primary" loading={end.isPending} disabled={!reason.trim()} onClick={() => end.mutate()}>End assignment</Button></div>
      </div>
    </Modal>}
  </section>;
}
