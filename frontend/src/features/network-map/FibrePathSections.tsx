// ============================================================
// OPSYN NETWORK MAP — fibre and port paths in the inspector (chunk 5.3). Recorded, then followed:
//
//   PortsSection     a device's ports (made from its type and capacity): the fibre on each, connect / disconnect a
//                    fibre (a cable that ends here, and its fibre number), and Trace: every path from the port, hop by
//                    hop -- fibres with their colours, splices with their loss, the splitter, the far port -- ending in
//                    a port, a free output, or an end where nothing is recorded (never guessed)
//   SplicesSection   a device where cables end: the splices made in it, add one (two fibres of cables ending here,
//                    optional loss), remove one
// ============================================================

import { useEffect, useId, useState, type FormEvent } from 'react';
import { Route, Scissors, Trash2, X } from 'lucide-react';
import type { NetClaim, NetFibreRef, NetPathHop, NetPortList, NetPortPath, NetPortTraceDirection, NetSpliceList } from '@shared';
import type { ApiError } from '../../api/client';
import { useAddSplice, useAddSpliceTray, useClaims, useCorePath, usePortPath, usePorts, useRemoveSplice, useSetPortFibre, useUpdateSplice,
  useSetPortPatch, useSplices } from './queries';
import { CabinetInventoryMetrics, ClaimBox } from './CapacitySections';
import { useNetworkMapStore } from './store';
import s from './NetworkMap.module.css';

function message(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403) return "You don't have permission to change the live network. Ask an administrator for network editing access.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

function Swatch({ hex, label }: { hex: string; label: string }) {
  return <span className={s.swatch} style={{ background: hex }} role="img" aria-label={label} />;
}

function fibreText(f: Pick<NetFibreRef, 'fiber_no' | 'colour' | 'tube_no' | 'tube_colour' | 'tube_group' | 'position'> & { cable_code: string }, detailed = false) {
  if (detailed && f.tube_group != null) {
    return `${f.cable_code} fibre ${f.fiber_no} (tube ${f.tube_no}, group ${f.tube_group}, ${f.tube_colour}; position ${f.position}, ${f.colour})`;
  }
  return `${f.cable_code} fibre ${f.fiber_no} (${f.tube_colour} tube, ${f.colour})`;
}

// ── A path, hop by hop ──────────────────────────────────────

function hopText(h: NetPathHop, detailed: boolean): string {
  switch (h.kind) {
    case 'port': return `${h.asset_code} ${h.port}${h.tray_no != null ? ` · Tray ${h.tray_no}, position ${h.position_no}` : ''}`;
    case 'fibre': return `${fibreText(h, detailed)} → ${h.to ?? 'far end'}`;
    case 'splice': return `Splice in ${h.asset_code}${h.tray_no != null ? ` · Tray ${h.tray_no}, position ${h.position_no}` : ''}${h.loss_db != null ? ` (${h.loss_db} dB)` : ''}`;
    case 'patch': return `Patch cord in ${h.asset_code}`;
    case 'splitter': return `Splitter in ${h.asset_code}: ${h.detail}`;
    default: return h.detail;
  }
}

