// ============================================================
// OPSYN NETWORK MAP — maintenance and fault changes in the inspector (chunk 5.5, DC-44..46).
// The plant itself (position, status, capacity, type, retirement) changes only through a maintenance change set
// opened from a ticket, approved by someone other than its author, then published; names, notes and records stay
// directly editable.
//
//   MaintenanceSection   the change sets that touch this device / cable (status, ticket, items), each opened in place:
//                        submit, approve / reject (someone else), publish, withdraw; "Propose a change" adds an item to
//                        a draft, or opens a new change set from a ticket number
// ============================================================

import { useState, type FormEvent } from 'react';
import { Wrench } from 'lucide-react';
import type { NetChangeKind, NetChangeSet, NetChangeSetStatus, NetLifecycleStatus } from '@shared';
import type { ApiError } from '../../api/client';
import { useChangeSet, useChangeSets, useChangeSetStep, useProposeChange, useRemoveChangeItem } from './queries';
import s from './NetworkMap.module.css';

const STATUS_WORD: Record<NetChangeSetStatus, string> = {
  DRAFT: 'Draft', SUBMITTED: 'Waiting for approval', APPROVED: 'Approved, not published', PUBLISHED: 'Published',
  REJECTED: 'Rejected', WITHDRAWN: 'Withdrawn',
};

function message(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403 && !e.detail) return "You don't have permission to change the live network.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

function itemText(i: NetChangeSet['items'][number]): string {
  const p = i.proposed as Record<string, unknown>;
  switch (i.kind) {
    case 'STATUS': return `${i.code}: ${p.to === 'FAULTY' ? 'faulty' : 'repaired (in service)'}`;
    case 'CAPACITY': return p.module_size != null
      ? `${i.code}: ${p.capacity} design positions, ${p.module_size} ports per module, ${p.installed_modules} installed modules from T01`
      : `${i.code}: capacity ${String(p.capacity)}${p.fibres_per_tube != null ? `, ${p.fibres_per_tube} fibres per tube` : ''}`;
    case 'TYPE': return `${i.code}: replace with ${String(p.type)}${p.capacity != null ? ` (capacity ${String(p.capacity)})` : ''}`;
    case 'MOVE': return `${i.code}: move`;
    default: return `${i.code}: retire`;
  }
}

// ── One change set, opened in place ─────────────────────────

function ChangeSetView({ id }: { id: string }) {
  const q = useChangeSet(id);
  const step = useChangeSetStep();
  const remove = useRemoveChangeItem();
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState('');
  const cs = q.data;
  if (!cs) return <div className={s.skeleton} />;
  const act = (st: 'submit' | 'publish' | 'withdraw') => step.mutate({ setId: cs.id, step: st });
  return (
    <div className={s.claimBox} role="region" aria-label={`Change set ${cs.title}`}>
      <p className={s.claimLine}>
        <strong>{STATUS_WORD[cs.status]}</strong> · ticket {cs.ticket} · opened by {cs.author ?? 'unknown'}
        {cs.decided && ` · ${cs.status === 'REJECTED' ? 'rejected' : 'approved'} by ${cs.decided.by}`}
        {cs.published && ` · published by ${cs.published.by}`}
      </p>
      {cs.decided?.note && <p className={s.hint}>“{cs.decided.note}”</p>}
      <ul className={s.ductList} aria-label="Changes in this set">
        {cs.items.map(i => (
          <li key={i.id}>
            {itemText(i)} <span className={s.muted}>— {i.reason}</span>
            {i.stale && <span className={s.error} style={{ display: 'block', margin: 0 }}>Changed since proposed: publishing will be refused</span>}
            {cs.status === 'DRAFT' && (
              <button type="button" className={s.textBtn} disabled={remove.isPending} onClick={() => remove.mutate({ setId: cs.id, itemId: i.id })}>Remove</button>
            )}
          </li>
        ))}
      </ul>
      {(step.error || remove.error) && <p className={s.error} role="alert">{message(step.error ?? remove.error)}</p>}
      {!rejecting && (
        <div className={s.claimActions}>
          {cs.status === 'DRAFT' && <button type="button" className={s.textBtn} disabled={step.isPending} onClick={() => act('submit')}>Submit for approval</button>}
          {cs.status === 'SUBMITTED' && (<>
            <button type="button" className={s.textBtn} disabled={step.isPending}
              onClick={() => step.mutate({ setId: cs.id, step: 'decide', body: { decision: 'APPROVE' } })}>Approve</button>
            <button type="button" className={s.textBtn} onClick={() => { setRejecting(true); step.reset(); }}>Reject…</button>
          </>)}
          {cs.status === 'APPROVED' && <button type="button" className={s.textBtn} disabled={step.isPending} onClick={() => act('publish')}>Publish to the live network</button>}
          {['DRAFT', 'SUBMITTED', 'APPROVED'].includes(cs.status) && (
            <button type="button" className={s.textBtn} disabled={step.isPending} onClick={() => act('withdraw')}>Withdraw</button>
          )}
        </div>
      )}
      {rejecting && (
        <form className={s.form} aria-label="Reject the change set"
          onSubmit={e => { e.preventDefault(); step.mutate({ setId: cs.id, step: 'decide', body: { decision: 'REJECT', note } }, { onSuccess: () => setRejecting(false) }); }}>
          <div className={s.formRow}>
            <label htmlFor={`rej-${cs.id}`}>Why it is rejected</label>
            <input id={`rej-${cs.id}`} value={note} onChange={e => setNote(e.target.value)} />
          </div>
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setRejecting(false)}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={!note.trim() || step.isPending}>Reject</button>
          </div>
        </form>
      )}
    </div>
  );
}

