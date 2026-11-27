// ============================================================
// OPSYN NETWORK MAP — capacity measures and reservations in the inspector (chunk 5.4).
//
//   CapacityMeasuresSection  design / installed / reserved / allocated / observed, each with where it comes from;
//                            record an observation (a measured or reported "in use" figure, its source and time)
//   ClaimBox                 one port's or fibre's claim: who holds it (reserved until a date, or allocated), by whom;
//                            reserve (owner, purpose, until), allocate, release. Someone else's claim is refused by the
//                            server and said in words.
// ============================================================

import { useState, type FormEvent } from 'react';
import { format } from 'date-fns';
import type { NetCabinetInventory, NetCapacityMeasureKey, NetClaim, NetClaimTarget } from '@shared';
import type { ApiError } from '../../api/client';
import { useCapacity, useClaim, useObserve, useReleaseClaim } from './queries';
import s from './NetworkMap.module.css';

const MEASURE: Record<NetCapacityMeasureKey, string> = {
  design: 'Design', installed: 'Installed', reserved: 'Reserved', allocated: 'Allocated', observed: 'Observed in use',
};

export function CabinetInventoryMetrics({ inventory }: { inventory: NetCabinetInventory }) {
  const values: [string, number | string | null][] = [
    ['Design capacity', inventory.design_capacity], ['Installed ports', inventory.installed], ['Termination trays', inventory.termination_trays],
    ['Physical adapters', inventory.adapters], ['Available', inventory.available], ['Occupied', inventory.occupied],
    ['Reserved', inventory.reserved], ['Allocated', inventory.allocated], ['Faulty', inventory.faulty],
    ['Uninstalled', inventory.uninstalled], ['Terminated fibres', inventory.terminated], ['Patched ports', inventory.patched],
    ['Recorded utilisation', inventory.recorded_utilisation == null ? null : `${inventory.recorded_utilisation}%`],
    ['Splice positions occupied', `${inventory.splice_occupied} / ${inventory.splice_capacity}`],
  ];
  return <dl className={s.cabinetMetrics} aria-label="Recorded cabinet inventory">
    {values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>)}
  </dl>;
}

function message(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403) return "You don't have permission to change the live network. Ask an administrator for network editing access.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

function day(iso: string): string {
  try { return format(new Date(iso), 'd MMM yyyy'); } catch { return iso; }
}

/** Default reservation: two weeks from now, as the date input wants it (yyyy-mm-dd) */
function inTwoWeeks(): string {
  const d = new Date(Date.now() + 14 * 86_400_000);
  return d.toISOString().slice(0, 10);
}

function claimText(c: NetClaim): string {
  return c.kind === 'RESERVED'
    ? `Reserved for ${c.owner} until ${day(c.expires_at!)}${c.by ? ` (by ${c.by})` : ''}`
    : `Allocated to ${c.owner}${c.by ? ` (by ${c.by})` : ''}`;
}

// ── Measures ─────────────────────────────────────────────────

