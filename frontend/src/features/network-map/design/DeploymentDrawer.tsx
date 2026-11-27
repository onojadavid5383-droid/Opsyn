// ============================================================
// OPSYN DESIGN — deployment (Network GIS Phase 10).
//   Start     only through the approval gate (design + BOQ approved): the
//             rows go to construction, their designed geometry is kept
//   Progress  one bar through the build (not installed → installed →
//             testing → verified; the map rings use the same colours),
//             FATs installed x / y, cable installed / planned, per FDT
//   Field     choose devices / cables (filter by state), then install /
//             test / verify / fail (a failed test needs a note); the
//             server allows only legal lifecycle steps and says which
//             it refused and why
//   As-built  click where a device really went, or along a cable's real
//             route; the variance table compares it with the design
//   Promote   when everything is verified: the SAME rows become the live
//             network (confirmed first; it can't be undone)
// ============================================================

import { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, CircleDot, HardHat, MapPin, Rocket, Route, Tag, X } from 'lucide-react';
import type { Design, DeploymentAction, DeploymentAdvanceResult, DeploymentItem, EvidenceFile, DeploymentProgress, FieldDefect, FieldSubmission, InspectionOverview, ItemQuality, NetLifecycleStatus, PackageProposal } from '@shared';
import { designApi } from '../../../api/design.api';
import { DEPLOY_STEPS } from './DeploymentLayer';
import { designError } from './designFormat';
import { useDeployment, useDeploymentAction, useDeploymentQuantities, useDesignFeatures, usePackageProposals } from './designQueries';
import { useDesignMapStore } from './designStore';
import d from './Design.module.css';

type Row = { kind: 'asset' | 'cable'; id: string; code: string; type: string; state: NetLifecycleStatus };

const ACTIONS: { action: DeploymentAction; label: string }[] = [
  { action: 'install', label: 'Installed' },
  { action: 'test', label: 'Testing' },
  { action: 'verify', label: 'Verified' },
];

