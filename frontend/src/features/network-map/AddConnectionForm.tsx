import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import type {
  NetAsset, NetAssetSummary, NetAssetType, NetCableSummary, NetConnectionInventory, NetConnectionPreview,
  NetConnectionSelection, NetConnectionType, NetCoreAssignment, NetEndpointAssignment,
} from '@shared';
import { networkApi } from '../../api/network.api';
import type { ApiError } from '../../api/client';
import { RecordSpliceTray } from './FibrePathSections';
import { useAssetSearch, useCablePage, useConfirmConnection, usePorts } from './queries';
import { CONNECTION_LABEL } from './symbology';
import s from './NetworkMap.module.css';

const TRAY_DEVICE_TYPES = ['CABINET', 'CLOSURE', 'FDT'];

function useSearchTerm(value: string) {
  const [term, setTerm] = useState('');
  useEffect(() => {
    const timeout = window.setTimeout(() => setTerm(value.trim()), 200);
    return () => window.clearTimeout(timeout);
  }, [value]);
  return term;
}

function message(error: unknown) {
  const e = error as ApiError;
  return e.detail || e.message || 'The connection could not be saved.';
}

function DeviceSearch({ asset, label, selected, onSelect, cascade, outgoing }: {
  asset: NetAsset; label: string; selected: NetAssetSummary | null; onSelect: (value: NetAssetSummary | null) => void;
  cascade: NetAssetType[]; outgoing: boolean;
}) {
  const [query, setQuery] = useState('');
  const term = useSearchTerm(query);
  const results = useAssetSearch(selected ? '' : term, 'any');
  const stage = cascade.indexOf(asset.asset_type);
  const adjacent = cascade[stage + (outgoing ? 1 : -1)];
  const matches = (results.data ?? []).filter(device => device.id !== asset.id && (
    stage === -1 || !cascade.includes(device.asset_type) || device.asset_type === adjacent ||
    (asset.asset_type === 'CABINET' && device.asset_type === 'CABINET')
  )).slice(0, 8);
  if (selected) return <SelectedRecord label={label} code={selected.asset_code} name={selected.name}
    onClear={() => { setQuery(''); onSelect(null); }} />;
  return <div className={s.formRow}>
    <label>{label}<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Device name or code" /></label>
    {term.length >= 2 && <ul className={s.peerResults} aria-label="Matching devices">
      {matches.map(device => <li key={device.id}>
        <button type="button" onClick={() => onSelect(device)}>{device.asset_code}
          <span className={s.hint}>{device.name || device.asset_type}</span>
        </button>
      </li>)}
      {results.isFetching && <li role="status">Searching devices…</li>}
      {results.error && <li role="alert">{message(results.error)}</li>}
      {!results.isFetching && !results.error && !matches.length && <li>No matching devices.</li>}
    </ul>}
  </div>;
}

function CableSearch({ boxToBox, selected, onSelect }: {
  boxToBox: boolean; selected: NetCableSummary | null; onSelect: (value: NetCableSummary | null) => void;
}) {
  const [query, setQuery] = useState('');
  const term = useSearchTerm(query);
  const results = useCablePage({ q: term, page: 1, size: 8, category: boxToBox ? 'BOX_TO_BOX' : undefined }, !selected && term.length >= 2);
  if (selected) return <SelectedRecord label="Cable" code={selected.asset_code} name={selected.name}
    onClear={() => { setQuery(''); onSelect(null); }} />;
  return <div className={s.formRow}>
    <label>Cable<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Cable name or code" /></label>
    {boxToBox && <span className={s.hint}>Box-to-box cables</span>}
    {term.length >= 2 && <ul className={s.peerResults} aria-label="Matching cables">
      {(results.isPlaceholderData ? [] : results.data?.items ?? []).map(cable => <li key={cable.id}>
        <button type="button" onClick={() => onSelect(cable)}>{cable.asset_code}
          <span className={s.hint}>{cable.name || cable.cable_category} · {cable.fiber_count ?? 'Unknown'} cores</span>
        </button>
      </li>)}
      {results.isFetching && <li role="status">Searching cables…</li>}
      {results.error && <li role="alert">{message(results.error)}</li>}
      {!results.isFetching && !results.error && !results.data?.items.length && <li>No matching cables.</li>}
    </ul>}
  </div>;
}

