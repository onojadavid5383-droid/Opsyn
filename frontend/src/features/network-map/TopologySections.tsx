// ============================================================
// OPSYN NETWORK MAP — inspector sections for topology (Phase 3).
//   UtilisationSection  capacity in use from GET …/utilisation, with where
//                       the number comes from (never a bare percentage)
//   ConnectionsSection  what feeds this asset and what it feeds; trace
//                       buttons; add a link by hand; remove hand-made ones
//                       (derived links change through their source data)
//   FibresSection       a cable's fibres by tube in TIA-598 colours; record
//                       a fibre's status
// ============================================================

import { useState } from 'react';
import { Trash2 } from 'lucide-react';
import type {
  NetConnection, NetFibre, NetFibreStatus, NetTraceDirection, NetUtilisationBasis,
  NetUtilisationState, NetPortTraceDirection,
} from '@shared';
import type { ApiError } from '../../api/client';
import {
  useClaims, useConnections, useDeleteConnection, useFibres, useSetFibre, useUtilisation,
} from './queries';
import { formatLength } from './mapMath';
import { ClaimBox } from './CapacitySections';
import { CorePathView } from './FibrePathSections';
import { CONNECTION_LABEL, DERIVED_LABEL, FAULT_COLOR } from './symbology';
import s from './NetworkMap.module.css';

function errorText(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403) return "You don't have permission to change the live network. Ask an administrator for network editing access.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

// ── Utilisation ──────────────────────────────────────────────

const STATE_LABEL: Record<NetUtilisationState, string> = {
  ok: 'Room to grow', warning: 'Filling up', critical: 'Nearly full', full: 'Over capacity', unknown: 'Not known',
};
const STATE_COLOR: Record<NetUtilisationState, string> = {
  ok: '#1F8A4C', warning: '#C77700', critical: FAULT_COLOR, full: FAULT_COLOR, unknown: '#94A3B8',
};
const BASIS_TEXT: Record<NetUtilisationBasis, string> = {
  ports: 'Counted from PON ports marked in use.',
  fat_ports: 'Ports of the FATs this FDT feeds.',
  connections: 'Counted from the assets it feeds.',
  recorded: 'As recorded on the asset; nothing is connected below it yet.',
  none: 'Nothing is connected below it and no figure is recorded.',
};

export function UtilisationSection({ assetId, capacityLabel }: { assetId: string; capacityLabel: string }) {
  const { data: u, isLoading, isError } = useUtilisation(assetId);
  return (
    <section className={s.section} aria-labelledby="insp-capacity">
      <h3 id="insp-capacity" className={s.sectionTitle}>Capacity</h3>
      {isLoading && <div className={s.skeleton} />}
      {isError && <p className={s.error} role="alert">Capacity could not be loaded.</p>}
      {u && (
        <>
          <dl className={s.facts}>
            <dt>{capacityLabel}</dt><dd>{u.capacity ?? 'Not recorded'}</dd>
            <dt>In use</dt><dd>{u.used ?? 'Not known'}{u.pct != null && ` (${Math.round(u.pct)}%)`}</dd>
            {u.available != null && (<><dt>Free</dt><dd>{Math.max(u.available, 0)}</dd></>)}
          </dl>
          {u.pct != null && (
            <div className={s.meter} role="meter" aria-label={`${capacityLabel} in use`}
              aria-valuemin={0} aria-valuemax={u.capacity ?? 0} aria-valuenow={u.used ?? 0}
              aria-valuetext={`${Math.round(u.pct)}%, ${STATE_LABEL[u.state].toLowerCase()}`}>
              <div className={s.meterFill} style={{ width: `${Math.min(100, u.pct)}%`, background: STATE_COLOR[u.state] }} />
            </div>
          )}
          <p className={s.utilState} style={{ ['--state-color' as string]: STATE_COLOR[u.state] }}>
            <span className={s.stateMark} aria-hidden="true" data-state={u.state} />
            {STATE_LABEL[u.state]}
          </p>
          <p className={s.hint}>{BASIS_TEXT[u.basis]}</p>
        </>
      )}
    </section>
  );
}

// ── Connections ──────────────────────────────────────────────

