// ============================================================
// OPSYN NETWORK MAP — what the open design does with a LIVE asset.
// Shown in the feature popup in design mode (chunks 1.5b, 1.5c):
//   reuse it as it is (poles), propose a change (name, capacity, with a
//   note), or propose retiring it (with a reason) — and withdraw any of
//   those. Nothing touches the live asset until the design is handed over;
//   the server validates each proposal and states its errors in words.
// ============================================================

import { useState, type FormEvent } from 'react';
import type { DesignAssetChange, DesignAssetFields } from '@shared';
import s from './NetworkMap.module.css';

export interface LiveAssetChangeProps {
  /** Reuse is offered for poles only (operations.py REUSABLE_TYPES) */
  canReuse: boolean;
  current:  DesignAssetChange | null;
  /** The live values, for the change form's defaults */
  live:     { name: string | null; capacity: number | null };
  pending:  boolean;
  error:    string | null;
  onReuse:   () => void;
  onRelease: () => void;
  onModify:  (changes: DesignAssetFields, reason: string | null) => Promise<unknown>;
  onRetire:  (reason: string) => Promise<unknown>;
}

type Form = null | 'modify' | 'retire';

function show(v: unknown): string {
  return v === null || v === undefined || v === '' ? 'none' : String(v);
}

export function LiveAssetChange({ canReuse, current, live, pending, error, onReuse, onRelease, onModify, onRetire }: LiveAssetChangeProps) {
  const kind = current?.change_kind ?? null;
  // A form belongs to the state it was opened in: if the design's choice changes (undo, another tab), it closes
  const [opened, setOpened] = useState<{ form: Form; kind: typeof kind }>({ form: null, kind: null });
  const form: Form = opened.kind === kind ? opened.form : null;
  const setForm = (f: Form) => setOpened({ form: f, kind });

  const before = current?.current ?? { name: live.name, capacity: live.capacity, description: null, attributes: {} };
  const proposed = current?.change_kind === 'MODIFY' ? current.proposed ?? {} : {};

  return (
    <div className={s.popupSection} aria-label="This design and this asset">
      {kind === null && canReuse && (
        <p className={s.popupType}>Use this existing pole in the design instead of planting a new one.</p>
      )}
      {kind === 'REUSE' && <p className={s.popupType}>This design reuses this pole: nothing new is built or bought for it.</p>}
      {kind === 'MODIFY' && (
        <>
          <p className={s.popupType}>This design changes this asset at handover:</p>
          <ul className={s.changeList} aria-label="Proposed changes">
            {'name' in proposed && <li>Name: {show(before.name)} → {show(proposed.name)}</li>}
            {'capacity' in proposed && <li>Capacity: {show(before.capacity)} → {show(proposed.capacity)}</li>}
            {'description' in proposed && <li>Description: {show(proposed.description)}</li>}
            {proposed.attributes && Object.entries(proposed.attributes).map(([k, v]) => <li key={k}>{k}: {show(v)}</li>)}
          </ul>
          {current?.reason && <p className={s.popupType}>Note: {current.reason}</p>}
        </>
      )}
      {kind === 'RETIRE' && (
        <>
          <p className={s.popupType}>This design retires this asset at handover. Nothing is bought for it.</p>
          {current?.reason && <p className={s.popupType}>Reason: {current.reason}</p>}
        </>
      )}

      {form === null && (
        <div className={s.popupActions} style={{ flexWrap: 'wrap' }}>
          {kind === null && canReuse && (
            <button type="button" className={s.primaryBtn} disabled={pending} onClick={onReuse}>Reuse in this design</button>
          )}
          {kind === 'REUSE' && <button type="button" className={s.primaryBtn} disabled={pending} onClick={onRelease}>Stop reusing</button>}
          {kind === 'MODIFY' && <button type="button" className={s.linkBtn} disabled={pending} onClick={onRelease}>Withdraw change</button>}
          {kind === 'RETIRE' && <button type="button" className={s.linkBtn} disabled={pending} onClick={onRelease}>Withdraw retirement</button>}
          {kind !== 'RETIRE' && (
            <button type="button" className={s.linkBtn} disabled={pending} onClick={() => setForm('modify')}>
              {kind === 'MODIFY' ? 'Edit change' : 'Propose a change'}
            </button>
          )}
          {kind === null && (
            <button type="button" className={s.linkBtn} disabled={pending} onClick={() => setForm('retire')}>Propose retirement</button>
          )}
        </div>
      )}

      {form === 'modify' && (
        <ModifyForm before={before} proposed={proposed} reason={current?.reason ?? ''} pending={pending}
                    onCancel={() => setForm(null)}
                    onSubmit={async (c, r) => { await onModify(c, r); setForm(null); }} />
      )}
      {form === 'retire' && (
        <RetireForm pending={pending} onCancel={() => setForm(null)}
                    onSubmit={async r => { await onRetire(r); setForm(null); }} />
      )}
      {error && <p className={s.popupType} role="alert">{error}</p>}
    </div>
  );
}

