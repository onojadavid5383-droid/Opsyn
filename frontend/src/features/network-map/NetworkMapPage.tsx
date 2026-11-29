// ============================================================
// OPSYN NETWORK MAP — /network (Network GIS Phase 1, NETWORK mode).
//
// Data path: PostGIS net_assets/net_cables → /gis/tiles MVT → MapLibre
// vector source → click → selectedId + kind (store) → GET
// /network/assets|cables/{id} → inspector. Search: /network/search → fly to
// → same selection path. Deep links: /network?asset=<id> or ?cable=<id>
// (the Infrastructure register's "Show on map") open straight onto one.
// Trace (Phase 3): inspector or popup buttons → store.trace →
// GET …/trace → TraceLayer (map, network dimmed) + TracePanel.
// Design mode (Phase 4): /network?mode=design&design=<id> swaps the layer
// panel for the DesignPanel, draws the design over the dimmed, non-clickable
// live network (design/DesignWorkspace) and frames the design.
// ============================================================

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Marker } from 'maplibre-gl';
import { useNavigate, useSearchParams } from 'react-router-dom';
import type { DesignAssetFields, NetAssetSummary, NetAssetType, NetCableCategory, NetTraceDirection } from '@shared';
import { networkApi } from '../../api/network.api';
import { MapCanvas } from './MapCanvas';
import { MapInstanceProvider, type MapCtx } from './mapContext';
import { fitNetwork } from './mapMath';
import { NetworkLayers, type Picked } from './NetworkLayers';
import { LayerPanel } from './LayerPanel';
import { MapSearch } from './MapSearch';
import { FeaturePopup } from './FeaturePopup';
import { AssetInspector, type AssetRefTarget } from './AssetInspector';
import { FibreTraceLayer } from './FibreTraceLayer';
import { ToolRail } from './ToolRail';
import { StatusBar } from './StatusBar';
import { networkKeys, useCatalogue, useLayerRegistry, useNetworkBounds, useTrace } from './queries';
import { TraceLayer } from './TraceLayer';
import { TracePanel } from './TracePanel';
import { useNetworkMapStore } from './store';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useDesign, useDesignAssetChanges, useOperate } from './design/designQueries';
import { useDesignMapStore } from './design/designStore';
import { DesignPanel } from './design/DesignPanel';
import { DesignTitle } from './design/DesignTitle';
import { BoqFocus } from './design/BoqFocus';
import { DesignMapContent, DesignOverlays } from './design/DesignWorkspace';
import { DesignFeatureActions } from './design/DesignFeatureActions';
import { EDITING } from './design/editMachine';
import { designError, isEditable } from './design/designFormat';
import { fttxDesignerApi } from '../../api/fttx-designer.api';
import { fttxSpatialLayerOrder, FttxAttributeTable, FttxRelationshipPanel, FttxRunPreviewLayers, FttxRunPreviewPanel } from './FttxRunPreview';
import s from './NetworkMap.module.css';
import { EquipmentTools } from './EquipmentTools';
import { LiveMapDraw, type LiveDrawSelection } from './LiveMapDraw';