function ConnectionRow({ c, direction, onGoTo, onRemove, removing }: {
  c: NetConnection; direction: string; onGoTo: (id: string, code: string) => void; onRemove: (id: string) => void; removing: boolean;
}) {
  return (
    <tr>
      <th scope="row">
        <button type="button" className={s.refBtn} onClick={() => onGoTo(c.peer.id, c.peer.asset_code)}>{c.peer.asset_code}</button>
      </th>
      <td>{direction}</td>
      <td>
          {CONNECTION_LABEL[c.connection_type]}
          {c.via_cable && ` via ${c.via_cable.asset_code}${c.via_cable.length_m != null ? `, ${formatLength(c.via_cable.length_m)}` : ''}`}
      </td>
      <td>{c.derived_from ? DERIVED_LABEL[c.derived_from] ?? 'From other records' : 'Added by hand'}</td>
      <td>
      {!c.derived_from && (
        <button type="button" className={s.iconBtn} onClick={() => onRemove(c.id)} disabled={removing}
          aria-label={`Remove the link with ${c.peer.asset_code}`} title="Remove this link">
          <Trash2 size={15} aria-hidden />
        </button>
      )}
      </td>
    </tr>
  );
}

export function ConnectionsSection({ assetId, onGoTo, direction, search }: {
  assetId: string; search: string;
  onGoTo: (id: string, code: string) => void; direction?: NetTraceDirection;
}) {
  const { data, isLoading, isError } = useConnections(assetId);
  const remove = useDeleteConnection();
  const groups = [
    { direction: 'upstream', label: 'Upstream', links: data?.upstream ?? [] },
    { direction: 'downstream', label: 'Downstream', links: data?.downstream ?? [] },
  ].filter(group => !direction || group.direction === direction);
  const query = search.trim().toLowerCase();
  const rows = groups.flatMap(group => group.links
    .filter(link => [link.peer.asset_code, link.peer.name, link.via_cable?.asset_code, CONNECTION_LABEL[link.connection_type]]
      .some(value => value?.toLowerCase().includes(query)))
    .map(link => ({ link, label: group.label })));
  const heading = direction === 'upstream' ? 'Upstream connections' : direction === 'downstream' ? 'Downstream connections' : 'Connections';

  return (
    <div className={s.section}>
      {isLoading && <div className={s.skeleton} />}
      {isError && <p className={s.error} role="alert">Connections could not be loaded.</p>}
      {data && (
        <>
          {rows.length ? (
            <div className={s.inspTableScroll}>
              <table className={s.inspTable} aria-label={heading}>
                <thead><tr><th scope="col">Asset</th><th scope="col">Direction</th><th scope="col">Connection</th><th scope="col">Source</th><th scope="col">Actions</th></tr></thead>
                <tbody>{rows.map(({ link, label }) => (
                  <ConnectionRow key={link.id} c={link} direction={label} onGoTo={onGoTo}
                    onRemove={id => remove.mutate(id)} removing={remove.isPending} />
                ))}</tbody>
              </table>
            </div>
          ) : <p className={s.muted}>{query ? 'No connections match your search.' : 'No connections recorded.'}</p>}
          {errorText(remove.error) && <p className={s.error} role="alert">{errorText(remove.error)}</p>}
        </>
      )}
    </div>
  );
}

// ── Fibres ───────────────────────────────────────────────────

const FIBRE_STATUS_LABEL: Record<NetFibreStatus, string> = {
  FREE: 'Free', USED: 'In use', RESERVED: 'Reserved', FAULTY: 'Faulty', DARK: 'Dark (unlit)',
};

