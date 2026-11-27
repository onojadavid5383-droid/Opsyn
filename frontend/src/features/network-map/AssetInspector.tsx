// ============================================================
// OPSYN NETWORK MAP — inspector for an asset or a cable.
//
// Reads the authoritative record (GET /network/assets|cables/{id}); the
// tile feature that was clicked only points at it. Sections:
//   asset  Location · Capacity · <type section> · Housing · Connections · Details · Record
//   cable  Route · Fibres · Details · Record
// Capacity, Connections and Fibres (Phase 3) live in TopologySections.tsx.
// Details are rendered and edited from the catalogue's attribute specs
// (AttributeFields.tsx). Type-specific sections plug into TYPE_SECTIONS.
// Writes go through PATCH; 403 (no network.edit), 409 (lifecycle) and 422
// (a field the server rejects) come back as sentences.
// ============================================================

import { useEffect, useId, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from 'react';
import { format } from 'date-fns';
import { Activity, ArrowDown, ArrowUp, Crosshair, Gauge, History, LayoutGrid, Network, Pencil, Plus, Search, X } from 'lucide-react';
import type {
  NetAsset, NetAssetType, NetCable, NetCableCategory, NetCatalogue, NetFieldSpec, NetPortList,
} from '@shared';
import type { ApiError } from '../../api/client';
import type { NetAssetPatch, NetCablePatch } from '../../api/network.api';
import { useAsset, useCable, useCatalogue, usePorts, useUpdateAsset, useUpdateCable } from './queries';
import { markerDataUrl } from './markerImages';
import { LifecycleState } from './LifecycleState';
import { AttributeView, FactRow, FieldInput } from './AttributeFields';
import { mergeDraft, toDraft, type Draft } from './attributeFormat';
import { formatLength } from './mapMath';
import { ConnectionsSection, FibresSection, UtilisationSection } from './TopologySections';
import { AddConnectionForm } from './AddConnectionForm';
import { CABLE_STYLE, CREATION_LABEL, LIFECYCLE_LABEL } from './symbology';
import { useEntityHistory } from './design/designQueries';
import { HistoryList } from './design/HistoryList';
import { LifeTimelineSection } from './LifeTimeline';
import { CableDuctsSection, DuctBody, SupportSection, type OpenRecord } from './ContainmentSections';
import { PortsSection, SplicesSection } from './FibrePathSections';
import { CapacityMeasuresSection } from './CapacitySections';
import { MaintenanceSection } from './MaintenanceSections';
import { useDuct } from './queries';
import { DUCT_COLOR } from './NetworkLayers';
import s from './NetworkMap.module.css';

export interface AssetRefTarget { id: string; code: string }

function when(iso: string): string {
  try { return format(new Date(iso), 'd MMM yyyy, HH:mm'); } catch { return iso; }
}

function errorMessage(err: unknown): string | null {
  if (!err) return null;
  const e = err as ApiError;
  if (e.status === 403) return "You don't have permission to change the live network. Ask an administrator for network editing access.";
  return e.detail ?? e.message ?? 'The change could not be saved.';
}

// ── Shared sections ──────────────────────────────────────────

interface Patchable {
  mutate:    (patch: Record<string, unknown>, opts?: { onSuccess?: () => void }) => void;
  isPending: boolean;
  error:     unknown;
}

interface CapacityEdit { label: string; capacity: number | null; used: number | null }

function DetailsSection({ specs, record, capacity, save }: {
  specs:     NetFieldSpec[];
  record:    { name: string | null; description: string | null; attributes: Record<string, unknown> };
  capacity?: CapacityEdit;
  save:      Patchable;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>({});
  const [base, setBase] = useState({ name: '', description: '', capacity: '', used: '' });
  const [localError, setLocalError] = useState<string | null>(null);

  const start = () => {
    setDraft(toDraft(specs, record.attributes));
    setBase({
      name: record.name ?? '', description: record.description ?? '',
      capacity: capacity?.capacity?.toString() ?? '', used: capacity?.used?.toString() ?? '',
    });
    setLocalError(null);
    setEditing(true);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const num = (v: string, what: string): number | null | undefined => {
      if (v.trim() === '') return null;
      const n = Number(v);
      if (!Number.isInteger(n) || n < 0) { setLocalError(`${what} must be a whole number of 0 or more.`); return undefined; }
      return n;
    };
    const patch: Record<string, unknown> = {
      name: base.name.trim() || null,
      description: base.description.trim() || null,
      attributes: mergeDraft(specs, record.attributes, draft),
    };
    if (capacity) {
      const u = num(base.used, 'In use');
      if (u === undefined) return;
      const c = capacity.capacity;
      if (c !== null && u !== null && u > c) { setLocalError(`In use cannot be more than ${capacity.label.toLowerCase()}.`); return; }
      patch.used_capacity = u;                        // the capacity itself changes through a change set (chunk 5.5)
    }
    setLocalError(null);
    save.mutate(patch, { onSuccess: () => setEditing(false) });
  };

  const message = localError ?? (editing ? errorMessage(save.error) : null);

  return (
    <section className={s.section} aria-labelledby="insp-details">
      <div className={s.sectionHead}>
        <h3 id="insp-details" className={s.sectionTitle}>Details</h3>
        {!editing && (
          <button type="button" className={s.textBtn} onClick={start}>
            <Pencil size={13} aria-hidden /> Edit details
          </button>
        )}
      </div>
      {!editing ? (
        <>
          {(record.name || record.description) && (
            <dl className={s.facts} style={{ marginBottom: 8 }}>
              {record.name && <FactRow label="Name">{record.name}</FactRow>}
              {record.description && <FactRow label="Description">{record.description}</FactRow>}
            </dl>
          )}
          <AttributeView specs={specs} values={record.attributes} />
        </>
      ) : (
        <form className={s.form} onSubmit={submit} aria-label="Edit details">
          <div className={s.formRow}>
            <label htmlFor="insp-name">Name</label>
            <input id="insp-name" value={base.name} onChange={e => setBase({ ...base, name: e.target.value })} maxLength={200} />
          </div>
          <div className={s.formRow}>
            <label htmlFor="insp-desc">Description</label>
            <textarea id="insp-desc" rows={2} value={base.description} onChange={e => setBase({ ...base, description: e.target.value })} />
          </div>
          {capacity && (
            <div className={s.formPair}>
              <div className={s.formRow}>
                <span className={s.formLabel}>{capacity.label}</span>
                <span id="insp-cap">{capacity.capacity ?? 'Not recorded'}</span>
                <span className={s.hint}>Changed through a maintenance change set.</span>
              </div>
              <div className={s.formRow}>
                <label htmlFor="insp-used">In use</label>
                <input id="insp-used" inputMode="numeric" value={base.used} onChange={e => setBase({ ...base, used: e.target.value })} />
              </div>
            </div>
          )}
          {specs.map(f => (
            <FieldInput key={f.key} spec={f} value={draft[f.key] ?? ''} onChange={v => setDraft({ ...draft, [f.key]: v })} />
          ))}
          {message && <p className={s.error} role="alert">{message}</p>}
          <div className={s.formActions}>
            <button type="button" className={s.linkBtn} onClick={() => setEditing(false)} disabled={save.isPending}>Cancel</button>
            <button type="submit" className={s.primaryBtn} disabled={save.isPending}>
              {save.isPending ? 'Saving…' : 'Save details'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

function RecordSection({ creation, created, updated }: { creation: string; created: string; updated: string }) {
  return (
    <section className={s.section} aria-labelledby="insp-record">
      <h3 id="insp-record" className={s.sectionTitle}>Record</h3>
      <dl className={s.facts}>
        <dt>Origin</dt><dd>{CREATION_LABEL[creation] ?? creation}</dd>
        <dt>Added</dt><dd>{when(created)}</dd>
        <dt>Last changed</dt><dd>{when(updated)}</dd>
      </dl>
    </section>
  );
}

/** Every recorded change to this asset or cable (Phase 8 audit trail) */
function HistorySection({ entityId }: { entityId: string }) {
  const trail = useEntityHistory(entityId);
  return (
    <section className={s.section} aria-labelledby="insp-history">
      <h3 id="insp-history" className={s.sectionTitle}>History</h3>
      <HistoryList entries={trail.data?.slice(0, 20)} loading={trail.isLoading} error={trail.error} showCode={false}
        empty="No changes recorded since the audit trail began." />
    </section>
  );
}

// ── Type-specific sections (inspector registry) ──────────────

/** Visual summary of output ports and usage. */
function OutputLayoutSection({ asset }: { asset: NetAsset }) {
  const at = asset.attributes as Record<string, unknown>;
  const splitter = asset.asset_type === 'SPLITTER';
  const inventory = usePorts(splitter ? null : asset.id).data?.ports ?? [];
  const installed = inventory.filter(port => port.direction === 'OUT' || port.direction === 'BIDI');
  const outputs = splitter ? Number(at.output_ports ?? asset.capacity ?? 0) : installed.length;
  const inUse = splitter ? Number(at.number_customer ?? asset.used_capacity ?? 0)
    : installed.filter(port => port.fibre || port.status === 'USED').length;
  if (!outputs || (splitter && outputs > 128)) return null;
  const inputs = inventory.filter(port => port.direction === 'IN').length;
  const usageLabel = splitter ? 'serving customers' : 'in use';
  return (
    <section className={s.section} aria-labelledby="insp-split">
      <h3 id="insp-split" className={s.sectionTitle}>{splitter ? 'Split' : 'Termination layout'}</h3>
      <p className={s.muted} style={{ marginTop: 0 }}>
        {splitter ? `1 input to ${outputs} outputs`
          : `${inputs} input${inputs === 1 ? '' : 's'}, ${outputs} output${outputs === 1 ? '' : 's'}`}
        {inUse ? `, ${inUse} ${usageLabel}` : ''}.
      </p>
      <div className={s.ports} role="img" aria-label={`${inUse} of ${outputs} output ports ${usageLabel}`}>
        {splitter
          ? Array.from({ length: outputs }, (_, i) => <span key={i} className={s.port} data-used={i < inUse} />)
          : installed.map(port => (
            <span key={port.id} title={port.label} className={s.port} data-used={!!port.fibre || port.status === 'USED'} />
          ))}
      </div>
    </section>
  );
}

const TYPE_SECTIONS: Partial<Record<NetAssetType, (p: { asset: NetAsset }) => React.ReactNode>> = {
  SPLITTER: OutputLayoutSection,
  FAT: OutputLayoutSection,
  FDT: OutputLayoutSection,
};

// ── Asset body ───────────────────────────────────────────────

function CabinetHeaderConfiguration({ asset }: { asset: NetAsset }) {
  const plan = asset.attributes._cabinet_configuration as NonNullable<NetPortList['cabinet']>['configuration'];
  return plan ? <small className={s.hint}>{plan.connector}/{plan.polish} · {plan.adapter} · {plan.termination_trays} trays</small> : null;
}

function AssetBody({ asset, catalogue, onZoomTo, onGoTo, onOpen, pane }: {
  asset: NetAsset; catalogue: NetCatalogue | undefined;
  onZoomTo: (lng: number, lat: number) => void; onGoTo: (ref: AssetRefTarget) => void;
  onOpen: OpenRecord; pane: RenderPane;
}) {
  // One mutation per section, so an error shows only where it happened
  const detailsSave = useUpdateAsset(asset.id);
  const typeSpec = catalogue?.asset_types.find(t => t.code === asset.asset_type);
  const capacityLabel = typeSpec?.capacity_label ?? null;
  const TypeSection = TYPE_SECTIONS[asset.asset_type];
  const cabinetConfiguration = asset.asset_type === 'CABINET'
    ? asset.attributes._cabinet_configuration as NonNullable<NetPortList['cabinet']>['configuration']
    : null;
  const asPatchable = (m: typeof detailsSave): Patchable => ({
    mutate: (p, o) => m.mutate(p as NetAssetPatch, o), isPending: m.isPending, error: m.error,
  });

  return (<>
    {pane('connections', <ConnectionWorkspace asset={asset} catalogue={catalogue} onGoTo={onGoTo} />)}
    {asset.asset_type !== 'CABINET' && capacityLabel && pane('capacity', <>
      <UtilisationSection assetId={asset.id} capacityLabel={capacityLabel} />
      <CapacityMeasuresSection kind="asset" id={asset.id} />
    </>)}
    {pane(asset.asset_type === 'CABINET' ? 'cabinet' : 'equipment', asset.asset_type === 'CABINET'
      ? <InspectorBranches label="Virtual cabinet views" views={[
        { tab: 'cabinet', label: 'Layout', content: <>
          <PortsSection assetId={asset.id} cabinet />
          <SplicesSection assetId={asset.id} recordTrays={asset.lifecycle_status !== 'RETIRED'} />
        </> },
        { tab: 'capacity', content: <>
          {capacityLabel && <UtilisationSection assetId={asset.id} capacityLabel={capacityLabel} />}
          <CapacityMeasuresSection kind="asset" id={asset.id} />
        </> },
      ]} />
      : <>
        <SplicesSection assetId={asset.id}
          recordTrays={['CLOSURE', 'FDT'].includes(asset.asset_type) && asset.lifecycle_status !== 'RETIRED'} />
        {TypeSection && <TypeSection asset={asset} />}
      </>)}
    {pane('details', <InspectorBranches label="Details views" views={[
      { tab: 'details', label: 'Overview', content: <>
        <section className={s.section} aria-labelledby="insp-location">
          <h3 id="insp-location" className={s.sectionTitle}>Location</h3>
          <dl className={s.facts}>
            <dt>Latitude</dt><dd className={s.mono}>{asset.lat.toFixed(6)}</dd>
            <dt>Longitude</dt><dd className={s.mono}>{asset.lng.toFixed(6)}</dd>
            {asset.proposed_code && <><dt>Project reference</dt><dd className={s.mono} title="Its code in the design, before the id on site replaced it">{asset.proposed_code}</dd></>}
          </dl>
          <div className={s.transition}>
            <button type="button" className={s.linkBtn} onClick={() => onZoomTo(asset.lng, asset.lat)}>
              <Crosshair size={14} aria-hidden /> Zoom to asset
            </button>
          </div>
          {catalogue && !catalogue.live_states.includes(asset.lifecycle_status) && (
            <p className={s.hint}>
              Not drawn on this map: it shows the network in service, and this asset is {LIFECYCLE_LABEL[asset.lifecycle_status].toLowerCase()}.
            </p>
          )}
        </section>

        <SupportSection assetId={asset.id} assetType={asset.asset_type} onOpen={onOpen} />

        {(asset.parent || asset.children_count > 0) && (
          <section className={s.section} aria-labelledby="insp-housing">
            <h3 id="insp-housing" className={s.sectionTitle}>Housing</h3>
            <dl className={s.facts}>
              {asset.parent && (
                <FactRow label="Housed in">
                  <button type="button" className={s.refBtn} onClick={() => onGoTo({ id: asset.parent!.id, code: asset.parent!.asset_code })}>
                    {asset.parent.asset_code}
                  </button>
                </FactRow>
              )}
              {asset.children_count > 0 && <FactRow label="Houses">{asset.children_count} assets</FactRow>}
            </dl>
          </section>
        )}

        {cabinetConfiguration && <section className={s.section} aria-labelledby="insp-cabinet-configuration">
          <h3 id="insp-cabinet-configuration" className={s.sectionTitle}>Cabinet configuration</h3>
          <p className={s.hint}>{cabinetConfiguration.mode === 'standard' ? 'Standard' : 'Custom'}</p>
          <h4>Connector configuration</h4>
          <dl className={s.facts}>
            <FactRow label="Connector">{cabinetConfiguration.connector}/{cabinetConfiguration.polish} · {cabinetConfiguration.adapter}</FactRow>
          </dl>
          <h4>Termination configuration</h4>
          <dl className={s.facts}>
            <FactRow label="Termination trays">{cabinetConfiguration.termination_trays}</FactRow>
            <FactRow label="Physical adapters">{cabinetConfiguration.total_adapters}</FactRow>
            <FactRow label="Installed fibre ports">{cabinetConfiguration.installed_ports}</FactRow>
          </dl>
          <h4>Splice configuration</h4>
          <dl className={s.facts}>
            <FactRow label="Provisioned splice trays">{cabinetConfiguration.splice_trays} × {cabinetConfiguration.splice_capacity}F</FactRow>
            <FactRow label="Arrangement">{cabinetConfiguration.arrangement === 'integrated' ? 'Integrated' : 'Separate'}</FactRow>
          </dl>
        </section>}
        <DetailsSection
          key={asset.id}
          specs={typeSpec?.attributes.filter(field => !cabinetConfiguration || !['connector', 'number_tray'].includes(field.key)) ?? []}
          record={asset}
          capacity={capacityLabel ? { label: capacityLabel, capacity: asset.capacity, used: asset.used_capacity } : undefined}
          save={asPatchable(detailsSave)}
        />
      </> },
      { tab: 'timeline', content: <>
        <RecordSection creation={asset.creation_method} created={asset.created_at} updated={asset.updated_at} />
        <LifeTimelineSection kind="asset" id={asset.id} />
        <HistorySection entityId={asset.id} />
      </> },
    ]} />)}
    {pane('maintenance', <MaintenanceSection key={`maintenance-${asset.id}`} target="asset" id={asset.id} status={asset.lifecycle_status} capacityLabel={capacityLabel ?? 'Capacity'}
      cabinet={asset.asset_type === 'CABINET'}
      provisionedCabinet={!!cabinetConfiguration}
      types={(catalogue?.asset_types ?? []).filter(t => t.code !== asset.asset_type).map(t => ({ code: t.code, label: t.label }))}
      point={{ lng: asset.lng, lat: asset.lat }} />)}
  </>);
}

// ── Cable body ───────────────────────────────────────────────

const ROUTE_LABEL: Record<string, string> = {
  ROAD_GRAPH: 'Follows the roads (routed)',
  IMPORTED: 'As built (imported survey)',
  MANUAL_GEOMETRY: 'Drawn by hand',
  DIRECT: 'Straight to the premises (drop)',
};

function CableBody({ cable, catalogue, onFitBounds, onGoTo, onOpen, pane }: {
  cable: NetCable; catalogue: NetCatalogue | undefined;
  onFitBounds: (bbox: [number, number, number, number]) => void; onGoTo: (ref: AssetRefTarget) => void;
  onOpen: OpenRecord; pane: RenderPane;
}) {
  const detailsSave = useUpdateCable(cable.id);
  const specs = catalogue?.cable_categories.find(c => c.code === cable.cable_category)?.attributes ?? [];
  const asPatchable = (m: typeof detailsSave): Patchable => ({
    mutate: (p, o) => m.mutate(p as NetCablePatch, o), isPending: m.isPending, error: m.error,
  });
  const end = (label: string, ref: NetCable['source']) => (
    <FactRow label={label}>
      {ref
        ? <button type="button" className={s.refBtn} onClick={() => onGoTo({ id: ref.id, code: ref.asset_code })}>{ref.asset_code}</button>
        : 'Not linked'}
    </FactRow>
  );

  return (<>
    {pane('route', <>
      <section className={s.section} aria-labelledby="insp-route">
        <h3 id="insp-route" className={s.sectionTitle}>Route</h3>
        <dl className={s.facts}>
          <dt>Length</dt><dd>{formatLength(cable.length_m)}</dd>
          <dt>Fibres</dt><dd>{cable.fiber_count ?? 'Not recorded'}</dd>
          <dt>Installed</dt><dd>{cable.installation_type ? cable.installation_type.charAt(0) + cable.installation_type.slice(1).toLowerCase().replace(/_/g, ' ') : 'Not recorded'}</dd>
          <dt>Geometry</dt><dd>{ROUTE_LABEL[cable.route_method] ?? cable.route_method}</dd>
          {end('From', cable.source)}
          {end('To', cable.dest)}
        </dl>
        <div className={s.transition}>
          <button type="button" className={s.linkBtn} onClick={() => onFitBounds(cable.bbox)}>
            <Crosshair size={14} aria-hidden /> Zoom to cable
          </button>
        </div>
      </section>

      <CableDuctsSection cableId={cable.id} onOpen={onOpen} />
    </>)}

    {pane('capacity', <CapacityMeasuresSection kind="cable" id={cable.id} />)}

    {pane('fibres', <FibresSection key={cable.id} cableId={cable.id} statuses={catalogue?.fiber_statuses ?? ['FREE', 'USED', 'RESERVED', 'FAULTY', 'DARK']} />)}

    {pane('details', <InspectorBranches label="Details views" views={[
      { tab: 'details', label: 'Overview', content: <DetailsSection specs={specs} record={cable} save={asPatchable(detailsSave)} /> },
      { tab: 'timeline', content: <>
        <RecordSection creation={cable.creation_method} created={cable.created_at} updated={cable.updated_at} />
        <LifeTimelineSection kind="cable" id={cable.id} />
        <HistorySection entityId={cable.id} />
      </> },
    ]} />)}
    {pane('maintenance', <MaintenanceSection target="cable" id={cable.id} status={cable.lifecycle_status} capacityLabel="Fibres"
      types={(catalogue?.cable_categories ?? []).filter(c => c.code !== cable.cable_category).map(c => ({ code: c.code, label: c.label }))} />)}
  </>);
}

// ── Shell ────────────────────────────────────────────────────

interface Props {
  kind:        'asset' | 'cable' | 'duct';
  id:          string;
  typeLabel:   (t: NetAssetType) => string;
  cableLabel:  (c: NetCableCategory) => string;
  onClose:     () => void;
  onZoomTo:    (lng: number, lat: number) => void;
  onFitBounds: (bbox: [number, number, number, number]) => void;
  onGoTo:      (ref: AssetRefTarget) => void;
  /** Open another record (a pole, a duct, a cable in a duct) in this inspector (chunk 5.2) */
  onOpen?:     OpenRecord;
}

const NOUN = { asset: 'asset', cable: 'cable', duct: 'duct' } as const;

const TABS = {
  connections: { label: 'Connection', icon: Network },
  upstream: { label: 'Upstream', icon: ArrowUp },
  downstream: { label: 'Downstream', icon: ArrowDown },
  equipment: { label: 'Fibre layout', icon: LayoutGrid },
  cabinet: { label: 'Virtual cabinet', icon: LayoutGrid },
  capacity: { label: 'Capacity measures', icon: Gauge },
  fibres: { label: 'Fibres', icon: Network },
  route: { label: 'Route', icon: Crosshair },
  details: { label: 'Details', icon: LayoutGrid },
  maintenance: { label: 'Maintenance', icon: Activity },
  timeline: { label: 'Timeline', icon: History },
  duct: { label: 'Duct and cables', icon: Network },
} as const;
type InspectorTab = keyof typeof TABS;
type RenderPane = (tab: InspectorTab, children: ReactNode) => ReactNode;

function navigateTabs(event: ReactKeyboardEvent<HTMLButtonElement>, index: number, count: number, select: (index: number) => void) {
  const next = {
    Home: 0, End: count - 1,
    ArrowLeft: (index + count - 1) % count, ArrowRight: (index + 1) % count,
  };
  const target = next[event.key as keyof typeof next];
  if (typeof target !== 'number') return;
  event.preventDefault();
  select(target);
}

function ConnectionWorkspace({ asset, catalogue, onGoTo }: {
  asset: NetAsset; catalogue: NetCatalogue | undefined; onGoTo: (ref: AssetRefTarget) => void;
}) {
  const [adding, setAdding] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [search, setSearch] = useState('');
  const searchId = useId();
  const searchButton = useRef<HTMLButtonElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (searchOpen) searchInput.current?.focus();
  }, [searchOpen]);

  const closeSearch = () => {
    setSearch('');
    setSearchOpen(false);
    searchButton.current?.focus();
  };

  return <InspectorBranches label="Connection views"
    actions={active => (
      <div className={s.inspBranchActions}>
        {active !== 'connections' && <div className={s.inspBranchSearch}>
          <button ref={searchButton} type="button" className={s.iconBtn}
            aria-label={searchOpen ? 'Close connection search' : 'Search connections'} aria-expanded={searchOpen}
            aria-controls={searchOpen ? searchId : undefined}
            onClick={() => searchOpen ? closeSearch() : setSearchOpen(true)}>
            {searchOpen ? <X size={15} aria-hidden /> : <Search size={15} aria-hidden />}
          </button>
          {searchOpen && <input ref={searchInput} id={searchId} type="search" aria-label="Search connections"
            placeholder="Asset, cable or connection type" value={search}
            onChange={event => setSearch(event.target.value)}
            onKeyDown={event => {
              if (event.key !== 'Escape') return;
              event.preventDefault();
              event.stopPropagation();
              closeSearch();
            }} />}
        </div>}
        {active === 'connections' && !adding && (
          <button type="button" className={s.textBtn} onClick={() => setAdding(true)}>
            <Plus size={14} aria-hidden /> Add connection
          </button>
        )}
      </div>
    )}
    views={(['connections', 'upstream', 'downstream'] as const).map(tab => ({
      tab,
      label: tab === 'connections' ? 'Overview' : TABS[tab].label,
      content: <>
        {tab === 'connections' && adding && (
          <div className={s.section}>
            <AddConnectionForm asset={asset}
              cascade={catalogue?.connection_cascade}
              types={catalogue?.connection_types ?? ['FEED']} onDone={() => setAdding(false)} />
          </div>
        )}
        {tab === 'connections' && <>
          <PortsSection assetId={asset.id} showEmpty={['CABINET', 'FDT', 'FAT', 'SPLITTER'].includes(asset.asset_type)} />
          {asset.asset_type === 'CABINET' && (
            <SplicesSection assetId={asset.id} recordTrays={asset.lifecycle_status !== 'RETIRED'} />
          )}
        </>}
        {tab !== 'connections' && (
          <ConnectionsSection assetId={asset.id} search={search} direction={tab}
            onGoTo={(id, code) => onGoTo({ id, code })} />
        )}
      </>,
    }))} />;
}

function InspectorBranches({ label, views, actions }: {
  label: string; views: { tab: InspectorTab; label?: string; content: ReactNode }[];
  actions?: (active: InspectorTab) => ReactNode;
}) {
  const id = useId();
  const [active, setActive] = useState(0);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <>
      <div className={s.inspBranchBar}>
        <div className={s.inspBranches} role="tablist" aria-label={label}>
          {views.map(({ tab, label: name }, index) => (
            <button key={tab} ref={button => { buttons.current[index] = button; }} type="button" role="tab"
              id={`${id}-tab-${tab}`} aria-controls={`${id}-pane-${tab}`} aria-selected={active === index}
              tabIndex={active === index ? 0 : -1} onClick={() => setActive(index)}
              onKeyDown={event => navigateTabs(event, index, views.length, next => {
                setActive(next);
                buttons.current[next]?.focus();
              })}>
              {name ?? TABS[tab].label}
            </button>
          ))}
        </div>
        {actions?.(views[active].tab)}
      </div>
      {views.map(({ tab, content }, index) => (
        <div key={tab} className={s.inspPane} role="tabpanel" id={`${id}-pane-${tab}`}
          aria-labelledby={`${id}-tab-${tab}`} hidden={active !== index} tabIndex={0}>
          {content}
        </div>
      ))}
    </>
  );
}

export function AssetInspector({ kind, id, typeLabel, cableLabel, onClose, onZoomTo, onFitBounds, onGoTo, onOpen }: Props) {
  const workspaceId = useId();
  const [selection, setSelection] = useState<InspectorTab | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const catalogue = useCatalogue();
  const asset = useAsset(kind === 'asset' ? id : null);
  const cable = useCable(kind === 'cable' ? id : null);
  const duct = useDuct(kind === 'duct' ? id : null);
  const q = kind === 'asset' ? asset : kind === 'cable' ? cable : duct;
  const open: OpenRecord = onOpen ?? ((k, rid) => { if (k === 'asset') onGoTo({ id: rid, code: '' }); });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  const notFound = (q.error as ApiError | null)?.status === 404;
  const code = kind === 'asset' ? asset.data?.asset_code : kind === 'cable' ? cable.data?.asset_code : duct.data?.code;
  const status = kind === 'asset' ? asset.data?.lifecycle_status : kind === 'cable' ? cable.data?.lifecycle_status : duct.data?.status;
  const assetType = asset.data?.asset_type;
  const hasCapacity = catalogue.data?.asset_types.some(t => t.code === assetType && t.capacity_label);
  const metric = kind === 'asset'
    ? { label: 'Capacity', value: asset.data?.capacity }
    : kind === 'cable'
      ? { label: 'Fibre count', value: cable.data?.fiber_count }
      : { label: 'Sub-duct count', value: duct.data?.subduct_count };
  const tabs: InspectorTab[] = kind === 'asset'
    ? ['connections', assetType === 'CABINET' ? 'cabinet' : 'equipment',
      ...(assetType !== 'CABINET' && hasCapacity ? ['capacity' as const] : []), 'maintenance', 'details']
    : kind === 'cable' ? ['fibres', 'route', 'capacity', 'details', 'maintenance'] : ['duct', 'timeline'];
  const active = selection && tabs.includes(selection) ? selection : tabs[0];
  const selectTab = (tab: InspectorTab) => {
    setSelection(tab);
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
  };
  const pane: RenderPane = (tab, children) => (
    <div key={tab} role="tabpanel" id={workspaceId + '-pane-' + tab} aria-labelledby={workspaceId + '-tab-' + tab}
      hidden={active !== tab} tabIndex={0} className={s.inspPane}>
      {children}
    </div>
  );
  const type = assetType ? typeLabel(assetType) : cable.data ? `${cableLabel(cable.data.cable_category)} cable` : 'Duct';

  return (
    <aside className={s.inspector} aria-label={kind === 'asset' ? 'Asset details' : kind === 'cable' ? 'Cable details' : 'Duct details'}>
      <header className={s.inspHead}>
        {kind === 'asset' && asset.data && <img className={s.inspPlate} src={markerDataUrl(asset.data.asset_type)} alt="" />}
        {kind === 'cable' && cable.data && (
          <svg className={s.inspPlate} viewBox="0 0 40 40" aria-hidden="true">
            <path d="M5 30 C 15 30, 20 10, 35 10" fill="none" stroke="#FFFFFF" strokeWidth={CABLE_STYLE[cable.data.cable_category].width * 2 + 4} strokeLinecap="round" />
            <path d="M5 30 C 15 30, 20 10, 35 10" fill="none" stroke={CABLE_STYLE[cable.data.cable_category].color} strokeWidth={CABLE_STYLE[cable.data.cable_category].width * 2} strokeLinecap="round" />
          </svg>
        )}
        {kind === 'duct' && duct.data && (
          <svg className={s.inspPlate} viewBox="0 0 40 40" aria-hidden="true">
            <path d="M5 30 C 15 30, 20 10, 35 10" fill="none" stroke={DUCT_COLOR} strokeWidth={5} strokeDasharray="7 4" />
          </svg>
        )}
        {status ? (
          <dl className={s.inspSummary}>
            <div><dt>Code</dt><dd><h2 className={s.inspCode}>{code}</h2></dd></div>
            <div><dt>Type</dt><dd>{type}{kind === 'asset' && asset.data?.asset_type === 'CABINET' &&
              <CabinetHeaderConfiguration asset={asset.data} />}</dd></div>
            <div><dt>Status</dt><dd><LifecycleState status={status} />
              {status === 'RETIRED' && <span className={s.hint}>Out of service. This status is final.</span>}
            </dd></div>
            <div><dt>{metric.label}</dt><dd>{metric.value ?? 'Not recorded'}</dd></div>
          </dl>
        ) : (
          <h2 className={s.inspTitle}>{q.isLoading ? 'Loading…' : kind === 'asset' ? 'Asset' : kind === 'cable' ? 'Cable' : 'Duct'}</h2>
        )}
        <button type="button" className={s.iconBtn} onClick={onClose} aria-label="Close details">
          <X size={18} aria-hidden />
        </button>
      </header>

      {status && (
        <>
          <div className={s.inspNav} role="tablist" aria-label="Record sections">
            {tabs.map((tab, index) => {
              const { label, icon: Icon } = TABS[tab];
              return (
                <button key={tab} type="button" role="tab" id={workspaceId + '-tab-' + tab}
                  aria-controls={workspaceId + '-pane-' + tab} aria-selected={active === tab}
                  tabIndex={active === tab ? 0 : -1} onClick={() => selectTab(tab)}
                  onKeyDown={event => navigateTabs(event, index, tabs.length, next => {
                    selectTab(tabs[next]);
                    document.getElementById(workspaceId + '-tab-' + tabs[next])?.focus();
                  })}>
                  <Icon size={15} aria-hidden /> {label}
                </button>
              );
            })}
          </div>
        </>
      )}

      <div className={s.inspBody} ref={bodyRef}>
        {q.isLoading && [0, 1, 2, 3, 4].map(i => <div key={i} className={s.skeleton} />)}
        {q.isError && (
          <p className={s.error} role="alert">
            {notFound
              ? `This ${NOUN[kind]} is no longer in the live network. It may have been retired or removed.`
              : `Couldn't load this ${NOUN[kind]}. Check your connection and try again.`}
          </p>
        )}
        {asset.data && kind === 'asset' && <AssetBody asset={asset.data} catalogue={catalogue.data} onZoomTo={onZoomTo} onGoTo={onGoTo} onOpen={open} pane={pane} />}
        {cable.data && kind === 'cable' && <CableBody cable={cable.data} catalogue={catalogue.data} onFitBounds={onFitBounds} onGoTo={onGoTo} onOpen={open} pane={pane} />}
        {duct.data && kind === 'duct' && <DuctBody duct={duct.data} onOpen={open} onFitBounds={onFitBounds} pane={pane} />}
      </div>
    </aside>
  );
}
