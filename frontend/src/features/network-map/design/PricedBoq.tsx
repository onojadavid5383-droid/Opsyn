// ============================================================
// OPSYN DESIGN — the priced BOQ inside the design's BOQ drawer (chunks 2.4, 2.5)
//   amount + named warnings + product lines by origin (from the design,
//   from templates, added by hand), each line can be shown on the map.
//   In an editable design: load / unload templates (linked templates bring
//   their items for every feature of the type), remove a template item with
//   a reason, add an item with a reason, undo any of those. The choices are
//   design data (they survive regeneration and travel with versions).
// ============================================================

import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { MapPin, Undo2 } from 'lucide-react';
import type { DesignIssue, PricedLine } from '@shared';
import { designApi } from '../../../api/design.api';
import { catalogueApi } from '../../../api/catalogue.api';
import { designKeys, useDesign, useDesignFeatures } from './designQueries';
import { useDesignMapStore } from './designStore';
import { designError, isEditable } from './designFormat';
import { money, quantity } from './boqFormat';
import d from './Design.module.css';
import s from './PricedBoq.module.css';

const ORIGINS: { origin: PricedLine['origin']; title: string; note: string }[] = [
  { origin: 'derived', title: 'From the design', note: 'Each device and cable as the product it is (catalogue mappings).' },
  { origin: 'template', title: 'From templates', note: 'Template items, for every feature of the linked type.' },
  { origin: 'manual', title: 'Added by hand', note: 'Items added with a reason.' },
];

const qty = quantity;

export function PricedBoq() {
  // Nothing to price without an open design (and no queries are started for none)
  const designId = useDesignMapStore(st => st.designId);
  return designId ? <PricedBoqFor designId={designId} /> : null;
}