export function CapacityMeasuresSection({ kind, id }: { kind: 'asset' | 'cable'; id: string }) {
  const q = useCapacity(kind, id);
  const observe = useObserve(kind, id);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ value: '', source: 'field' as 'field' | 'nms' | 'import', note: '' });
  if (!q.data) return null;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    observe.mutate({ value: Number(form.value), source: form.source, note: form.note.trim() || null },
      { onSuccess: () => { setOpen(false); setForm({ value: '', source: 'field', note: '' }); } });
  };
  return (
    <section className={s.section} aria-labelledby={`insp-measures-${kind}`}>
      <div className={s.sectionHead}>
        <h3 id={`insp-measures-${kind}`} className={s.sectionTitle}>Capacity measures</h3>
        {!open && <button type="button" className={s.textBtn} onClick={() => setOpen(true)}>Record an observation</button>}
      </div>
      <table className={s.measures} aria-label={`Capacity in ${q.data.unit}`}>
        <tbody>
          {q.data.measures.map(m => (
            <tr key={m.measure}>
              <th scope="row">{MEASURE[m.measure]}</th>
              <td className={s.num}>{m.value ?? '—'}</td>
              <td className={s.measureSource}>{m.source}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {q.data.cabinet_inventory && <CabinetInventoryMetrics inventory={q.data.cabinet_inventory} />}
      {open && (
        <form className={s.form} onSubmit={submit} aria-label="Record an observation" style={{ marginTop: 12 }}>
          <div className={s.formPair}>
            <div className={s.formRow}>
              <label htmlFor={`obs-v-${kind}`}>{q.data.unit === 'ports' ? 'Ports' : 'Fibres'} in use</label>
              <input id={`obs-v-${kind}`} inputMode="numeric" value={form.value} onChange={e => setForm({ ...form, value: e.target.value })} />
            </div>
            <div className={s.formRow}>
              <label htmlFor={`obs-s-${kind}`}>Source</label>
              <select id={`obs-s-${kind}`} value={form.source} onChange={e => setForm({ ...form, source: e.target.value as typeof form.source })}>
                <option value="field">Field (seen on site)</option>
                <option value="nms">NMS (network management)</option>
                <option value="import">Import</option>
              </select>
            </div>
          </div>
          <div className={s.formRow}>
            <label htmlFor={`obs-n-${kind}`}>Note (optional)</label>
            <input id={`obs-n-${kind}`} value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} />
          </div>
          {observe.error && <p className={s.error} role="alert">{message(observe.error)}</p>}
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setOpen(false)} disabled={observe.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={observe.isPending || !/^\d+$/.test(form.value)}>
              {observe.isPending ? 'Saving…' : 'Save observation'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

// ── One port's / fibre's claim ──────────────────────────────

export function ClaimBox({ target, label, claim }: { target: NetClaimTarget; label: string; claim: NetClaim | undefined }) {
  const make = useClaim();
  const release = useReleaseClaim();
  const [mode, setMode] = useState<'RESERVED' | 'ALLOCATED' | null>(null);
  const [form, setForm] = useState({ owner: '', purpose: '', until: inTwoWeeks() });
  const start = (k: 'RESERVED' | 'ALLOCATED') => {
    make.reset();
    setMode(k);
    setForm({ owner: k === 'ALLOCATED' && claim?.kind === 'RESERVED' ? claim.owner : '', purpose: '', until: inTwoWeeks() });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!mode) return;
    make.mutate({ ...target, kind: mode, owner: form.owner.trim(), purpose: form.purpose.trim() || null,
                  expires_at: mode === 'RESERVED' ? new Date(`${form.until}T23:59:00`).toISOString() : null },
                { onSuccess: () => setMode(null) });
  };
  return (
    <div className={s.claimBox} role="group" aria-label={`Claim on ${label}`}>
      <p className={s.claimLine}>{claim ? claimText(claim) : 'Free: not reserved or allocated'}</p>
      {!mode && (
        <div className={s.claimActions}>
          {!claim && <button type="button" className={s.textBtn} onClick={() => start('RESERVED')}>Reserve</button>}
          {(!claim || claim.kind === 'RESERVED') && <button type="button" className={s.textBtn} onClick={() => start('ALLOCATED')}>Allocate</button>}
          {claim && (
            <button type="button" className={s.textBtn} disabled={release.isPending} onClick={() => release.mutate(claim.id)}>Release</button>
          )}
        </div>
      )}
      {release.error && <p className={s.error} role="alert">{message(release.error)}</p>}
      {mode && (
        <form className={s.form} onSubmit={submit} aria-label={mode === 'RESERVED' ? `Reserve ${label}` : `Allocate ${label}`}>
          <div className={s.formRow}>
            <label htmlFor={`cl-o-${label}`}>For whom</label>
            <input id={`cl-o-${label}`} value={form.owner} onChange={e => setForm({ ...form, owner: e.target.value })}
              placeholder="Customer, service or project" autoComplete="off" />
          </div>
          <div className={s.formRow}>
            <label htmlFor={`cl-p-${label}`}>Purpose (optional)</label>
            <input id={`cl-p-${label}`} value={form.purpose} onChange={e => setForm({ ...form, purpose: e.target.value })} />
          </div>
          {mode === 'RESERVED' && (
            <div className={s.formRow}>
              <label htmlFor={`cl-u-${label}`}>Held until</label>
              <input id={`cl-u-${label}`} type="date" value={form.until} onChange={e => setForm({ ...form, until: e.target.value })} />
              <span className={s.hint}>At most a year. It is released by itself after this date.</span>
            </div>
          )}
          {make.error && <p className={s.error} role="alert">{message(make.error)}</p>}
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setMode(null)} disabled={make.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={make.isPending || !form.owner.trim() || (mode === 'RESERVED' && !form.until)}>
              {make.isPending ? 'Saving…' : mode === 'RESERVED' ? 'Reserve' : 'Allocate'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
