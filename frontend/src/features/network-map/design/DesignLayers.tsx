// ============================================================
// OPSYN DESIGN — the design drawn over the (dimmed) live network.
//
// Sources and layers, bottom → top:
//   design-mask        the world outside the boundary, shaded, so the
//                      design area reads as a lit window
//   design-boundary    the boundary: pale fill + dashed ink edge
//   design-in-<key>    one GeoJSON source per input layer (roads,
//                      homepasses, poles, buildings, pickups, existing
//                      structures), fetched only while it is switched on
//   design-ws          the working set, drawn exactly like the live
//                      network (same icon images and cable expressions)
//   design-issue       the issue chosen in the validation panel
// Looking back (Phase 8), the working set is swapped for a version's
// features (the `features` prop) — same layers, same symbology.
// Clicking a working-set feature shows the usual popup (no "Details": the
// inspector reads the live network only).
// ============================================================

import { useEffect, useState } from 'react';
import type { ExpressionSpecification, GeoJSONSource, LayerSpecification, Map as MlMap, MapMouseEvent } from 'maplibre-gl';
import type { Design, DesignInputLayerKey, DesignIssue } from '@shared';
import { useMapInstance } from '../mapContext';
import { addMarkerImages } from '../markerImages';
import { styleEquipmentFeatures } from '../equipmentStyle';
import { toolColor } from '../toolColors';
import { CABLE_CATEGORIES } from '../symbology';
import { DUCT_COLOR, type Picked } from '../NetworkLayers';
import {
  LABEL_FONT, SELECT_COLOR, FAULT_COLOR, assetIconExpr, designIconSizeExpr, assetSortExpr, cableCasingWidthExpr, cableWidthExpr,
} from '../symbology';
import { INPUT_LAYERS, INPUT_META, SEVERITY_COLOR, geometryBounds, isPointBox } from './designFormat';
import { useDesignFeatures, useDesignInputFeatures } from './designQueries';
import { flattenAttributes, kindFilter, labelExpr, positionExpr, rankExpr } from './designOutputs';

const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };
const BOUNDARY_INK = '#0B1520';
export const WS_ASSET_LAYER = 'design-ws-assets';
export const WS_CABLE_LAYER = 'design-ws-cables';
export const WS_DUCT_LAYER = 'design-ws-ducts';            // chunk 5.2
export const WORKING_SET_PICK_RADIUS = 6;

function setData(map: MlMap, source: string, data: GeoJSON.FeatureCollection | GeoJSON.Feature) {
  (map.getSource(source) as GeoJSONSource | undefined)?.setData(data);
}

function removeAll(map: MlMap, layers: string[], sources: string[]) {
  if (!map.getStyle()) return;          // the map may be gone already
  for (const id of [...layers].reverse()) if (map.getLayer(id)) map.removeLayer(id);
  for (const id of sources) if (map.getSource(id)) map.removeSource(id);
}

/** The world with the boundary cut out — the shade outside the design */
function maskOf(boundary: Design['boundary']): GeoJSON.Feature | GeoJSON.FeatureCollection {
  if (!boundary) return EMPTY;
  const polys = boundary.coordinates as number[][][][];
  const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
  return {
    type: 'Feature', properties: {},
    geometry: { type: 'Polygon', coordinates: [world, ...polys.map(p => p[0])] },
  };
}

// ── Boundary ─────────────────────────────────────────────────

function BoundaryLayer({ boundary }: { boundary: Design['boundary'] }) {
  const { map } = useMapInstance();
  useEffect(() => {
    map.addSource('design-mask', { type: 'geojson', data: EMPTY });
    map.addSource('design-boundary', { type: 'geojson', data: EMPTY });
    map.addLayer({ id: 'design-mask', type: 'fill', source: 'design-mask',
      paint: { 'fill-color': BOUNDARY_INK, 'fill-opacity': 0.12 } });
    map.addLayer({ id: 'design-boundary-fill', type: 'fill', source: 'design-boundary',
      paint: { 'fill-color': SELECT_COLOR, 'fill-opacity': 0.04 } });
    map.addLayer({ id: 'design-boundary-line', type: 'line', source: 'design-boundary',
      layout: { 'line-join': 'round' },
      paint: { 'line-color': BOUNDARY_INK, 'line-width': 2, 'line-dasharray': [3, 2] } });
    return () => removeAll(map, ['design-mask', 'design-boundary-fill', 'design-boundary-line'], ['design-mask', 'design-boundary']);
  }, [map]);
  useEffect(() => {
    setData(map, 'design-boundary', boundary ? { type: 'Feature', properties: {}, geometry: boundary as GeoJSON.MultiPolygon } : EMPTY);
    setData(map, 'design-mask', maskOf(boundary));
  }, [map, boundary]);
  return null;
}