function SelectedRecord({ label, code, name, onClear }: {
  label: string; code: string; name?: string | null; onClear?: () => void;
}) {
  return <div className={s.formRow}>
    <span className={s.formLabel}>{label}</span>
    <div className={s.peerChosen}>
      <span className={s.traceCode}>{code}{name && name !== code ? ` · ${name}` : ''}</span>
      {onClear && <button type="button" className={s.textBtn} onClick={onClear} aria-label={`Change ${label.toLowerCase()}`}>Change</button>}
    </div>
  </div>;
}

function EndpointFields({ inventory, cableId, value, needsPatch, sameCabinets, pairedTrays, existingPort, onChange }: {
  inventory: NetConnectionInventory; cableId: string; value: NetEndpointAssignment; needsPatch: boolean;
  sameCabinets: boolean; pairedTrays: boolean; existingPort?: string | null;
  onChange: (value: NetEndpointAssignment) => void;
}) {
  const [preferredMode, setMode] = useState<'port' | 'splice'>(() =>
    existingPort || inventory.ports.some(p => p.eligible) || needsPatch ? 'port' : 'splice');
  const mode = value.port_id ? 'port' : preferredMode;
  const tray = inventory.trays.find(t => t.id === value.tray_id);
  const selectedPosition = tray && value.position_no ? `${tray.id}:${value.position_no}` : '';
  const hasFreePosition = inventory.trays.some(t => t.positions.length);
  const port = inventory.ports.find(p => p.id === value.port_id);
  const continuation = inventory.continuations.find(c => c.id === value.splice_cable_id);
  const set = (patch: NetEndpointAssignment) => onChange({ ...value, ...patch });
  return <fieldset className={s.connectionEnd}>
    <legend>{inventory.asset_code}</legend>
    <label>Termination
      <select value={mode} disabled={Boolean(existingPort)} onChange={e => {
        const next = e.target.value === 'splice' ? 'splice' : 'port';
        setMode(next);
        onChange({ tray_id: value.tray_id, position_no: value.position_no });
      }}>
        <option value="port">Device port</option>
        {!needsPatch && <option value="splice">Splice to another cable</option>}
      </select>
    </label>
    {!existingPort && (inventory.trays.length > 0 || TRAY_DEVICE_TYPES.includes(inventory.asset_type)) && (
      <label>Tray position
        <select value={selectedPosition} disabled={!hasFreePosition && !selectedPosition} onChange={e => {
          const [trayId, position] = e.target.value.split(':');
          set({
            tray_id: trayId || undefined,
            position_no: position ? Number(position) : undefined,
            preconnectorized: undefined,
            port_id: undefined,
            patch_port_id: undefined,
          });
        }}>
          <option value="">{!inventory.trays.length ? 'No physical trays recorded' : !hasFreePosition
            ? 'No free tray positions' : mode === 'splice' ? 'Choose a tray position' : 'Select a tray position or use a direct port'}</option>
          {selectedPosition && !tray?.positions.includes(value.position_no!) && (
            <option value={selectedPosition} disabled>Previously selected position is unavailable</option>
          )}
          {inventory.trays.map(t => <optgroup key={t.id} label={`Tray ${t.no} · ${t.positions.length} free`}>
            {t.positions.length ? t.positions.map(n => (
              <option key={n} value={`${t.id}:${n}`}>Tray {t.no} · Position {n}</option>
            )) : <option disabled value={`${t.id}:full`}>No free positions</option>}
          </optgroup>)}
        </select>
      </label>
    )}
    {mode === 'port' ? <>
      {pairedTrays && !existingPort && !value.tray_id && (
        <label className={s.connectionChoice}>
          <input type="checkbox" checked={value.preconnectorized ?? false}
            onChange={e => set({ preconnectorized: e.target.checked })} /> Verify this is a pre-connectorized end
        </label>
      )}
      <label>{value.tray_id ? 'Panel port' : 'Port'}
        <select value={value.port_id ?? ''} disabled={Boolean(existingPort)}
          onChange={e => set({ port_id: e.target.value || undefined, patch_port_id: undefined })}>
          <option value="">Choose port</option>
          {inventory.ports.map(p => <option key={p.id} value={p.id} disabled={!p.eligible && p.id !== existingPort}>
            {p.label}{!p.eligible ? ` · ${p.reason ?? 'Wrong direction'}` : ''}
          </option>)}
        </select>
      </label>
      {value.tray_id && <span className={s.hint}>Choose the installed panel port for this tray position.</span>}
      {!existingPort && !inventory.ports.some(p => p.eligible) && <span className={s.hint}>No eligible installed ports.</span>}
      {(needsPatch || sameCabinets || (port && ['CABINET', 'ODF'].includes(port.type))) && <label>Patch cord port
        <select value={value.patch_port_id ?? ''} onChange={e => set({ patch_port_id: e.target.value || undefined })}>
          <option value="">{needsPatch || sameCabinets ? 'Choose patch port' : 'No patch cord'}</option>
          {inventory.ports.filter(p => ['CABINET', 'ODF'].includes(p.type) && p.id !== value.port_id)
            .map(p => <option key={p.id} value={p.id}
              disabled={Boolean(p.reason && p.reason !== 'Already terminated' && p.id !== port?.patch?.port_id)
                || !port?.connector || port.connector.toLowerCase() !== p.connector?.toLowerCase()}>
              {p.label}{p.connector ? ` · ${p.connector}` : ''}
            </option>)}
        </select>
      </label>}
    </> : <>
      {!inventory.trays.some(t => t.positions.length) && <span className={s.hint}>No recorded splice position is available.</span>}
      <label>Continuation cable
        <select value={value.splice_cable_id ?? ''} onChange={e => set({ splice_cable_id: e.target.value || undefined, splice_fiber_no: undefined })}>
          <option value="">Choose cable</option>
          {inventory.continuations.filter(c => c.id !== cableId).map(c => <option key={c.id} value={c.id}>{c.code}</option>)}
        </select>
      </label>
      {continuation && <ContinuationCore cableId={continuation.id} assetCode={inventory.asset_code} value={value.splice_fiber_no}
        onChange={fiber => set({ splice_fiber_no: fiber })} />}
    </>}
  </fieldset>;
}