// ── Proposing a change ───────────────────────────────────────

interface Props {
  target: 'asset' | 'cable';
  id: string;
  status: NetLifecycleStatus;
  /** the types a device can be replaced with (catalogue) */
  types: { code: string; label: string }[];
  capacityLabel: string;
  cabinet?: boolean;
  provisionedCabinet?: boolean;
  point?: { lng: number; lat: number };
}

function ProposeForm({ target, id, status, types, capacityLabel, cabinet, provisionedCabinet, point, onDone }: Props & { onDone: () => void }) {
  const drafts = useChangeSets({ status: 'DRAFT' });
  const propose = useProposeChange();
  const kinds: { kind: NetChangeKind; label: string; to?: string }[] = [
    ...(status === 'ACTIVE' ? [{ kind: 'STATUS' as const, label: 'Faulty (a fault)', to: 'FAULTY' }] : []),
    ...(status === 'FAULTY' ? [{ kind: 'STATUS' as const, label: 'Repaired (back in service)', to: 'ACTIVE' }] : []),
    ...(!provisionedCabinet ? [
      { kind: 'CAPACITY' as const, label: cabinet ? 'Configure cabinet modules' : `New ${capacityLabel.toLowerCase()}` },
      { kind: 'TYPE' as const, label: target === 'asset' ? 'Replace with another type' : 'Replace with another category' },
    ] : []),
    ...(target === 'asset' ? [{ kind: 'MOVE' as const, label: 'Move' }] : []),
    { kind: 'RETIRE', label: 'Retire (out of service)' },
  ];
  const [setId, setSetId] = useState<string>('new');
  const [form, setForm] = useState({ ticket: '', title: '', choice: '0', value: '', type: types[0]?.code ?? '', lng: point?.lng.toFixed(6) ?? '', lat: point?.lat.toFixed(6) ?? '', reason: '' });
  const chosen = kinds[Number(form.choice)];
  const [moduleSize, setModuleSize] = useState(24);
  const [installed, setInstalled] = useState('0');
  const [tubeWidth, setTubeWidth] = useState('');
  const layout = cabinet && chosen.kind === 'CAPACITY';
  const cableCapacity = target === 'cable' && chosen.kind === 'CAPACITY';
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const proposed: Record<string, unknown> =
      chosen.kind === 'STATUS' ? { to: chosen.to }
      : chosen.kind === 'CAPACITY' ? {
        capacity: Number(form.value),
        ...(layout ? { module_size: moduleSize, installed_modules: Number(installed) } : {}),
        ...(cableCapacity && tubeWidth ? { fibres_per_tube: Number(tubeWidth) } : {}),
      }
      : chosen.kind === 'TYPE' ? { type: form.type, ...(form.value.trim() ? { capacity: Number(form.value) } : {}) }
      : chosen.kind === 'MOVE' ? { geometry: { type: 'Point', coordinates: [Number(form.lng), Number(form.lat)] } }
      : {};
    propose.mutate({ setId: setId === 'new' ? null : setId, ticket: form.ticket.trim(), title: form.title.trim(),
                     item: { target, id, kind: chosen.kind, proposed, reason: form.reason.trim() } }, { onSuccess: onDone });
  };
  const needsValue = chosen.kind === 'CAPACITY';
  return (
    <form className={s.form} onSubmit={submit} aria-label="Propose a change" style={{ marginTop: 8 }}>
      <div className={s.formRow}>
        <label htmlFor="mx-set">Change set</label>
        <select id="mx-set" value={setId} onChange={e => setSetId(e.target.value)}>
          <option value="new">A new change set, from a ticket…</option>
          {(drafts.data ?? []).map(d => <option key={d.id} value={d.id}>{d.ticket}: {d.title} (draft, {d.items} changes)</option>)}
        </select>
      </div>
      {setId === 'new' && (
        <div className={s.formPair}>
          <div className={s.formRow}>
            <label htmlFor="mx-ticket">Ticket number</label>
            <input id="mx-ticket" value={form.ticket} onChange={e => setForm({ ...form, ticket: e.target.value })} placeholder="e.g. TSK-0042" autoComplete="off" />
          </div>
          <div className={s.formRow}>
            <label htmlFor="mx-title">Title</label>
            <input id="mx-title" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} />
          </div>
        </div>
      )}
      <div className={s.formRow}>
        <label htmlFor="mx-kind">Change</label>
        <select id="mx-kind" value={form.choice} onChange={e => setForm({ ...form, choice: e.target.value, value: '' })}>
          {kinds.map((k, i) => <option key={k.label} value={String(i)}>{k.label}</option>)}
        </select>
      </div>
      {chosen.kind === 'TYPE' && (
        <div className={s.formRow}>
          <label htmlFor="mx-type">Replace with</label>
          <select id="mx-type" value={form.type} onChange={e => setForm({ ...form, type: e.target.value })}>
            {types.map(t => <option key={t.code} value={t.code}>{t.label}</option>)}
          </select>
        </div>
      )}
      {(needsValue || chosen.kind === 'TYPE') && (
        <div className={s.formRow}>
          <label htmlFor="mx-value">{capacityLabel}{chosen.kind === 'TYPE' ? ' (optional)' : ''}</label>
          <input id="mx-value" inputMode="numeric" value={form.value} onChange={e => setForm({ ...form, value: e.target.value })} />
          {layout && <div className={s.formActions}>
            {[144, 288, 576].map(n => <button key={n} type="button" className={s.linkBtn}
              onClick={() => { setModuleSize(24); setForm({ ...form, value: String(n) }); }}>{n}F</button>)}
          </div>}
        </div>
      )}
      {layout && <div className={s.formPair}>
        <div className={s.formRow}>
          <label htmlFor="mx-module-size">Ports per module</label>
          <select id="mx-module-size" value={moduleSize} onChange={e => setModuleSize(Number(e.target.value))}>
            {[12, 24, 48].map(n => <option key={n}>{n}</option>)}
          </select>
        </div>
        <div className={s.formRow}>
          <label htmlFor="mx-installed">Installed modules from T01</label>
          <input id="mx-installed" type="number" min="0" max={Math.floor(Number(form.value) / moduleSize)} step="1"
            required value={installed} onChange={e => setInstalled(e.target.value)} />
        </div>
      </div>}
      {cableCapacity && <div className={s.formRow}>
        <label htmlFor="mx-tube-width">Fibres per tube (optional)</label>
        <input id="mx-tube-width" type="number" min="1" max="48" step="1" value={tubeWidth}
          onChange={e => setTubeWidth(e.target.value)} />
      </div>}
      {chosen.kind === 'MOVE' && (
        <div className={s.formPair}>
          <div className={s.formRow}>
            <label htmlFor="mx-lat">Latitude</label>
            <input id="mx-lat" inputMode="decimal" value={form.lat} onChange={e => setForm({ ...form, lat: e.target.value })} />
          </div>
          <div className={s.formRow}>
            <label htmlFor="mx-lng">Longitude</label>
            <input id="mx-lng" inputMode="decimal" value={form.lng} onChange={e => setForm({ ...form, lng: e.target.value })} />
          </div>
        </div>
      )}
      <div className={s.formRow}>
        <label htmlFor="mx-reason">Reason</label>
        <input id="mx-reason" value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} placeholder="What happened, what was done" />
      </div>
      {propose.error && <p className={s.error} role="alert">{message(propose.error)}</p>}
      <div className={s.formActions}>
        <button type="button" className={s.linkBtn} onClick={onDone} disabled={propose.isPending}>Cancel</button>
        <button type="submit" className={s.primaryBtn}
          disabled={propose.isPending || !form.reason.trim() || (setId === 'new' && (!form.ticket.trim() || !form.title.trim()))
            || (needsValue && !/^\d+$/.test(form.value))
            || (layout && (Number(form.value) < moduleSize || Number(form.value) > 4096 || Number(form.value) % moduleSize !== 0))}>
          {propose.isPending ? 'Saving…' : 'Add to the change set'}
        </button>
      </div>
    </form>
  );
}