// ── Inputs ───────────────────────────────────────────────────

function inputLayers(key: DesignInputLayerKey, source: string): LayerSpecification[] {
  const { color } = INPUT_META[key];
  const id = (s: string) => `${source}-${s}`;
  switch (key) {
    case 'road':
      // The routing graph: a slate band the cables will sit on
      return [
        { id: id('casing'), type: 'line', source, layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': '#FFFFFF', 'line-width': ['interpolate', ['linear'], ['zoom'], 12, 3, 17, 9] } },
        { id: id('line'), type: 'line', source, layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': color, 'line-opacity': 0.85, 'line-width': ['interpolate', ['linear'], ['zoom'], 12, 1.5, 17, 5] } },
      ];
    case 'building':
      return [
        { id: id('fill'), type: 'fill', source, filter: ['!=', ['geometry-type'], 'Point'],
          paint: { 'fill-color': color, 'fill-opacity': 0.25, 'fill-outline-color': color } },
        { id: id('point'), type: 'circle', source, filter: ['==', ['geometry-type'], 'Point'],
          paint: { 'circle-radius': 3, 'circle-color': color } },
      ];
    case 'homepass':
      // Rings sized by customers: a block of 8 reads bigger than a house
      return [{ id: id('point'), type: 'circle', source, paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'],
          12, 2, 16, ['+', 3.5, ['*', 0.6, ['min', ['coalesce', ['get', 'customers'], 1], 12]]]],
        'circle-color': '#FFFFFF', 'circle-stroke-color': color,
        'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 1, 16, 2],
      } }];
    case 'pickup':
      return [{ id: id('point'), type: 'circle', source, paint: {
        'circle-radius': 7, 'circle-color': color, 'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 2.5,
      } }];
    default:
      // Poles and existing structures: small solid dots with a white rim
      return [{ id: id('point'), type: 'circle', source, paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 13, 2, 17, 4.5],
        'circle-color': color, 'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 1.2,
      } }];
  }
}

function InputLayer({ designId, layerKey, visible, count }: {
  designId: string; layerKey: DesignInputLayerKey; visible: boolean; count: number;
}) {
  const { map } = useMapInstance();
  const source = `design-in-${layerKey}`;
  const q = useDesignInputFeatures(designId, layerKey, visible && count > 0);
  const [layers] = useState(() => inputLayers(layerKey, source));

  useEffect(() => {
    map.addSource(source, { type: 'geojson', data: EMPTY });
    // Inputs go under the working set and the issue ring, whichever exists
    const before = map.getLayer('design-ws-casing') ? 'design-ws-casing' : undefined;
    for (const l of layers) map.addLayer(l, before);
    return () => removeAll(map, layers.map(l => l.id), [source]);
  }, [map, source, layers]);

  useEffect(() => {
    setData(map, source, visible && count > 0 && q.data ? q.data : EMPTY);
  }, [map, source, visible, count, q.data]);
  return null;
}

// ── Working set ──────────────────────────────────────────────

const WS_ASSET_LABELS = 'design-ws-asset-labels';
const WS_CABLE_LABELS = 'design-ws-cable-labels';
const WS_LAYERS = [WS_DUCT_LAYER, 'design-ws-casing', WS_CABLE_LAYER, WS_ASSET_LAYER, WS_CABLE_LABELS, WS_ASSET_LABELS];