function downloadPath(path: NetPortPath) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(path, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `fibre-trace-${path.trace_id ?? path.port_id}.json`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function PathView({ portId, direction, onClose }: { portId: string; direction?: NetPortTraceDirection; onClose: () => void }) {
  const q = usePortPath(portId, direction);
  return <PathResult path={q.data} error={q.error} directional={!!direction} onClose={onClose} />;
}

export function CorePathView({ cableId, fiberNo, direction, onClose }: {
  cableId: string; fiberNo: number; direction: NetPortTraceDirection; onClose: () => void;
}) {
  const q = useCorePath(cableId, fiberNo, direction);
  return <PathResult path={q.data} error={q.error} directional onClose={onClose} />;
}

function PathResult({ path, error, directional, onClose }: {
  path?: NetPortPath; error: unknown; directional: boolean; onClose: () => void;
}) {
  const showFibrePath = useNetworkMapStore(state => state.showFibrePath);
  const hideFibrePath = useNetworkMapStore(state => state.hideFibrePath);
  const traceId = path?.trace_id;
  useEffect(() => () => {
    if (traceId) hideFibrePath(traceId);
  }, [hideFibrePath, traceId]);
  return (
    <div className={s.pathBox} role="region" aria-label="Fibre path">
      <div className={s.sectionHead}>
        <p className={s.pathTitle}>
          {path ? `${path.paths.length} ${path.paths.length === 1 ? 'path' : 'paths'}${path.complete ? ', all recorded to the end' : ', some not recorded to the end'}` : error ? 'Trace unavailable' : 'Tracing…'}
        </p>
        <button type="button" className={s.iconBtn} onClick={onClose} aria-label="Close the path"><X size={14} aria-hidden /></button>
      </div>
      {!!error && <p className={s.error} role="alert">{message(error)}</p>}
      {directional && path && <div className={s.formActions}>
        {!!Object.keys(path.routes ?? {}).length && <button type="button" className={s.linkBtn} onClick={() => showFibrePath(path)}>Show routes on map</button>}
        <button type="button" className={s.linkBtn} onClick={() => downloadPath(path)}>Export trace</button>
      </div>}
      {path?.paths.map((hops, i) => {
        const contents = <>
          <ol className={s.path} aria-label={`Path ${i + 1}`}>
            {hops.map((h, j) => (
              <li key={j} data-kind={h.kind}>
                {h.kind === 'fibre' && <Swatch hex={h.colour_hex} label={h.colour} />}
                {hopText(h, directional)}
                {directional && h.kind === 'fibre' && !path.routes?.[h.cable_id] && <span className={s.muted}> · No recorded route</span>}
              </li>
            ))}
          </ol>
          {path.loss_db[i] > 0 && <p className={s.pathLoss}>Splice loss on path {i + 1}: {path.loss_db[i]} dB</p>}
        </>;
        return directional ? <details key={i} open={i === 0}>
          <summary>Path {i + 1}</summary>
          {contents}
        </details> : <div key={i}>{contents}</div>;
      })}
    </div>
  );
}

// ── Ports ────────────────────────────────────────────────────

type Port = NetPortList['ports'][number];

function ConnectForm({ port, cables, onDone }: { port: Port; cables: NetPortList['cables']; onDone: () => void }) {
  const save = useSetPortFibre();
  const [cableId, setCableId] = useState(port.fibre?.cable_id ?? cables[0]?.id ?? '');
  const [fibre, setFibre] = useState(port.fibre ? String(port.fibre.fiber_no) : '');
  const cable = cables.find(c => c.id === cableId);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ portId: port.id, cableId, fiberNo: Number(fibre) }, { onSuccess: onDone });
  };
  if (!cables.length) return <p className={s.hint}>No cable ends at this device, so no fibre can be connected to its ports.</p>;
  return (
    <form className={s.form} onSubmit={submit} aria-label={`Connect a fibre to ${port.label}`} style={{ marginTop: 8 }}>
      <div className={s.formPair}>
        <div className={s.formRow}>
          <label htmlFor={`pf-cable-${port.id}`}>Cable</label>
          <select id={`pf-cable-${port.id}`} value={cableId} onChange={e => setCableId(e.target.value)}>
            {cables.map(c => <option key={c.id} value={c.id}>{c.code}{c.fiber_count ? ` (${c.fiber_count} fibres)` : ''}</option>)}
          </select>
        </div>
        <div className={s.formRow}>
          <label htmlFor={`pf-no-${port.id}`}>Fibre</label>
          <input id={`pf-no-${port.id}`} inputMode="numeric" value={fibre} onChange={e => setFibre(e.target.value)}
            placeholder={cable?.fiber_count ? `1 to ${cable.fiber_count}` : 'Number'} />
        </div>
      </div>
      {save.error && <p className={s.error} role="alert">{message(save.error)}</p>}
      <div className={s.formActions}>
        {port.fibre && (
          <button type="button" className={s.linkBtn} disabled={save.isPending}
            onClick={() => save.mutate({ portId: port.id, cableId: null, fiberNo: null }, { onSuccess: onDone })}>Disconnect</button>
        )}
        <button type="button" className={s.linkBtn} onClick={onDone} disabled={save.isPending}>Cancel</button>
        <button type="submit" className={s.primaryBtn} disabled={save.isPending || !/^\d+$/.test(fibre)}>
          {save.isPending ? 'Saving…' : 'Connect'}
        </button>
      </div>
    </form>
  );
}

function portState(port?: Port, claim?: NetClaim) {
  if (!port) return 'Uninstalled';
  if (port.inventory_state) return port.inventory_state;
  if (port.status === 'FAULTY') return 'Faulty';
  if (claim) return claim.kind === 'RESERVED' ? 'Reserved' : 'Allocated';
  if (port.fibre || port.patch || port.status === 'USED') return 'Occupied';
  return port.status === 'RESERVED' ? 'Reserved' : 'Available';
}