// ── The section ──────────────────────────────────────────────

export function MaintenanceSection(props: Props) {
  const sets = useChangeSets({ record_id: props.id });
  const [open, setOpen] = useState<string | null>(null);
  const [proposing, setProposing] = useState(false);
  const retired = props.status === 'RETIRED';
  return (
    <section className={s.section} aria-labelledby={`insp-maint-${props.target}`}>
      <div className={s.sectionHead}>
        <h3 id={`insp-maint-${props.target}`} className={s.sectionTitle}>Maintenance</h3>
        {!proposing && !retired && (
          <button type="button" className={s.textBtn} onClick={() => setProposing(true)}><Wrench size={13} aria-hidden /> Propose a change</button>
        )}
      </div>
      <p className={s.hint} style={{ marginTop: 0 }}>
        Faults, repairs, moves, capacity, replacement and retirement go through a change set on a ticket, approved by someone else.
      </p>
      {proposing && <ProposeForm {...props} onDone={() => setProposing(false)} />}
      {sets.data && sets.data.length > 0 && (
        <ul className={s.portList} aria-label="Change sets for this record">
          {sets.data.map(c => (
            <li key={c.id}>
              <button type="button" className={s.refBtn} onClick={() => setOpen(open === c.id ? null : c.id)} aria-expanded={open === c.id}>
                {c.ticket}: {c.title}
              </button>{' '}<span className={s.muted}>{STATUS_WORD[c.status]}</span>
              {open === c.id && <ChangeSetView id={c.id} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
