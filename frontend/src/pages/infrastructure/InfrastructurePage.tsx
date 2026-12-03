// ============================================================
// OPSYN — InfrastructurePage  (Stage 4 redesign)
// Light theme · DataTable · Badge · Button
// Tabs: Network (the live network) · Sites / Nodes / Routes (retired legacy registers, read-only, 6.2) · OLTs ·
// Cabinets · Splitters · Map
// ============================================================

import { lazy, Suspense, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { infrastructureApi } from '../../api/index';
import {
  Button, Badge, Input, DataTable,
  type Column,
} from '../../components/ui';
import { formBuilderApi, type ContextSchema } from '../../api/form-builder.api';
import FormRenderer from '../../components/form-builder/FormRenderer';
import { useUrlTab } from '../../hooks/useUrlTab';
import { NetworkRegister } from '../../features/network-map/NetworkRegister';
import { GlassModal } from '../../components/glass';
import { Archive, ArrowLeft, Map as MapIcon, Search, Upload } from 'lucide-react';
import { Page, PageHeader, PageStats } from '../../components/layout/Page';
import { Tabs } from '../../components/ui/Tabs';
import s from './Infrastructure.module.css';

const InfraMapView = lazy(() => import('./InfraMapView'));
const NetworkMapPage = lazy(() => import('../../features/network-map/NetworkMapPage'));

function InfrastructureMap({ onBack }: { onBack: () => void }) {
  const [operations, setOperations] = useState(false);
  return (
    <div className={s.mapWorkspace} role="region" aria-label="Infrastructure map workspace">
      <Suspense fallback={<div className={s.mapLoading} role="status">Loading map…</div>}>
        {operations ? <InfraMapView /> : <NetworkMapPage showAllLayersOnOpen />}
      </Suspense>
      <div className={s.mapActions}>
        <Button variant="secondary" size="xs" onClick={onBack}>
          <ArrowLeft size={14} aria-hidden="true" /> Asset registry
        </Button>
        <Button variant="secondary" size="xs" onClick={() => setOperations(current => !current)}>
          {operations ? 'Show live network' : 'Show incidents and utilisation'}
        </Button>
      </div>
    </div>
  );
}

const toArr = (d: any): any[] => Array.isArray(d) ? d : (d?.items ?? []);

type TabKey = 'network' | 'sites' | 'nodes' | 'routes' | 'olts' | 'cabinets' | 'splitters' | 'map';

const statusVariant = (s: string) =>
  s === 'active' ? 'resolved' : s === 'maintenance' ? 'warning' : 'critical';

// ── InfraFormsModal — Form Builder integration (Phase 8) ─────

function InfraFormsModal({
  itemId,
  itemName,
  onClose,
}: {
  itemId:   string;
  itemName: string;
  onClose:  () => void;
}) {
  const [activeIdx, setActiveIdx] = useState(0);

  const contextQ = useQuery({
    queryKey: ['form-builder', 'context', 'module', itemId],
    queryFn:  () => formBuilderApi.getContextSchemas('module', itemId),
    staleTime: 60_000,
  });

  const schemas: ContextSchema[] = contextQ.data ?? [];

  return (
    <GlassModal open onClose={onClose} ariaLabel="Infrastructure forms" size="lg" hideClose>
        {/* Header */}
        <div style={{
          display: 'flex', alignItems: 'center',
          padding: '14px 18px', borderBottom: '1px solid var(--color-border)',
          flexShrink: 0,
        }}>
          <div style={{ flex: 1 }}>
            <div style={{
              fontSize: 14, fontWeight: 700,
              fontFamily: 'var(--font-display)', color: 'var(--chalk1)',
            }}>
              Forms — {itemName}
            </div>
            <div style={{ fontSize: 11, color: 'rgba(255,255,255,0.40)', fontFamily: 'var(--font-display)' }}>
              Dynamic forms associated with this infrastructure item
            </div>
          </div>
          <button
            onClick={onClose}
            style={{
              background: 'none', border: 'none', cursor: 'pointer',
              color: 'rgba(255,255,255,0.40)', fontSize: 22, lineHeight: 1, padding: 4,
            }}
          >
            ×
          </button>
        </div>

        {/* Body */}
        <div style={{ padding: 20, overflowY: 'auto', flex: 1 }}>
          {contextQ.isLoading && (
            <div style={{
              textAlign: 'center', padding: '32px 0',
              fontSize: 12, color: 'rgba(255,255,255,0.30)', fontFamily: 'var(--font-display)',
            }}>
              Loading associated forms…
            </div>
          )}

          {!contextQ.isLoading && schemas.length === 0 && (
            <div style={{
              textAlign: 'center', padding: '40px 0',
              fontSize: 12, color: 'rgba(255,255,255,0.30)', fontFamily: 'var(--font-display)',
            }}>
              No forms are associated with this item.
              <br />
              <span style={{ fontSize: 11, opacity: 0.7 }}>
                Use the Form Builder to create associations for the infrastructure module.
              </span>
            </div>
          )}

          {!contextQ.isLoading && schemas.length > 0 && (
            <>
              {schemas.length > 1 && (
                <div style={{ display: 'flex', gap: 6, marginBottom: 16, flexWrap: 'wrap' }}>
                  {schemas.map((cs, i) => (
                    <button
                      key={cs.association.id}
                      onClick={() => setActiveIdx(i)}
                      style={{
                        padding: '4px 12px', borderRadius: 6, fontSize: 11, fontWeight: 600,
                        border:      activeIdx === i ? 'none' : '1px solid var(--color-border)',
                        background:  activeIdx === i ? 'var(--color-teal)' : 'transparent',
                        color:       activeIdx === i ? 'var(--color-navy)' : 'rgba(255,255,255,0.55)',
                        cursor: 'pointer', fontFamily: 'var(--font-display)',
                      }}
                    >
                      {cs.schema.name}
                      {cs.schema.is_mandatory && (
                        <span style={{ color: activeIdx === i ? 'var(--color-navy)' : '#ff5a5a', marginLeft: 3 }}>*</span>
                      )}
                    </button>
                  ))}
                </div>
              )}

              {(() => {
                const active = schemas[activeIdx] ?? schemas[0];
                return (
                  <FormRenderer
                    schemaId={active.schema.id}
                    entityType="module"
                    entityId={itemId}
                    associationId={active.association.id}
                  />
                );
              })()}
            </>
          )}
        </div>
      </GlassModal>
  );
}

const TAB_KEYS: readonly TabKey[] = ['network', 'sites', 'nodes', 'routes', 'olts', 'cabinets', 'splitters', 'map'];

export default function InfrastructurePage() {
  // In the URL (?tab=map) so "Network map" in the navigation opens the map directly
  const [tab, setTab]               = useUrlTab<TabKey>(TAB_KEYS, 'network');
  const [search, setSearch]         = useState('');
  const [infraFormsItem, setInfraFormsItem] = useState<{ id: string; name: string } | null>(null);
  const navigate = useNavigate();

  const { data: summary }                            = useQuery({ queryKey: ['infra', 'summary'], queryFn: () => infrastructureApi.getSummary(), refetchInterval: 60000 });
  const { data: sitesData,    isLoading: sitesLoading    } = useQuery({ queryKey: ['infra', 'sites'],    queryFn: () => infrastructureApi.listSites({ size: 200 }) });
  const { data: nodesData,    isLoading: nodesLoading    } = useQuery({ queryKey: ['infra', 'nodes'],    queryFn: () => infrastructureApi.listNodes({ size: 200 }) });
  const { data: routesData,   isLoading: routesLoading   } = useQuery({ queryKey: ['infra', 'routes'],   queryFn: () => infrastructureApi.listRoutes({ size: 200 }) });
  const { data: oltsData,     isLoading: oltsLoading     } = useQuery({ queryKey: ['infra', 'olts'],     queryFn: () => infrastructureApi.listOlts({ size: 200 }) });
  const { data: cabinetsData, isLoading: cabinetsLoading } = useQuery({ queryKey: ['infra', 'cabinets'], queryFn: () => infrastructureApi.listCabinets({ size: 200 }) });
  const { data: splittersData, isLoading: splittersLoading } = useQuery({ queryKey: ['infra', 'splitters'], queryFn: () => infrastructureApi.listSplitters({ size: 200 }) });

  const sites    = toArr((sitesData    as any)?.items ?? sitesData);
  const nodes    = toArr((nodesData    as any)?.items ?? nodesData);
  const routes   = toArr((routesData   as any)?.items ?? routesData);
  const olts     = toArr((oltsData     as any)?.items ?? oltsData);
  const cabinets = toArr((cabinetsData as any)?.items ?? cabinetsData);
  const splitters = toArr((splittersData as any)?.items ?? splittersData);

  // ── Search filtering ─────────────────────────────────────────
  const q = search.trim().toLowerCase();

  const matchCoord = (lat: any, lng: any): boolean => {
    if (!q || lat == null || lng == null) return false;
    return `${Number(lat).toFixed(5)}, ${Number(lng).toFixed(5)}`.includes(q);
  };
  const anyOf = (...vals: any[]) => vals.some(v => v != null && String(v).toLowerCase().includes(q));

  const sitesFiltered    = !q ? sites    : sites.filter((r: any)    => anyOf(r.name, r.id, r.address));
  const nodesFiltered    = !q ? nodes    : nodes.filter((r: any)    => anyOf(r.name, r.id, r.ip_address, r.manufacturer, r.model));
  const routesFiltered   = !q ? routes   : routes.filter((r: any)   => {
    const fn = nodes.find((n: any) => n.id === r.from_node_id);
    const tn = nodes.find((n: any) => n.id === r.to_node_id);
    return anyOf(r.id, r.cable_type, fn?.name, tn?.name);
  });
  const oltsFiltered     = !q ? olts     : olts.filter((r: any)     => anyOf(r.name, r.id, r.location_description) || matchCoord(r.latitude, r.longitude));
  const cabinetsFiltered = !q ? cabinets : cabinets.filter((r: any) => anyOf(r.cabinet_id, r.id)                   || matchCoord(r.latitude, r.longitude));
  const splittersFiltered = !q ? splitters : splitters.filter((r: any) => anyOf(r.box_id, r.id, r.splitter_level, r.splitter_type) || matchCoord(r.latitude, r.longitude));

  const summ = summary as any;

  // ── Column definitions ───────────────────────────────────────
  const siteColumns: Column[] = [
    {
      key: 'name', header: 'Name', sortable: true,
      render: (_v: any, row: any) => (
        <span style={{ fontWeight: 600, color: 'var(--color-text-primary)', fontSize: 12 }}>{row.name}</span>
      ),
    },
    {
      key: 'site_type', header: 'Type', width: 110,
      render: (_v: any, row: any) => <Badge variant="info" size="sm">{row.site_type}</Badge>,
    },
    {
      key: 'address', header: 'Address',
      render: (_v: any, row: any) => (
        <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{row.address ?? '—'}</span>
      ),
    },
    {
      key: 'status', header: 'Status', width: 110,
      render: (_v: any, row: any) => (
        <Badge variant={statusVariant(row.status)} size="sm">{row.status}</Badge>
      ),
    },
    {
      key: 'created_at', header: 'Created', width: 130,
      render: (_v: any, row: any) => (
        <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
          {new Date(row.created_at).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}
        </span>
      ),
    },
  ];

  const nodeTypeVariant = (t: string) => t === 'OLT' ? 'info' : t === 'AGG' ? 'teal' : 'warning';

  const nodeColumns: Column[] = [
    {
      key: 'name', header: 'Name', sortable: true,
      render: (_v: any, row: any) => (
        <span style={{ fontWeight: 600, color: 'var(--color-text-primary)', fontSize: 12 }}>{row.name}</span>
      ),
    },
    {
      key: 'node_type', header: 'Type', width: 100,
      render: (_v: any, row: any) => <Badge variant={nodeTypeVariant(row.node_type)} size="sm">{row.node_type}</Badge>,
    },
    {
      key: 'ip_address', header: 'IP Address', width: 140,
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--color-teal)' }}>
          {row.ip_address ?? '—'}
        </span>
      ),
    },
    {
      key: 'manufacturer', header: 'Manufacturer', width: 130,
      render: (_v: any, row: any) => <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{row.manufacturer ?? '—'}</span>,
    },
    {
      key: 'model', header: 'Model', width: 120,
      render: (_v: any, row: any) => <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{row.model ?? '—'}</span>,
    },
    {
      key: 'status', header: 'Status', width: 110,
      render: (_v: any, row: any) => <Badge variant={statusVariant(row.status)} size="sm">{row.status}</Badge>,
    },
  ];

  const coordCell = (lat: any, lng: any) => (
    <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--color-text-muted)' }}>
      {lat != null ? Number(lat).toFixed(5) : '—'}, {lng != null ? Number(lng).toFixed(5) : '—'}
    </span>
  );

  const uploadedAt = (iso: string) => (
    <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
      {new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}
    </span>
  );

  const oltColumns: Column[] = [
    {
      key: 'name', header: 'Name', sortable: true,
      render: (_v: any, row: any) => (
        <span style={{ fontWeight: 600, color: 'var(--color-text-primary)', fontSize: 12 }}>{row.name}</span>
      ),
    },
    {
      key: 'location_description', header: 'Location',
      render: (_v: any, row: any) => (
        <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{row.location_description ?? '—'}</span>
      ),
    },
    {
      key: 'number_of_odf', header: 'ODF Ports', width: 100, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{row.number_of_odf ?? '—'}</span>
      ),
    },
    {
      key: 'latitude', header: 'Coordinates', width: 180,
      render: (_v: any, row: any) => coordCell(row.latitude, row.longitude),
    },
    {
      key: 'created_at', header: 'Uploaded', width: 130,
      render: (_v: any, row: any) => uploadedAt(row.created_at),
    },
  ];

  const cabinetColumns: Column[] = [
    {
      key: 'cabinet_id', header: 'Cabinet ID', sortable: true,
      render: (_v: any, row: any) => (
        <span style={{ fontWeight: 600, color: 'var(--color-text-primary)', fontSize: 12 }}>{row.cabinet_id}</span>
      ),
    },
    {
      key: 'capacity', header: 'Capacity', width: 100, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{row.capacity ?? '—'}</span>
      ),
    },
    {
      key: 'number_tray', header: 'Trays', width: 90, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{row.number_tray ?? '—'}</span>
      ),
    },
    {
      key: 'latitude', header: 'Coordinates', width: 180,
      render: (_v: any, row: any) => coordCell(row.latitude, row.longitude),
    },
    {
      key: 'created_at', header: 'Uploaded', width: 130,
      render: (_v: any, row: any) => uploadedAt(row.created_at),
    },
  ];

  const levelVariant = (l: string) => l === 'First-Level' ? 'info' : 'teal';
  const typeVariant  = (t: string) => t === 'PCC'         ? 'info' : 'warning';

  const splitterColumns: Column[] = [
    {
      key: 'box_id', header: 'Box ID', sortable: true,
      render: (_v: any, row: any) => (
        <span style={{ fontWeight: 600, color: 'var(--color-text-primary)', fontSize: 12 }}>{row.box_id}</span>
      ),
    },
    {
      key: 'splitter_level', header: 'Level', width: 130,
      render: (_v: any, row: any) => (
        <Badge variant={levelVariant(row.splitter_level)} size="sm">{row.splitter_level}</Badge>
      ),
    },
    {
      key: 'splitter_type', header: 'Type', width: 90,
      render: (_v: any, row: any) => (
        <Badge variant={typeVariant(row.splitter_type)} size="sm">{row.splitter_type}</Badge>
      ),
    },
    {
      key: 'input_ports', header: 'Ports (in:out)', width: 120, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{row.input_ports}:{row.output_ports}</span>
      ),
    },
    {
      key: 'number_customer', header: 'Customers', width: 100, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>{row.number_customer ?? 0}</span>
      ),
    },
    {
      key: 'latitude', header: 'Coordinates', width: 180,
      render: (_v: any, row: any) => coordCell(row.latitude, row.longitude),
    },
    {
      key: 'created_at', header: 'Uploaded', width: 130,
      render: (_v: any, row: any) => uploadedAt(row.created_at),
    },
  ];

  const routeColumns: Column[] = [
    {
      key: 'from_node_id', header: 'From Node',
      render: (_v: any, row: any) => {
        const fn = nodes.find((n: any) => n.id === row.from_node_id);
        return <span style={{ fontSize: 12, color: 'var(--color-text-primary)' }}>{fn?.name ?? row.from_node_id?.slice(0, 8) + '…'}</span>;
      },
    },
    {
      key: 'to_node_id', header: 'To Node',
      render: (_v: any, row: any) => {
        const tn = nodes.find((n: any) => n.id === row.to_node_id);
        return <span style={{ fontSize: 12, color: 'var(--color-text-primary)' }}>{tn?.name ?? row.to_node_id?.slice(0, 8) + '…'}</span>;
      },
    },
    {
      key: 'cable_type', header: 'Cable Type', width: 130,
      render: (_v: any, row: any) => <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{row.cable_type ?? '—'}</span>,
    },
    {
      key: 'length_km', header: 'Length (km)', width: 110, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>
          {row.length_km != null ? Number(row.length_km).toFixed(2) : '—'}
        </span>
      ),
    },
    {
      key: 'capacity_gbps', header: 'Capacity (Gbps)', width: 130, align: 'right',
      render: (_v: any, row: any) => (
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>
          {row.capacity_gbps != null ? Number(row.capacity_gbps).toFixed(1) : '—'}
        </span>
      ),
    },
    {
      key: 'status', header: 'Status', width: 110,
      render: (_v: any, row: any) => <Badge variant={statusVariant(row.status)} size="sm">{row.status}</Badge>,
    },
  ];

  const resultCount =
    tab === 'sites' ? sitesFiltered.length : tab === 'nodes' ? nodesFiltered.length
    : tab === 'routes' ? routesFiltered.length : tab === 'olts' ? oltsFiltered.length
    : tab === 'cabinets' ? cabinetsFiltered.length : splittersFiltered.length;
  // 6.2 (DC-3): the legacy sites / nodes / routes registers are retired and read-only; the live network replaces them
  const retiredTab = tab === 'sites' || tab === 'nodes' || tab === 'routes';

  if (tab === 'map') return <InfrastructureMap onBack={() => setTab('network')} />;

  return (
    <Page>
      <PageHeader
        title="Infrastructure"
        lede="FTTx asset registry — sites, nodes, fiber routes and field assets"
        secondary={[
          { id: 'upload', label: 'Bulk upload', icon: <Upload size={16} aria-hidden="true" />, onSelect: () => navigate('/infrastructure/upload') },
        ]}
      />

      {tab !== 'network' && (
        <PageStats items={[
          { label: 'active sites', value: summ?.active_sites ?? '–' },
          { label: 'active nodes', value: summ?.active_nodes ?? '–' },
          { label: 'OLTs', value: summ?.olt_count ?? '–' },
          { label: 'active routes', value: summ?.active_routes ?? '–' },
          { label: 'of fiber', value: summ?.total_fiber_km != null ? `${Number(summ.total_fiber_km).toFixed(1)} km` : '–' },
        ]} />
      )}

      <div className={s.toolbar}>
        <Tabs
          label="Asset types"
          value={tab}
          onChange={setTab}
          idPrefix="infra"
          className={s.tabs}
          items={[
            { value: 'network', label: 'Network' },
            { value: 'sites', label: 'Sites (retired)' },
            { value: 'nodes', label: 'Nodes (retired)' },
            { value: 'routes', label: 'Routes (retired)' },
            { value: 'olts', label: 'OLTs' },
            { value: 'cabinets', label: 'Cabinets' },
            { value: 'splitters', label: 'Splitters' },
            { value: 'map', label: 'Map', icon: <MapIcon size={14} /> },
          ]}
        />
        {tab !== 'network' && (
          <div className={s.search}>
            <Input
              id="infra-search"
              value={search}
              onChange={setSearch}
              placeholder="Search by name, ID or coordinates"
              prefix={<Search size={14} aria-hidden="true" />}
              autoComplete="off"
              style={{ marginBottom: 0 }}
            />
            <span className="sr-only" aria-live="polite">
              {search ? `${resultCount} result${resultCount === 1 ? '' : 's'}` : ''}
            </span>
          </div>
        )}
      </div>

      <div role="tabpanel" id="infra-panel" aria-labelledby={`infra-tab-${tab}`}>
        {/* The unified network (net_assets / net_cables), Network GIS Phase 2 */}
        {tab === 'network' && <NetworkRegister />}

        {retiredTab && (
          <div className={s.retired} role="note" aria-label="Retired register">
            <Archive size={16} aria-hidden="true" />
            <div>
              <strong>This register is retired and read-only.</strong>{' '}
              The live network is now the one record of sites, equipment and cables: record and change them on the network
              map or in the Network tab. What is listed here is kept as history.
            </div>
            <Button variant="secondary" size="xs" onClick={() => setTab('network')}>Open the live network</Button>
          </div>
        )}

        {/* Sites table */}
        {tab === 'sites' && (
          <DataTable
            columns={siteColumns}
            data={sitesFiltered}
            rowKey={(row: any) => row.id}
            isLoading={sitesLoading}
            emptyTitle={search ? 'No sites match your search' : 'No sites registered'}
            emptyMessage={search ? 'Try a different name or ID.' : 'The legacy register held no sites.'}
            onRowClick={(row: any) => setInfraFormsItem({ id: row.id, name: row.name })}
          />
        )}

        {/* Nodes table */}
        {tab === 'nodes' && (
          <DataTable
            columns={nodeColumns}
            data={nodesFiltered}
            rowKey={(row: any) => row.id}
            isLoading={nodesLoading}
            emptyTitle={search ? 'No nodes match your search' : 'No nodes registered'}
            emptyMessage={search ? 'Try a different name, IP or ID.' : 'The legacy register held no nodes.'}
            onRowClick={(row: any) => setInfraFormsItem({ id: row.id, name: row.name })}
          />
        )}

        {/* Routes table */}
        {tab === 'routes' && (
          <DataTable
            columns={routeColumns}
            data={routesFiltered}
            rowKey={(row: any) => row.id}
            isLoading={routesLoading}
            emptyTitle={search ? 'No routes match your search' : 'No fiber routes registered'}
            emptyMessage={search ? 'Try a node name or cable type.' : 'The legacy register held no fiber routes.'}
          />
        )}

        {/* OLTs table */}
        {tab === 'olts' && (
          <DataTable
            columns={oltColumns}
            data={oltsFiltered}
            rowKey={(row: any) => row.id}
            isLoading={oltsLoading}
            emptyTitle={search ? 'No OLTs match your search' : 'No OLTs uploaded'}
            emptyMessage={search ? 'Try the OLT name, ID or coordinates.' : 'Use Bulk Upload to add OLT assets.'}
          />
        )}

        {/* Cabinets table */}
        {tab === 'cabinets' && (
          <DataTable
            columns={cabinetColumns}
            data={cabinetsFiltered}
            rowKey={(row: any) => row.id}
            isLoading={cabinetsLoading}
            emptyTitle={search ? 'No cabinets match your search' : 'No cabinets uploaded'}
            emptyMessage={search ? 'Try the cabinet ID or coordinates.' : 'Use Bulk Upload to add cabinet assets.'}
          />
        )}

        {/* Splitters table */}
        {tab === 'splitters' && (
          <DataTable
            columns={splitterColumns}
            data={splittersFiltered}
            rowKey={(row: any) => row.id}
            isLoading={splittersLoading}
            emptyTitle={search ? 'No splitter boxes match your search' : 'No splitter boxes uploaded'}
            emptyMessage={search ? 'Try the box ID, type or coordinates.' : 'Use Bulk Upload to add splitter assets.'}
          />
        )}

      </div>

      {/* Infrastructure Forms Modal — triggered by row click on Sites/Nodes */}
      {infraFormsItem && (
        <InfraFormsModal
          itemId={infraFormsItem.id}
          itemName={infraFormsItem.name}
          onClose={() => setInfraFormsItem(null)}
        />
      )}
    </Page>
  );
}