export function pickDesignFeature(f: GeoJSON.Feature, click: [number, number]): Picked {
  const p = f.properties as Record<string, string | number | null>;
  if (p.kind === 'duct') {
    return { kind: 'duct', source: 'design', id: String(p.id), asset_code: String(p.asset_code), lifecycle_status: p.lifecycle_status as never,
      size_mm: p.size_mm == null ? null : Number(p.size_mm), subduct_count: Number(p.subduct_count ?? 1), cables: 0,
      length_m: p.length_m == null ? null : Number(p.length_m), lngLat: click };
  }
  return p.kind === 'asset'
    ? { kind: 'asset', source: 'design', id: String(p.id), asset_code: String(p.asset_code), asset_type: p.asset_type as never,
        name: String(p.name ?? ''), lifecycle_status: p.lifecycle_status as never,
        lngLat: f.geometry.type === 'Point' ? (f.geometry.coordinates as [number, number]) : click }
    : { kind: 'cable', source: 'design', id: String(p.id), asset_code: String(p.asset_code), cable_category: p.cable_category as never,
        name: String(p.name ?? ''),
        endpoints: {
          start: { assetId: p.source_asset_id ? String(p.source_asset_id) : null, code: p.source_code ? String(p.source_code) : null,
            lngLat: p.start_lng != null && p.start_lat != null ? [Number(p.start_lng), Number(p.start_lat)] : undefined },
          end: { assetId: p.dest_asset_id ? String(p.dest_asset_id) : null, code: p.dest_code ? String(p.dest_code) : null,
            lngLat: p.end_lng != null && p.end_lat != null ? [Number(p.end_lng), Number(p.end_lat)] : undefined },
        },
        lifecycle_status: p.lifecycle_status as never,
        fiber_count: p.fiber_count == null ? null : Number(p.fiber_count),
        length_m: p.length_m == null ? null : Number(p.length_m),
        route_method: String(p.route_method ?? ''), lngLat: click };
}

/** How the panel's "Design layers" list wants the working set drawn */
export interface OutputLook { hidden: string[]; order: string[]; labels: Record<string, string> }

