// ============================================================
// OPSYN NETWORK MAP — containment and support in the inspector (chunk 5.2, DC-43). Recorded, never inferred: a box
// is mounted on a pole only when someone recorded it, a cable runs through the ducts recorded for it, in order.
//
//   SupportSection      a device: what it is mounted on (a box can record its pole here), what is mounted on it (a
//                       pole's boxes), and the ducts that end at it (a chamber)
//   CableDuctsSection   a cable: the ducts it runs through, in order, by sub-duct; record them by duct code
//   DuctBody            a duct: its ends, size, sub-ducts, ownership, the cables in it, its timeline and history
// ============================================================

import { useState, type FormEvent } from 'react';
import { Crosshair, Pencil, Plus, Trash2 } from 'lucide-react';
import type { NetAssetType, NetDuct } from '@shared';
import type { ApiError } from '../../api/client';
import { networkApi } from '../../api/network.api';
import { useAssetSupport, useCableDucts, useSetCableDucts, useSetMount } from './queries';
import { FactRow } from './AttributeFields';
import { formatLength } from './mapMath';
import { LifeTimelineSection } from './LifeTimeline';
import { useEntityHistory } from './design/designQueries';
import { HistoryList } from './design/HistoryList';
import type { SelectionKind } from './store';
import { MOUNTABLE } from './design/editMachine';            // network/containment.py MOUNTABLE
import s from './NetworkMap.module.css';

const OWNERSHIP: Record<string, string> = { OWNED: 'Owned', LEASED: 'Leased', SHARED: 'Shared' };

export type OpenRecord = (kind: SelectionKind, id: string) => void;

function message(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403) return "You don't have permission to change the live network. Ask an administrator for network editing access.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

// ── A device: mounted on / carries / ducts ending here ──────