function PatchForm({ port, ports, onDone }: { port: Port; ports: Port[]; onDone: () => void }) {
  const save = useSetPortPatch();
  const [peer, setPeer] = useState('');
  const candidates = ports.filter(p => p.id !== port.id && !p.patch && p.status !== 'FAULTY' && ['ODF', 'CABINET'].includes(p.type));
  return <form className={s.form} onSubmit={e => {
    e.preventDefault();
    save.mutate({ portId: port.id, peerPortId: port.patch ? null : peer }, { onSuccess: onDone });
  }} aria-label="Patch cord">
    {!port.patch && <div className={s.formRow}>
      <label htmlFor={`peer-${port.id}`}>Other installed port</label>
      <select id={`peer-${port.id}`} required value={peer} onChange={e => setPeer(e.target.value)}>
        <option value="">Choose a port</option>
        {candidates.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
      </select>
    </div>}
    {save.error && <p className={s.error} role="alert">{message(save.error)}</p>}
    <div className={s.formActions}>
      <button type="button" className={s.linkBtn} onClick={onDone}>Cancel</button>
      <button type="submit" className={s.primaryBtn} disabled={save.isPending || (!port.patch && !peer)}>
        {port.patch ? `Disconnect patch to ${port.patch.label}` : 'Record patch'}
      </button>
    </div>
  </form>;
}

function CabinetPortDetails({ port, claim, data }: { port: Port; claim?: NetClaim; data: NetPortList }) {
  const [action, setAction] = useState<'connect' | 'claim' | 'patch' | NetPortTraceDirection>();
  return <div className={s.pathBox}>
    <p className={s.pathTitle}>{port.label} · Port {port.no} · {portState(port, claim)}</p>
    {port.tray_label && <p className={s.hint}>{port.tray_label} · {port.adapter_position}</p>}
    {port.connector && <p className={s.hint}>Connector {port.connector.replace('_', '/')}</p>}
    {port.fibre ? <p><Swatch hex={port.fibre.colour_hex} label={port.fibre.colour} /> {fibreText(port.fibre, true)}</p>
      : <p className={s.muted}>No fibre terminated on this port.</p>}
    {port.patch && <p>Patched to {port.patch.label}</p>}
    <CabinetFibreReferences port={port} />
    <div className={s.formActions}>
      <button type="button" className={s.linkBtn} onClick={() => setAction('connect')}>{port.fibre ? 'Change fibre' : 'Connect fibre'}</button>
      <button type="button" className={s.linkBtn} onClick={() => setAction('claim')}>Reservation or allocation</button>
      {['CABINET', 'ODF'].includes(port.type) && <button type="button" className={s.linkBtn} onClick={() => setAction('patch')}>
        {port.patch ? 'Manage patch cord' : 'Record patch cord'}
      </button>}
      <button type="button" className={s.linkBtn} onClick={() => setAction('upstream')}>Trace upstream</button>
      <button type="button" className={s.linkBtn} onClick={() => setAction('downstream')}>Trace downstream</button>
    </div>
    {action === 'connect' && <ConnectForm port={port} cables={data.cables} onDone={() => setAction(undefined)} />}
    {action === 'patch' && <PatchForm port={port} ports={data.ports} onDone={() => setAction(undefined)} />}
    {action === 'claim' && <ClaimBox target={{ port_id: port.id }} label={port.label} claim={claim} />}
    {(action === 'upstream' || action === 'downstream') && <PathView portId={port.id} direction={action} onClose={() => setAction(undefined)} />}
  </div>;
}

function CabinetFibreReferences({ port }: { port: Port }) {
  return <>
    {port.upstream_fibre && <div>Upstream · {fibreText(port.upstream_fibre, true)}</div>}
    {port.downstream_fibre && <div>Downstream · {fibreText(port.downstream_fibre, true)}</div>}
  </>;
}

function CabinetExplorer({ data, claims }: { data: NetPortList; claims?: Record<string, NetClaim> }) {
  const [moduleLabel, setModuleLabel] = useState('T01');
  const [selected, setSelected] = useState('');
  const cabinet = data.cabinet!;
  const module = cabinet.modules.find(m => m.label === moduleLabel) ?? cabinet.modules[0];
  const installed = new Map(data.ports.map(port => [port.id, port]));
  const selectedPort = installed.get(selected);
  const placed = new Set(cabinet.modules.flatMap(m => m.positions.map(p => p.id)));
  const legacy = data.ports.filter(port => !placed.has(port.id));
  const occupied = data.ports.filter(port => port.fibre || port.patch || port.status === 'USED').length;
  const faulty = data.ports.filter(port => port.status === 'FAULTY').length;
  const available = data.ports.filter(port => portState(port, claims?.[port.id]) === 'Available').length;
  const uninstalled = cabinet.modules.reduce((count, m) => count + m.positions.filter(p => !installed.has(p.id)).length, 0);
  const inventoryKnown = !!(data.ports.length || cabinet.layout_recorded);
  const utilization = (capacity: number | null) => capacity && inventoryKnown ? `${(100 * occupied / capacity).toFixed(1)}%` : '—';
  return <section className={s.section} aria-labelledby="insp-cabinet">
    <h3 id="insp-cabinet" className={s.sectionTitle}>Virtual cabinet</h3>
    {!module && <p className={s.hint}>No module layout recorded. Propose a cabinet module change under Maintenance to configure one.</p>}
    {cabinet.inventory ? <CabinetInventoryMetrics inventory={cabinet.inventory} /> : <dl className={s.cabinetMetrics}>
      <div><dt>Design positions</dt><dd>{cabinet.design_capacity ?? '—'}</dd></div>
      <div><dt>Installed ports</dt><dd>{inventoryKnown ? data.ports.length : '—'}</dd></div>
      {cabinet.configuration && <>
        <div><dt>Termination trays</dt><dd>{cabinet.modules.length}</dd></div>
        <div><dt>Physical adapters</dt><dd>{cabinet.configuration.total_adapters}</dd></div>
      </>}
      <div><dt>Occupied</dt><dd>{inventoryKnown ? occupied : '—'}</dd></div>
      <div><dt>Reserved</dt><dd>{claims ? Object.values(claims).filter(claim => claim.kind === 'RESERVED').length : '—'}</dd></div>
      <div><dt>Available</dt><dd>{claims && inventoryKnown ? available : '—'}</dd></div>
      <div><dt>Faulty</dt><dd>{inventoryKnown ? faulty : '—'}</dd></div>
      <div><dt>Uninstalled</dt><dd>{cabinet.layout_recorded && module && !legacy.length ? uninstalled : '—'}</dd></div>
      <div><dt>Installed utilization</dt><dd>{utilization(data.ports.length)}</dd></div>
      <div><dt>Design utilization</dt><dd>{utilization(cabinet.design_capacity)}</dd></div>
    </dl>}
    {module && <div className={s.formRow}>
      <div role="group" aria-label="Termination trays" className={s.cabinetRack}>
        {cabinet.modules.map(m => {
          const used = m.occupied ?? m.positions.filter(({ id }) => {
            const port = installed.get(id);
            return port && (port.fibre || port.patch || port.status === 'USED');
          }).length;
          return <button type="button" key={m.label} aria-pressed={module.label === m.label}
            onClick={() => { setModuleLabel(m.label); setSelected(''); }}>
            <strong>{m.label}</strong><small>{used} / {m.positions.length} used</small>
          </button>;
        })}
      </div>
      <div className={s.portLegend} aria-label="Port status legend">
        {['Available', 'Occupied', 'Reserved', 'Allocated', 'Faulty', 'Uninstalled'].map(state => (
          <span key={state} data-status={state}><i aria-hidden />{state}</span>
        ))}
      </div>
      <ul className={s.cabinetPorts} aria-label={`Positions in ${module.label}`}>
        {(module.adapters ?? module.positions.map(position => ({ label: position.label, port_position_ids: [position.id] }))).map(adapter => (
          <li key={adapter.label} className={s.cabinetAdapter} data-polish={cabinet.configuration?.polish}>
            {module.adapters && <small>{adapter.label}</small>}
            <div className={s.cabinetAdapterPorts}>
            {adapter.port_position_ids.map((id, index) => {
          const position = module.positions.find(item => item.id === id)!;
          const port = installed.get(position.id);
          const state = !port && !cabinet.layout_recorded ? 'Installation unknown' : portState(port, claims?.[position.id]);
          return <button key={position.id} type="button" disabled={!port} aria-pressed={selected === position.id}
              aria-label={`${position.label.split('/').at(-1)} ${state}`}
              data-status={state} onClick={() => setSelected(position.id)}>
              <span>{position.label.split('/').at(-1)}{adapter.port_position_ids.length === 2 && ` ${index === 0 ? 'A' : 'B'}`}</span>
              <i className={s.portStatusDot} aria-hidden />
            </button>;
        })}
            </div>
          </li>
        ))}
      </ul>
    </div>}
    {legacy.length > 0 && <div className={s.formRow}>
      <label htmlFor="cabinet-legacy-port">Individually recorded ports</label>
      <select id="cabinet-legacy-port" value={legacy.some(port => port.id === selected) ? selected : ''}
        onChange={e => setSelected(e.target.value)}>
        <option value="">Choose a port</option>
        {legacy.map(port => <option key={port.id} value={port.id}>{port.label}</option>)}
      </select>
    </div>}
    {selectedPort && <CabinetPortDetails key={selectedPort.id} port={selectedPort} claim={claims?.[selectedPort.id]} data={data} />}
  </section>;
}

export function PortsSection({ assetId, cabinet, showEmpty }: {
  assetId: string; cabinet?: boolean; showEmpty?: boolean;
}) {
  const q = usePorts(assetId);
  const claims = useClaims('asset', assetId);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('All');
  const [editing, setEditing] = useState<string | null>(null);
  const [tracing, setTracing] = useState<string | null>(null);
  const [claiming, setClaiming] = useState<string | null>(null);
  const [patching, setPatching] = useState<string | null>(null);
  if (cabinet && q.data?.cabinet) return <CabinetExplorer data={q.data} claims={claims.data} />;
  if (cabinet && (q.isPending || q.isError || !q.data?.ports.length)) {
    return <section className={s.section} aria-labelledby="insp-cabinet">
      <h3 id="insp-cabinet" className={s.sectionTitle}>Virtual cabinet</h3>
      <p role={q.isError ? 'alert' : 'status'}>
        {q.isError ? message(q.error) : q.isPending ? 'Loading cabinet layout…' : 'No cabinet layout recorded.'}
      </p>
    </section>;
  }
  if (!q.data?.ports.length) return showEmpty ? (
    <section className={s.section} aria-labelledby="insp-ports">
      <h3 id="insp-ports" className={s.sectionTitle}>Port and fibre mapping</h3>
      <p role={q.isError ? 'alert' : 'status'}>
        {q.isError ? message(q.error) : q.isPending ? 'Loading ports…'
          : q.data?.cabinet
            ? 'No installed ports are recorded. Configure a cabinet module layout through Maintenance to install ports.'
            : 'No ports are recorded. Record a positive capacity through Maintenance to generate the port list.'}
      </p>
    </section>
  ) : null;
  const { ports, cables } = q.data;
  const query = search.trim().toLowerCase();
  const visiblePorts = ports.map(port => ({ port, state: portState(port, claims.data?.[port.id]) }))
    .filter(({ port, state }) => (filter === 'All' || state === filter) &&
      [port.label, port.fibre?.cable_code, port.fibre?.colour].some(value => value?.toLowerCase().includes(query)));
  return (
    <section className={s.section} aria-labelledby={cabinet ? 'insp-cabinet' : 'insp-ports'}>
      {q.data.cabinet?.inventory && <details className={s.cabinetInventoryDisclosure}>
        <summary>Recorded cabinet inventory</summary>
        <CabinetInventoryMetrics inventory={q.data.cabinet.inventory} />
      </details>}
      <div className={s.inspPortHeader}>
        <h3 id={cabinet ? 'insp-cabinet' : 'insp-ports'} className={s.sectionTitle}>{cabinet ? 'Virtual cabinet' : 'Port and fibre mapping'}</h3>
        <div className={s.inspTableTools}>
          <input type="search" aria-label="Search ports" value={search} onChange={event => setSearch(event.target.value)}
            placeholder="Port, cable or core colour" />
          <select aria-label="Port status" value={filter} onChange={event => setFilter(event.target.value)}>
            {['All', 'Occupied', 'Available', 'Reserved', 'Faulty'].map(state => (
              <option key={state} value={state}>{state === 'All' ? `All statuses (${ports.length})` : state}</option>
            ))}
          </select>
        </div>
      </div>
      {visiblePorts.length ? <div className={s.inspTableScroll}>
        <table className={s.inspTable} aria-label="Ports">
          <thead><tr><th scope="col">Port</th><th scope="col">Fibre and core colour</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
          {visiblePorts.map(({ port: p, state }) => (
            <tbody key={p.id} aria-label={`Port ${p.label}`}>
              <tr>
                <th scope="row" className={s.mono}>{p.label}{p.tray_label && (
                  <div className={s.hint}>{p.tray_label} · {p.adapter_position}</div>
                )}</th>
                <td><span className={s.portFibre}>
                  {p.fibre ? (<><Swatch hex={p.fibre.colour_hex} label={p.fibre.colour} />{fibreText(p.fibre)}</>) : 'No fibre'}
                </span>{p.type === 'CABINET' && <CabinetFibreReferences port={p} />}</td>
                <td><span className={s.inspPortState} data-status={state}>{state}</span></td>
                <td>
                  <button type="button" className={s.textBtn} onClick={() => setTracing(tracing === p.id ? null : p.id)}>
                    <Route size={13} aria-hidden /> Trace
                  </button>
                  <button type="button" className={s.textBtn} onClick={() => setEditing(editing === p.id ? null : p.id)}>
                    {p.fibre ? 'Change' : 'Connect'}
                  </button>
                  <button type="button" className={s.textBtn} onClick={() => setClaiming(claiming === p.id ? null : p.id)}
                    aria-label={`Reservation of ${p.label}`} data-claimed={claims.data?.[p.id]?.kind ?? 'FREE'}>
                    {claims.data?.[p.id] ? (claims.data[p.id].kind === 'RESERVED' ? 'Reserved' : 'Allocated') : 'Free'}
                  </button>
                  {p.type === 'CABINET' && <button type="button" className={s.textBtn}
                    onClick={() => setPatching(patching === p.id ? null : p.id)}>
                    {p.patch ? `Patched to ${p.patch.label}` : 'Record patch cord'}
                  </button>}
                </td>
              </tr>
              {(claiming === p.id || p.type === 'ODF' || patching === p.id || editing === p.id || tracing === p.id) && (
                <tr><td colSpan={4}>
                  {claiming === p.id && <ClaimBox target={{ port_id: p.id }} label={p.label} claim={claims.data?.[p.id]} />}
                  {p.type === 'ODF' && <button type="button" className={s.linkBtn} onClick={() => setPatching(patching === p.id ? null : p.id)}>
                    {p.patch ? `Patched to ${p.patch.label}` : 'Record patch cord'}
                  </button>}
                  {patching === p.id && <PatchForm port={p} ports={ports} onDone={() => setPatching(null)} />}
                  {editing === p.id && <ConnectForm port={p} cables={cables} onDone={() => setEditing(null)} />}
                  {tracing === p.id && <PathView portId={p.id} onClose={() => setTracing(null)} />}
                </td></tr>
              )}
            </tbody>
          ))}
        </table>
      </div> : <p className={s.muted}>No ports match the current filters.</p>}
    </section>
  );
}

// ── Splices ─────────────────────────────────────────────────

export function RecordSpliceTray({ assetId, inline = false }: { assetId: string; inline?: boolean }) {
  const save = useAddSpliceTray(assetId);
  const id = useId();
  const [open, setOpen] = useState(false);
  const [number, setNumber] = useState('');
  const [capacity, setCapacity] = useState('');
  if (!open) return <button type="button" className={s.linkBtn} onClick={() => setOpen(true)}>Record tray</button>;
  const valid = Number.isInteger(Number(number)) && Number(number) >= 1 && Number(number) <= 9999 &&
    Number.isInteger(Number(capacity)) && Number(capacity) >= 1 && Number(capacity) <= 288;
  const submit = () => {
    if (!valid || save.isPending) return;
    save.mutate({ tray_no: Number(number), capacity: Number(capacity) }, { onSuccess: () => {
        setNumber(''); setCapacity(''); setOpen(false);
    } });
  };
  const fields = <>
      <div className={s.formPair}>
        <div className={s.formRow}>
          <label htmlFor={`${id}-no`}>Tray number</label>
          <input id={`${id}-no`} type="number" min="1" max="9999" value={number} onChange={e => setNumber(e.target.value)} />
        </div>
        <div className={s.formRow}>
          <label htmlFor={`${id}-capacity`}>Splice positions</label>
          <input id={`${id}-capacity`} type="number" min="1" max="288" value={capacity} onChange={e => setCapacity(e.target.value)} />
        </div>
      </div>
      {save.error && <p className={s.error} role="alert">{message(save.error)}</p>}
      <div className={s.formActions}>
        <button type="button" className={s.linkBtn} disabled={save.isPending} onClick={() => { save.reset(); setOpen(false); }}>Cancel</button>
        <button type={inline ? 'button' : 'submit'} className={s.primaryBtn} disabled={!valid || save.isPending}
          onClick={inline ? submit : undefined}>Save tray</button>
      </div>
  </>;
  return inline
    ? <div className={s.form} role="group" aria-label="Record splice tray" onKeyDown={e => {
      if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') { e.preventDefault(); submit(); }
    }}>{fields}</div>
    : <form className={s.form} aria-label="Record splice tray" onSubmit={e => { e.preventDefault(); submit(); }}>{fields}</form>;
}

function SpliceTrays({ assetId, trays, splices, canRecord, onRecord }: {
  assetId: string; trays: NonNullable<NetSpliceList['trays']>; splices: NetSpliceList['splices'];
  canRecord: boolean; onRecord?: (tray: string, position: number) => void;
}) {
  const [trayId, setTrayId] = useState('');
  const [position, setPosition] = useState(1);
  const tray = trays.find(t => t.id === trayId) ?? trays[0];
  const traySplices = new Map(splices.filter(splice => splice.tray_id === tray?.id).map(splice => [splice.position_no, splice]));
  const terminations = new Map(tray?.terminations?.map(end => [end.position_no, end]));
  const splice = traySplices.get(position);
  const termination = terminations.get(position);
  return <>
    <h4 className={s.pathTitle}>Splice trays</h4>
    {trays.length ? <ul className={s.spliceRack} aria-label="Recorded splice trays">
      {trays.map(tray => <li key={tray.id}>
        <button type="button" aria-pressed={tray.id === (trayId || trays[0]?.id)}
          onClick={() => { setTrayId(tray.id); setPosition(1); }}>
          {tray.label ?? `Tray ${tray.no}`} · {tray.occupied} of {tray.capacity} positions occupied
          {tray.termination_tray_label && ` · Integrated with ${tray.termination_tray_label}`}
        </button>
      </li>)}
    </ul> : <p className={s.hint}>No physical trays recorded.</p>}
    {tray && <>
      <p className={s.hint}>{tray.capacity - tray.occupied} of {tray.capacity} splice positions available</p>
      <div role="group" aria-label="Splice positions" className={s.splicePositions}>
        {Array.from({ length: tray.capacity }, (_, index) => {
          const n = index + 1;
          const status = traySplices.has(n) ? 'Spliced' : terminations.has(n) ? 'Termination' : 'Available';
          return <button key={n} type="button" aria-pressed={position === n} aria-label={`Position ${n}, ${status}`}
            data-status={status} onClick={() => setPosition(n)}>{String(n).padStart(2, '0')}</button>;
        })}
      </div>
      <div className={s.pathBox} aria-label="Selected splice position">
        <strong>{tray.label ?? `Tray ${tray.no}`} · Position {position}</strong>
        {splice ? <SplicePositionDetail key={splice.id} splice={splice} canEdit={canRecord} />
          : termination ? <p>Pigtail to {termination.port_label} · {fibreText(termination.fibre, true)}</p>
          : <p>Available {onRecord && <button type="button" className={s.linkBtn}
            onClick={() => onRecord(tray.id, position)}>Record fusion splice here</button>}</p>}
      </div>
    </>}
    {canRecord && <RecordSpliceTray assetId={assetId} />}
  </>;
}

function SplicePositionDetail({ splice, canEdit }: { splice: NetSpliceList['splices'][number]; canEdit: boolean }) {
  const update = useUpdateSplice();
  const remove = useRemoveSplice();
  const [editing, setEditing] = useState(false);
  const [loss, setLoss] = useState('');
  const [note, setNote] = useState('');
  const [trace, setTrace] = useState<NetFibreRef>();
  return <>
    {splice.ends.map(end => <div key={`${end.cable_id}:${end.fiber_no}:${end.side}`}>
      <Swatch hex={end.colour_hex} label={end.colour} /> {end.side === 'B' ? 'Incoming' : 'Outgoing'} · {fibreText(end, true)}
      <button type="button" className={s.linkBtn} onClick={() => setTrace(end)}>Trace {end.side === 'B' ? 'incoming' : 'outgoing'} fibre</button>
    </div>)}
    <p>{splice.loss_db == null ? 'Loss unrecorded' : `${splice.loss_db} dB`}{splice.note && ` · ${splice.note}`}</p>
    {canEdit && <div className={s.formActions}>
      <button type="button" className={s.linkBtn} onClick={() => {
        setLoss(splice.loss_db?.toString() ?? ''); setNote(splice.note ?? ''); setEditing(true);
      }}>Edit splice</button>
      <button type="button" className={s.linkBtn} disabled={remove.isPending} onClick={() => remove.mutate(splice.id)}>Remove splice</button>
    </div>}
    {editing && <form aria-label="Edit splice" className={s.form} onSubmit={event => {
      event.preventDefault();
      update.mutate({ id: splice.id, loss_db: loss === '' ? null : Number(loss), note: note.trim() || null },
        { onSuccess: () => setEditing(false) });
    }}>
      <label>Measured loss (dB)<input type="number" min="0" max="30" step="0.001" value={loss} onChange={e => setLoss(e.target.value)} /></label>
      <label>Splice notes<input maxLength={1000} value={note} onChange={e => setNote(e.target.value)} /></label>
      <button type="button" onClick={() => setEditing(false)}>Cancel</button>
      <button type="submit" disabled={update.isPending}>Save measurements</button>
    </form>}
    {(update.error || remove.error) && <p role="alert">{message(update.error || remove.error)}</p>}
    {trace && <CorePathView cableId={trace.cable_id} fiberNo={trace.fiber_no}
      direction={trace.side === 'B' ? 'downstream' : 'upstream'} onClose={() => setTrace(undefined)} />}
  </>;
}

const EMPTY_SPLICE = { a: '', af: '', b: '', bf: '', loss: '', tray: '', position: '' };

export function SplicesSection({ assetId, recordTrays }: { assetId: string; recordTrays?: boolean }) {
  const q = useSplices(assetId);
  const add = useAddSplice(assetId);
  const remove = useRemoveSplice();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_SPLICE);
  const data = q.data;
  if (!data && recordTrays) return (
    <section className={s.section} aria-labelledby="insp-splices">
      <h3 id="insp-splices" className={s.sectionTitle}>Splice trays</h3>
      <p role={q.isError ? 'alert' : 'status'}>{q.isError ? message(q.error) : 'Loading splice trays…'}</p>
    </section>
  );
  if (!data || (!recordTrays && !data.trays?.length && data.cables.length < 2 && !data.splices.length)) return null;
  const tray = data.trays?.find(t => t.id === form.tray);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate({
      a: { cable_id: form.a, fiber_no: Number(form.af) }, b: { cable_id: form.b, fiber_no: Number(form.bf) },
      loss_db: form.loss.trim() ? Number(form.loss) : null,
      ...(tray ? { tray_id: tray.id, position_no: Number(form.position) } : {}),
    }, { onSuccess: () => { setOpen(false); setForm(EMPTY_SPLICE); } });
  };
  const cableSelect = (key: 'a' | 'b', label: string) => (
    <div className={s.formRow}>
      <label htmlFor={`sp-${key}`}>{label}</label>
      <select id={`sp-${key}`} value={form[key]} onChange={e => setForm({ ...form, [key]: e.target.value })}>
        <option value="">Choose a cable…</option>
        {data.cables.map(c => <option key={c.id} value={c.id}>{c.code}</option>)}
      </select>
    </div>
  );
  return (
    <section className={s.section} aria-labelledby="insp-splices">
      <div className={s.sectionHead}>
        <h3 id="insp-splices" className={s.sectionTitle}>Splices</h3>
        {!open && data.cables.length >= 2 && (
          <button type="button" className={s.textBtn} onClick={() => setOpen(true)}><Scissors size={13} aria-hidden /> Record a splice</button>
        )}
      </div>
      {(recordTrays || !!data.trays?.length) && (
        <SpliceTrays assetId={assetId} trays={data.trays ?? []} splices={data.splices} canRecord={!!recordTrays}
          onRecord={recordTrays && data.cables.length >= 2 ? (tray, position) => {
            setForm({ ...EMPTY_SPLICE, tray, position: String(position) }); setOpen(true);
          } : undefined} />
      )}
      {data.splices.some(sp => !sp.tray_id) ? (
        <ul className={s.ductList} aria-label="Splices in this device">
          {data.splices.filter(sp => !sp.tray_id).map(sp => (
            <li key={sp.id}>
              {sp.ends.map(f => fibreText(f)).join(' ↔ ')}{sp.loss_db != null ? ` · ${sp.loss_db} dB` : ''}{sp.note ? ` · ${sp.note}` : ''}
              {sp.tray_id && ` · Tray ${data.trays?.find(t => t.id === sp.tray_id)?.no ?? '—'}, position ${sp.position_no}`}
              {' '}
              <button type="button" className={s.iconBtn} aria-label={`Remove the splice ${sp.ends.map(f => fibreText(f)).join(' to ')}`}
                disabled={remove.isPending} onClick={() => remove.mutate(sp.id)}><Trash2 size={13} aria-hidden /></button>
            </li>
          ))}
        </ul>
      ) : !data.splices.length && <p className={s.muted} style={{ margin: 0 }}>No splices recorded here.</p>}
      {remove.error && <p className={s.error} role="alert">{message(remove.error)}</p>}
      {open && (
        <form className={s.form} onSubmit={submit} aria-label="Record a splice" style={{ marginTop: 12 }}>
          <div className={s.formPair}>
            {cableSelect('a', 'From cable')}
            <div className={s.formRow}>
              <label htmlFor="sp-af">Fibre</label>
              <input id="sp-af" inputMode="numeric" value={form.af} onChange={e => setForm({ ...form, af: e.target.value })} />
            </div>
          </div>
          <div className={s.formPair}>
            {cableSelect('b', 'To cable')}
            <div className={s.formRow}>
              <label htmlFor="sp-bf">Fibre</label>
              <input id="sp-bf" inputMode="numeric" value={form.bf} onChange={e => setForm({ ...form, bf: e.target.value })} />
            </div>
          </div>
          <div className={s.formRow}>
            <label htmlFor="sp-loss">Measured loss (dB, optional)</label>
            <input id="sp-loss" inputMode="decimal" value={form.loss} onChange={e => setForm({ ...form, loss: e.target.value })} />
          </div>
          {!!data.trays?.length && <div className={s.formPair}>
            <div className={s.formRow}>
              <label htmlFor="sp-tray">Splice tray</label>
              <select id="sp-tray" value={form.tray} onChange={e => setForm({ ...form, tray: e.target.value, position: '' })}>
                <option value="">Position unrecorded</option>
                {data.trays.map(t => <option key={t.id} value={t.id} disabled={t.occupied >= t.capacity}>Tray {t.no}</option>)}
              </select>
            </div>
            {tray && <div className={s.formRow}>
              <label htmlFor="sp-position">Position</label>
              <input id="sp-position" type="number" required min="1" max={tray.capacity} value={form.position}
                onChange={e => setForm({ ...form, position: e.target.value })} />
            </div>}
          </div>}
          {add.error && <p className={s.error} role="alert">{message(add.error)}</p>}
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setOpen(false)} disabled={add.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn}
              disabled={add.isPending || !form.a || !form.b || !/^\d+$/.test(form.af) || !/^\d+$/.test(form.bf)}>
              {add.isPending ? 'Saving…' : 'Save splice'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