export function WorkingSet({ designId = null, onPick, features, look }: {
  designId?: string | null; onPick: (p: Picked | null) => void; features?: GeoJSON.FeatureCollection; look: OutputLook;
}) {
  const { map } = useMapInstance();
  const ws = useDesignFeatures(designId);
  const shown = features ?? ws.data;
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    addMarkerImages(map).then(() => {
      if (cancelled || map.getSource('design-ws')) return;
      map.addSource('design-ws', { type: 'geojson', data: EMPTY });
      const before = ['design-deploy-cable', 'design-issue-line'].find(id => map.getLayer(id));
      // the design's ducts under its cables: earth brown, dashed (as on the live map)
      map.addLayer({ id: WS_DUCT_LAYER, type: 'line', source: 'design-ws', filter: ['==', ['get', 'kind'], 'duct'],
        layout: { 'line-join': 'round' }, paint: { 'line-color': DUCT_COLOR, 'line-width': 3, 'line-dasharray': [2, 1.2] } }, before);
      map.addLayer({ id: 'design-ws-casing', type: 'line', source: 'design-ws', filter: ['==', ['get', 'kind'], 'cable'],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#FFFFFF', 'line-opacity': 0.9, 'line-width': cableCasingWidthExpr } }, before);
      map.addLayer({ id: WS_CABLE_LAYER, type: 'line', source: 'design-ws', filter: ['==', ['get', 'kind'], 'cable'],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': ['case', ['==', ['get', 'lifecycle_status'], 'FAULTY'], FAULT_COLOR,
          ['match', ['get', 'cable_category'], ...CABLE_CATEGORIES.flatMap(category => [category, toolColor(category)]), '#5B6B7E']] as unknown as ExpressionSpecification, 'line-width': cableWidthExpr } }, before);
      map.addLayer({ id: WS_ASSET_LAYER, type: 'symbol', source: 'design-ws', filter: kindFilter('asset', []),
        layout: {
          'icon-image': ['coalesce', ['get', 'equipment_icon'], assetIconExpr], 'icon-size': designIconSizeExpr, 'icon-allow-overlap': true,
          'icon-ignore-placement': true, 'symbol-sort-key': assetSortExpr,
        } }, before);
      // Labels chosen per layer in the panel (empty until one is): devices beside the plate, cables along the line
      map.addLayer({ id: WS_CABLE_LABELS, type: 'symbol', source: 'design-ws', filter: ['==', ['get', 'kind'], 'cable'],
        layout: { 'symbol-placement': 'line', 'text-field': '', 'text-font': LABEL_FONT, 'text-size': 11,
          'text-max-angle': 30, 'symbol-spacing': 250 },
        paint: { 'text-color': '#142536', 'text-halo-color': '#FFFFFF', 'text-halo-width': 1.5 } }, before);
      map.addLayer({ id: WS_ASSET_LABELS, type: 'symbol', source: 'design-ws', filter: kindFilter('asset', []),
        layout: { 'text-field': '', 'text-font': LABEL_FONT,
          'text-size': ['interpolate', ['linear'], ['zoom'], 13, 10, 17, 12, 20, 14],
          'text-variable-anchor': ['top', 'bottom', 'left', 'right'], 'text-radial-offset': 1.3, 'text-padding': 3 },
        paint: { 'text-color': '#142536', 'text-halo-color': '#FFFFFF', 'text-halo-width': 1.5 } }, before);
      setReady(true);
    }).catch(() => { /* images failed: the live layers report tile trouble already */ });
    return () => { cancelled = true; removeAll(map, WS_LAYERS, ['design-ws']); };
  }, [map]);

  useEffect(() => {
    if (ready) setData(map, 'design-ws', flattenAttributes(styleEquipmentFeatures(shown ?? EMPTY)));
  }, [map, ready, shown]);

  // The panel's layer list: hidden groups filtered out, the order as sort keys, the chosen labels
  const { hidden, order, labels } = look;
  useEffect(() => {
    if (!ready) return;
    const rank = rankExpr(order);
    map.setFilter(WS_DUCT_LAYER, kindFilter('duct', hidden));
    for (const id of ['design-ws-casing', WS_CABLE_LAYER, WS_CABLE_LABELS]) map.setFilter(id, kindFilter('cable', hidden));
    for (const id of [WS_ASSET_LAYER, WS_ASSET_LABELS]) map.setFilter(id, kindFilter('asset', hidden));
    for (const id of ['design-ws-casing', WS_CABLE_LAYER]) map.setLayoutProperty(id, 'line-sort-key', rank);
    // the group first, then the usual tier order inside it (plates: lower key on top, see positionExpr)
    map.setLayoutProperty(WS_ASSET_LAYER, 'symbol-sort-key', ['+', ['*', positionExpr(order), 10], assetSortExpr]);
    const text = labelExpr(labels);
    map.setLayoutProperty(WS_ASSET_LABELS, 'text-field', text);
    map.setLayoutProperty(WS_CABLE_LABELS, 'text-field', text);
  }, [map, ready, hidden, order, labels]);

  useEffect(() => {
    if (!ready) return;
    const layers = [WS_ASSET_LAYER, WS_CABLE_LAYER, WS_DUCT_LAYER];
    const hit = (e: MapMouseEvent) => {
      const { x, y } = e.point;
      const r = WORKING_SET_PICK_RADIUS;
      return map.queryRenderedFeatures([[x - r, y - r], [x + r, y + r]], { layers });
    };
    const onClick = (e: MapMouseEvent) => {
      const features = hit(e);
      const f = features.find(ft => ft.layer.id === WS_ASSET_LAYER) ?? features.find(ft => ft.layer.id === WS_CABLE_LAYER)
        ?? features[0];
      if (!f) { onPick(null); return; }
      if (e.type === 'contextmenu') e.preventDefault();
      onPick(pickDesignFeature(f, [e.lngLat.lng, e.lngLat.lat]));
    };
    const onMove = (e: MapMouseEvent) => { map.getCanvas().style.cursor = hit(e).length ? 'pointer' : ''; };
    map.on('click', onClick);
    map.on('contextmenu', onClick);
    map.on('mousemove', onMove);
    return () => { map.off('click', onClick); map.off('contextmenu', onClick); map.off('mousemove', onMove); };
  }, [map, ready, onPick]);
  return null;
}