function PricedBoqFor({ designId }: { designId: string }) {
  const setFocusIssue = useDesignMapStore(st => st.setFocusIssue);
  const design = useDesign(designId);
  const features = useDesignFeatures(designId);
  const qc = useQueryClient();
  const id = designId;
  const priced = useQuery({ queryKey: designKeys.boqPriced(id), queryFn: () => designApi.boqPriced(id), enabled: !!designId });
  const choices = useQuery({ queryKey: designKeys.boqChoices(id), queryFn: () => designApi.boqChoices(id), enabled: !!designId });
  const editable = !!design.data && isEditable(design.data.status);
  const [shown, setShown] = useState<string | null>(null);
  const [removing, setRemoving] = useState<PricedLine | null>(null);
  const [adding, setAdding] = useState(false);

  const refresh = () => {
    for (const key of [designKeys.boqPriced(id), designKeys.boqChoices(id), designKeys.boq(id)]) {
      void qc.invalidateQueries({ queryKey: key, exact: true });
    }
  };
  const change = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSuccess: () => { refresh(); setRemoving(null); setAdding(false); },
  });

  const geom = useMemo(() => {
    const m = new Map<string, GeoJSON.Geometry>();
    for (const f of features.data?.features ?? []) if (f.properties?.id && f.geometry) m.set(String(f.properties.id), f.geometry);
    return m;
  }, [features.data]);

  const showOnMap = (ln: PricedLine) => {
    const gs = ln.feature_ids.map(fid => geom.get(fid)).filter(Boolean) as GeoJSON.Geometry[];
    const points = gs.filter(g => g.type === 'Point').map(g => (g as GeoJSON.Point).coordinates);
    const lines = gs.filter(g => g.type === 'LineString').map(g => (g as GeoJSON.LineString).coordinates);
    if (!points.length && !lines.length) { setShown(`${ln.code}: none of its features are in the working set any more.`); return; }
    const geometry = lines.length ? { type: 'MultiLineString', coordinates: lines } : { type: 'MultiPoint', coordinates: points };
    setFocusIssue({ id: `boq:${ln.key}`, severity: 'INFO', code: 'BOQ_LINE', rule: null, message: ln.item,
                    asset_id: null, cable_id: null, geometry, metadata: {} } as unknown as DesignIssue);
    const n = lines.length || points.length;
    setShown(`Showing ${n} ${n === 1 ? 'feature' : 'features'} of ${ln.code} on the map.`);
  };

  const p = priced.data;
  const manualId = (ln: PricedLine) => ln.key.split('|')[2];
  return (
    <section className={d.boqGroup} aria-label="Priced BOQ">
      <h3>Priced BOQ</h3>
      {priced.isLoading && <div className={d.skel} />}
      {priced.isError && <p className={d.err} role="alert">{designError(priced.error, "Couldn't price the BOQ.")}</p>}
      {p && (<>
        <p className={s.amount} aria-label="BOQ amount">
          <span>Amount</span> <strong>{money(p.amount, p.currency)}</strong>
          {p.unpriced_lines > 0 && <span className={s.muted}> · {p.unpriced_lines} {p.unpriced_lines === 1 ? 'line has' : 'lines have'} no rate</span>}
        </p>
        <p className={d.blockNote}>Rates are today's catalogue rates; submitting the BOQ copies them, and approval freezes them. No tax.</p>
        {p.warnings.length > 0 && (
          <ul className={s.warnings} aria-label="BOQ warnings">
            {p.warnings.map((w, i) => <li key={`${w.code}-${i}`}>{w.message}</li>)}
          </ul>
        )}
        {shown && <p className={s.muted} role="status">{shown}</p>}
        {ORIGINS.map(o => {
          const rows = p.lines.filter(l => l.origin === o.origin);
          if (!rows.length) return null;
          return (
            <section key={o.origin} className={s.group} aria-label={o.title}>
              <h4>{o.title}</h4>
              <p className={d.blockNote}>{o.note}</p>
              <table className={d.boqTable}>
                <thead><tr><th scope="col">Item</th><th scope="col" className={d.num}>Qty</th><th scope="col" className={d.num}>Rate</th>
                  <th scope="col" className={d.num}>Total</th><th scope="col"><span className={s.sr}>Actions</span></th></tr></thead>
                <tbody>
                  {rows.map(ln => (
                    <tr key={ln.key} aria-label={`${ln.code} ${ln.item}`}>
                      <td><code>{ln.code}</code> {ln.item}
                        {ln.template && <span className={s.tag}>{ln.template}</span>}
                        {ln.note && <span className={s.note}>{ln.note}</span>}</td>
                      <td className={d.num}>{qty(ln.quantity)} {ln.unit}</td>
                      <td className={d.num}>{money(ln.rate)}</td>
                      <td className={d.num}>{money(ln.total)}</td>
                      <td className={s.actions}>
                        {ln.feature_ids.length > 0 && (
                          <button type="button" className={s.iconBtn} aria-label={`Show ${ln.code} on the map`} onClick={() => showOnMap(ln)}>
                            <MapPin size={15} aria-hidden /></button>)}
                        {editable && ln.origin === 'template' && (
                          <button type="button" className={d.miniBtn} onClick={() => setRemoving(ln)}>Remove…</button>)}
                        {editable && ln.origin === 'manual' && (
                          <button type="button" className={s.iconBtn} aria-label={`Undo adding ${ln.code}`}
                            onClick={() => change.mutate(() => designApi.deleteBoqAdjustment(id, manualId(ln)))}><Undo2 size={15} aria-hidden /></button>)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          );
        })}
        {p.lines.length === 0 && <p className={d.blockNote}>Nothing priced yet: map the design's devices and cables to products in the catalogue, or load a template.</p>}
      </>)}

      {removing && (
        <ReasonForm title={`Remove ${removing.code} from ${removing.template}`} label="Why isn't it needed?" busy={change.isPending}
          onCancel={() => setRemoving(null)}
          onSubmit={reason => change.mutate(() => designApi.addBoqAdjustment(id, {
            kind: 'exclude', template_id: removing.template_id!, product_id: removing.product_id, reason }))} />
      )}
      {editable && <TemplatesBlock designId={id} choices={choices.data} busy={change.isPending}
        onLoad={tid => change.mutate(() => designApi.loadBoqTemplate(id, tid))}
        onUnload={tid => change.mutate(() => designApi.unloadBoqTemplate(id, tid))}
        onUndo={aid => change.mutate(() => designApi.deleteBoqAdjustment(id, aid))} />}
      {editable && (adding
        ? <AddItemForm busy={change.isPending} onCancel={() => setAdding(false)}
            onSubmit={(pid, q, reason) => change.mutate(() => designApi.addBoqAdjustment(id, { kind: 'add', product_id: pid, quantity: q, reason }))} />
        : <div className={d.choiceBtns}><button type="button" className={d.miniBtn} onClick={() => setAdding(true)}>Add an item…</button></div>)}
      {change.isError && <p className={d.err} role="alert">{designError(change.error)}</p>}
    </section>
  );
}

function TemplatesBlock({ designId, choices, busy, onLoad, onUnload, onUndo }: {
  designId: string; choices: import('@shared').BoqChoices | undefined; busy: boolean;
  onLoad: (templateId: string) => void; onUnload: (templateId: string) => void; onUndo: (adjustmentId: string) => void;
}) {
  const all = useQuery({ queryKey: ['catalogue', 'templates', false], queryFn: () => catalogueApi.templates(false), enabled: !!designId });
  const [pick, setPick] = useState('');
  const loaded = choices?.templates ?? [];
  const options = (all.data ?? []).filter(t => !loaded.some(l => l.template_id === t.id));
  const removed = (choices?.adjustments ?? []).filter(a => a.kind === 'exclude');
  return (
    <section className={s.group} aria-label="Templates in this BOQ">
      <h4>Templates</h4>
      {loaded.length === 0 && <p className={d.blockNote}>No template loaded.</p>}
      <ul className={s.plain}>
        {loaded.map(t => (
          <li key={t.template_id}>{t.name} <span className={s.muted}>{t.feature_type ? `· per ${t.feature_type.toLowerCase()}` : '· once'}</span>
            <button type="button" className={s.linkish} disabled={busy} onClick={() => onUnload(t.template_id)}>Unload</button></li>
        ))}
      </ul>
      <div className={s.inline}>
        <label className={s.sr} htmlFor="boq-template-pick">Template to load</label>
        <select id="boq-template-pick" className={s.select} value={pick} onChange={e => setPick(e.target.value)}>
          <option value="">Choose a template…</option>
          {options.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        <button type="button" className={d.miniBtn} data-strong disabled={!pick || busy} onClick={() => { onLoad(pick); setPick(''); }}>Load template</button>
      </div>
      {removed.length > 0 && (<>
        <h4>Removed from templates</h4>
        <ul className={s.plain} aria-label="Removed template items">
          {removed.map(a => (
            <li key={a.id}><code>{a.product_code}</code> {a.product_name} <span className={s.note}>{a.reason}</span>
              <button type="button" className={s.linkish} disabled={busy} onClick={() => onUndo(a.id)}>Put back</button></li>
          ))}
        </ul>
      </>)}
    </section>
  );
}

function ReasonForm({ title, label, busy, onCancel, onSubmit }: {
  title: string; label: string; busy: boolean; onCancel: () => void; onSubmit: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const submit = (e: FormEvent) => { e.preventDefault(); if (reason.trim()) onSubmit(reason.trim()); };
  return (
    <form className={s.form} aria-label={title} onSubmit={submit}>
      <p className={s.formTitle}>{title}</p>
      <label htmlFor="boq-reason">{label}</label>
      <textarea id="boq-reason" rows={2} maxLength={1000} required value={reason} onChange={e => setReason(e.target.value)} />
      <div className={d.choiceBtns}>
        <button type="button" className={d.miniBtn} onClick={onCancel}>Cancel</button>
        <button type="submit" className={d.miniBtn} data-strong disabled={busy || !reason.trim()}>Remove it</button>
      </div>
    </form>
  );
}

function AddItemForm({ busy, onCancel, onSubmit }: {
  busy: boolean; onCancel: () => void; onSubmit: (productId: string, quantity: string, reason: string) => void;
}) {
  const products = useQuery({ queryKey: ['catalogue', 'products', '', false], queryFn: () => catalogueApi.products({}) });
  const [pid, setPid] = useState('');
  const [q, setQ] = useState('1');
  const [reason, setReason] = useState('');
  const submit = (e: FormEvent) => { e.preventDefault(); if (pid && reason.trim()) onSubmit(pid, q.trim(), reason.trim()); };
  return (
    <form className={s.form} aria-label="Add an item" onSubmit={submit}>
      <p className={s.formTitle}>Add an item</p>
      <label htmlFor="boq-add-product">Product</label>
      <select id="boq-add-product" className={s.select} value={pid} onChange={e => setPid(e.target.value)} required>
        <option value="">Choose a product…</option>
        {(products.data ?? []).map(pr => <option key={pr.id} value={pr.id}>{pr.product_code} · {pr.product_name}</option>)}
      </select>
      <label htmlFor="boq-add-qty">Quantity</label>
      <input id="boq-add-qty" inputMode="decimal" value={q} onChange={e => setQ(e.target.value)} required />
      <label htmlFor="boq-add-reason">Why is it needed?</label>
      <textarea id="boq-add-reason" rows={2} maxLength={1000} required value={reason} onChange={e => setReason(e.target.value)} />
      <div className={d.choiceBtns}>
        <button type="button" className={d.miniBtn} onClick={onCancel}>Cancel</button>
        <button type="submit" className={d.miniBtn} data-strong disabled={busy || !pid || !reason.trim()}>Add item</button>
      </div>
    </form>
  );
}
