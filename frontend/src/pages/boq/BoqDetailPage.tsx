// ============================================================
// OPSYN — one BOQ (chunk 2.5): the frozen record of what a design version
// costs. Tabs: Products (priced, with rate source and date), Engineering
// (what was measured: counts, route metres, allowances), Changes (against
// the previous revision), Approval (who decided what, when). Lines open the
// design on the map with their features highlighted.
// ============================================================

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import type { BaselineLine, BoqDetail, BoqParentChange } from '@shared';
import { boqApi } from '../../api/boq.api';
import { Tabs } from '../../components/ui';
import { Page, PageHeader } from '../../components/layout/Page';
import { BOQ_STATUS, money, quantity } from '../../features/network-map/design/boqFormat';
import s from './Boq.module.css';

type Tab = 'products' | 'engineering' | 'changes' | 'approval';
const MAX_FOCUS = 100;
const when = (v: string | null) => (v ? new Date(v).toLocaleString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');
const day = (v: string | null) => (v ? new Date(v).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—');

function mapHref(designId: string, line: BaselineLine): string | null {
  const ids = line.sources.filter(src => src.kind !== 'live_asset').map(src => src.feature_id).slice(0, MAX_FOCUS);
  return ids.length ? `/network?mode=design&design=${designId}&focus=${ids.join(',')}` : null;
}

/** Chunk 2.7: download the BOQ as a PDF (fetched with the user's session, then saved) */
function DownloadPdf({ requestId, number }: { requestId: string; number: string }) {
  const [state, setState] = useState<'idle' | 'busy' | 'error'>('idle');
  const download = async () => {
    setState('busy');
    try {
      const blob = await boqApi.pdf(requestId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${number}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setState('idle');
    } catch {
      setState('error');
    }
  };
  return (
    <span className={s.pdfAction}>
      <button type="button" className={s.ghostBtn} onClick={download} disabled={state === 'busy'}>
        {state === 'busy' ? 'Preparing PDF…' : 'Download PDF'}
      </button>
      {state === 'error' && <span role="alert" className={s.err}>Couldn't prepare the PDF.</span>}
    </span>
  );
}

export default function BoqDetailPage() {
  const { requestId = '' } = useParams();
  const [tab, setTab] = useState<Tab>('products');
  const q = useQuery({ queryKey: ['boq', requestId], queryFn: () => boqApi.get(requestId), enabled: !!requestId });
  if (q.isLoading) return <Page><p className={s.muted}>Loading the BOQ…</p></Page>;
  if (q.isError || !q.data) return <Page><p className={s.err} role="alert">Couldn't load this BOQ.</p></Page>;
  const { baseline: b, request: r, design, diff } = q.data;
  const priced = b.lines.filter(l => l.kind === 'priced');
  const engineering = b.lines.filter(l => l.kind === 'engineering');
  const approver = [...r.steps].reverse().find(st => st.status === 'APPROVED');
  return (
    <Page>
      <p className={s.crumbs}><Link to="/boqs">BOQs</Link> / {b.boq_number}</p>
      <PageHeader title={b.boq_number}
        lede={<>{design.project_name} · {design.name}{design.version_no != null && ` · version ${design.version_no}`}</>}
        primary={<span className={s.headerActions}>
          <DownloadPdf requestId={requestId} number={b.boq_number} />
          <Link className={s.linkBtn} to={`/network?mode=design&design=${design.id}`}>Open the design</Link>
        </span>} />
      <Chain detail={q.data} />
      <dl className={s.facts} aria-label="BOQ summary">
        <div><dt>Status</dt><dd><span className={s.status} data-status={b.status}>{BOQ_STATUS[b.status] ?? b.status}</span></dd></div>
        <div><dt>Amount</dt><dd className={s.big}>{money(b.amount, b.currency)}</dd></div>
        <div><dt>Revision</dt><dd>{b.revision}</dd></div>
        <div><dt>Submitted</dt><dd>{r.submitted_by ?? '—'} · {day(r.submitted_at)}</dd></div>
        <div><dt>Approved</dt><dd>{approver ? `${approver.decided_by ?? '—'} · ${day(approver.decided_at)}` : '—'}</dd></div>
        <div><dt>Counted with</dt><dd>{b.rule_version ?? '—'}</dd></div>
      </dl>
      {b.status === 'approved' && (
        <p className={s.note}>Approved and released to finance, stores, audit and deployment{b.released_at ? ` on ${day(b.released_at)}` : ''}.
          Quantities and rates are frozen: later catalogue changes don't alter this BOQ.</p>
      )}
      {b.warnings.length > 0 && (
        <ul className={s.warnings} aria-label="BOQ warnings">{b.warnings.map((w, i) => <li key={i}>{w.message}</li>)}</ul>
      )}
      <Tabs<Tab> label="BOQ sections" idPrefix="boq" value={tab} onChange={setTab} items={[
        { value: 'products', label: 'Products', count: priced.length },
        { value: 'engineering', label: 'Engineering', count: engineering.length },
        { value: 'changes', label: q.data.chain.parent ? 'Changes vs parent' : 'Changes',
          count: q.data.chain.changes ? q.data.chain.changes.priced.length + q.data.chain.changes.engineering.length : diff.changes.length },
        { value: 'approval', label: 'Approval' },
      ]} />
      <div id="boq-panel" role="tabpanel" aria-labelledby={`boq-tab-${tab}`} className={s.panel}>
        {tab === 'products' && <Products detail={q.data} lines={priced} />}
        {tab === 'engineering' && <Engineering detail={q.data} lines={engineering} />}
        {tab === 'changes' && <Changes detail={q.data} />}
        {tab === 'approval' && <Approval detail={q.data} />}
      </div>
    </Page>
  );
}

function Products({ detail, lines }: { detail: BoqDetail; lines: BaselineLine[] }) {
  const b = detail.baseline;
  if (!lines.length) return <p className={s.muted}>No priced lines: this BOQ was submitted before products were mapped, or nothing was mapped.</p>;
  return (
    <table className={s.table} aria-label="Priced products">
      <thead><tr><th scope="col">Item</th><th scope="col">From</th><th scope="col" className={s.num}>Quantity</th>
        <th scope="col" className={s.num}>Rate</th><th scope="col">Rate set</th><th scope="col" className={s.num}>Total</th><th scope="col"><span className={s.sr}>Map</span></th></tr></thead>
      <tbody>
        {lines.map(l => {
          const href = mapHref(b.design_id, l);
          return (
            <tr key={l.id} aria-label={`${l.code} ${l.item}`}>
              <td><code>{l.code}</code> {l.item}{l.note && <span className={s.sub}>{l.note}</span>}</td>
              <td>{l.group}</td>
              <td className={s.num}>{quantity(l.quantity)} {l.unit}</td>
              <td className={s.num}>{money(l.rate)}</td>
              <td>{day(l.rate_date)}</td>
              <td className={s.num}>{money(l.total)}</td>
              <td>{href && <Link to={href} className={s.small} aria-label={`Show ${l.code} on the map`}>On map</Link>}</td>
            </tr>
          );
        })}
      </tbody>
      <tfoot><tr><th scope="row" colSpan={5}>Total (no tax)</th><td className={s.num}><strong>{money(b.amount, b.currency)}</strong></td><td /></tr></tfoot>
    </table>
  );
}

function Engineering({ detail, lines }: { detail: BoqDetail; lines: BaselineLine[] }) {
  const b = detail.baseline;
  const allow = b.allowances && Object.keys(b.allowances).length ? JSON.stringify(b.allowances) : 'none';
  return (<>
    <p className={s.muted}>What was measured on design version {detail.design.version_no ?? '—'}. Allowances used: {allow}.</p>
    <table className={s.table} aria-label="Engineering quantities">
      <thead><tr><th scope="col">Line</th><th scope="col">Rule</th><th scope="col" className={s.num}>Quantity</th><th scope="col">Bought</th><th scope="col"><span className={s.sr}>Map</span></th></tr></thead>
      <tbody>
        {lines.map(l => {
          const href = mapHref(b.design_id, l);
          return (
            <tr key={l.id} aria-label={l.item}>
              <td>{l.item}{l.group && <span className={s.sub}>{l.group}</span>}</td>
              <td title={l.rule ? b.rules[l.rule.split(':')[0]] : undefined}>{l.rule}</td>
              <td className={s.num}>{quantity(l.quantity)} {l.unit}</td>
              <td>{l.purchase ? 'Yes' : 'No'}</td>
              <td>{href && <Link to={href} className={s.small} aria-label={`Show ${l.item} on the map`}>On map</Link>}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  </>);
}

function Chain({ detail }: { detail: BoqDetail }) {
  const c = detail.chain;
  if (!c.members.length) return null;
  return (
    <nav className={s.chain} aria-label="BOQ chain">
      <span className={s.muted}>{c.role === 'master' ? 'Master BOQ of the project' : c.role === 'child' ? 'Child BOQ' : 'BOQ'} · chain:</span>
      <ol>
        {c.members.map(m => (
          <li key={m.id}>
            {m.id === detail.baseline.id
              ? <strong aria-current="page">{m.boq_number}</strong>
              : <Link to={`/boqs/${m.request_id}`}>{m.boq_number}</Link>}
            <span className={s.muted}> · {BOQ_STATUS[m.status] ?? m.status}</span>
          </li>
        ))}
      </ol>
    </nav>
  );
}

function ParentChanges({ detail }: { detail: BoqDetail }) {
  const c = detail.chain;
  const ch = c.changes!;
  const cur = detail.baseline.currency;
  const sign = (v: string) => (Number(v) > 0 ? `+${quantity(v)}` : quantity(v));
  const label = (r: BoqParentChange) => (r.kind === 'added' ? 'New' : r.kind === 'removed' ? 'Gone' : 'Changed');
  return (<>
    <p className={s.muted}>
      Compared with its parent <Link to={`/boqs/${c.parent!.request_id}`}>{c.parent!.boq_number}</Link>. A child is a complete BOQ,
      priced at the catalogue rates of its submission. Amount {money(ch.amount_before, cur)} → {money(ch.amount_after, cur)}
      {ch.amount_change != null && <> ({Number(ch.amount_change) >= 0 ? '+' : ''}{money(ch.amount_change)})</>}.
    </p>
    {ch.priced.length === 0 && ch.engineering.length === 0 && <p className={s.muted}>Nothing changed against the parent.</p>}
    {ch.priced.length > 0 && (
      <table className={s.table} aria-label="Priced changes vs parent">
        <thead><tr><th scope="col">Product</th><th scope="col">What</th><th scope="col" className={s.num}>Quantity</th>
          <th scope="col" className={s.num}>Rate</th><th scope="col" className={s.num}>Total</th></tr></thead>
        <tbody>{ch.priced.map(r => (
          <tr key={`p-${r.code}-${r.item}`} aria-label={`${r.code} ${r.item}`}>
            <td><code>{r.code}</code> {r.item}</td><td>{label(r)}</td>
            <td className={s.num}>{quantity(r.before)} → {quantity(r.after)} {r.unit} ({sign(r.change)})</td>
            <td className={s.num}>{money(r.rate_before)} → {money(r.rate_after)}</td>
            <td className={s.num}>{money(r.total_before)} → {money(r.total_after)}</td>
          </tr>))}</tbody>
      </table>
    )}
    {ch.engineering.length > 0 && (
      <table className={s.table} aria-label="Engineering changes vs parent">
        <thead><tr><th scope="col">Measured</th><th scope="col">What</th><th scope="col" className={s.num}>Quantity</th></tr></thead>
        <tbody>{ch.engineering.map(r => (
          <tr key={`e-${r.code}-${r.item}`}><td>{r.item}</td><td>{label(r)}</td>
            <td className={s.num}>{quantity(r.before)} → {quantity(r.after)} {r.unit} ({sign(r.change)})</td></tr>))}</tbody>
      </table>
    )}
  </>);
}

function Changes({ detail }: { detail: BoqDetail }) {
  if (detail.chain.parent && detail.chain.changes) return <ParentChanges detail={detail} />;
  const d = detail.diff;
  if (d.previous_revision == null) return <p className={s.muted}>{detail.chain.role === 'master'
    ? 'This is the master BOQ of the project: it has no parent to compare with.'
    : "This is the first revision of this design's BOQ: nothing to compare with yet."}</p>;
  if (!d.changes.length) return <p className={s.muted}>No quantity changed since revision {d.previous_revision}.</p>;
  return (
    <table className={s.table} aria-label={`Changes since revision ${d.previous_revision}`}>
      <thead><tr><th scope="col">Item</th><th scope="col" className={s.num}>Before</th><th scope="col" className={s.num}>After</th><th scope="col" className={s.num}>Change</th></tr></thead>
      <tbody>{d.changes.map(c => (
        <tr key={`${c.code}-${c.item}`}><td>{c.item}</td><td className={s.num}>{c.before}</td><td className={s.num}>{c.after}</td>
          <td className={s.num}>{c.change > 0 ? `+${c.change}` : c.change}</td></tr>))}</tbody>
    </table>
  );
}

function Approval({ detail }: { detail: BoqDetail }) {
  const r = detail.request;
  return (<>
    <ol className={s.steps} aria-label="Approval steps">
      <li><strong>Submitted</strong> by {r.submitted_by ?? '—'} · {when(r.submitted_at)}{r.note && <span className={s.sub}>{r.note}</span>}</li>
      {r.steps.map(st => (
        <li key={st.step_no}><strong>{st.label}</strong>: {st.status.toLowerCase()}
          {st.decided_by && <> by {st.decided_by} · {when(st.decided_at)}</>}{st.comment && <span className={s.sub}>{st.comment}</span>}</li>
      ))}
    </ol>
    <p className={s.muted}>Fingerprint <code>{detail.baseline.content_hash?.slice(0, 16) ?? '—'}</code>: it changes if any line, quantity, rate or source would.</p>
  </>);
}