// ── Focused issue ────────────────────────────────────────────

function IssueFocus({ issue }: { issue: DesignIssue | null }) {
  const { map } = useMapInstance();
  useEffect(() => {
    map.addSource('design-issue', { type: 'geojson', data: EMPTY });
    map.addLayer({ id: 'design-issue-line', type: 'line', source: 'design-issue',
      // Multi* too: a BOQ line's features are shown as one MultiPoint / MultiLineString (chunk 2.5)
      filter: ['match', ['geometry-type'], ['Point', 'MultiPoint'], false, true],
      paint: { 'line-color': ['get', 'color'], 'line-width': 7, 'line-opacity': 0.45 } });
    map.addLayer({ id: 'design-issue-point', type: 'circle', source: 'design-issue',
      filter: ['match', ['geometry-type'], ['Point', 'MultiPoint'], true, false],
      paint: { 'circle-radius': 22, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-width': 3.5, 'circle-stroke-color': ['get', 'color'] } });
    return () => removeAll(map, ['design-issue-line', 'design-issue-point'], ['design-issue']);
  }, [map]);

  useEffect(() => {
    const g = issue?.geometry;
    setData(map, 'design-issue', g
      ? { type: 'Feature', properties: { color: SEVERITY_COLOR[issue.severity] }, geometry: g as GeoJSON.Geometry }
      : EMPTY);
    const box = geometryBounds(g);
    if (!box) return;
    if (isPointBox(box)) map.flyTo({ center: [box[0], box[1]], zoom: Math.max(map.getZoom(), 18), duration: 600 });
    else map.fitBounds([[box[0], box[1]], [box[2], box[3]]], { padding: 120, maxZoom: 18, duration: 600 });
  }, [map, issue]);
  return null;
}

// ── Found from a table row ───────────────────────────────────

/** The feature an attribute-table row took the map to: a teal ring (device) or glow (cable) */
function FoundRing({ geometry }: { geometry: GeoJSON.Geometry | null }) {
  const { map } = useMapInstance();
  useEffect(() => {
    map.addSource('design-found', { type: 'geojson', data: EMPTY });
    map.addLayer({ id: 'design-found-line', type: 'line', source: 'design-found',
      filter: ['match', ['geometry-type'], ['Point', 'MultiPoint'], false, true],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': SELECT_COLOR, 'line-width': 9, 'line-opacity': 0.45 } });
    map.addLayer({ id: 'design-found-point', type: 'circle', source: 'design-found',
      filter: ['match', ['geometry-type'], ['Point', 'MultiPoint'], true, false],
      paint: { 'circle-radius': 20, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-width': 3.5, 'circle-stroke-color': SELECT_COLOR } });
    return () => removeAll(map, ['design-found-line', 'design-found-point'], ['design-found']);
  }, [map]);
  useEffect(() => {
    setData(map, 'design-found', geometry ? { type: 'Feature', properties: {}, geometry } : EMPTY);
  }, [map, geometry]);
  return null;
}

// ── All of it ────────────────────────────────────────────────

interface Props {
  design:     Design;
  hidden:     DesignInputLayerKey[];
  focusIssue: DesignIssue | null;
  onPick:     (p: Picked | null) => void;
  /** Another version's features instead of the working set (Phase 8: view / compare) */
  features?:  GeoJSON.FeatureCollection;
  look:       OutputLook;
  /** Ringed: the feature an attribute-table row took the map to */
  found?:     GeoJSON.Geometry | null;
}

export function DesignLayers({ design, hidden, focusIssue, onPick, features, look, found = null }: Props) {
  return (
    <>
      <BoundaryLayer boundary={design.boundary} />
      {INPUT_LAYERS.map(l => (
        <InputLayer
          key={l.key}
          designId={design.id}
          layerKey={l.key}
          visible={!hidden.includes(l.key)}
          count={design.input_counts[l.key] ?? 0}
        />
      ))}
      <WorkingSet designId={design.id} onPick={onPick} features={features} look={look} />
      <IssueFocus issue={focusIssue} />
      <FoundRing geometry={found} />
    </>
  );
}
