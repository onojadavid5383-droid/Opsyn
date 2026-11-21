// ============================================================
// OPSYN — an engineering project's workspace tabs (chunk C.4, classification addendum)
//   Design      its designs; each opens Manual design or Auto design on the map (ProjectDesigns)
//   BOQ         the project's BOQ chain (master / children), from the BOQ register
//   Deployment  each design's deployment state and progress
//   As-built    accepted revision and child BOQ per design (chunk 3.5)
// Everything reads the existing records (designs, /boqs, /designs/{id}/deployment); nothing new is stored.
// ============================================================

import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { Design } from '@shared';
import { boqApi } from '../../api/boq.api';
import { Badge } from '../../components/ui';
import { useDeployment, useProjectDesigns } from '../network-map/design/designQueries';
import { DESIGN_STATUS_LABEL, DESIGN_STATUS_TONE, designHref } from '../network-map/design/designFormat';
import { BOQ_STATUS, money } from '../network-map/design/boqFormat';
import d from '../network-map/design/Design.module.css';
import s from '../../pages/boq/Boq.module.css';

export const WORKSPACE_TABS = ['design', 'boq', 'deployment', 'as-built'] as const;
export type WorkspaceTab = typeof WORKSPACE_TABS[number];
export const WORKSPACE_LABEL: Record<WorkspaceTab, string> = {
  design: 'Design', boq: 'BOQ', deployment: 'Deployment', 'as-built': 'As-built',
};

/** A design opened on the map with one of its panels (the map reads ?panel=) */
export const designPanelHref = (id: string, panel: 'auto' | 'manual' | 'boq' | 'deployment') => `${designHref(id)}&panel=${panel}`;

// ── BOQ ───────────────────────────────────────────────────────

