// ============================================================
// OPSYN NETWORK MAP — layer panel. The legend is the control:
// each row shows the exact plate (or cable stroke) drawn on the map, the
// live count from /gis/layers, and switches that layer on or off. Rows
// whose layer only appears further in say so, instead of looking broken.
// ============================================================

import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { PanelLeftClose, RefreshCw, Search } from 'lucide-react';
import type { GisLayer, GisLayerGroup, GisLayerRegistry, NetAssetType, NetCableCategory, NetTier } from '@shared';
import { markerDataUrl } from './markerImages';
import { CABLE_STYLE, TIER_COLOR } from './symbology';
import { useNetworkMapStore } from './store';
import { useSyncUploaded } from './queries';
import type { MapProject, ProjectMapMode } from './ProjectMapLayers';
import type { LiveDrawSelection } from './LiveMapDraw';
import s from './NetworkMap.module.css';

function CableSwatch({ category }: { category: NetCableCategory }) {
  const { color, width } = CABLE_STYLE[category];
  return (
    <svg className={s.swatch} viewBox="0 0 26 26" aria-hidden="true">
      <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke="#FFFFFF" strokeWidth={width + 3} strokeLinecap="round" />
      <path d="M3 19 C 9 19, 12 7, 23 7" fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" />
    </svg>
  );
}

function LayerRow({ layer, zoom, hidden, onToggle, onCreate, creating }: {
  layer: GisLayer; zoom: number; hidden: boolean; onToggle: () => void;
  onCreate?: (selection: LiveDrawSelection) => void; creating?: boolean;
}) {
  const id = useId();
  const tooFar = zoom < layer.min_zoom;
  const selection: LiveDrawSelection = layer.kind === 'asset'
    ? { mode: 'device', type: layer.key as NetAssetType }
    : { mode: 'cable', type: layer.key as NetCableCategory };
  const symbol = selection.mode === 'device'
    ? <img className={s.swatch} src={markerDataUrl(selection.type)} alt="" />
    : <CableSwatch category={selection.type} />;
  return (
    <li>
      <div className={s.row} data-empty={layer.count === 0}>
        {onCreate ? (
          <button type="button" className={s.createSymbol} aria-label={`Add ${layer.label}`}
            title={`Add ${layer.label}`} disabled={creating} onClick={() => onCreate(selection)}>
            {symbol}
          </button>
        ) : symbol}
        <label className={s.rowLabel} htmlFor={id}>
          {layer.label}
          {tooFar && layer.count > 0 && <span className={s.rowHint}>Zoom in to {layer.min_zoom} to see</span>}
        </label>
        <span className={s.rowCount} aria-label={`${layer.count} in service`}>{layer.count}</span>
        <input id={id} type="checkbox" checked={!hidden} onChange={onToggle} />
      </div>
    </li>
  );
}

function GroupHeader({ group, hidden, onSet }: {
  group: GisLayerGroup; hidden: string[]; onSet: (visible: boolean) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const keys = group.layers.map(l => l.key as string);
  const shown = keys.filter(k => !hidden.includes(k)).length;
  const total = group.layers.reduce((n, l) => n + l.count, 0);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = shown > 0 && shown < keys.length;
  }, [shown, keys.length]);
  return (
    <div className={s.groupHead}>
      <label>
        <input ref={ref} type="checkbox" checked={shown === keys.length} onChange={e => onSet(e.target.checked)} />
        {group.label}
      </label>
      <span className={s.groupCount}>{total}</span>
    </div>
  );
}

/**
 * One tier. Layers with nothing in service are folded away behind a
 * toggle — a list of twenty mostly-zero rows buries the ones that matter.
 */
export function LayerGroup({ group, zoom, allTypes = false, checklist = false, onCreate, creating }: {
  group: GisLayerGroup; zoom: number; allTypes?: boolean; checklist?: boolean;
  onCreate?: (selection: LiveDrawSelection) => void; creating?: boolean;
}) {
  const { hidden, toggleLayer, setLayers } = useNetworkMapStore();
  const [showEmpty, setShowEmpty] = useState(allTypes);
  const empty = group.layers.filter(l => l.count === 0).length;
  const rows = checklist || showEmpty ? group.layers : group.layers.filter(l => l.count > 0);
  return (
    <section className={s.group} aria-label={group.label}>
      <GroupHeader
        group={group}
        hidden={hidden}
        onSet={visible => setLayers(group.layers.map(l => l.key), visible)}
      />
      {rows.length > 0 && (
        <ul
          className={s.rows}
          style={{ ['--tier' as string]: group.key === 'cables' ? 'var(--border-strong)' : TIER_COLOR[group.key as NetTier] }}
        >
          {rows.map(layer => (
            <LayerRow
              key={layer.key}
              layer={layer}
              zoom={zoom}
              hidden={hidden.includes(layer.key)}
              onToggle={() => toggleLayer(layer.key)}
              onCreate={onCreate}
              creating={creating}
            />
          ))}
        </ul>
      )}
      {!checklist && empty > 0 && (
        <button type="button" className={s.moreBtn} aria-expanded={showEmpty} onClick={() => setShowEmpty(v => !v)}>
          {showEmpty
            ? 'Hide types with nothing in service'
            : `${rows.length ? 'Show' : 'None in service yet. Show'} ${empty} ${empty === 1 ? 'type' : 'types'}`}
        </button>
      )}
    </section>
  );
}