function ContinuationCore({ cableId, assetCode, value, onChange }: {
  cableId: string; assetCode: string; value?: number; onChange: (fiber: number | undefined) => void;
}) {
  const query = useQuery({ queryKey: ['network', 'fibres', cableId], queryFn: () => networkApi.fibres(cableId) });
  return <label>Continuation core
    <select value={value ?? ''} onChange={e => onChange(Number(e.target.value) || undefined)} disabled={query.isPending}>
      <option value="">{query.isPending ? 'Loading cores…' : 'Choose core'}</option>
      {query.data?.map(core => <option key={core.fiber_no} value={core.fiber_no}
        disabled={core.ends?.some(end => end.asset_code === assetCode) ||
          (core.status !== 'FREE' && !(core.status === 'USED' && core.ends?.length))}>
        Buffer {core.tube_no} · Core {core.position ?? core.fiber_no} · {core.colour}
      </option>)}
    </select>
    {query.error && <span role="alert">{message(query.error)}</span>}
  </label>;
}

function patchRequired(preview: NetConnectionPreview, end: 'source' | 'destination', link: NetConnectionType) {
  return ['CABINET', 'ODF'].includes(preview[end].asset_type) && link === 'PATCH';
}

function complete(end: NetEndpointAssignment, needsPatch: boolean) {
  const trayComplete = Boolean(end.tray_id) === Boolean(end.position_no);
  if (end.splice_cable_id) return !needsPatch && Boolean(end.splice_fiber_no && end.tray_id && end.position_no);
  return Boolean(end.port_id && trayComplete && (!needsPatch || end.patch_port_id));
}

type EndpointSide = 'source' | 'destination';