export default function NetworkMapPage() {
  const fibrePath = useNetworkMapStore(state => state.fibrePath);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const registry = useLayerRegistry();
  const bounds = useNetworkBounds();
  const {
    hidden, basemap, panelOpen, sheetOpen, setPanelOpen, setSheetOpen,
    selectedId, selectedKind, inspectorOpen, select, openInspector, closeInspector,
    trace, startTrace, clearTrace, showCapacity, setShowCapacity,
  } = useNetworkMapStore();
  const catalogue = useCatalogue();
  const traceQ = useTrace(trace?.assetId ?? null, trace?.direction ?? 'upstream');
  // Same breakpoint as the stylesheet: below it the panel is a sheet over the map
  const narrow = useMediaQuery('(max-width: 900px)');
  const panelShown = narrow ? sheetOpen : panelOpen;
  const showPanel = () => (narrow ? setSheetOpen(true) : setPanelOpen(true));
  const hidePanel = () => (narrow ? setSheetOpen(false) : setPanelOpen(false));

  const [mapCtx, setMapCtx] = useState<MapCtx | null>(null);
  const [searchedCoordinate, setSearchedCoordinate] = useState<[lng: number, lat: number] | null>(null);
  const map = mapCtx?.map;
  const [params] = useSearchParams();
  const fttxRunId = params.get('fttxRun');
  const findingLng = params.get('findingLng');
  const findingLat = params.get('findingLat');
  const findingLocation = useMemo<[number, number] | null>(() => {
    if (!fttxRunId || !findingLng?.trim() || !findingLat?.trim()) return null;
    const lng = Number(findingLng);
    const lat = Number(findingLat);
    return Math.abs(lng) <= 180 && Math.abs(lat) <= 90 ? [lng, lat] : null;
  }, [fttxRunId, findingLng, findingLat]);
  useEffect(() => {
    const location = searchedCoordinate ?? findingLocation;
    if (!map || !location) return;
    const [lng, lat] = location;
    const element = document.createElement('div');
    element.className = s.coordinateMarker;
    element.setAttribute('role', 'img');
    element.setAttribute('aria-label', `${searchedCoordinate ? 'Search location' : 'Validation finding'}: ${lat}, ${lng}`);
    const badge = document.createElement('span');
    badge.className = s.coordinateMarkerBadge;
    element.append(badge);
    const marker = new Marker({ element, anchor: 'bottom' }).setLngLat(location).addTo(map);
    return () => { marker.remove(); };
  }, [map, searchedCoordinate, findingLocation]);

  const [drawMode, setDrawMode] = useState<LiveDrawSelection | null>(null);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [tilesFailed, setTilesFailed] = useState(false);
  const [zoom, setZoom] = useState(10);
  const [notice, setNotice] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<HTMLDivElement | null>(null);
  const framed = useRef(false);
  const designId = params.get('design');
  const fttxResults = useQuery({
    queryKey: ['fttx-designer', 'run', fttxRunId, 'results'],
    queryFn: () => fttxDesignerApi.getResults(fttxRunId!),
    enabled: !!fttxRunId,
  });
  const fttxInputLayers = useQuery({
    queryKey: ['fttx-designer', 'run', fttxRunId, 'layers'],
    queryFn: () => fttxDesignerApi.listLayers(fttxRunId!),
    enabled: !!fttxRunId,
  });
  const [fttxVisible, setFttxVisible] = useState<Record<string, boolean>>({});
  const [fttxTableKey, setFttxTableKey] = useState<string | null>(null);
  const [fttxOrder, setFttxOrder] = useState<string[]>([]);
  const [fttxLabelFields, setFttxLabelFields] = useState<Record<string,string>>({});
  const [fttxSelected, setFttxSelected] = useState<{layer:string;properties:Record<string,unknown>}|null>(null);
  const fttxInitializedRun = useRef<string|null>(null);
  useEffect(() => {
    if (!fttxResults.data || !fttxRunId || fttxInitializedRun.current === fttxRunId) return;
    fttxInitializedRun.current = fttxRunId;
    setFttxOrder(fttxSpatialLayerOrder(fttxResults.data));
    setFttxVisible(fttxResults.data.output_layers.ug_duct_routes ? { b2c: true } : {});
    setFttxLabelFields({});
    setFttxSelected(null);
  }, [fttxRunId, fttxResults.data]);
  const moveFttxLayer = useCallback((key:string,direction:-1|1) => setFttxOrder(current => {
    const keys = [...new Set([...current, ...(fttxResults.data ? fttxSpatialLayerOrder(fttxResults.data) : [])])];
    const index=keys.indexOf(key), target=index+direction;
    if(index<0||target<0||target>=keys.length) return keys;
    [keys[index],keys[target]]=[keys[target],keys[index]]; return keys;
  }),[fttxResults.data]);
  const designQ = useDesign(designId);
  const design = designQ.data;
  const openDesign = useDesignMapStore(st => st.open);
  const openHistory = useCallback((id: string, code: string) => {
    const st = useDesignMapStore.getState();
    st.setHistoryOf({ id, code });
    st.setDrawer('versions');
  }, []);
  const designFramed = useRef<string | null>(null);
  useEffect(() => {
    if (!designId) return;
    openDesign(designId);
    useDesignMapStore.getState().setManual(true);
  }, [designId, openDesign]);
  const deepLink = useRef<{ kind: 'asset' | 'cable'; id: string } | null>(
    params.get('asset') ? { kind: 'asset', id: params.get('asset')! }
    : params.get('cable') ? { kind: 'cable', id: params.get('cable')! }
    : null,
  );

  const labels = useMemo(() => {
    const m = new Map<string, string>();
    for (const g of registry.data?.groups ?? []) for (const l of g.layers) m.set(l.key, l.label);
    return m;
  }, [registry.data]);
  const typeLabel = useCallback((t: NetAssetType) => labels.get(t) ?? t, [labels]);
  const cableLabel = useCallback((c: NetCableCategory) => labels.get(c) ?? c, [labels]);

  // Zoom for the panel's "zoom in to see" hints
  useEffect(() => {
    if (!mapCtx) return;
    const { map } = mapCtx;
    const onZoom = () => setZoom(map.getZoom());
    onZoom();
    map.on('zoomend', onZoom);
    return () => { map.off('zoomend', onZoom); };
  }, [mapCtx]);

  // First load: frame the whole live network once it is known
  useEffect(() => {
    if (!mapCtx || framed.current || !bounds.data || deepLink.current || designId || fttxRunId) return;
    framed.current = true;
    fitNetwork(mapCtx.map, bounds.data, false);
  }, [mapCtx, bounds.data, designId, fttxRunId]);

  // Design mode: frame the design (boundary, inputs, working set) once per design;
  // an empty design falls back to the live network
  useEffect(() => {
    if (!mapCtx || !design || designFramed.current === design.id) return;
    const box = design.bbox ?? bounds.data?.bbox ?? null;
    if (!design.bbox && !bounds.data) return;
    designFramed.current = design.id;
    framed.current = true;
    if (box) mapCtx.map.fitBounds([[box[0], box[1]], [box[2], box[3]]], { padding: 80, maxZoom: 17, duration: 0 });
  }, [mapCtx, design, bounds.data]);

  const onPick = useCallback((p: Picked | null) => {
    setPicked(p);
    select(p?.id ?? null, p?.kind ?? 'asset');
  }, [select]);

  const clearSelection = useCallback(() => { setPicked(null); select(null); }, [select]);
  const designSelectionEditable = useDesignMapStore(st =>
    st.mode === 'design' && !st.view && !st.drawing && !st.commentPick && !st.asbuilt && !EDITING(st.edit.tool));
  const canEditPicked = design && isEditable(design.status) && designSelectionEditable && picked?.source === 'design'
    && (picked.kind === 'cable' || (picked.kind === 'asset' && picked.asset_type !== 'SPLITTER'));
  const showPickedHistory = designId && picked ? () => {
    setPicked(null);
    openHistory(picked.id, picked.asset_code);
  } : undefined;

  const flyAndPick = useCallback((a: NetAssetSummary) => {
    mapCtx?.map.flyTo({ center: [a.lng, a.lat], zoom: Math.max(mapCtx.map.getZoom(), 17), duration: 700 });
    setPicked({
      kind: 'asset', id: a.id, asset_code: a.asset_code, asset_type: a.asset_type,
      name: a.name ?? '', lifecycle_status: a.lifecycle_status, lngLat: [a.lng, a.lat],
      source: 'live',                    // search only finds the live network
    });
    select(a.id, 'asset');
  }, [mapCtx, select]);

  // Design mode: a live asset found on the map can be reused (poles), or proposed for a change or for
  // retirement, by the open design (chunks 1.5b, 1.5c). Nothing touches the live asset before handover.
  const changesQ = useDesignAssetChanges(designId);
  const operate = useOperate(designId ?? '');
  const resetOperate = operate.reset;
  useEffect(() => { resetOperate(); }, [picked?.id, resetOperate]);
  const liveAsset = designId && design && isEditable(design.status) && picked?.kind === 'asset' && picked.source === 'live'
    ? picked : null;
  const liveRecord = useQuery({
    queryKey: networkKeys.asset(liveAsset?.id ?? ''), queryFn: () => networkApi.get(liveAsset!.id), enabled: !!liveAsset,
  });
  const liveChange = liveAsset
    ? {
        canReuse: liveAsset.asset_type === 'POLE',
        current: changesQ.data?.find(r => r.asset_id === liveAsset.id) ?? null,
        live: { name: liveRecord.data?.name ?? liveAsset.name ?? null, capacity: liveRecord.data?.capacity ?? null },
        pending: operate.isPending,
        error: operate.isError ? designError(operate.error) : null,
        onReuse: () => operate.mutate({ op: 'REUSE_ASSET', asset_id: liveAsset.id }),
        onRelease: () => operate.mutate({ op: 'RELEASE_ASSET', asset_id: liveAsset.id }),
        onModify: (changes: DesignAssetFields, reason: string | null) =>
          operate.mutateAsync({ op: 'MODIFY_ASSET', asset_id: liveAsset.id, changes, reason }),
        onRetire: (reason: string) => operate.mutateAsync({ op: 'RETIRE_ASSET', asset_id: liveAsset.id, reason }),
      }
    : undefined;

  const goTo = useCallback(async (ref: AssetRefTarget) => {
    try {
      const a = await qc.fetchQuery({ queryKey: networkKeys.asset(ref.id), queryFn: () => networkApi.get(ref.id) });
      flyAndPick(a);
      setPicked(null);                 // the inspector shows it; no popup on top
      openInspector(a.id, 'asset');
    } catch {
      setNotice(`${ref.code} isn't in the live network any more.`);
    }
  }, [qc, flyAndPick, openInspector]);

  // coveredBottom: an attribute table over the bottom of the map — frame the box above it
  const fitBox = useCallback((bbox: [number, number, number, number], coveredBottom = 0) => {
    const map = mapCtx?.map;
    if (!map) return;
    // never more padding than the map is tall (fitBounds gives up then)
    const bottom = Math.max(0, Math.min(coveredBottom, map.getContainer().clientHeight - 2 * 96 - 60));
    map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]],
      { padding: { top: 96, left: 96, right: 96, bottom: 96 + bottom }, maxZoom: 18, duration: 600 });
  }, [mapCtx]);

  const onTrace = useCallback((assetId: string, direction: NetTraceDirection) => {
    setPicked(null);
    startTrace(assetId, direction);
  }, [startTrace]);

  // Deep link: open straight onto one asset or cable, once the map is ready
  useEffect(() => {
    const link = deepLink.current;
    if (!mapCtx || !link) return;
    deepLink.current = null;
    framed.current = true;
    if (link.kind === 'asset') {
      void goTo({ id: link.id, code: 'This asset' });
      return;
    }
    qc.fetchQuery({ queryKey: networkKeys.cable(link.id), queryFn: () => networkApi.getCable(link.id) })
      .then(c => { fitBox(c.bbox); openInspector(c.id, 'cable'); })
      .catch(() => setNotice("This cable isn't in the live network any more."));
  }, [mapCtx, goTo, qc, fitBox, openInspector]);

  // Esc on the map clears the selection (the inspector handles its own Esc)
  useEffect(() => {
    if (inspectorOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.target instanceof HTMLInputElement) return;
      if (picked) clearSelection();
      else if (trace) clearTrace();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [picked, inspectorOpen, clearSelection, trace, clearTrace]);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(null), 6000);
    return () => window.clearTimeout(t);
  }, [notice]);

  const liveMap = !designId && !fttxRunId;
  const drawing = liveMap && drawMode !== null;
  const empty = liveMap && !drawing && registry.data && bounds.data && !bounds.data.bbox;
  const fitDesign = () => { if (design?.bbox) fitBox(design.bbox); };

  return (
    <div ref={setWorkspace} className={s.workspace} data-panel={(designId || fttxRunId) && panelShown ? 'open' : 'closed'}>
      {!drawing && <EquipmentTools zoom={zoom} onLiveDraw={liveMap && mapCtx && catalogue.data
        ? selection => { clearSelection(); closeInspector(); setDrawMode(selection); }
        : undefined} />}
      {fttxRunId ? (
        <FttxRunPreviewPanel
          runId={fttxRunId}
          results={fttxResults.data}
          error={fttxResults.error}
          inputLayers={fttxInputLayers.data}
          visible={fttxVisible}
          tableKey={fttxTableKey}
          order={fttxOrder}
          labelFields={fttxLabelFields}
          onMove={moveFttxLayer}
          onLabelField={(key,field)=>setFttxLabelFields(current=>({...current,[key]:field}))}
          onToggle={(key, checked) => setFttxVisible(current => ({ ...current, [key]: checked }))}
          onOpenTable={setFttxTableKey}
          onBack={() => navigate(`/fttx-designer/runs/${fttxRunId}`)}
        />
      ) : designId ? (
        design ? <DesignPanel design={design} onHide={hidePanel} onFit={fitDesign} /> : (
          <aside className={s.panel} aria-label="Design">
            <div className={s.panelHead}>
              <div>
                <h1 className={s.title} tabIndex={-1}>Design</h1>
                <p className={s.summary}>
                  {designQ.isError ? designError(designQ.error, "Couldn't open this design.") : 'Opening the design…'}
                </p>
              </div>
            </div>
          </aside>
        )
      ) : narrow ? (
        <LayerPanel
          registry={registry.data}
          loading={registry.isLoading}
          error={registry.isError}
          zoom={zoom}
          onHide={hidePanel}
        />
      ) : null}

      <div className={s.mapCell}>
        <MapCanvas className={s.canvas} basemap={basemap} label="Network map" onMapChange={setMapCtx}>
          {registry.data && (
            <NetworkLayers
              registry={registry.data}
              hidden={hidden}
              selectedId={selectedId}
              onPick={onPick}
              onTileError={setTilesFailed}
              dimmed={!!trace || !!fibrePath || !!designId || !!fttxRunId}
              interactive={liveMap && !drawing && !fibrePath}
              showCapacity={showCapacity}
              thresholds={catalogue.data?.utilisation_thresholds}
            />
          )}
          {trace && <TraceLayer trace={traceQ.data} />}
          {liveMap && fibrePath && <FibreTraceLayer path={fibrePath} />}
          {design && <DesignMapContent design={design} onPick={onPick} />}
          {fttxRunId && <FttxRunPreviewLayers runId={fttxRunId} results={fttxResults.data} findingLocation={findingLocation} visible={fttxVisible} order={fttxOrder} labelFields={fttxLabelFields} onSelect={(layer,properties)=>setFttxSelected({layer,properties})} />}
          {/* An open inspector follows the new selection, so it already shows the picked asset: no popup hidden under it (U37) */}
          {picked && !(inspectorOpen && selectedId === picked.id) && (
            <FeaturePopup
              picked={picked}
              typeLabel={typeLabel}
              cableLabel={cableLabel}
              onDetails={designId ? undefined : (id, kind) => { setPicked(null); openInspector(id, kind); }}
              onTrace={liveMap ? onTrace : undefined}
              onHistory={canEditPicked ? undefined : showPickedHistory}
              liveChange={liveChange}
              onClose={clearSelection}
            >
              {canEditPicked && (
                <DesignFeatureActions key={picked.id} picked={picked} onClose={clearSelection} onHistory={showPickedHistory} />
              )}
            </FeaturePopup>
          )}
        </MapCanvas>

        <MapSearch
          typeLabel={typeLabel}
          onChoose={flyAndPick}
          onCoordinates={(lat, lng) => {
            clearSelection();
            const center: [number, number] = [lng, lat];
            setSearchedCoordinate(center);
            map?.flyTo({ center, zoom: Math.max(map.getZoom(), 17), duration: 700 });
          }}
        />
        {liveMap && mapCtx && catalogue.data && drawMode && (
          <LiveMapDraw key={drawMode.type} selection={drawMode} map={mapCtx.map} catalogue={catalogue.data}
            onClose={() => setDrawMode(null)}
            onSaved={(id, kind) => { setDrawMode(null); openInspector(id, kind); }} />
        )}

        {fttxRunId && fttxTableKey && (
          <FttxAttributeTable
            key={`${fttxRunId}:${fttxTableKey}`}
            runId={fttxRunId}
            layerKey={fttxTableKey}
            results={fttxResults.data}
            inputLayers={fttxInputLayers.data}
            onClose={() => setFttxTableKey(null)}
          />
        )}
        {fttxRunId && <FttxRelationshipPanel selected={fttxSelected} results={fttxResults.data} onClose={()=>setFttxSelected(null)} />}

        {design && <DesignOverlays design={design} onFit={fitBox} />}
        {design && <DesignTitle design={design} />}{/* in the top bar, beside the breadcrumb */}
        {design && designId && params.get('focus') && (
          <BoqFocus designId={designId} ids={(params.get('focus') ?? '').split(',').filter(Boolean)} />   // from the BOQ Manager (2.5)
        )}

        {inspectorOpen && selectedId && (
          <AssetInspector
            key={`${selectedKind}:${selectedId}`}
            kind={selectedKind}
            id={selectedId}
            typeLabel={typeLabel}
            cableLabel={cableLabel}
            onClose={closeInspector}
            onZoomTo={(lng, lat) => mapCtx?.map.flyTo({ center: [lng, lat], zoom: Math.max(mapCtx.map.getZoom(), 18) })}
            onFitBounds={fitBox}
            onGoTo={goTo}
            onOpen={(k, rid) => {                                   // chunk 5.2: a pole, a duct, a cable in a duct
              if (k === 'asset') { void goTo({ id: rid, code: 'This asset' }); return; }
              if (k === 'duct') { openInspector(rid, 'duct'); return; }
              qc.fetchQuery({ queryKey: networkKeys.cable(rid), queryFn: () => networkApi.getCable(rid) })
                .then(c => { fitBox(c.bbox); openInspector(c.id, 'cable'); })
                .catch(() => setNotice("This cable isn't in the live network any more."));
            }}
          />
        )}

        {trace && (
          <TracePanel
            trace={traceQ.data}
            loading={traceQ.isLoading}
            error={traceQ.isError}
            startCode={traceQ.data?.hops.find(h => h.depth === 0)?.asset.asset_code ?? '…'}
            direction={trace.direction}
            typeLabel={typeLabel}
            cableLabel={c => cableLabel(c as NetCableCategory)}
            onOpen={id => void goTo({ id, code: 'This asset' })}
            onClose={clearTrace}
          />
        )}

        {empty && (
          <div className={s.notice} role="status">
            <h2>No network in service yet</h2>
            <p>
              Upload OLTs, cabinets and splitters under Infrastructure, bulk upload. Then use
              Sync uploads in the layer panel to place them on this map.
            </p>
          </div>
        )}
        {notice && <div className={s.notice} role="status"><p style={{ margin: 0 }}>{notice}</p></div>}
      </div>

      {mapCtx ? (
        <MapInstanceProvider value={mapCtx}>
          <ToolRail
            bounds={bounds.data}
            workspace={workspace}
            onLocateError={setNotice}
            panelShown={panelShown}
            onShowPanel={showPanel}
            showCapacity={showCapacity}
            onToggleCapacity={() => setShowCapacity(!showCapacity)}
          />
          <StatusBar tilesFailed={tilesFailed} showCapacity={showCapacity} thresholds={catalogue.data?.utilisation_thresholds} />
        </MapInstanceProvider>
      ) : (
        <>
          <nav className={s.rail} aria-label="Map tools" />
          <footer className={s.status}>Loading map…</footer>
        </>
      )}
    </div>
  );
}