export function ProjectBoqs({ projectId }: { projectId: string }) {
  const boqs = useQuery({ queryKey: ['boqs', 'project', projectId], queryFn: () => boqApi.list({ projectId }) });
  const rows = [...(boqs.data ?? [])].sort((a, b) => (a.sequence ?? 0) - (b.sequence ?? 0));
  return (
    <section aria-labelledby="pw-boq" className={d.designs}>
      <header className={d.designsHead}>
        <div>
          <h2 id="pw-boq" className={d.designsTitle}>BOQ chain</h2>
          <p className={d.designsLede}>
            The project's master BOQ and its children, in order. Each is a complete, approved bill; only approved BOQs are
            released to finance, stores, audit and deployment. Prepare a BOQ from a design (Design tab → open → BOQ).
          </p>
        </div>
        <div className={d.designsActions}><Link className={d.ghostBtn} to="/boqs">All BOQs</Link></div>
      </header>
      {boqs.isLoading ? <p className={s.muted}>Loading BOQs…</p>
        : boqs.isError ? <p role="alert" className={s.err}>Could not load this project's BOQs.</p>
        : rows.length === 0 ? <p className={s.muted}>No BOQ has been submitted for this project yet.</p>
        : (
          <table className={s.table} aria-label="Project BOQs">
            <thead><tr><th>BOQ</th><th>Kind</th><th>Design</th><th>Status</th><th className={s.num}>Amount</th></tr></thead>
            <tbody>
              {rows.map(b => (
                <tr key={b.request_id}>
                  <td><Link to={`/boqs/${b.request_id}`}>{b.boq_number}</Link></td>
                  <td>{b.role === 'master' ? 'Master' : b.role === 'child' ? `Child of ${b.parent_number ?? '—'}` : '—'}</td>
                  <td>{b.design_name}{b.version_no != null && <span className={s.sub}>version {b.version_no}</span>}</td>
                  <td><span className={s.status} data-status={b.status}>{BOQ_STATUS[b.status] ?? b.status}</span></td>
                  <td className={s.num}>{money(b.amount, b.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
    </section>
  );
}

// ── Deployment ────────────────────────────────────────────────

function DeploymentRow({ design }: { design: Design }) {
  const dep = useDeployment(design.id);
  const p = dep.data;
  const state = !p ? (dep.isLoading ? 'Loading…' : 'Unavailable')
    : p.deployment?.promoted_at ? 'Handed over'
    : p.deployment?.status === 'ACCEPTED' ? 'As-built accepted'
    : p.deployment ? 'Under construction'
    : 'Not started';
  return (
    <tr>
      <td><Link to={designPanelHref(design.id, 'deployment')}>{design.name}</Link></td>
      <td><Badge tone={DESIGN_STATUS_TONE[design.status]} dot>{DESIGN_STATUS_LABEL[design.status]}</Badge></td>
      <td>{state}</td>
      <td className={s.num}>{p && p.deployment ? `${p.installed_pct}%` : '—'}</td>
      <td className={s.num}>{p && p.deployment ? `${p.verified_pct}%` : '—'}</td>
    </tr>
  );
}

export function ProjectDeployment({ projectId }: { projectId: string }) {
  const designs = useProjectDesigns(projectId);
  const list = designs.data ?? [];
  return (
    <section aria-labelledby="pw-dep" className={d.designs}>
      <header className={d.designsHead}>
        <div>
          <h2 id="pw-dep" className={d.designsTitle}>Deployment</h2>
          <p className={d.designsLede}>
            Construction of each design: started once its design and BOQ are approved, then installed and verified on the map,
            and handed over to the live network.
          </p>
        </div>
      </header>
      {designs.isLoading ? <p className={s.muted}>Loading designs…</p>
        : list.length === 0 ? <p className={s.muted}>This project has no designs yet.</p>
        : (
          <table className={s.table} aria-label="Deployment by design">
            <thead><tr><th>Design</th><th>Design status</th><th>Construction</th><th className={s.num}>Installed</th><th className={s.num}>Verified</th></tr></thead>
            <tbody>{list.map(x => <DeploymentRow key={x.id} design={x} />)}</tbody>
          </table>
        )}
    </section>
  );
}

// ── As-built ──────────────────────────────────────────────────

function AsBuiltRow({ design }: { design: Design }) {
  const query = useDeployment(design.id);
  const dep = query.data?.deployment;
  return <tr>
    <td><Link to={designPanelHref(design.id, 'deployment')}>{design.name}</Link></td>
    <td>{query.isLoading ? 'Loading…' : query.isError ? 'Unavailable' : dep?.asbuilt_version_no != null ? `Version ${dep.asbuilt_version_no}` : 'Not accepted yet'}</td>
    <td>{dep?.asbuilt_boq ? <Link to={`/boqs/${dep.asbuilt_boq.request_id}`}>{dep.asbuilt_boq.boq_number}</Link> : '—'}</td>
    <td>{dep?.asbuilt_boq?.status ?? '—'}</td>
  </tr>;
}

export function ProjectAsBuilt({ projectId }: { projectId: string }) {
  const designs = useProjectDesigns(projectId);
  return (
    <section aria-labelledby="pw-ab" className={d.designs}>
      <header className={d.designsHead}>
        <div>
          <h2 id="pw-ab" className={d.designsTitle}>As-built</h2>
          <p className={d.designsLede}>
            Accepted as-built revisions and their child BOQs. Open a design to review verified work and accept its as-built.
          </p>
        </div>
      </header>
      {designs.isLoading ? <p className={s.muted}>Loading designs…</p>
        : designs.isError ? <p role="alert" className={s.err}>Could not load this project's designs.</p>
        : !designs.data?.length ? <p className={s.muted}>This project has no designs yet.</p>
        : <table className={s.table} aria-label="As-built by design">
          <thead><tr><th>Design</th><th>Accepted revision</th><th>As-built BOQ</th><th>BOQ status</th></tr></thead>
          <tbody>{designs.data.map(x => <AsBuiltRow key={x.id} design={x} />)}</tbody>
        </table>}
    </section>
  );
}