function BatchEndpointPicker({ inventory, count, onApply }: {
  inventory: NetConnectionInventory; count: number;
  onApply: (positions: string[], ports: string[]) => void;
}) {
  const [positions, setPositions] = useState<string[]>([]);
  const [ports, setPorts] = useState<string[]>([]);
  const positionOptions = inventory.trays.flatMap(tray => tray.positions.map(position => ({
    id: `${tray.id}:${position}`, label: `Tray ${tray.no} · Position ${position}`,
  })));
  const portOptions = inventory.ports.filter(port => port.eligible);
  const currentPositions = positions.filter(id => positionOptions.some(option => option.id === id));
  const currentPorts = ports.filter(id => portOptions.some(option => option.id === id));
  const ready = Boolean(count && (currentPositions.length || currentPorts.length) &&
    [currentPositions.length, currentPorts.length].every(length => length === 0 || length === count));
  const toggle = (id: string, values: string[], set: (next: string[]) => void) =>
    set(values.includes(id) ? values.filter(value => value !== id) : [...values, id]);
  return <details className={s.connectionEnd}>
    <summary>Batch assign · {inventory.asset_code}</summary>
    <p className={s.hint}>Choose {count} tray positions, {count} ports, or both. The order you select them maps to fibres in ascending order.</p>
    <div className={s.connectionPair}>
      <fieldset className={s.connectionChoicesList}>
        <legend>Tray positions · {currentPositions.length}/{count}</legend>
        {!positionOptions.length && <span className={s.hint}>No free tray positions.</span>}
        {positionOptions.map(({ id, label }) => (
          <label className={s.connectionChoice} key={id}>
            <input type="checkbox" checked={currentPositions.includes(id)}
              disabled={!currentPositions.includes(id) && currentPositions.length >= count}
              onChange={() => toggle(id, currentPositions, setPositions)} />
            {label}{currentPositions.includes(id) ? ` · ${currentPositions.indexOf(id) + 1} in order` : ''}
          </label>
        ))}
      </fieldset>
      <fieldset className={s.connectionChoicesList}>
        <legend>Panel ports · {currentPorts.length}/{count}</legend>
        {!portOptions.length && <span className={s.hint}>No eligible panel ports.</span>}
        {portOptions.map(({ id, label }) => (
          <label className={s.connectionChoice} key={id}>
            <input type="checkbox" checked={currentPorts.includes(id)} disabled={!currentPorts.includes(id) && currentPorts.length >= count}
              onChange={() => toggle(id, currentPorts, setPorts)} />
            {label}{currentPorts.includes(id) ? ` · ${currentPorts.indexOf(id) + 1} in order` : ''}
          </label>
        ))}
      </fieldset>
    </div>
    <button type="button" className={s.linkBtn} disabled={!ready} onClick={() => onApply(currentPositions, currentPorts)}>
      Apply to {inventory.asset_code}
    </button>
  </details>;
}

function endpointLabel(inventory: NetConnectionInventory, end: NetEndpointAssignment) {
  const tray = inventory.trays.find(item => item.id === end.tray_id);
  const port = inventory.ports.find(item => item.id === end.port_id);
  const patch = inventory.ports.find(item => item.id === end.patch_port_id);
  const splice = inventory.continuations.find(item => item.id === end.splice_cable_id);
  return [
    tray && `Tray ${tray.no} · Position ${end.position_no}`,
    port && `Port ${port.label}`,
    patch && `Patch to ${patch.label}`,
    splice && `Splice to ${splice.code}, fibre ${end.splice_fiber_no ?? 'unselected'}`,
  ].filter(Boolean).join(' · ') || 'Unassigned';
}