function km(m: number): string {
  return m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`;
}

function Bar({ states, items }: { states: Partial<Record<NetLifecycleStatus, number>>; items: number }) {
  return (
    <div className={d.deployBar} role="img"
      aria-label={DEPLOY_STEPS.map(s => `${s.label} ${states[s.state] ?? 0}`).join(', ')}>
      {DEPLOY_STEPS.map(s => (states[s.state] ?? 0) > 0 && (
        <span key={s.state} style={{ flexGrow: states[s.state], background: s.color }} title={`${s.label}: ${states[s.state]}`} />
      ))}
      {items === 0 && <span style={{ flexGrow: 1 }} />}
    </div>
  );
}

function AsBuiltCard({ designId }: { designId: string }) {
  const { asbuilt, setAsBuilt } = useDesignMapStore();
  // chunk 3.2: one operation id per capture, so a retried tap returns the same submission instead of a duplicate
  const opId = useMemo(() => (asbuilt ? `asbuilt-${asbuilt.id}-${Date.now().toString(36)}` : null), [asbuilt?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = useDeploymentAction(designId, (a: NonNullable<typeof asbuilt>) => designApi.asBuilt(designId, {
    kind: a.kind, id: a.id, client_op_id: opId,
    geometry: a.kind === 'asset' ? { type: 'Point', coordinates: a.points[0] } : { type: 'LineString', coordinates: a.points },
  }));
  if (!asbuilt) return null;
  const enough = asbuilt.kind === 'asset' ? asbuilt.points.length === 1 : asbuilt.points.length >= 2;
  return (
    <div className={d.outcome} data-tone="ok" role="status">
      <p><strong>As-built: <code>{asbuilt.code}</code></strong></p>
      <p className={d.blockNote}>
        {asbuilt.kind === 'asset' ? 'Click where it was really installed.' : 'Click along the route the cable really takes, end to end.'}
        {' '}{asbuilt.points.length} {asbuilt.points.length === 1 ? 'point' : 'points'}.
      </p>
      <div className={d.choiceBtns}>
        <button type="button" className={d.miniBtn} data-strong disabled={!enough || save.isPending}
          onClick={() => save.mutate(asbuilt, { onSuccess: () => setAsBuilt(null) })}>
          {save.isPending ? 'Submitting…' : 'Submit as-built for review'}
        </button>
        {asbuilt.kind === 'cable' && asbuilt.points.length > 0 && (
          <button type="button" className={d.miniBtn} onClick={() => setAsBuilt({ ...asbuilt, points: asbuilt.points.slice(0, -1) })}>
            Undo point
          </button>
        )}
        <button type="button" className={d.miniBtn} onClick={() => setAsBuilt(null)}>Cancel</button>
      </div>
      {save.isError && <p className={d.err} role="alert">{designError(save.error)}</p>}
    </div>
  );
}

function FieldUpdates({ designId }: { designId: string }) {
  const ws = useDesignFeatures(designId);
  const setAsBuilt = useDesignMapStore(s => s.setAsBuilt);
  const [filter, setFilter] = useState<NetLifecycleStatus | 'ALL'>('ALL');
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [failing, setFailing] = useState(false);
  const [note, setNote] = useState('');
  const [outcome, setOutcome] = useState<DeploymentAdvanceResult | null>(null);
  const advance = useDeploymentAction(designId,
    (b: { items: DeploymentItem[]; action: DeploymentAction; note?: string | null; override_reason?: string | null }) => designApi.advance(designId, b));

  const rows: Row[] = useMemo(() => (ws.data?.features ?? []).map(f => {
    const p = f.properties as Record<string, string>;
    return { kind: p.kind as Row['kind'], id: String(p.id), code: String(p.asset_code),
             type: String(p.kind === 'asset' ? p.asset_type : p.cable_category), state: p.lifecycle_status as NetLifecycleStatus };
  }).sort((a, b) => a.kind.localeCompare(b.kind) || a.code.localeCompare(b.code)), [ws.data]);
  const shown = filter === 'ALL' ? rows : rows.filter(r => r.state === filter);
  const chosen = rows.filter(r => picked.has(r.id));
  const allShown = shown.length > 0 && shown.every(r => picked.has(r.id));

  const toggle = (id: string) => setPicked(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const [override, setOverride] = useState('');                 // chunk 3.4: administrators only, recorded
  // chunk C.9: the id on the installed device, entered by the field engineer; reviewed like any submission
  const [deviceFor, setDeviceFor] = useState<Row | null>(null);
  const [deviceId, setDeviceId] = useState('');
  const deviceOp = useMemo(() => (deviceFor ? `deviceid-${deviceFor.id}-${Date.now().toString(36)}` : null), [deviceFor?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const saveDeviceId = useDeploymentAction(designId, (b: { target_id: string; device_id: string }) =>
    designApi.submitDeviceId(designId, { ...b, client_op_id: deviceOp }));
  const run = (action: DeploymentAction, why?: string) => advance.mutate(
    { items: chosen.map(r => ({ kind: r.kind, id: r.id })), action, note: why ?? null,
      override_reason: action === 'verify' && override.trim() ? override.trim() : null },
    { onSuccess: res => { setOutcome(res); setPicked(new Set()); setFailing(false); setNote(''); } },
  );

  return (
    <section className={d.boqGroup} aria-label="Field updates">
      <h3><HardHat size={14} aria-hidden /> Field updates <span className={d.groupN}>{chosen.length} chosen</span></h3>
      <div className={d.chips} role="radiogroup" aria-label="Show">
        {[{ state: 'ALL' as const, label: 'All' }, ...DEPLOY_STEPS].map(s => (
          <button key={s.state} type="button" role="radio" className={d.chip} aria-checked={filter === s.state}
            onClick={() => setFilter(s.state)}>
            {s.label} {s.state === 'ALL' ? rows.length : rows.filter(r => r.state === s.state).length}
          </button>
        ))}
      </div>
      <div className={d.itemScroll}>
        <table className={d.boqTable}>
          <thead>
            <tr>
              <th scope="col"><input type="checkbox" aria-label="Choose all shown" checked={allShown}
                onChange={() => setPicked(s => { const n = new Set(s); for (const r of shown) { if (allShown) n.delete(r.id); else n.add(r.id); } return n; })} /></th>
              <th scope="col">Code</th><th scope="col">State</th><th scope="col"><span className="sr-only">As-built</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.map(r => {
              const step = DEPLOY_STEPS.find(s => s.state === r.state);
              return (
                <tr key={r.id}>
                  <td><input type="checkbox" aria-label={`Choose ${r.code}`} checked={picked.has(r.id)} onChange={() => toggle(r.id)} /></td>
                  <td><code>{r.code}</code> <span className={d.pieces}>{r.type.replace(/_/g, ' ').toLowerCase()}</span></td>
                  <td><span className={d.stateMark} style={{ ['--c' as string]: step?.color ?? '#94A3B8' }} />{step?.label ?? r.state.toLowerCase()}</td>
                  <td className={d.num}>
                    {r.state !== 'CONSTRUCTION' && (
                      <button type="button" className={d.linkish} title="Record where it was really installed"
                        onClick={() => setAsBuilt({ kind: r.kind, id: r.id, code: r.code, points: [] })}>
                        {r.kind === 'asset' ? <MapPin size={12} aria-hidden /> : <Route size={12} aria-hidden />} As-built
                      </button>
                    )}
                    {r.state !== 'CONSTRUCTION' && r.kind === 'asset' && (
                      <button type="button" className={d.linkish} title="Record the id on the installed device"
                        aria-label={`Device id on site for ${r.code}`}
                        onClick={() => { setDeviceFor(r); setDeviceId(''); saveDeviceId.reset(); }}>
                        <Tag size={12} aria-hidden /> Device id
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {deviceFor && (
        <form aria-label="Device id on site" className={d.releaseBox}
          onSubmit={e => { e.preventDefault(); if (deviceId.trim()) saveDeviceId.mutate({ target_id: deviceFor.id, device_id: deviceId.trim() }, { onSuccess: () => { setDeviceFor(null); setDeviceId(''); } }); }}>
          <p><strong>Device id on site: <code>{deviceFor.code}</code></strong></p>
          <p className={d.blockNote}>The id written on the installed device. Once a reviewer accepts it, it replaces the proposed code, which is kept as its project reference.</p>
          <label htmlFor="device-id-on-site">Device id</label>
          <input id="device-id-on-site" className={d.textarea} value={deviceId} onChange={e => setDeviceId(e.target.value)} maxLength={100}
            autoComplete="off" spellCheck={false} placeholder="e.g. LAG-FAT-10231" />
          <div className={d.choiceBtns}>
            <button type="submit" className={d.miniBtn} data-strong disabled={!deviceId.trim() || saveDeviceId.isPending}>
              {saveDeviceId.isPending ? 'Submitting…' : 'Submit for review'}
            </button>
            <button type="button" className={d.miniBtn} onClick={() => setDeviceFor(null)}>Cancel</button>
          </div>
          {saveDeviceId.isError && <p className={d.err} role="alert">{designError(saveDeviceId.error)}</p>}
        </form>
      )}
      {!failing ? (
        <div className={d.choiceBtns}>
          <span className={d.historyMeta}>Mark as</span>
          {ACTIONS.map(a => (
            <button key={a.action} type="button" className={d.miniBtn} disabled={!chosen.length || advance.isPending}
              onClick={() => run(a.action)}>{a.label}</button>
          ))}
          <button type="button" className={d.miniBtn} data-danger disabled={!chosen.length || advance.isPending}
            onClick={() => setFailing(true)}>Failed test…</button>
          <label className={d.fieldLabel} htmlFor="dp-override" style={{ width: '100%' }}>
            Verify override reason (administrators verifying their own installation)
          </label>
          <input id="dp-override" className={d.textarea} value={override} onChange={e => setOverride(e.target.value)} />
        </div>
      ) : (
        <div className={d.choice} style={{ margin: 0 }}>
          <label className={d.fieldLabel} htmlFor="dp-fail">What failed? It goes back to installed for rework.</label>
          <textarea id="dp-fail" className={d.textarea} rows={2} value={note} onChange={e => setNote(e.target.value)} />
          <div className={d.choiceBtns}>
            <button type="button" className={d.miniBtn} data-danger disabled={!note.trim() || advance.isPending}
              onClick={() => run('fail', note.trim())}>Record the failure</button>
            <button type="button" className={d.miniBtn} onClick={() => setFailing(false)}>Cancel</button>
          </div>
        </div>
      )}
      {outcome && (
        <div className={d.outcome} data-tone={outcome.refused.length ? 'bad' : 'ok'} role="status">
          <p>{outcome.changed.length} updated{outcome.refused.length ? `, ${outcome.refused.length} not` : ''}.</p>
          {outcome.refused.length > 0 && (
            <ul>{outcome.refused.slice(0, 8).map(r => <li key={r.code}><code>{r.code}</code>: {r.reason}</li>)}</ul>
          )}
        </div>
      )}
      {advance.isError && <p className={d.err} role="alert">{designError(advance.error)}</p>}
    </section>
  );
}

async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const h = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(h)).map(b => b.toString(16).padStart(2, '0')).join('');
}

/** chunk 3.4: what each item must pass before it can be verified, and the evidence that makes a test count */
/** Hand a downloaded file to the browser's save dialog */
function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function fileSize(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : bytes >= 1024 ? `${Math.round(bytes / 1024)} KB` : `${bytes} B`;
}

/**
 * U14: the complete evidence files of a test, an inspection or a fix. The project's assigned department and people
 * (and the uploader, and administrators) can download each one; anyone else sees the names and why they can't.
 */
export function EvidenceFiles({ designId, files, canDownload }: { designId: string; files: EvidenceFile[] | undefined; canDownload: boolean }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!files?.length) return null;
  const download = async (f: EvidenceFile) => {
    setBusy(f.id); setError(null);
    try {
      saveBlob(await designApi.downloadEvidence(designId, f.id), f.filename);
    } catch (e) {
      const status = (e as { response?: { status?: number } }).response?.status;
      setError(status === 403 ? "Only the project's assigned department and people can download evidence."
        : `${f.filename} could not be downloaded.`);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className={d.muted} role="group" aria-label="Evidence files">
      {files.map(f => canDownload ? (
        <button key={f.id} type="button" className={d.linkish} disabled={busy === f.id} onClick={() => void download(f)}
          aria-label={`Download ${f.filename}`}>
          {busy === f.id ? 'Downloading…' : `Download ${f.filename}`} ({fileSize(f.size_bytes)})
        </button>
      ) : (
        <span key={f.id}>{f.filename} ({fileSize(f.size_bytes)}) </span>
      ))}
      {!canDownload && <span>· only the project's assigned department and people can download evidence</span>}
      {error && <p className={d.err} role="alert">{error}</p>}
    </div>
  );
}

function TestsAndEvidence({ designId, items, canDownload, canRecord }: { designId: string; items: ItemQuality[]; canDownload: boolean; canRecord: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const [f, setF] = useState({ test_kind: '', result: 'PASS' as 'PASS' | 'FAIL', value: '', note: '' });
  const [file, setFile] = useState<File | null>(null);
  const record = useDeploymentAction(designId, async (it: ItemQuality) => {
    const t = await designApi.recordTest(designId, {
      kind: it.kind, id: it.id, test_kind: f.test_kind, result: f.result,
      reading: f.value.trim() ? { value: f.value.trim() } : null, note: f.note.trim() || null,
    });
    if (file) {
      const buf = await file.arrayBuffer();
      const e = await designApi.declareEvidence(designId, {
        kind: it.kind, id: it.id, filename: file.name, content_type: file.type || 'application/octet-stream',
        size_bytes: buf.byteLength, sha256: await sha256Hex(buf), test_id: t.id,
      });
      await designApi.uploadEvidence(designId, e.id, buf);
    }
    return t;
  });
  return (
    <section className={d.boqGroup} aria-label="Tests and evidence">
      <h3>Tests and evidence</h3>
      <p className={d.blockNote}>An item is verified only when each required test has passed with its evidence uploaded, and by someone
        other than whoever installed it.</p>
      <ul className={d.submissionList}>
        {items.map(it => (
          <li key={it.id} aria-label={`Tests for ${it.code}`}>
            <p><strong><code>{it.code}</code></strong> · needs {it.required.join(', ')}</p>
            <p className={d.muted}>
              {it.missing.length ? `Missing: ${it.missing.join('; ')}` : 'Ready to verify'}
              {it.verify_override_reason && ` · verified by override: ${it.verify_override_reason}`}
            </p>
            {it.tests.length > 0 && (
              <p className={d.muted}>{it.tests.map(t => `${t.test_kind} ${t.result}${t.evidence ? ` (${t.evidence} evidence)` : ''}`).join(' · ')}</p>
            )}
            <EvidenceFiles designId={designId} files={it.tests.flatMap(t => t.files ?? [])} canDownload={canDownload} />
            {!canRecord ? null : open !== it.id ? (
              <button type="button" className={d.miniBtn} onClick={() => {
                setOpen(it.id); setFile(null); setF({ test_kind: it.required[0] ?? '', result: 'PASS', value: '', note: '' });
              }}>Record a test…</button>
            ) : (
              <form aria-label={`Record a test for ${it.code}`} onSubmit={e => {
                e.preventDefault();
                record.mutate(it, { onSuccess: () => setOpen(null) });
              }}>
                <label className={d.fieldLabel} htmlFor={`tk-${it.id}`}>Test</label>
                <select id={`tk-${it.id}`} className={d.textarea} value={f.test_kind} onChange={e => setF(v => ({ ...v, test_kind: e.target.value }))}>
                  {it.required.map(k => <option key={k} value={k}>{k}</option>)}
                </select>
                <label className={d.fieldLabel} htmlFor={`tr-${it.id}`}>Result</label>
                <select id={`tr-${it.id}`} className={d.textarea} value={f.result} onChange={e => setF(v => ({ ...v, result: e.target.value as 'PASS' | 'FAIL' }))}>
                  <option value="PASS">Pass</option><option value="FAIL">Fail</option>
                </select>
                <label className={d.fieldLabel} htmlFor={`tv-${it.id}`}>Reading (optional)</label>
                <input id={`tv-${it.id}`} className={d.textarea} value={f.value} onChange={e => setF(v => ({ ...v, value: e.target.value }))} />
                {f.result === 'FAIL' && (<>
                  <label className={d.fieldLabel} htmlFor={`tn-${it.id}`}>What failed?</label>
                  <input id={`tn-${it.id}`} className={d.textarea} value={f.note} onChange={e => setF(v => ({ ...v, note: e.target.value }))} />
                </>)}
                <label className={d.fieldLabel} htmlFor={`te-${it.id}`}>Evidence (photo or file)</label>
                <input id={`te-${it.id}`} type="file" onChange={e => setFile(e.target.files?.[0] ?? null)} />
                <div className={d.choiceBtns}>
                  <button type="submit" className={d.miniBtn} data-strong disabled={!f.test_kind || record.isPending}>
                    {record.isPending ? 'Saving…' : 'Save test'}
                  </button>
                  <button type="button" className={d.miniBtn} onClick={() => setOpen(null)}>Cancel</button>
                </div>
              </form>
            )}
          </li>
        ))}
      </ul>
      {record.isError && <p className={d.err} role="alert">{designError(record.error)}</p>}
    </section>
  );
}

const KIND_LABEL: Record<FieldSubmission['kind'], string> = {
  ASSET_POSITION: 'Device position', CABLE_ROUTE: 'Cable route', SUBSTITUTION: 'Substitution', CONNECTION: 'Connection',
  DEVICE_ID: 'Device id on site',
};

function measured(s: FieldSubmission): string | null {
  const m = s.measure;
  if (!m) return null;
  if (m.measure === 'scope') return 'A change of scope: it needs an approved variation';
  if (m.measure === 'device_id') return 'Its identity: no variation needed';
  const label = m.measure === 'moved_m' ? 'Moved' : 'Length changed by';
  return `${label} ${m.value} m (tolerance ${m.limit} m)`;
}

function what(s: FieldSubmission): string {
  if (s.kind === 'CONNECTION') return `${s.payload.change === 'add' ? 'Add' : 'Remove'} a connection`;
  if (s.kind === 'DEVICE_ID') return `Its id on site is ${String(s.payload.device_id)}; it replaces the proposed code`;
  if (s.kind === 'SUBSTITUTION') {
    const parts = [s.payload.name && `name ${String(s.payload.name)}`, s.payload.capacity != null && `capacity ${String(s.payload.capacity)}`,
      s.payload.attributes && Object.entries(s.payload.attributes as Record<string, unknown>).map(([k, v]) => `${k} ${String(v)}`).join(', ')]
      .filter(Boolean);
    return `${parts.join('; ')}${s.payload.reason ? ` (why: ${String(s.payload.reason)})` : ''}`;
  }
  return s.kind === 'CABLE_ROUTE' ? 'Where the cable really runs' : 'Where it was really installed';
}

/** chunk 3.2: field submissions -- nothing changes on the design until one is accepted */
function FieldSubmissions({ designId, items, canReview }: { designId: string; items: FieldSubmission[]; canReview: boolean }) {
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const accept = useDeploymentAction(designId, (sid: string) => designApi.acceptSubmission(designId, sid, null));
  const reject = useDeploymentAction(designId, (a: { sid: string; note: string }) => designApi.rejectSubmission(designId, a.sid, a.note));
  const pending = items.filter(s => s.status === 'SUBMITTED');
  const [varying, setVarying] = useState<string | null>(null);
  const [vf, setVf] = useState({ reason: '', cost: '', days: '' });
  const raise = useDeploymentAction(designId, (a: { sid: string }) => designApi.raiseVariation(designId, a.sid, {
    reason: vf.reason.trim(), cost_impact: vf.cost.trim() || null, schedule_impact_days: vf.days.trim() ? Number(vf.days) : null,
  }));
  return (
    <section className={d.boqGroup} aria-label="Field submissions">
      <h3>Field submissions {pending.length > 0 && <span className={d.count}>{pending.length} to review</span>}</h3>
      <p className={d.blockNote}>What the field reports changes the design only when it is accepted.</p>
      <ul className={d.submissionList}>
        {items.map(s => (
          <li key={s.id} data-status={s.status} aria-label={`${KIND_LABEL[s.kind]}${s.target_code ? ` ${s.target_code}` : ''}`}>
            <p><strong>{KIND_LABEL[s.kind]}</strong>{s.target_code && <> · <code>{s.target_code}</code></>} — {what(s)}</p>
            <p className={d.muted}>
              {s.status === 'SUBMITTED' ? 'Awaiting review' : s.status === 'ACCEPTED' ? 'Accepted' : `Rejected: ${s.review_note}`}
              {s.stale && <strong className={d.err}> · Changed since it was captured: reject it and capture it again</strong>}
            </p>
            {measured(s) && <p className={d.muted}>{measured(s)}</p>}
            {s.needs_variation && s.status === 'SUBMITTED' && (
              <p className={d.muted} aria-label="Variation">
                {!s.variation ? 'Outside tolerance: raise a variation before it can be accepted.'
                  : s.variation.status === 'APPROVED' ? `Variation ${s.variation.revision} approved`
                  : s.variation.status === 'PENDING' ? `Variation ${s.variation.revision} is in review (see Review)`
                  : `Variation ${s.variation.revision} ${s.variation.status.toLowerCase()}: raise a new one or reject the submission`}
              </p>
            )}
            {canReview && s.status === 'SUBMITTED' && rejecting !== s.id && (
              <div className={d.choiceBtns}>
                <button type="button" className={d.miniBtn} data-strong
                  disabled={accept.isPending || s.stale || (!!s.needs_variation && s.variation?.status !== 'APPROVED')}
                  onClick={() => accept.mutate(s.id)}>Accept</button>
                {s.needs_variation && (!s.variation || ['REJECTED', 'WITHDRAWN'].includes(s.variation.status)) && (
                  <button type="button" className={d.miniBtn} onClick={() => { setVarying(s.id); setVf({ reason: '', cost: '', days: '' }); }}>
                    Raise variation…
                  </button>
                )}
                <button type="button" className={d.miniBtn} onClick={() => { setRejecting(s.id); setReason(''); }}>Reject…</button>
              </div>
            )}
            {varying === s.id && (
              <form aria-label="Raise variation" onSubmit={e => {
                e.preventDefault();
                if (vf.reason.trim()) raise.mutate({ sid: s.id }, { onSuccess: () => setVarying(null) });
              }}>
                <label className={d.fieldLabel} htmlFor={`vr-${s.id}`}>Why is the change needed?</label>
                <input id={`vr-${s.id}`} className={d.textarea} value={vf.reason} onChange={e => setVf(v => ({ ...v, reason: e.target.value }))} />
                <label className={d.fieldLabel} htmlFor={`vc-${s.id}`}>Cost impact (optional)</label>
                <input id={`vc-${s.id}`} className={d.textarea} inputMode="decimal" value={vf.cost} onChange={e => setVf(v => ({ ...v, cost: e.target.value }))} />
                <label className={d.fieldLabel} htmlFor={`vd-${s.id}`}>Schedule impact in days (optional)</label>
                <input id={`vd-${s.id}`} className={d.textarea} inputMode="numeric" value={vf.days} onChange={e => setVf(v => ({ ...v, days: e.target.value }))} />
                <div className={d.choiceBtns}>
                  <button type="submit" className={d.miniBtn} data-strong disabled={!vf.reason.trim() || raise.isPending}>Raise variation</button>
                  <button type="button" className={d.miniBtn} onClick={() => setVarying(null)}>Cancel</button>
                </div>
              </form>
            )}
            {rejecting === s.id && (
              <form aria-label="Reject submission" onSubmit={e => {
                e.preventDefault();
                if (reason.trim()) reject.mutate({ sid: s.id, note: reason.trim() }, { onSuccess: () => setRejecting(null) });
              }}>
                <label className={d.fieldLabel} htmlFor={`rj-${s.id}`}>Why is it rejected?</label>
                <input id={`rj-${s.id}`} className={d.textarea} value={reason} onChange={e => setReason(e.target.value)} />
                <div className={d.choiceBtns}>
                  <button type="submit" className={d.miniBtn} data-strong disabled={!reason.trim() || reject.isPending}>Reject</button>
                  <button type="button" className={d.miniBtn} onClick={() => setRejecting(null)}>Cancel</button>
                </div>
              </form>
            )}
          </li>
        ))}
      </ul>
      {(accept.isError || reject.isError || raise.isError) && (
        <p className={d.err} role="alert">{designError(accept.error ?? reject.error ?? raise.error)}</p>
      )}
    </section>
  );
}

async function attach(designId: string, file: File, link: { inspection_id?: string; defect_id?: string }): Promise<void> {
  const buf = await file.arrayBuffer();
  const e = await designApi.declareCheckEvidence(designId, {
    filename: file.name, content_type: file.type || 'application/octet-stream', size_bytes: buf.byteLength,
    sha256: await sha256Hex(buf), ...link,
  });
  await designApi.uploadEvidence(designId, e.id, buf);
}

const DEFECT_STATE: Record<FieldDefect['status'], string> = { OPEN: 'open', FIXED: 'fixed, to verify', VERIFIED: 'fix verified', WAIVED: 'waived' };

/**
 * Chunk 4.3: the package's inspections (DC-38: a passed FINAL inspection with evidence, by someone other than whoever
 * accepts) and its defects (DC-39: a BLOCKING defect blocks acceptance until its fix -- note and evidence -- is verified by
 * someone other than the fixer, or an approver waives it with a reason).
 */
export function InspectionsAndDefects({ designId, data, open, canDownload = false, pkg }: { designId: string; data: InspectionOverview; open: boolean; canDownload?: boolean; pkg?: string | null }) {
  const [ins, setIns] = useState({ kind: data.required[0] ?? 'FINAL', result: 'PASS' as 'PASS' | 'FAIL', note: '' });
  const [insFile, setInsFile] = useState<File | null>(null);
  const [raising, setRaising] = useState(false);
  const [df, setDf] = useState({ severity: 'BLOCKING' as 'BLOCKING' | 'MINOR', description: '' });
  const [acting, setActing] = useState<{ id: string; action: 'fix' | 'waive' } | null>(null);
  const [actNote, setActNote] = useState('');
  const [actFile, setActFile] = useState<File | null>(null);
  const inspect = useDeploymentAction(designId, async () => {
    const r = await designApi.recordInspection(designId, { kind: ins.kind, result: ins.result, note: ins.note.trim() || null }, pkg);
    if (insFile) await attach(designId, insFile, { inspection_id: r.id });
    return r;
  });
  const raise = useDeploymentAction(designId, () => designApi.raiseDefect(designId, { severity: df.severity, description: df.description.trim() }, pkg));
  const act = useDeploymentAction(designId, async (a: { id: string; action: 'fix' | 'verify' | 'waive' }) => {
    if (a.action === 'fix' && actFile) await attach(designId, actFile, { defect_id: a.id });
    return designApi.defectAction(designId, a.id, a.action, a.action === 'verify' ? null : actNote.trim());
  });
  const err = inspect.error ?? raise.error ?? act.error;
  return (
    <section className={d.boqGroup} aria-label="Inspections and defects">
      <h3>Inspections and defects</h3>
      <p className={d.blockNote}>
        {data.missing.length ? `Still needed: ${data.missing.join('; ')}.` : 'Required inspections are complete.'}
        {data.open_blocking > 0 && ` ${data.open_blocking} blocking defect${data.open_blocking === 1 ? '' : 's'} open or not verified.`}
        {' '}Whoever accepts can't be the one who recorded the inspection.
      </p>
      {data.inspections.length > 0 && (
        <ul className={d.submissionList} aria-label="Inspections">
          {data.inspections.map(i => (
            <li key={i.id} aria-label={`${i.kind} inspection ${i.result}`}>
              <p><strong>{i.kind}</strong> · {i.result === 'PASS' ? 'passed' : 'failed'} · {i.inspected_by ?? 'someone'} ·{' '}
                {new Date(i.inspected_at).toLocaleString()} · {i.evidence ? `${i.evidence} evidence` : 'no evidence yet'}</p>
              {i.note && <p className={d.muted}>{i.note}</p>}
              <EvidenceFiles designId={designId} files={i.files} canDownload={canDownload} />
            </li>
          ))}
        </ul>
      )}
      {open && (
        <form aria-label="Record an inspection" className={d.releaseBox} onSubmit={e => {
          e.preventDefault();
          inspect.mutate(undefined, { onSuccess: () => { setIns(v => ({ ...v, note: '' })); setInsFile(null); } });
        }}>
          <label className={d.fieldLabel} htmlFor="ins-kind">Inspection</label>
          <select id="ins-kind" className={d.textarea} value={ins.kind} onChange={e => setIns(v => ({ ...v, kind: e.target.value }))}>
            {data.required.map(k => <option key={k} value={k}>{k}</option>)}
          </select>
          <label className={d.fieldLabel} htmlFor="ins-result">Result</label>
          <select id="ins-result" className={d.textarea} value={ins.result} onChange={e => setIns(v => ({ ...v, result: e.target.value as 'PASS' | 'FAIL' }))}>
            <option value="PASS">Pass</option><option value="FAIL">Fail</option>
          </select>
          <label className={d.fieldLabel} htmlFor="ins-note">{ins.result === 'FAIL' ? 'What failed?' : 'Note (optional)'}</label>
          <input id="ins-note" className={d.textarea} value={ins.note} onChange={e => setIns(v => ({ ...v, note: e.target.value }))} />
          <label className={d.fieldLabel} htmlFor="ins-file">Evidence (photo or report)</label>
          <input id="ins-file" type="file" onChange={e => setInsFile(e.target.files?.[0] ?? null)} />
          <button type="submit" className={d.miniBtn} data-strong disabled={inspect.isPending || (ins.result === 'FAIL' && !ins.note.trim())}>
            {inspect.isPending ? 'Saving…' : 'Record inspection'}
          </button>
        </form>
      )}

      <h4>Defects</h4>
      {data.defects.length === 0 && <p className={d.muted}>No defects recorded.</p>}
      <ul className={d.submissionList} aria-label="Defects">
        {data.defects.map(f => (
          <li key={f.id} data-status={f.status} aria-label={`${f.severity === 'BLOCKING' ? 'Blocking' : 'Minor'} defect: ${f.description}`}>
            <p><strong>{f.severity === 'BLOCKING' ? 'Blocking' : 'Minor'}</strong>{f.target_code && <> · <code>{f.target_code}</code></>} — {f.description}</p>
            <p className={d.muted}>
              {DEFECT_STATE[f.status]}{f.raised_by && ` · raised by ${f.raised_by}`}
              {f.fix_note && ` · fix: ${f.fix_note} (${f.fixed_by ?? 'someone'}, ${f.evidence} evidence)`}
              {f.verified_by && ` · verified by ${f.verified_by}`}
              {f.waive_reason && ` · waived by ${f.waived_by ?? 'someone'}: ${f.waive_reason}`}
            </p>
            <EvidenceFiles designId={designId} files={f.files} canDownload={canDownload} />
            {open && (f.status === 'OPEN' || f.status === 'FIXED') && acting?.id !== f.id && (
              <div className={d.choiceBtns}>
                {f.status === 'OPEN' && (
                  <button type="button" className={d.miniBtn} onClick={() => { setActing({ id: f.id, action: 'fix' }); setActNote(''); setActFile(null); }}>Record fix…</button>
                )}
                {f.status === 'FIXED' && (
                  <button type="button" className={d.miniBtn} data-strong disabled={act.isPending} onClick={() => act.mutate({ id: f.id, action: 'verify' })}>Verify fix</button>
                )}
                <button type="button" className={d.miniBtn} onClick={() => { setActing({ id: f.id, action: 'waive' }); setActNote(''); }}>Waive…</button>
              </div>
            )}
            {acting?.id === f.id && (
              <form aria-label={acting.action === 'fix' ? 'Record fix' : 'Waive defect'} onSubmit={e => {
                e.preventDefault();
                act.mutate({ id: f.id, action: acting.action }, { onSuccess: () => setActing(null) });
              }}>
                <label className={d.fieldLabel} htmlFor={`act-${f.id}`}>{acting.action === 'fix' ? 'How was it fixed?' : 'Why is it waived?'}</label>
                <input id={`act-${f.id}`} className={d.textarea} value={actNote} onChange={e => setActNote(e.target.value)} />
                {acting.action === 'fix' && (<>
                  <label className={d.fieldLabel} htmlFor={`actf-${f.id}`}>Evidence of the fix</label>
                  <input id={`actf-${f.id}`} type="file" onChange={e => setActFile(e.target.files?.[0] ?? null)} />
                </>)}
                <div className={d.choiceBtns}>
                  <button type="submit" className={d.miniBtn} data-strong disabled={!actNote.trim() || act.isPending || (acting.action === 'fix' && !actFile)}>
                    {acting.action === 'fix' ? 'Save fix' : 'Waive'}
                  </button>
                  <button type="button" className={d.miniBtn} onClick={() => setActing(null)}>Cancel</button>
                </div>
              </form>
            )}
          </li>
        ))}
      </ul>
      {open && (!raising ? (
        <button type="button" className={d.miniBtn} onClick={() => setRaising(true)}>Raise a defect…</button>
      ) : (
        <form aria-label="Raise a defect" className={d.releaseBox} onSubmit={e => {
          e.preventDefault();
          raise.mutate(undefined, { onSuccess: () => { setRaising(false); setDf({ severity: 'BLOCKING', description: '' }); } });
        }}>
          <label className={d.fieldLabel} htmlFor="df-sev">Severity</label>
          <select id="df-sev" className={d.textarea} value={df.severity} onChange={e => setDf(v => ({ ...v, severity: e.target.value as 'BLOCKING' | 'MINOR' }))}>
            <option value="BLOCKING">Blocking (stops acceptance)</option><option value="MINOR">Minor</option>
          </select>
          <label className={d.fieldLabel} htmlFor="df-desc">What is wrong?</label>
          <input id="df-desc" className={d.textarea} value={df.description} onChange={e => setDf(v => ({ ...v, description: e.target.value }))} />
          <div className={d.choiceBtns}>
            <button type="submit" className={d.miniBtn} data-strong disabled={!df.description.trim() || raise.isPending}>Raise defect</button>
            <button type="button" className={d.miniBtn} onClick={() => setRaising(false)}>Cancel</button>
          </div>
        </form>
      ))}
      {err && <p className={d.err} role="alert">{designError(err)}</p>}
    </section>
  );
}

/** An exact decimal quantity in its unit: metres to the centimetre, counts as they are */
function qty(v: string | null, unit: string): string {
  if (v == null) return '—';
  const n = Number(v);
  const s = n.toLocaleString('en-GB', { maximumFractionDigits: unit === 'm' ? 2 : 3 });
  return unit === 'm' ? `${s} m` : unit === 'each' ? s : `${s} ${unit}`;
}

/**
 * Chunk 4.1: what the field reported, what was verified and what was accepted as built, line by line against the
 * released BOQ baseline -- not one percentage. Reused live plant is shown as existing; a manual line's quantity that no
 * feature accounts for is marked as not measured in the field.
 */
export function Quantities({ designId, pkg }: { designId: string; pkg?: string | null }) {
  const q = useDeploymentQuantities(designId, pkg);
  const data = q.data;
  if (!data?.baseline) return null;
  const order = (k: string) => (k === 'engineering' ? 0 : 1);
  const lines = [...data.lines].sort((a, b) => order(a.kind) - order(b.kind));
  return (
    <section className={d.boqGroup} aria-label="Quantities against the baseline">
      <h3>Quantities against the baseline</h3>
      <p className={d.historyMeta}>
        Baseline {data.baseline.boq_number}
        {data.as_built ? ` · accepted as built in ${data.as_built.boq_number} (${data.as_built.status})` : ' · accepted quantities appear when the as-built is accepted'}
      </p>
      <div className={d.tableScroll}>
        <table className={d.boqTable} aria-label="Quantities by BOQ line">
          <thead><tr>
            <th scope="col">Item</th><th scope="col" className={d.num}>Baseline</th><th scope="col" className={d.num}>Reported</th>
            <th scope="col" className={d.num}>Verified</th><th scope="col" className={d.num}>Accepted</th><th scope="col" className={d.num}>Difference</th>
          </tr></thead>
          <tbody>{lines.map(l => (
            <tr key={`${l.kind}:${l.line_key}`} aria-label={`${l.code ? `${l.code} ` : ''}${l.item}`} data-kind={l.kind}>
              <td>
                {l.code && <><code>{l.code}</code>{' '}</>}{l.item}
                {l.added && <span className={d.historyMeta}> · added as built</span>}
                {l.unattributed && <span className={d.historyMeta}> · {qty(l.unattributed, l.unit)} not measured in the field</span>}
              </td>
              <td className={d.num}>{qty(l.baseline, l.unit)}</td>
              {l.existing ? (
                <td className={d.num} colSpan={4}>existing, not built</td>
              ) : (<>
                <td className={d.num}>{qty(l.reported, l.unit)}</td>
                <td className={d.num}>{qty(l.verified, l.unit)}</td>
                <td className={d.num}>{qty(l.accepted, l.unit)}</td>
                <td className={d.num} data-over={l.difference != null && Number(l.difference) > 0 || undefined}>
                  {l.difference == null ? '—' : `${Number(l.difference) > 0 ? '+' : ''}${qty(l.difference, l.unit)}`}
                </td>
              </>)}
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}

/**
 * Chunk 4.2 (DC-36): material issued to the package and returned from it, per released BOQ line, reconciled as
 * issued − returned − installed. While the package is in construction stores can issue and take back; after acceptance
 * only returns are recorded. One submission keeps one operation id until it succeeds, so a retried click can't
 * record twice.
 */
export function Materials({ designId, open, pkg }: { designId: string; open: boolean; pkg?: string | null }) {
  const q = useDeploymentQuantities(designId, pkg);
  const lines = (q.data?.lines ?? []).filter(l => l.materials && l.id);
  const [lineId, setLineId] = useState('');
  const [kind, setKind] = useState<'ISSUE' | 'RETURN'>('ISSUE');
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const opId = useRef<string | null>(null);
  const record = useDeploymentAction(designId, (b: Parameters<typeof designApi.recordMaterial>[1]) => designApi.recordMaterial(designId, b, pkg));
  if (!lines.length) return null;
  // no default line: material is never recorded against a line nobody chose
  const chosen = lines.find(l => l.id === lineId) ?? null;
  const movement = open ? kind : 'RETURN';
  const submit = () => {
    if (!chosen) return;
    opId.current ??= (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`);
    record.mutate({ boq_item_id: chosen.id!, kind: movement, quantity: amount.trim(), note: note.trim() || null, client_op_id: opId.current },
      { onSuccess: () => { opId.current = null; setAmount(''); setNote(''); } });
  };
  return (
    <section className={d.boqGroup} aria-label="Materials issued and returned">
      <h3>Materials</h3>
      <p className={d.historyMeta}>Unaccounted = issued − returned − installed. Above zero: material out that nobody has accounted for.</p>
      <div className={d.tableScroll}>
        <table className={d.boqTable} aria-label="Materials by BOQ line">
          <thead><tr>
            <th scope="col">Item</th><th scope="col" className={d.num}>Issued</th><th scope="col" className={d.num}>Returned</th>
            <th scope="col" className={d.num}>Installed</th><th scope="col" className={d.num}>Unaccounted</th>
          </tr></thead>
          <tbody>{lines.map(l => (
            <tr key={l.id!} aria-label={`${l.code ? `${l.code} ` : ''}${l.item}`}>
              <td>{l.code && <><code>{l.code}</code>{' '}</>}{l.item}</td>
              <td className={d.num}>{qty(l.materials!.issued, l.unit)}</td>
              <td className={d.num}>{qty(l.materials!.returned, l.unit)}</td>
              <td className={d.num}>{qty(l.materials!.installed, l.unit)}</td>
              <td className={d.num} data-over={Number(l.materials!.unaccounted) > 0 || undefined}>{qty(l.materials!.unaccounted, l.unit)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <form aria-label="Record material" className={d.releaseBox} onSubmit={e => { e.preventDefault(); submit(); }}>
        <label className={d.fieldLabel} htmlFor="mat-line">BOQ line</label>
        <select id="mat-line" className={d.textarea} value={chosen?.id ?? ''} onChange={e => { setLineId(e.target.value); opId.current = null; }}>
          <option value="" disabled>Choose a line…</option>
          {lines.map(l => <option key={l.id!} value={l.id!}>{l.code ? `${l.code} ` : ''}{l.item} ({l.unit})</option>)}
        </select>
        <label className={d.fieldLabel} htmlFor="mat-kind">Movement</label>
        <select id="mat-kind" className={d.textarea} value={movement} onChange={e => setKind(e.target.value as 'ISSUE' | 'RETURN')} disabled={!open}>
          {open && <option value="ISSUE">Issued from stores</option>}
          <option value="RETURN">Returned to stores</option>
        </select>
        <label className={d.fieldLabel} htmlFor="mat-qty">Quantity{chosen ? ` (${chosen.unit})` : ''}</label>
        <input id="mat-qty" className={d.textarea} inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} />
        <label className={d.fieldLabel} htmlFor="mat-note">Note (optional)</label>
        <input id="mat-note" className={d.textarea} value={note} onChange={e => setNote(e.target.value)} />
        <button type="submit" className={d.miniBtn} data-strong disabled={!chosen || !amount.trim() || record.isPending}>
          {record.isPending ? 'Recording…' : 'Record'}
        </button>
        {record.isError && <p className={d.err} role="alert">{designError(record.error)}</p>}
      </form>
    </section>
  );
}

const PACKAGE_STATE: Record<string, string> = { IN_PROGRESS: 'in construction', ACCEPTED: 'accepted, awaiting handover', PROMOTED: 'in service' };

function proposalSummary(c: PackageProposal['counts']): string {
  return [c.asset && `${c.asset} device${c.asset === 1 ? '' : 's'}`, c.cable && `${c.cable} cable${c.cable === 1 ? '' : 's'}`,
          c.change && `${c.change} live-asset change${c.change === 1 ? '' : 's'}`].filter(Boolean).join(', ');
}

/**
 * Releasing a construction package (chunk 3.1): exactly what is released, confirmed before it goes to the field.
 * Chunk 4.4 (DC-40): the package is either everything not released yet, or one of the suggested packages (the feeder
 * side, an FDT area) whose items the engineer can adjust before releasing.
 */
export function ReleaseBox({ design, p, onReleased, onCancel }: {
  design: Design; p: DeploymentProgress; onReleased: (packageId: string | null) => void; onCancel: () => void;
}) {
  const basis = p.release?.baseline ?? p.gate.baseline;
  const everything = p.deployment ? (p.release?.unreleased ?? 0) : p.items;
  const proposals = usePackageProposals(design.id, true);
  const offered = (proposals.data?.length ?? 0) > 1 ? proposals.data! : [];
  const [choice, setChoice] = useState<number | null>(null);          // null: everything not released yet
  const [left, setLeft] = useState<Set<string>>(new Set());           // items taken out of the chosen proposal
  const [label, setLabel] = useState('');
  const [note, setNote] = useState('');
  const chosen = choice === null ? null : offered[choice] ?? null;
  const picked = chosen ? chosen.items.filter(i => !left.has(i.id)) : null;
  const count = picked ? picked.filter(i => i.kind !== 'change').length : everything;
  const start = useDeploymentAction(design.id, () => designApi.deploy(design.id, note.trim() || null, {
    version_id: p.release?.version_id ?? design.current_version?.id ?? null, boq_id: basis?.id ?? null,
  }, picked ? { items: picked.map(i => ({ kind: i.kind, id: i.id })), label: label.trim() || chosen!.label } : undefined), true);
  const choose = (i: number | null) => { setChoice(i); setLeft(new Set()); setLabel(i === null ? '' : offered[i].label); };
  return (
    <section role="dialog" aria-label="Release construction package" className={d.releaseBox}>
      <h3 className={d.releaseTitle}>Release construction package</h3>
      {offered.length > 0 && (
        <fieldset className={d.releaseChoice}>
          <legend className={d.fieldLabel}>What goes into this package</legend>
          <label><input type="radio" name="pkg-choice" checked={choice === null} onChange={() => choose(null)} />
            {' '}Everything not released yet ({everything} devices and cables)</label>
          {offered.map((o, i) => (
            <label key={o.label}><input type="radio" name="pkg-choice" checked={choice === i} onChange={() => choose(i)} />
              {' '}{o.label} — {proposalSummary(o.counts)}</label>
          ))}
          {chosen && (<>
            <label className={d.fieldLabel} htmlFor="dp-label">Package name</label>
            <input id="dp-label" className={d.textarea} value={label} maxLength={120} onChange={e => setLabel(e.target.value)} />
            <details>
              <summary>Adjust its items ({picked!.length} of {chosen.items.length})</summary>
              <ul className={d.submissionList} aria-label="Items of this package">
                {chosen.items.map(it => (
                  <li key={it.id}><label><input type="checkbox" checked={!left.has(it.id)} onChange={e => setLeft(prev => {
                    const next = new Set(prev);
                    if (e.target.checked) next.delete(it.id); else next.add(it.id);
                    return next;
                  })} /> <code>{it.code}</code> · {it.kind === 'change' ? `live asset, ${it.type.toLowerCase()}` : it.type}</label></li>
                ))}
              </ul>
            </details>
          </>)}
        </fieldset>
      )}
      <dl className={d.releaseFacts}>
        <div><dt>Design</dt><dd>{design.name}{basis?.version_no != null && `, version ${basis.version_no}`}</dd></div>
        <div><dt>BOQ</dt><dd>{basis?.boq_number ?? '—'}</dd></div>
        {basis?.amount != null && (
          <div><dt>Amount</dt><dd>{basis.currency} {Number(basis.amount).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</dd></div>
        )}
        <div><dt>Devices and cables</dt><dd>{count}</dd></div>
        <div><dt>Fingerprint</dt><dd><code>{basis?.content_hash.slice(0, 12) ?? '—'}</code></dd></div>
      </dl>
      <label className={d.fieldLabel} htmlFor="dp-note">Note for the field (optional)</label>
      <textarea id="dp-note" className={d.textarea} rows={2} value={note} onChange={e => setNote(e.target.value)} />
      <div className={d.releaseActions}>
        <button type="button" className={d.solidBtn} disabled={start.isPending || count === 0}
          onClick={() => start.mutate(undefined, { onSuccess: data => onReleased((data as DeploymentProgress | undefined)?.deployment?.id ?? null) })}>
          <HardHat size={14} aria-hidden />{start.isPending ? 'Releasing…' : 'Release package'}
        </button>
        <button type="button" className={d.ghostBtn} onClick={onCancel} disabled={start.isPending}>Cancel</button>
      </div>
      {start.isError && <p className={d.err} role="alert">{designError(start.error)}</p>}
    </section>
  );
}

export function DeploymentDrawer({ design, onClose }: { design: Design; onClose: () => void }) {
  const asbuilt = useDesignMapStore(state => state.asbuilt);
  const [pkg, setPkg] = useState<string | null>(null);          // chunk 4.4: the package shown (none: the server's pick)
  const q = useDeployment(design.id, pkg);
  const [note, setNote] = useState('');
  const [confirming, setConfirming] = useState(false);
  const [releasing, setReleasing] = useState(false);
  const [accepting, setAccepting] = useState(false);
  const shown = q.data?.deployment?.id ?? null;
  const accept = useDeploymentAction(design.id, (n: string | null) => designApi.acceptAsBuilt(design.id, n, shown), true);
  const promote = useDeploymentAction(design.id, () => designApi.promote(design.id, shown), true);
  const p = q.data;
  const dep = p?.deployment;
  const open = dep?.status === 'IN_PROGRESS';
  const capturing = open && !!asbuilt;
  const several = (p?.packages?.length ?? 0) > 1;
  const waiting = dep?.waiting_for ?? [];
  const more = !!(dep && p?.release?.can_release);

  return (
    <aside className={`${d.drawer} ${d.deploymentDrawer}`} aria-label="Deployment" data-capturing={capturing || undefined}>
      {capturing && <div className={d.deploymentCapture}><AsBuiltCard designId={design.id} /></div>}
      <header className={`${d.drawerHead} ${d.deploymentHead}`} hidden={capturing}>
        <div className={d.deploymentIcon}><HardHat size={20} aria-hidden /></div>
        <div className={d.deploymentHeading}>
          <h2 className={d.drawerTitle}>Deployment</h2>
          {dep?.package_number && <code className={d.deploymentPackage}>{dep.package_number}</code>}
          <p className={d.drawerSub}>
            {q.isLoading ? 'Loading…' : !dep ? 'Not released' : open ? `In construction since ${new Date(dep.started_at).toLocaleDateString()}`
              : dep.status === 'ACCEPTED' ? 'As-built accepted, awaiting handover'
              : `In service since ${new Date(dep.promoted_at!).toLocaleDateString()}`}
          </p>
        </div>
        <button type="button" className={d.closeBtn} onClick={onClose} aria-label="Close deployment"><X size={18} aria-hidden /></button>
      </header>
      <div className={d.drawerBody} hidden={capturing}>
        {q.isLoading && <div className={d.skel} />}
        {q.isError && <p className={d.err} role="alert">{designError(q.error, "Couldn't load the deployment.")}</p>}
        {open && dep?.id && <p><Link to={`/field-collection/packages/${encodeURIComponent(dep.id)}/capture-form`}>
          Field capture: assignments and ODK form for {dep.package_number ?? 'this package'}</Link>
          {' · '}<Link to={`/field-collection/designs/${encodeURIComponent(design.id)}/review?package=${encodeURIComponent(dep.id)}`}>
          Review captures</Link></p>}

        {p && !dep && (
          <section className={d.boqGroup} aria-label="Start the deployment">
            <ul className={d.gate} aria-label="What deployment needs">
              <li data-ok={p.gate.design_approved}>{p.gate.design_approved ? <Check size={14} aria-hidden /> : <CircleDot size={14} aria-hidden />}Design approved</li>
              <li data-ok={p.gate.boq_approved}>{p.gate.boq_approved ? <Check size={14} aria-hidden /> : <CircleDot size={14} aria-hidden />}BOQ approved</li>
            </ul>
            {p.gate.can_deploy ? (<>
              <p className={d.blockNote}>
                {p.items} devices and cables go to construction. Their designed positions are kept, so what is really built
                can be compared with them.
              </p>
              {p.gate.baseline && (
                <p className={d.blockNote} aria-label="What is released">
                  Released with BOQ <strong>{p.gate.baseline.boq_number}</strong>
                  {p.gate.baseline.version_no != null && <> for design version {p.gate.baseline.version_no}</>}
                  {' '}(fingerprint <code>{p.gate.baseline.content_hash.slice(0, 12)}</code>).
                </p>
              )}
              {!releasing ? (
                <button type="button" className={d.solidBtn} style={{ alignSelf: 'flex-start' }} onClick={() => setReleasing(true)}>
                  <HardHat size={14} aria-hidden />Release construction package…
                </button>
              ) : (
                <ReleaseBox design={design} p={p} onCancel={() => setReleasing(false)}
                  onReleased={id => { setReleasing(false); setPkg(id); }} />
              )}
            </>) : (
              <p className={d.blockNote}>{p.gate.reasons.join('. ')}. Approvals are in Review.</p>
            )}
          </section>
        )}

        {p && several && (
          // chunk 4.4: the design's packages; one is shown at a time
          <section className={d.boqGroup} aria-label="Packages">
            <h3>Packages</h3>
            <ul className={d.submissionList}>
              {p.packages!.map(x => (
                <li key={x.id} aria-label={`Package ${x.package_number}`} data-status={x.status}>
                  <button type="button" className={d.miniBtn} aria-pressed={x.id === dep?.id} data-strong={x.id === dep?.id || undefined}
                    onClick={() => setPkg(x.id)}>{x.package_number}</button>
                  {' '}{x.label && <strong>{x.label} · </strong>}{PACKAGE_STATE[x.status]} · {x.items} devices and cables
                  {x.status !== 'PROMOTED' && x.depends_on.length > 0 && (
                    <p className={d.muted}>
                      Needs {x.depends_on.map(u => `${u.package_number}${u.in_service ? ' (in service)' : ' (not in service yet)'}`
                        + (u.origin === 'manual' && u.reason ? `: ${u.reason}` : '')).join('; ')} before handover.
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}

        {p && more && (
          <section className={d.boqGroup} aria-label="More to release">
            <p className={d.blockNote}>{p.release!.unreleased} devices and cables of this design are not released yet.</p>
            {!releasing ? (
              <button type="button" className={d.miniBtn} onClick={() => setReleasing(true)}><HardHat size={14} aria-hidden /> Release another package…</button>
            ) : (
              <ReleaseBox design={design} p={p} onCancel={() => setReleasing(false)}
                onReleased={id => { setReleasing(false); setPkg(id); }} />
            )}
          </section>
        )}

        {p && dep && (
          <section className={d.deployOverview} aria-label="Progress">
            <div className={d.deployOverviewHead}>
              <h3>Build progress</h3>
              <span>{p.items.toLocaleString()} devices and cables</span>
            </div>
            <dl className={d.deployStats}>
              <div className={d.stat}><dt>Installed</dt><dd>{p.installed_pct}%</dd></div>
              <div className={d.stat}><dt>Verified</dt><dd>{p.verified_pct}%</dd></div>
              <div className={d.stat}><dt>FATs installed</dt><dd>{p.fats.installed} <small>/ {p.fats.total}</small></dd></div>
              <div className={d.stat}><dt>Cable installed</dt><dd>{km(p.cable_m.installed)} <small>/ {km(p.cable_m.planned)}</small></dd></div>
            </dl>
            <Bar states={p.states} items={p.items} />
            <ul className={d.deployLegend}>
              {DEPLOY_STEPS.map(s => (
                <li key={s.state}>
                  <span className={d.stateMark} style={{ ['--c' as string]: s.color }} aria-hidden />
                  <span>{s.label}</span>
                  <strong>{(p.states[s.state] ?? 0).toLocaleString()}</strong>
                </li>
              ))}
            </ul>
          </section>
        )}

        {dep && (dep.package_number || dep.boq_number || dep.boq_content_hash || dep.version_no != null) && (
          <section className={d.deployDetails} aria-label="Construction package">
            <h3>Package details</h3>
            <dl className={d.releaseFacts}>
              {dep.version_no != null && <div><dt>Design version</dt><dd>{dep.version_no}</dd></div>}
              <div><dt>BOQ</dt><dd>{dep.boq_number ? <code>{dep.boq_number}</code> : 'Released before BOQ baselines'}</dd></div>
              {dep.boq_content_hash && <div><dt>Fingerprint</dt><dd><code>{dep.boq_content_hash.slice(0, 12)}</code></dd></div>}
            </dl>
          </section>
        )}

        {p && dep && p.per_fdt.length > 0 && (
          <section className={d.deployDetails} aria-label="FDT progress">
            <h3>FDT progress</h3>
            <div className={d.tableScroll}>
              <table className={d.boqTable} aria-label="Per FDT">
                <thead><tr><th scope="col">FDT</th><th scope="col" className={d.num}>FATs installed</th><th scope="col" className={d.num}>Verified</th></tr></thead>
                <tbody>{p.per_fdt.map(f => (
                  <tr key={f.fdt}><td><code>{f.fdt}</code></td><td className={d.num}>{f.installed} / {f.fats}</td><td className={d.num}>{f.verified}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </section>
        )}

        {open && <FieldUpdates designId={design.id} />}
        {dep && p && (p.quality?.length ?? 0) > 0 && <TestsAndEvidence designId={design.id} items={p.quality!} canDownload={!!p.can_download_evidence} canRecord={open} />}
        {p && (p.submissions?.length ?? 0) > 0 && <FieldSubmissions designId={design.id} items={p.submissions!} canReview={open} />}
        {p?.inspections && <InspectionsAndDefects designId={design.id} data={p.inspections} open={open} canDownload={!!p.can_download_evidence} pkg={shown} />}
        {dep && <Quantities designId={design.id} pkg={shown} />}
        {dep && <Materials designId={design.id} open={open} pkg={shown} />}

        {p && dep && p.variance.length > 0 && (
          <section className={d.boqGroup} aria-label="Design against as-built">
            <h3>Design against as-built</h3>
            <div className={d.tableScroll}>
              <table className={d.boqTable}>
                <thead><tr><th scope="col">Item</th><th scope="col" className={d.num}>Designed</th><th scope="col" className={d.num}>As built</th><th scope="col" className={d.num}>Difference</th></tr></thead>
                <tbody>{p.variance.map(v => (
                  <tr key={v.id}>
                    <td><code>{v.code}</code></td>
                    {v.kind === 'cable' ? (<>
                      <td className={d.num}>{km(v.design_m ?? 0)}</td><td className={d.num}>{km(v.asbuilt_m ?? 0)}</td>
                      <td className={d.num} data-over={(v.difference_m ?? 0) > 0 || undefined}>
                        {(v.difference_m ?? 0) > 0 ? '+' : ''}{v.difference_m} m{v.difference_pct != null ? ` (${v.difference_pct > 0 ? '+' : ''}${v.difference_pct}%)` : ''}
                      </td>
                    </>) : (<>
                      <td className={d.num}>—</td><td className={d.num}>—</td><td className={d.num}>moved {v.moved_m} m</td>
                    </>)}
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </section>
        )}

        {p && open && (
          <section className={d.boqGroup} aria-label="As-built acceptance">
            <h3>Accept the as-built</h3>
            {!p.ready_to_accept ? (
              <p className={d.blockNote}>{p.not_verified} still to verify. All items must be verified and all field submissions and variations reviewed.</p>
            ) : !accepting ? (
              <button type="button" className={d.solidBtn} onClick={() => setAccepting(true)}>Review as-built acceptance…</button>
            ) : (
              <section role="dialog" aria-label="Accept as-built" className={d.releaseBox}>
                <h3>Accept as-built</h3>
                <p>Accept {dep.package_number} with {p.items} verified devices and cables. Approved design version {dep.version_no} is preserved. A new as-built revision is frozen and a child BOQ is submitted for approval using installed lengths and current prices. Field work closes on acceptance.</p>
                <label className={d.fieldLabel} htmlFor="accept-note">Acceptance note (optional)</label>
                <textarea id="accept-note" className={d.textarea} value={note} onChange={e => setNote(e.target.value)} />
                <div className={d.choiceBtns}>
                  <button type="button" className={d.solidBtn} disabled={accept.isPending} onClick={() => accept.mutate(note.trim() || null, { onSuccess: () => setAccepting(false) })}>{accept.isPending ? 'Accepting…' : 'Accept as-built'}</button>
                  <button type="button" className={d.miniBtn} disabled={accept.isPending} onClick={() => setAccepting(false)}>Cancel</button>
                </div>
              </section>
            )}
            {accept.isError && <p className={d.err} role="alert">{designError(accept.error)}</p>}
          </section>
        )}

        {dep?.asbuilt_version_no != null && (
          <section className={d.boqGroup} aria-label="Accepted as-built">
            <h3>As-built accepted</h3>
            <p>As-built version {dep.asbuilt_version_no}. Approved design version {dep.version_no} is preserved.</p>
            {dep.asbuilt_boq && <p>As-built BOQ {dep.asbuilt_boq.boq_number}: {dep.asbuilt_boq.status}. Its approval is managed in Review.</p>}
          </section>
        )}

        {p && dep?.status === 'ACCEPTED' && (
          <section className={d.boqGroup} aria-label="Promote">
            <h3><Rocket size={14} aria-hidden /> Hand over to the live network</h3>
            {waiting.length > 0 ? (
              // chunk 4.4 (DC-42): accepted, but its upstream packages are not in service yet
              <p className={d.blockNote}>
                {dep.package_number} can't be handed over yet: it waits for {waiting.join(', ')} to be in service first.
              </p>
            ) : !p.ready_to_promote ? (
              <p className={d.blockNote}>{p.not_verified} still to verify. Everything must be verified first.</p>
            ) : !confirming ? (
              <button type="button" className={d.solidBtn} style={{ alignSelf: 'flex-start' }} onClick={() => setConfirming(true)}>
                <Rocket size={14} aria-hidden />Promote to the live network…
              </button>
            ) : (
              <div className={d.outcome} data-tone="bad" role="alertdialog" aria-label="Confirm promotion">
                <p>{p.items} devices and cables become the network in service{several || p.release?.unreleased
                  ? `. Only ${dep.package_number} goes live; the rest of the design carries on`
                  : ', and this design is closed'}. This can't be undone.</p>
                <div className={d.choiceBtns}>
                  <button type="button" className={d.solidBtn} disabled={promote.isPending}
                    onClick={() => promote.mutate(undefined, { onSuccess: () => setConfirming(false) })}>
                    {promote.isPending ? 'Promoting…' : 'Promote'}
                  </button>
                  <button type="button" className={d.miniBtn} onClick={() => setConfirming(false)}>Cancel</button>
                </div>
              </div>
            )}
            {promote.isError && <p className={d.err} role="alert">{designError(promote.error)}</p>}
          </section>
        )}

        {dep?.status === 'PROMOTED' && dep.summary && (
          <div className={d.outcome} data-tone="ok">
            <p><strong>In service.</strong> {dep.summary.assets} devices, {dep.summary.cables} cables ({km(dep.summary.cable_m)}) are
              now part of the live network. The as-built state is kept as version {dep.summary.version_no}.</p>
            {dep.handover && <p aria-label="Handover batch">Handover batch <code>{dep.handover.id}</code> records {dep.handover.id_map.length} identity mappings for {dep.handover.package_number}.</p>}
            <Link className={d.linkish} to="/network">Open the network map</Link>
          </div>
        )}
      </div>
    </aside>
  );
}