interface Props {
  registry: GisLayerRegistry | undefined;
  loading:  boolean;
  error:    boolean;
  zoom:     number;
  onHide:   () => void;
  checklist?: boolean;
  mode?: ProjectMapMode;
  onMode?: (mode: ProjectMapMode) => void;
  projectStatus?: string;
  onRetryProjects?: () => void;
  projects?: MapProject[];
  onProjectSelect?: (project: MapProject) => void;
  onCreate?: (selection: LiveDrawSelection) => void;
  creating?: boolean;
}

function ProjectDirectory({ projects, onSelect }: {
  projects: MapProject[]; onSelect: (project: MapProject) => void;
}) {
  const [search, setSearch] = useState('');
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches = projects.filter(project => terms.every(term => project.searchText.includes(term)));
  return (
    <>
      <label className={s.projectSearch}>
        <Search size={15} aria-hidden="true" />
        <input type="search" aria-label="Search projects" placeholder="Name, project or region"
          value={search} onChange={event => setSearch(event.target.value)} />
      </label>
      <p className={s.projectCount} role="status">{matches.length} {matches.length === 1 ? 'project' : 'projects'}</p>
      {matches.length ? (
        <ul className={s.projectDirectory} aria-label="Projects">
          {matches.map(project => (
            <li key={project.id}>
              <button type="button" disabled={!project.bbox} onClick={() => onSelect(project)}>
                <span>{project.name}</span>
                {(project.abbreviation || project.ticketNumber || project.regions.length > 0) && (
                  <small>{[project.abbreviation, project.ticketNumber, ...project.regions].filter(Boolean).join(' · ')}</small>
                )}
                {!project.bbox && <small>No map coverage</small>}
              </button>
            </li>
          ))}
        </ul>
      ) : <p className={s.projectCount}>No matching projects.</p>}
    </>
  );
}

export function LayerPanel({ registry, loading, error, zoom, onHide, checklist = false,
  mode = 'network', onMode, projectStatus, onRetryProjects, projects, onProjectSelect, onCreate, creating }: Props) {
  const sync = useSyncUploaded();

  const totals = useMemo(() => {
    let assets = 0;
    let cables = 0;
    for (const g of registry?.groups ?? []) for (const l of g.layers) {
      if (l.kind === 'asset') assets += l.count; else cables += l.count;
    }
    return { assets, cables };
  }, [registry]);

  const synced = sync.data
    ? Object.values(sync.data.mirrored).reduce((a, b) => a + b, 0)
    : null;
  const modeNoteId = useId();
  const projectMode = mode !== 'network';
  const modes = (
    <div className={s.modes} role="group" aria-label="Map mode">
      {(['network', 'design', 'deployment'] as const).map(value => (
        <button key={value} type="button" className={s.mode} aria-pressed={mode === value}
          disabled={!onMode && value !== 'network'} aria-describedby={!onMode ? modeNoteId : undefined}
          onClick={() => onMode?.(value)}>
          {value[0].toUpperCase() + value.slice(1)}
        </button>
      ))}
    </div>
  );

  return (
    <aside className={s.panel} aria-label="Map layers" data-checklist={checklist || undefined}>
      <div className={s.panelHead}>
        {checklist ? modes : <div>
          <h1 className={s.title} tabIndex={-1}>Network map</h1>
          <p className={s.summary}>
            {loading ? 'Loading the network…'
              : error ? 'Layer list unavailable'
              : `${totals.assets} assets and ${totals.cables} cables in service`}
          </p>
        </div>}
        <button type="button" className={s.iconBtn} onClick={onHide} aria-label="Hide layer panel" title="Hide layer panel">
          <PanelLeftClose size={18} aria-hidden />
        </button>
      </div>

      {!checklist && modes}
      {!onMode && <p id={modeNoteId} className={checklist ? s.srOnly : s.modeNote}>Showing the network in service. Open a design from its project's Network designs tab; deployment view is coming.</p>}

      {projectMode ? projects?.length && onProjectSelect ? (
        <ProjectDirectory key={mode} projects={projects} onSelect={onProjectSelect} />
      ) : (
        <div className={s.projectModeStatus}>
          <p role="status">{projectStatus}</p>
          {onRetryProjects && <button type="button" className={s.linkBtn} onClick={onRetryProjects}>Retry</button>}
        </div>
      ) : (
        <>
          <div className={s.groups}>
            {loading && [0, 1, 2, 3].map(i => <div key={i} className={s.skeleton} style={{ margin: '14px 16px' }} />)}
            {error && <p className={s.muted} style={{ padding: '12px 16px' }}>Couldn't load the layer list. Check your connection and reload the page.</p>}
            {registry?.groups.map(group => <LayerGroup key={group.key} group={group} zoom={zoom}
              checklist={checklist} onCreate={onCreate} creating={creating} />)}
          </div>
          <div className={s.panelFoot}>
            {!checklist && <p>Uploaded OLTs, cabinets or splitters missing from the map?</p>}
            <button type="button" className={s.linkBtn} onClick={() => sync.mutate()} disabled={sync.isPending}>
              <RefreshCw size={14} aria-hidden />
              {sync.isPending ? 'Syncing uploads…' : 'Sync uploads'}
            </button>
            <p className={s.syncResult} role="status">
              {synced !== null && `Synced ${synced} uploaded assets${sync.data!.skipped.length ? `; ${sync.data!.skipped.length} skipped because their code is already used` : ''}.`}
              {sync.isError && <span className={s.error}>{(sync.error as Error).message}</span>}
            </p>
          </div>
        </>
      )}
    </aside>
  );
}