export function AddConnectionForm({ asset, types, cascade = [], onDone }: {
  asset: NetAsset; types: NetConnectionType[]; cascade?: NetAssetType[]; onDone: () => void;
}) {
  const id = useId();
  const [outgoing, setOutgoing] = useState(cascade[0] === asset.asset_type);
  const [peer, setPeer] = useState<NetAssetSummary | null>(null);
  const [cable, setCable] = useState<NetCableSummary | null>(null);
  const [type, setType] = useState<NetConnectionType>('FEED');
  const [buffer, setBuffer] = useState(0);
  const [cores, setCores] = useState<number[]>([]);
  const [preferredTray, setPreferredTray] = useState('');
  const [assignments, setAssignments] = useState<NetCoreAssignment[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const operation = useRef<string | null>(null);
  const save = useConfirmConnection();
  const source = outgoing ? asset : peer;
  const dest = outgoing ? peer : asset;
  const selection: NetConnectionSelection | null = source && dest
    ? { source_asset_id: source.id, dest_asset_id: dest.id, cable_id: cable?.id } : null;
  const sourcePorts = usePorts(cable ? source?.id ?? null : null);
  const destPorts = usePorts(cable ? dest?.id ?? null : null);
  const query = useQuery({
    queryKey: ['network', 'connection-preview', selection, cores, preferredTray],
    queryFn: () => networkApi.previewConnection({ ...selection!, fiber_nos: cores, preferred_source_tray: preferredTray || undefined }),
    enabled: Boolean(selection && (!cable || (sourcePorts.isSuccess && destPorts.isSuccess))),
    placeholderData: (prior, priorQuery) => {
      const previous = priorQuery?.queryKey[2] as NetConnectionSelection | undefined;
      return previous?.source_asset_id === selection?.source_asset_id && previous?.dest_asset_id === selection?.dest_asset_id &&
        previous?.cable_id === selection?.cable_id ? prior : undefined;
    },
  });
  const preview = query.data;
  const sameCabinets = source?.asset_type === 'CABINET' && dest?.asset_type === 'CABINET';
  const link = preview?.cable_link_type ?? type;

  function resetConfirmation() {
    setConfirmed(false);
    operation.current = null;
    save.reset();
  }

  function selectCable(value: NetCableSummary | null) {
    setCable(value);
    setBuffer(0);
    setCores([]);
    setPreferredTray('');
    setAssignments([]);
    resetConfirmation();
  }

  function setCore(n: number) {
    setCores(current => current.includes(n) ? current.filter(value => value !== n) : [...current, n].sort((a, b) => a - b));
    setAssignments([]);
    resetConfirmation();
  }

  function propose() {
    if (!preview) return;
    setAssignments(preview.proposals.map(proposal => {
      const ends = preview.cores.find(core => core.fiber_no === proposal.fiber_no)?.ends;
      const assign = (end: 'source' | 'destination', existingPort?: string | null): NetEndpointAssignment => {
        const position = proposal[end];
        if (!existingPort) {
          const port = proposal[`${end}_port_id`];
          return { port_id: port ?? undefined, tray_id: position?.tray_id, position_no: position?.position_no };
        }
        const port = preview[end].ports.find(port => port.id === existingPort);
        return { port_id: existingPort, patch_port_id: port?.patch?.port_id };
      };
      return { fiber_no: proposal.fiber_no, source: assign('source', ends?.A), destination: assign('destination', ends?.B) };
    }));
    resetConfirmation();
  }

  function editableAt(end: EndpointSide, row: NetCoreAssignment) {
    const core = preview?.cores.find(item => item.fiber_no === row.fiber_no);
    return !core?.ends[end === 'source' ? 'A' : 'B'] && !row[end].splice_cable_id;
  }

  function applyBatch(end: EndpointSide, positions: string[], ports: string[]) {
    const ordered = assignments.filter(row => editableAt(end, row)).sort((a, b) => a.fiber_no - b.fiber_no);
    const order = new Map(ordered.map((row, index) => [row.fiber_no, index]));
    setAssignments(current => current.map(row => {
      const index = order.get(row.fiber_no);
      if (index == null) return row;
      const previous = row[end];
      const position = positions[index]?.split(':');
      const changedTray = position && (previous.tray_id !== position[0] || previous.position_no !== Number(position[1]));
      const port = ports[index] ?? (changedTray ? undefined : previous.port_id);
      return { ...row, [end]: {
        ...previous, port_id: port, patch_port_id: port === previous.port_id ? previous.patch_port_id : undefined,
        ...(position && { tray_id: position[0], position_no: Number(position[1]), preconnectorized: undefined }),
      } };
    }));
    resetConfirmation();
  }

  const ready = Boolean(selection && preview && !query.isFetching && !query.isError &&
    !sourcePorts.isError && !destPorts.isError && !preview.cable_problem && (
    !cable ? !preview.cable_required : confirmed && assignments.length > 0 &&
      assignments.length === cores.length && assignments.every(core =>
        complete(core.source, patchRequired(preview, 'source', link) || (sameCabinets && Boolean(core.source.port_id))) &&
        complete(core.destination, patchRequired(preview, 'destination', link) || (sameCabinets && Boolean(core.destination.port_id))) &&
        (!sameCabinets || !(core.source.tray_id || core.destination.tray_id) ||
          (['source', 'destination'] as const).every(end => core[end].tray_id || core[end].preconnectorized ||
            preview.cores.find(item => item.fiber_no === core.fiber_no)?.ends[end === 'source' ? 'A' : 'B'])))
  ));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || !selection || save.isPending) return;
    operation.current ??= crypto.randomUUID();
    save.mutate({ ...selection, operation_id: operation.current, connection_type: link,
      assignments, confirmed: true }, { onSuccess: onDone });
  }

  const buffers = [...new Map(preview?.cores.map(core => [core.tube_no, core])).values()];
  const currentBuffer = buffer || buffers[0]?.tube_no;
  const occupancy = preview?.usage;
  const bufferCores = preview?.cores.filter(core => core.tube_no === currentBuffer) ?? [];
  const lookupError = sourcePorts.error || destPorts.error || query.error;
  return <form className={s.form} onSubmit={submit} aria-label="Add a connection">
    <fieldset className={s.radioRow} disabled={save.isPending}>
      <legend className={s.srOnly}>Direction</legend>
      <label><input type="radio" name={id} checked={!outgoing} onChange={() => { setOutgoing(false); setPeer(null); selectCable(null); }} /> {asset.asset_code} is fed by</label>
      <label><input type="radio" name={id} checked={outgoing} onChange={() => { setOutgoing(true); setPeer(null); selectCable(null); }} /> {asset.asset_code} feeds</label>
    </fieldset>
    <fieldset className={s.connectionFields} disabled={save.isPending}>
      {cascade.includes(asset.asset_type) && <p className={s.hint}>{cascade.join(' → ')}</p>}
      <div className={s.connectionPair}>
        {outgoing
          ? <SelectedRecord label="From device" code={asset.asset_code} name={asset.name} />
          : <DeviceSearch key="from" asset={asset} label="From device" selected={peer} cascade={cascade} outgoing={false}
              onSelect={value => { setPeer(value); selectCable(null); }} />}
        {outgoing
          ? <DeviceSearch key="to" asset={asset} label="To device" selected={peer} cascade={cascade} outgoing
              onSelect={value => { setPeer(value); selectCable(null); }} />
          : <SelectedRecord label="To device" code={asset.asset_code} name={asset.name} />}
      </div>
      {selection && <CableSearch boxToBox={source?.asset_type === 'FDT' && dest?.asset_type === 'FAT'} selected={cable} onSelect={selectCable} />}
      {selection && !cable && <p className={s.hint}>{dest?.asset_type === 'ONU'
        ? 'Cable optional for this ONU. Saving without one records the relationship with an unrecorded drop.'
        : 'Select the cable that connects these devices.'}</p>}
      <label>Link
        <select value={link} disabled={Boolean(preview?.cable_link_type)}
          onChange={e => { setType(e.target.value as NetConnectionType); resetConfirmation(); }}>
          {(types.length ? types : ['FEED' as const]).map(t => <option key={t} value={t}>{CONNECTION_LABEL[t]}</option>)}
        </select>
      </label>
      {selection && !lookupError && (query.isFetching || (cable && !preview)) && <p role="status">Checking connection inventory…</p>}
      {lookupError && <p className={s.error} role="alert">{message(lookupError)}</p>}
      {cable && preview?.cable_endpoints && (preview.cable_endpoints.source || preview.cable_endpoints.destination) && (
        <p className={s.hint}>Recorded span {preview.cable_endpoints.source ?? 'unrecorded'} → {preview.cable_endpoints.destination ?? 'unrecorded'}</p>
      )}
      {cable && preview?.cable_endpoints && !preview.cable_endpoints.source && !preview.cable_endpoints.destination && (
        <p className={s.hint}>This cable has no recorded endpoints. Confirm both devices match the stored route.</p>
      )}
      {cable && occupancy && occupancy.total > 0 && <p className={s.connectionUsage}>
        {occupancy.total} cores · {occupancy.used} in use · {occupancy.reserved} reserved · {occupancy.available} available
        {occupancy.unavailable ? ` · ${occupancy.unavailable} unavailable` : ''}
      </p>}
      {preview?.cable_problem && <p className={s.error} role="alert">{preview.cable_problem}</p>}
      {cable?.lifecycle_status === 'PLANNED' && !cable.fiber_count && (
        <p className={s.hint}>Select an in-service cable with a recorded route and core count to assign trays and ports.</p>
      )}
      {preview && source && dest && <div className={s.connectionPair}>
        {([{ device: source, inventory: preview.source }, { device: dest, inventory: preview.destination }]).map(({ device, inventory }) => (
          TRAY_DEVICE_TYPES.includes(inventory.asset_type) && <fieldset key={device.id} className={s.connectionEnd}>
            <legend>{inventory.asset_code} splice trays</legend>
            <p className={s.hint}>{inventory.trays.length
              ? `${inventory.trays.length} recorded · ${inventory.trays.reduce((total, tray) => total + tray.positions.length, 0)} free positions`
              : 'No physical trays recorded. Enter the number and capacity of an installed tray.'}</p>
            {inventory.trays.length > 0 && <ul className={s.ductList} aria-label="Recorded trays">
              {inventory.trays.map(tray => <li key={tray.id}>Tray {tray.no} · {tray.positions.length} of {tray.capacity} positions free</li>)}
            </ul>}
            <RecordSpliceTray assetId={device.id} inline />
          </fieldset>
        ))}
      </div>}
      <label>Buffer
        <select value={currentBuffer ?? ''} disabled={!buffers.length || Boolean(preview?.cable_problem)}
          onChange={e => setBuffer(Number(e.target.value))}>
          {!buffers.length && <option value="">{!cable ? 'Select a cable first' : lookupError
            ? 'Buffer inventory unavailable' : !preview ? 'Loading buffers…' : 'No buffers recorded'}</option>}
          {buffers.map(core => <option key={core.tube_no} value={core.tube_no}>
            Buffer {core.tube_no} · {core.tube_colour}{(core.tube_group ?? 1) > 1 ? ` · Group ${core.tube_group}` : ''}
          </option>)}
        </select>
      </label>
      {cable && preview && !preview.cable_problem && <>
        <span className={s.connectionChoice}>
          <span className={s.connectionSwatch} style={{ backgroundColor: buffers.find(item => item.tube_no === currentBuffer)?.tube_colour_hex }} aria-hidden="true" />
          {bufferCores.filter(core => core.state === 'available').length} of {bufferCores.length} cores available in this buffer
        </span>
        <fieldset className={s.connectionCoreChoices}>
          <legend>Cores · {cores.length} selected</legend>
          {bufferCores.map(core => <label key={core.fiber_no} className={s.connectionChoice}>
            <input type="checkbox" checked={cores.includes(core.fiber_no)}
              disabled={core.state !== 'available' && !core.reusable && !cores.includes(core.fiber_no)}
              onChange={() => setCore(core.fiber_no)} />
            <span className={s.connectionSwatch} style={{ backgroundColor: core.colour_hex }} aria-hidden="true" />
            Core {core.position ?? core.fiber_no} · {core.colour}{core.reusable ? ' · Complete recorded end' : core.reason ? ` · ${core.reason}` : ''}
          </label>)}
        </fieldset>
        {!occupancy?.available && <p className={s.hint}>No cores are available for another connection on this span.</p>}
        {preview.source.trays.length > 0 && <label>Preferred source tray
          <select value={preferredTray} onChange={e => {
            setPreferredTray(e.target.value);
            setAssignments([]);
            resetConfirmation();
          }}>
            <option value="">First compatible tray</option>
            {preview.source.trays.map(tray => <option key={tray.id} value={tray.id}>Tray {tray.no}</option>)}
          </select>
        </label>}
        <div><button type="button" className={s.linkBtn}
          disabled={!cores.length || preview.proposals.length !== cores.length || query.isFetching}
          onClick={propose}>Review endpoint assignments</button></div>
      </>}
      {cable && preview && assignments.length > 0 && <>
        <p className={s.connectionUsage}>{source?.asset_code} → {cable.asset_code} → {dest?.asset_code}</p>
        <div className={s.connectionPair}>
          {(['source', 'destination'] as const).map(end => {
            const count = assignments.filter(row => editableAt(end, row)).length;
            return count > 1 && <BatchEndpointPicker key={`${end}-${count}`} inventory={preview[end]} count={count}
              onApply={(positions, ports) => applyBatch(end, positions, ports)} />;
          })}
        </div>
        <div className={s.inspTableScroll}>
          <table className={s.inspTable} aria-label="Selected tray positions and ports">
            <thead><tr><th scope="col">Fibre</th><th scope="col">{preview.source.asset_code}</th>
              <th scope="col">{preview.destination.asset_code}</th></tr></thead>
            <tbody>{assignments.map(core => <tr key={core.fiber_no}>
              <th scope="row">{core.fiber_no}</th>
              <td>{endpointLabel(preview.source, core.source)}</td>
              <td>{endpointLabel(preview.destination, core.destination)}</td>
            </tr>)}</tbody>
          </table>
        </div>
        {preview.proposals.some(p => p.source && p.destination && p.source.tray_no !== p.destination.tray_no) &&
          <p role="status" className={s.hint}>The matching far-end positions could not fit the selection. Review the proposed tray assignments.</p>}
        {sameCabinets && preview.proposals.some(p => Boolean(p.source) !== Boolean(p.destination)) &&
          <p role="status" className={s.hint}>There are too few available tray positions at one cabinet for this selection.</p>}
        {assignments.map((core, index) => <fieldset key={core.fiber_no} className={s.connectionEnd}>
          <legend>Fibre {core.fiber_no} · {preview.cores.find(item => item.fiber_no === core.fiber_no)?.colour}</legend>
          <div className={s.connectionPair}>
            {(['source', 'destination'] as const).map(end => <EndpointFields key={end} inventory={preview[end]} cableId={cable.id}
              value={core[end]} needsPatch={patchRequired(preview, end, link)} sameCabinets={sameCabinets}
              pairedTrays={sameCabinets && Boolean(core.source.tray_id || core.destination.tray_id)}
              existingPort={preview.cores.find(item => item.fiber_no === core.fiber_no)?.ends[end === 'source' ? 'A' : 'B']}
              onChange={value => {
                setAssignments(current => current.map((row, i) => i === index ? { ...row, [end]: value } : row));
                resetConfirmation();
              }} />)}
          </div>
        </fieldset>)}
        <label className={s.connectionChoice}><input type="checkbox" checked={confirmed} onChange={e => {
          setConfirmed(e.target.checked);
          operation.current = null;
        }} /> I verified both physical ends and their tray, port and patch assignments.</label>
      </>}
    </fieldset>
    {save.error && <p className={s.error} role="alert">{message(save.error)}</p>}
    {(save.error as ApiError | null)?.status === 409 && <button type="button" className={s.linkBtn} onClick={() => {
      setAssignments([]);
      resetConfirmation();
      void query.refetch();
    }}>Reload availability</button>}
    <div className={s.formActions}>
      <button type="button" className={s.linkBtn} disabled={save.isPending} onClick={onDone}>Cancel</button>
      <button type="submit" className={s.primaryBtn} disabled={!ready || save.isPending}>
        {save.isPending ? 'Adding…' : 'Add connection'}
      </button>
    </div>
  </form>;
}