export function SupportSection({ assetId, assetType, onOpen }: { assetId: string; assetType: NetAssetType; onOpen: OpenRecord }) {
  const q = useAssetSupport(assetId);
  const save = useSetMount(assetId);
  const [editing, setEditing] = useState(false);
  const [code, setCode] = useState('');
  const [notFound, setNotFound] = useState<string | null>(null);
  const mountable = MOUNTABLE.includes(assetType);
  const data = q.data;
  if (!data) return null;
  if (!mountable && !data.carries.length && !data.ducts.length && !data.mounted_on) return null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setNotFound(null);
    const term = code.trim();
    if (!term) return;
    const hits = await networkApi.search(term, 'code', 'POLE');
    const pole = hits.find(h => h.asset_code.toLowerCase() === term.toLowerCase());
    if (!pole) { setNotFound(`No pole in the live network has the code ${term}.`); return; }
    save.mutate(pole.id, { onSuccess: () => { setEditing(false); setCode(''); } });
  };

  return (
    <section className={s.section} aria-labelledby="insp-support">
      <div className={s.sectionHead}>
        <h3 id="insp-support" className={s.sectionTitle}>Support</h3>
        {mountable && !editing && (
          <button type="button" className={s.textBtn} onClick={() => setEditing(true)}>
            <Pencil size={13} aria-hidden /> {data.mounted_on ? 'Change pole' : 'Record pole'}
          </button>
        )}
      </div>
      <dl className={s.facts}>
        {mountable && (
          <FactRow label="Mounted on">
            {data.mounted_on
              ? <button type="button" className={s.refBtn} onClick={() => onOpen('asset', data.mounted_on!.id)}>{data.mounted_on.code}</button>
              : 'Not recorded'}
          </FactRow>
        )}
        {data.carries.length > 0 && (
          <FactRow label="Carries">
            {data.carries.map((c, i) => (<span key={c.id}>{i > 0 && ', '}
              <button type="button" className={s.refBtn} onClick={() => onOpen('asset', c.id)}>{c.code}</button>
            </span>))}
          </FactRow>
        )}
        {data.ducts.length > 0 && (
          <FactRow label="Ducts">
            {data.ducts.map((d, i) => (<span key={d.id}>{i > 0 && ', '}
              <button type="button" className={s.refBtn} onClick={() => onOpen('duct', d.id)}>{d.code}</button>
            </span>))}
          </FactRow>
        )}
      </dl>
      {editing && (
        <form className={s.form} onSubmit={submit} aria-label="Record the pole" style={{ marginTop: 12 }}>
          <div className={s.formRow}>
            <label htmlFor="insp-pole">Pole code</label>
            <input id="insp-pole" value={code} onChange={e => setCode(e.target.value)} placeholder="e.g. POLE-0342" autoComplete="off" />
            <span className={s.hint}>The pole it is fixed to, as recorded on site. Nothing is assumed from where it is drawn.</span>
          </div>
          {(notFound || save.error) && <p className={s.error} role="alert">{notFound ?? message(save.error)}</p>}
          <div className={s.formActions}>
            {data.mounted_on && (
              <button type="button" className={s.linkBtn} disabled={save.isPending}
                onClick={() => save.mutate(null, { onSuccess: () => setEditing(false) })}>Not mounted</button>
            )}
            <button type="button" className={s.linkBtn} onClick={() => { setEditing(false); setNotFound(null); save.reset(); }} disabled={save.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={save.isPending || !code.trim()}>
              {save.isPending ? 'Saving…' : 'Save pole'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

// ── A cable: the ducts it runs through ──────────────────────

interface Row { code: string; subduct: string }

export function CableDuctsSection({ cableId, onOpen }: { cableId: string; onOpen: OpenRecord }) {
  const q = useCableDucts(cableId);
  const save = useSetCableDucts(cableId);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const placed = q.data ?? [];

  const start = () => {
    setProblem(null);
    save.reset();
    setRows(placed.length ? placed.map(p => ({ code: p.code, subduct: p.subduct ? String(p.subduct) : '' })) : [{ code: '', subduct: '' }]);
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!rows) return;
    setProblem(null);
    const wanted = rows.filter(r => r.code.trim());
    const out: { duct_id: string; subduct: number | null }[] = [];
    for (const r of wanted) {
      const term = r.code.trim();
      const hit = (await networkApi.searchDucts(term)).find(d => d.code.toLowerCase() === term.toLowerCase());
      if (!hit) { setProblem(`No duct in the live network has the code ${term}.`); return; }
      const sub = r.subduct.trim() ? Number(r.subduct) : null;
      if (sub !== null && (!Number.isInteger(sub) || sub < 1)) { setProblem(`The sub-duct of ${term} must be a whole number of 1 or more.`); return; }
      out.push({ duct_id: hit.id, subduct: sub });
    }
    save.mutate(out, { onSuccess: () => setRows(null) });
  };
  const set = (i: number, patch: Partial<Row>) => setRows(rs => rs && rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  return (
    <section className={s.section} aria-labelledby="insp-ducts">
      <div className={s.sectionHead}>
        <h3 id="insp-ducts" className={s.sectionTitle}>Ducts</h3>
        {!rows && q.data && (
          <button type="button" className={s.textBtn} onClick={start}>
            <Pencil size={13} aria-hidden /> {placed.length ? 'Change ducts' : 'Record ducts'}
          </button>
        )}
      </div>
      {!rows && (placed.length
        ? (
          <ol className={s.ductList} aria-label="Ducts it runs through, in order">
            {placed.map(p => (
              <li key={p.duct_id}>
                <button type="button" className={s.refBtn} onClick={() => onOpen('duct', p.duct_id)}>{p.code}</button>
                {p.subduct ? ` · sub-duct ${p.subduct} of ${p.subduct_count}` : ''}{p.size_mm ? ` · ${p.size_mm} mm` : ''}
              </li>
            ))}
          </ol>
        )
        : <p className={s.muted} style={{ margin: 0 }}>{q.isLoading ? 'Loading…' : 'No ducts recorded for this cable.'}</p>)}
      {rows && (
        <form className={s.form} onSubmit={submit} aria-label="Record the ducts">
          <span className={s.hint} style={{ marginTop: 0 }}>In the order the cable runs. Each next duct must start where the last one ends.</span>
          {rows.map((r, i) => (
            <div key={i} className={s.formPair}>
              <div className={s.formRow}>
                <label htmlFor={`insp-duct-${i}`}>Duct {i + 1}</label>
                <input id={`insp-duct-${i}`} value={r.code} onChange={e => set(i, { code: e.target.value })} placeholder="e.g. DCT-0012" autoComplete="off" />
              </div>
              <div className={s.formRow}>
                <label htmlFor={`insp-sub-${i}`}>Sub-duct</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input id={`insp-sub-${i}`} inputMode="numeric" value={r.subduct} onChange={e => set(i, { subduct: e.target.value })} placeholder="Any" />
                  <button type="button" className={s.iconBtn} aria-label={`Remove duct ${i + 1}`} onClick={() => setRows(rs => rs && rs.filter((_, j) => j !== i))}>
                    <Trash2 size={14} aria-hidden />
                  </button>
                </div>
              </div>
            </div>
          ))}
          <div>
            <button type="button" className={s.linkBtn} onClick={() => setRows(rs => [...(rs ?? []), { code: '', subduct: '' }])}>
              <Plus size={14} aria-hidden /> Add a duct
            </button>
          </div>
          {(problem || save.error) && <p className={s.error} role="alert">{problem ?? message(save.error)}</p>}
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setRows(null)} disabled={save.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save ducts'}</button>
          </div>
        </form>
      )}
    </section>
  );
}

// ── A duct ───────────────────────────────────────────────────

function DuctHistory({ id }: { id: string }) {
  const trail = useEntityHistory(id);
  return (
    <section className={s.section} aria-labelledby="insp-history">
      <h3 id="insp-history" className={s.sectionTitle}>History</h3>
      <HistoryList entries={trail.data?.slice(0, 20)} loading={trail.isLoading} error={trail.error} showCode={false}
        empty="No changes recorded." />
    </section>
  );
}

export function DuctBody({ duct, onOpen, onFitBounds, pane = (_tab, children) => children }: {
  duct: NetDuct; onOpen: OpenRecord; onFitBounds: (bbox: [number, number, number, number]) => void;
  pane?: (tab: 'duct' | 'timeline', children: React.ReactNode) => React.ReactNode;
}) {
  const end = (label: string, ref: NetDuct['from']) => (
    <FactRow label={label}>
      {ref ? <button type="button" className={s.refBtn} onClick={() => onOpen('asset', ref.id)}>{ref.code}</button> : 'Not linked'}
    </FactRow>
  );
  return (<>
    {pane('duct', <>
      <section className={s.section} aria-labelledby="insp-route">
        <h3 id="insp-route" className={s.sectionTitle}>Duct</h3>
        <dl className={s.facts}>
          <dt>Length</dt><dd>{formatLength(duct.length_m)}</dd>
          <dt>Size</dt><dd>{duct.size_mm ? `${duct.size_mm} mm` : 'Not recorded'}</dd>
          <dt>Sub-ducts</dt><dd>{duct.subduct_count}</dd>
          <dt>Ownership</dt><dd>{duct.ownership ? OWNERSHIP[duct.ownership] : 'Not recorded'}</dd>
          {end('From', duct.from)}
          {end('To', duct.to)}
        </dl>
        <div className={s.transition}>
          <button type="button" className={s.linkBtn} onClick={() => onFitBounds(duct.bbox)}>
            <Crosshair size={14} aria-hidden /> Zoom to duct
          </button>
        </div>
      </section>
      <section className={s.section} aria-labelledby="insp-in-duct">
        <h3 id="insp-in-duct" className={s.sectionTitle}>Cables in it</h3>
        {duct.cables.length
          ? (
            <ul className={s.ductList} aria-label="Cables in this duct">
              {duct.cables.map(c => (
                <li key={c.id}>
                  {c.subduct ? `Sub-duct ${c.subduct}: ` : ''}
                  <button type="button" className={s.refBtn} onClick={() => onOpen('cable', c.id)}>{c.code}</button>
                  {c.fibres ? ` · ${c.fibres} fibres` : ''}{c.live ? '' : ' · in a design'}
                </li>
              ))}
            </ul>
          )
          : <p className={s.muted} style={{ margin: 0 }}>No cables recorded in this duct.</p>}
        {duct.subduct_count > 1 && (
          <p className={s.hint}>
            {duct.subduct_count - new Set(duct.cables.map(c => c.subduct).filter(Boolean)).size} of {duct.subduct_count} sub-ducts without a recorded cable.
          </p>
        )}
      </section>
    </>)}
    {pane('timeline', <>
      <LifeTimelineSection kind="duct" id={duct.id} />
      <DuctHistory id={duct.id} />
    </>)}
  </>);
}