function ModifyForm({ before, proposed, reason, pending, onCancel, onSubmit }: {
  before: { name: string | null; capacity: number | null }; proposed: DesignAssetFields; reason: string; pending: boolean;
  onCancel: () => void; onSubmit: (changes: DesignAssetFields, reason: string | null) => Promise<void>;
}) {
  const [name, setName] = useState(('name' in proposed ? proposed.name : before.name) ?? '');
  const cap0 = 'capacity' in proposed ? proposed.capacity : before.capacity;
  const [capacity, setCapacity] = useState(cap0 === null || cap0 === undefined ? '' : String(cap0));
  const [note, setNote] = useState(reason);
  const [local, setLocal] = useState<string | null>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const changes: DesignAssetFields = {};
    if (name.trim() !== (before.name ?? '')) changes.name = name.trim() || null;
    const cap = capacity.trim() === '' ? null : Number(capacity);
    if (cap !== null && (!Number.isInteger(cap) || cap < 0)) { setLocal('The capacity must be a whole number, 0 or more.'); return; }
    if (cap !== before.capacity) changes.capacity = cap;
    if (Object.keys(changes).length === 0) { setLocal('Nothing would change.'); return; }
    setLocal(null);
    void onSubmit(changes, note.trim() || null).catch(() => undefined);   // the server's error shows below
  };

  return (
    <form className={s.form} style={{ marginTop: 'var(--space-3)' }} onSubmit={submit} aria-label="Propose a change">
      <div className={s.formRow}>
        <label htmlFor="lac-name">Name</label>
        <input id="lac-name" value={name} maxLength={200} onChange={e => setName(e.target.value)} />
      </div>
      <div className={s.formRow}>
        <label htmlFor="lac-capacity">Capacity</label>
        <input id="lac-capacity" inputMode="numeric" value={capacity} onChange={e => setCapacity(e.target.value)} />
      </div>
      <div className={s.formRow}>
        <label htmlFor="lac-note">Note (optional)</label>
        <textarea id="lac-note" rows={2} maxLength={1000} value={note} onChange={e => setNote(e.target.value)} />
      </div>
      {local && <p className={s.popupType} role="alert">{local}</p>}
      <div className={s.formActions}>
        <button type="button" className={s.linkBtn} onClick={onCancel}>Cancel</button>
        <button type="submit" className={s.primaryBtn} disabled={pending}>Propose change</button>
      </div>
    </form>
  );
}

function RetireForm({ pending, onCancel, onSubmit }: {
  pending: boolean; onCancel: () => void; onSubmit: (reason: string) => Promise<void>;
}) {
  const [reason, setReason] = useState('');
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!reason.trim()) return;
    void onSubmit(reason.trim()).catch(() => undefined);
  };
  return (
    <form className={s.form} style={{ marginTop: 'var(--space-3)' }} onSubmit={submit} aria-label="Propose retirement">
      <p className={s.popupType}>The asset stays in service until this design is handed over; then it is retired.</p>
      <div className={s.formRow}>
        <label htmlFor="lac-reason">Why is it to be retired?</label>
        <textarea id="lac-reason" rows={2} maxLength={1000} required value={reason} onChange={e => setReason(e.target.value)} />
      </div>
      <div className={s.formActions}>
        <button type="button" className={s.linkBtn} onClick={onCancel}>Cancel</button>
        <button type="submit" className={s.primaryBtn} disabled={pending || !reason.trim()}>Propose retirement</button>
      </div>
    </form>
  );
}
