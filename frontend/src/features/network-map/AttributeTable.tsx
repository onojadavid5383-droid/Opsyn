// ============================================================
// OPSYN — a layer's attribute table over the map (QGIS-style): every
// feature as a row, every property as a column, search across all of
// them, minimise / maximise / resize. Used by the FTTx run preview and by
// design mode's layer list. onRowClick (optional) lets a row take the map
// to its feature. Callers key it by layer, so a new layer starts fresh.
// ============================================================

import { useMemo, useRef, useState } from 'react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import { Grip, Maximize2, Minimize2, Minus, X } from 'lucide-react';
import { DataTable, Input, Pagination, type Column } from '../../components/ui';
import s from './NetworkMap.module.css';

/** Any GeoJSON-like feature: the run preview's loose shape or a real GeoJSON.Feature */
export interface TableFeature { geometry?: unknown; properties?: Record<string, unknown> | null }

export type AttributeRow = Record<string, unknown> & { __rowId: number; __geometry: string };

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'object') {
    try { return JSON.stringify(value); } catch { return String(value); }
  }
  return String(value);
}

export function AttributeTable({ label, features, viewKey, isLoading = false, error = null, onClose, onRowClick, rowHint }: {
  /** The layer's name: "<label> — Attribute Table" */
  label:     string;
  features:  TableFeature[];
  /** Remembers the chosen columns per layer */
  viewKey:   string;
  isLoading?: boolean;
  /** Shown instead of the rows when the layer could not be loaded */
  error?:    string | null;
  onClose:   () => void;
  /** coveredPx: how tall the table is over the map, so the caller can frame the feature above it */
  onRowClick?: (feature: TableFeature, coveredPx: number) => void;
  /** A line under the title, e.g. what a row click does */
  rowHint?:  string;
}) {
  const [filter, setFilter] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [minimized, setMinimized] = useState(false);
  const [maximized, setMaximized] = useState(false);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const panelRef = useRef<HTMLElement>(null);
  const resizeStart = useRef<{ pointerId: number; x: number; y: number; width: number; height: number } | null>(null);
  const fields = useMemo(() => [...new Set(features.flatMap(f => Object.keys(f.properties ?? {})))], [features]);
  const rows = useMemo<AttributeRow[]>(() => features.map((feature, index) => ({
    ...(feature.properties ?? {}),
    __rowId: index + 1,
    __geometry: (feature.geometry as { type?: string } | null)?.type ?? 'No geometry',
  })), [features]);
  const columns = useMemo<Column<AttributeRow>[]>(() => [
    { key: '__rowId', header: 'FID', width: 80, numeric: true, sortable: true, mono: true, hideable: false },
    { key: '__geometry', header: 'Geometry', width: 120, sortable: true },
    ...fields.map(key => ({
      key, header: key, sortable: true, width: 160,
      render: (value: unknown) => displayValue(value),
      sortValue: (row: AttributeRow) => displayValue(row[key]),
    })),
  ], [fields]);
  const filtered = useMemo(() => {
    const q = filter.trim().toLocaleLowerCase();
    if (!q) return rows;
    return rows.filter(row => fields.some(field => displayValue(row[field]).toLocaleLowerCase().includes(q))
      || String(row.__rowId).includes(q) || row.__geometry.toLocaleLowerCase().includes(q));
  }, [rows, fields, filter]);
  const visibleRows = filtered.slice((page - 1) * pageSize, page * pageSize);

  const beginResize = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (maximized) return;
    event.preventDefault();
    const bounds = panelRef.current?.getBoundingClientRect();
    if (!bounds) return;
    resizeStart.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, width: bounds.width, height: bounds.height };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const resize = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const start = resizeStart.current;
    if (!start || start.pointerId !== event.pointerId) return;
    const workspace = panelRef.current?.parentElement;
    const maxWidth = Math.max(320, (workspace?.clientWidth ?? window.innerWidth) - 16);
    const maxHeight = Math.max(190, (workspace?.clientHeight ?? window.innerHeight) - 16);
    setSize({
      width: Math.max(320, Math.min(maxWidth, start.width + event.clientX - start.x)),
      height: Math.max(190, Math.min(maxHeight, start.height + start.y - event.clientY)),
    });
  };
  const endResize = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (resizeStart.current?.pointerId === event.pointerId) resizeStart.current = null;
  };

  return (
    <section ref={panelRef} className={s.attributeTable} data-minimized={minimized} data-maximized={maximized}
      aria-label={`${label} attribute table`}
      style={!maximized ? { width: size?.width, height: minimized ? undefined : size?.height } : undefined}>
      <header className={s.attributeHead}>
        <div>
          <strong>{label} — Attribute Table</strong>
          <span>{filtered.length.toLocaleString()} of {rows.length.toLocaleString()} features{rowHint ? ` · ${rowHint}` : ''}</span>
        </div>
        <div className={s.attributeActions}>
          <button type="button" onClick={() => { setMinimized(value => !value); setMaximized(false); }} className={s.attributeClose}
            aria-label={minimized ? 'Restore attribute table' : 'Minimize attribute table'} title={minimized ? 'Restore' : 'Minimize'}>
            {minimized ? <Maximize2 size={16} /> : <Minus size={18} />}
          </button>
          <button type="button" onClick={() => { setMaximized(value => !value); setMinimized(false); }} className={s.attributeClose}
            aria-label={maximized ? 'Restore attribute table size' : 'Maximize attribute table'} title={maximized ? 'Restore size' : 'Maximize'}>
            {maximized ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
          </button>
          <button type="button" onClick={onClose} className={s.attributeClose} aria-label="Close attribute table" title="Close"><X size={18} /></button>
        </div>
      </header>
      {!minimized && <>
        <div className={s.attributeGrid}>
          <DataTable<AttributeRow>
            columns={columns} data={visibleRows} rowKey={row => row.__rowId}
            isLoading={isLoading}
            onRowClick={onRowClick ? row => {
              const f = features[row.__rowId - 1];
              if (f) onRowClick(f, minimized ? 0 : panelRef.current?.getBoundingClientRect().height ?? 0);
            } : undefined}
            caption={`${label} attributes`} columnChooser densityToggle density="compact"
            toolbar={<Input ariaLabel="Search attributes" value={filter} onChange={v => { setFilter(v); setPage(1); }} placeholder="Search any field…" inputStyle={{ height: 32, paddingLeft: 10, paddingRight: 10 }} style={{ margin: 0, width: 250 }} />}
            viewKey={viewKey} maxHeight="calc(100% - 40px)"
            emptyTitle={error ? 'Could not load layer' : 'No features'}
            emptyMessage={error ?? (filter ? 'No features match this search.' : 'This layer has no features.')}
            responsive={false}
          />
        </div>
        <Pagination page={page} pageSize={pageSize} total={filtered.length}
          onPage={setPage} onPageSize={setPageSize} pageSizes={[25, 50, 100]} />
      </>}
      {!minimized && !maximized && <button type="button" className={s.attributeResizeHandle}
        aria-label="Resize attribute table" title="Drag to resize"
        onPointerDown={beginResize} onPointerMove={resize} onPointerUp={endResize} onLostPointerCapture={endResize}>
        <Grip size={17} aria-hidden="true" />
      </button>}
    </section>
  );
}