export function FibresSection({ cableId, statuses }: { cableId: string; statuses: NetFibreStatus[] }) {
  const { data: fibres, isLoading, isError } = useFibres(cableId);
  const claims = useClaims('cable', cableId);                    // chunk 5.4
  const save = useSetFibre(cableId);
  const [chosen, setChosen] = useState<NetFibre | null>(null);
  const [status, setStatus] = useState<NetFibreStatus>('FREE');
  const [tubeNo, setTubeNo] = useState(1);
  const [direction, setDirection] = useState<NetPortTraceDirection>();

  const tubes = new Map<number, NetFibre[]>();
  for (const f of fibres ?? []) tubes.set(f.tube_no, [...(tubes.get(f.tube_no) ?? []), f]);
  const visibleTubes = [...tubes.entries()].filter(([tube]) => tubes.size <= 12 || tube === tubeNo);
  function shownStatus(fibre: NetFibre): NetFibreStatus {
    if (fibre.status === 'FAULTY' || fibre.status === 'DARK') return fibre.status;
    if (fibre.ends?.length || fibre.status === 'USED' || claims.data?.[fibre.fiber_no]?.kind === 'ALLOCATED') return 'USED';
    return claims.data?.[fibre.fiber_no]?.kind === 'RESERVED' ? 'RESERVED' : fibre.status;
  }
  const used = (fibres ?? []).filter(f => shownStatus(f) === 'USED').length;

  return (
    <section className={s.section} aria-labelledby="insp-fibres">
      <h3 id="insp-fibres" className={s.sectionTitle}>Fibres</h3>
      {isLoading && <div className={s.skeleton} />}
      {isError && <p className={s.error} role="alert">Fibres could not be loaded.</p>}
      {fibres && fibres.length === 0 && <p className={s.muted}>No fibre count recorded for this cable.</p>}
      {fibres && fibres.length > 0 && (
        <>
          <p className={s.muted} style={{ marginTop: 0 }}>{fibres.length} fibres, {used} in use. Choose a fibre to record its status.</p>
          {tubes.size > 12 && <div className={s.formRow}>
            <label htmlFor="fibre-tube">Buffer tube</label>
            <select id="fibre-tube" value={tubeNo} onChange={e => { setTubeNo(Number(e.target.value)); setChosen(null); setDirection(undefined); }}>
              {[...tubes.entries()].map(([tube, fs]) => <option key={tube} value={tube}>
                Tube {tube} · {fs[0].tube_colour} · Group {fs[0].tube_group}
              </option>)}
            </select>
          </div>}
          {visibleTubes.map(([tube, fs]) => (
            <div key={tube} className={s.tube}>
              <span className={s.tubeLabel}>
                <span className={s.tubeSwatch} style={{ background: fs[0].tube_colour_hex }} aria-hidden="true" />
                Tube {tube}, {fs[0].tube_colour.toLowerCase()}
                {fs[0].tube_group != null && ` · Group ${fs[0].tube_group}`}
              </span>
              <div className={s.fibres} role="group" aria-label={`Tube ${tube}`}>
                {fs.map(f => (
                  <button key={f.fiber_no} type="button" className={s.fibre} data-status={shownStatus(f)}
                    aria-pressed={chosen?.fiber_no === f.fiber_no}
                    style={{ ['--fibre' as string]: f.colour_hex }}
                    onClick={() => { setChosen(f); setStatus(f.status); setDirection(undefined); save.reset(); }}
                    aria-label={`Fibre ${f.fiber_no}, ${f.colour.toLowerCase()}, ${FIBRE_STATUS_LABEL[shownStatus(f)].toLowerCase()}`}
                    title={`Fibre ${f.fiber_no}: ${f.colour}, ${FIBRE_STATUS_LABEL[shownStatus(f)]}`} />
                ))}
              </div>
            </div>
          ))}
          <p className={s.hint}>Filled: in use. Ring: free. Crossed: faulty.</p>
          {chosen && (
            <form className={s.transition} onSubmit={e => { e.preventDefault(); save.mutate({ fiberNo: chosen.fiber_no, status }, { onSuccess: f => setChosen(f) }); }}>
              <label className={s.srOnly} htmlFor="fibre-status">Status of fibre {chosen.fiber_no}</label>
              <span className={s.fibreChosen}>Fibre {chosen.fiber_no}</span>
              <select id="fibre-status" value={status} onChange={e => setStatus(e.target.value as NetFibreStatus)}>
                {statuses.map(st => <option key={st} value={st}>{FIBRE_STATUS_LABEL[st]}</option>)}
              </select>
              <button type="submit" className={s.primaryBtn} disabled={save.isPending || status === chosen.status}>
                {save.isPending ? 'Saving…' : 'Save'}
              </button>
            </form>
          )}
          {errorText(save.error) && <p className={s.error} role="alert">{errorText(save.error)}</p>}
          {chosen?.ends?.length ? <ul className={s.ductList} aria-label="Recorded fibre ends">
            {chosen.ends.map(end => <li key={end.side}>
              End {end.side} · {end.asset_code} · {end.port ?? 'Splice'}
            </li>)}
          </ul> : chosen && <p className={s.hint}>No terminations or splices recorded on this fibre.</p>}
          {chosen && (
            <ClaimBox target={{ cable_id: cableId, fiber_no: chosen.fiber_no }} label={`fibre ${chosen.fiber_no}`}
              claim={claims.data?.[String(chosen.fiber_no)]} />
          )}
          {chosen && <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setDirection('upstream')}>Trace fibre upstream</button>
            <button type="button" className={s.linkBtn} onClick={() => setDirection('downstream')}>Trace fibre downstream</button>
          </div>}
          {chosen && direction && <CorePathView cableId={cableId} fiberNo={chosen.fiber_no} direction={direction}
            onClose={() => setDirection(undefined)} />}
          {claims.data && Object.keys(claims.data).length > 0 && (
            <p className={s.hint}>
              {Object.values(claims.data).filter(c => c.kind === 'RESERVED').length} reserved,{' '}
              {Object.values(claims.data).filter(c => c.kind === 'ALLOCATED').length} allocated.
            </p>
          )}
        </>
      )}
    </section>
  );
}
