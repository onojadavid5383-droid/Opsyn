// ============================================================
// OPSYN — RunAssurancePanel (underground plan Phase 9)
// Below a completed run's results: the optical verdict, the validation summary, the network alternatives and
// cost (underground), report downloads, and the approval decision.
//
// Everything shown is the server's: the panel decides nothing. A disabled control only mirrors what the
// server will refuse anyway (the creator can't approve, nothing is approvable while preliminary or with
// criticals); the server re-checks every request. All values are rendered as text (React escapes them).
// ============================================================
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fttxDesignerApi, type FttxDesignRun, type FttxReportKind } from '../../api/fttx-designer.api';
import { useAuthStore } from '../../store/auth.store';
import { Badge, Button, Input } from '../ui';
import type { ApiError } from '../../api/client';

const DOWNLOADS: [FttxReportKind, string][] = [
  ['boq', 'BOQ'], ['costs', 'Costs'], ['alternatives', 'Alternatives'], ['coverage', 'Coverage'],
  ['survey_verification', 'Survey verification'], ['validation', 'Validation'],
];

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function asRecords(report?: { headers: string[]; rows: unknown[][] }) {
  return (report?.rows ?? []).map(row => Object.fromEntries(report!.headers.map((h, i) => [h, row[i]])));
}

export function RunAssurancePanel({ run, opticalVerdict, onError }: {
  run: FttxDesignRun;
  opticalVerdict?: Record<string, unknown> | null;
  onError: (title: string, detail?: string) => void;
}) {
  const queryClient = useQueryClient();
  const userId = useAuthStore(s => s.user?.id);
  const underground = run.config?.deployment_type === 'underground';
  const [note, setNote] = useState('');

  const validation = useQuery({
    queryKey: ['fttx-designer', 'run', run.id, 'validation'],
    queryFn: () => fttxDesignerApi.getValidation(run.id),
  });
  const findings = useQuery({
    queryKey: ['fttx-designer', 'run', run.id, 'report', 'validation'],
    queryFn: () => fttxDesignerApi.getReport(run.id, 'validation'),
  });
  const alternatives = useQuery({
    queryKey: ['fttx-designer', 'run', run.id, 'report', 'alternatives'],
    queryFn: () => fttxDesignerApi.getReport(run.id, 'alternatives'),
    enabled: underground,
  });
  const costs = useQuery({
    queryKey: ['fttx-designer', 'run', run.id, 'report', 'costs'],
    queryFn: () => fttxDesignerApi.getReport(run.id, 'costs'),
    enabled: underground,
  });

  const decide = useMutation({
    mutationFn: (action: 'approve' | 'reject') =>
      fttxDesignerApi.decideRun(run.id, action, validation.data?.approval_version ?? run.approval_version ?? 1, note),
    onSuccess: () => {
      setNote('');
      queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'run', run.id] });
      queryClient.invalidateQueries({ queryKey: ['fttx-designer', 'runs'] });
    },
    onError: (e: ApiError) => onError('The decision was not recorded', e?.detail),
  });

  const download = useMutation({
    mutationFn: async (kind: FttxReportKind) => ({ kind, blob: await fttxDesignerApi.downloadReportCsv(run.id, kind) }),
    onSuccess: ({ kind, blob }) => saveBlob(blob, `fttx_run_${run.id.slice(0, 8)}_${kind}.csv`),
    onError: (e: ApiError) => onError('The report could not be downloaded', e?.detail),
  });

  const status = validation.data?.approval_status ?? run.approval_status ?? 'none';
  const criticals = validation.data?.summary.criticals ?? [];
  const mode = validation.data?.summary.optical_mode ?? (opticalVerdict?.mode as string | undefined);
  const ownRun = Boolean(userId && run.created_by && userId === run.created_by);
  const approveBlocked = !validation.data?.approvable || ownRun || status === 'approved';
  const blockers = [
    ...(mode === 'preliminary' ? ['Optical results are preliminary: set the optical equipment specs and re-run.'] : []),
    ...(criticals.length ? [`${criticals.length} unresolved critical finding(s).`] : []),
    ...(ownRun ? ['You created this run: another user with approval rights must decide.'] : []),
    ...(status === 'approved' ? ['Already approved.'] : []),
  ];
  const rows = asRecords(findings.data).filter(r => ['critical', 'error', 'warning'].includes(String(r.Severity).toLowerCase()));
  const alternativeRows = asRecords(alternatives.data);
  const costRows = Object.fromEntries(asRecords(costs.data).map(r => [String(r.Item), r]));

  return <div style={{ display: 'grid', gap: 18 }} data-testid="run-assurance">
    <section aria-labelledby="verdict-title">
      <h2 id="verdict-title">Validation</h2>
      <p>
        <Badge variant={mode === 'final' ? 'resolved' : 'warning'} dot>Optical: {mode ?? 'not traced'}</Badge>{' '}
        <Badge variant={status === 'approved' ? 'resolved' : status === 'rejected' ? 'critical' : 'default'} dot>
          Approval: {status}
        </Badge>
      </p>
      {opticalVerdict?.reason ? <p>{String(opticalVerdict.reason)}</p> : null}
      {rows.length === 0 ? <p>No critical findings or warnings.</p> :
        <ul aria-label="Validation findings" style={{ maxHeight: 220, overflowY: 'auto', paddingLeft: 18 }}>
          {rows.slice(0, 200).map((r, i) => {
            const message = <><strong>{String(r.Severity)}</strong> {String(r.Code ?? '')}: {String(r.Message ?? '')}</>;
            const { Longitude: lng, Latitude: lat } = r;
            const hasLocation = typeof lng === 'number' && Math.abs(lng) <= 180
              && typeof lat === 'number' && Math.abs(lat) <= 90;
            return <li key={i}>{hasLocation
              ? <Link to={`/network?fttxRun=${encodeURIComponent(run.id)}&findingLng=${lng}&findingLat=${lat}`}>{message}</Link>
              : message}</li>;
          })}
        </ul>}
    </section>

    {underground && alternativeRows.length > 0 && <section aria-labelledby="alternatives-title">
      <h2 id="alternatives-title">Network alternatives evaluated</h2>
      <div style={{ overflowX: 'auto' }}>
        <table aria-label="Network alternatives">
          <thead><tr>{['Rank', 'Alternative', 'Feasible', 'Total', 'New duct (m)', 'Crossings', 'Reused (m)', 'Violations'].map(h => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{alternativeRows.map((r, i) => <tr key={i} data-selected={r.Selected ? 'true' : undefined} style={r.Selected ? { fontWeight: 600 } : undefined}>
            <td>{String(r.Rank)}</td><td>{String(r.Alternative)}{r.Selected ? ' (selected)' : ''}</td>
            <td>{r.Feasible ? 'yes' : 'no'}</td><td>{String(r.Total)} {String(r.Currency ?? '')}</td>
            <td>{String(r.New_Duct_m)}</td><td>{String(r.Crossings)}</td><td>{String(r.Reused_Duct_m)}</td>
            <td>{String(r.Violations ?? '')}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p style={{ fontSize: 12 }}>The best of the alternatives evaluated under the run's profile; not a proven optimum.</p>
      {costRows.TOTAL && <p>Total: {String(costRows.TOTAL.Total)} {String(costRows.TOTAL.Currency ?? '')}
        {costRows.PER_HOMEPASS?.Total != null && <> · per served homepass: {String(costRows.PER_HOMEPASS.Total)}</>}
        {String(costRows.TOTAL.Description ?? '').includes('incomplete') && ' (incomplete: some rates are missing)'}</p>}
    </section>}

    {underground && <section aria-labelledby="downloads-title">
      <h2 id="downloads-title">Reports</h2>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {DOWNLOADS.map(([kind, label]) => <Button key={kind} variant="secondary" size="sm"
          onClick={() => download.mutate(kind)} disabled={download.isPending}>{label} (CSV)</Button>)}
      </div>
    </section>}

    <section aria-labelledby="approval-title">
      <h2 id="approval-title">Approval</h2>
      {blockers.length > 0 && <ul aria-label="Why approval is not available">{blockers.map(b => <li key={b}>{b}</li>)}</ul>}
      {criticals.length > 0 && <details><summary>Unresolved criticals</summary>
        <ul>{criticals.slice(0, 100).map((c, i) => <li key={i}>{c}</li>)}</ul></details>}
      {status !== 'approved' && <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'flex-end' }}>
        <Input label="Decision note" value={note} onChange={setNote} maxLength={2000} />
        <Button variant="primary" onClick={() => decide.mutate('approve')} disabled={approveBlocked || decide.isPending}>Approve</Button>
        <Button variant="secondary" onClick={() => decide.mutate('reject')} disabled={ownRun || decide.isPending}>Reject</Button>
      </div>}
      {status === 'approved' && <p>Approved{run.approved_at ? ` on ${new Date(run.approved_at).toLocaleString()}` : ''}. The run is now read-only.</p>}
    </section>
  </div>;
}
