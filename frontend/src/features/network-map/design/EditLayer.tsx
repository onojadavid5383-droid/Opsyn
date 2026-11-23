// ============================================================
// OPSYN DESIGN — the manual tools on the map (Phase 6).
// Turns map clicks into EditTargets for the state machine (designStore
// .send): a device or cable of the design under the pointer, a device in
// service (cable ends, feeding), otherwise the server's snap
// (POST /designs/{id}/snap: pole, homepass, pickup, cable vertex, beside
// the nearest road). Draws the preview: a line being laid (cable, redraw,
// measure) as a solid line through its points with a dot on each — the
// cable in its own colour — and its last leg following the pointer; for
// the other two-click tools a dashed link from the first pick; and a ring
// on what a click would snap to. Right-click opens the edit menu — on a
// cable, a card: its name, type and length, then Edit and Delete (CableCard).
// Editing a cable's line (redraw tool) works like Google Earth Pro: its
// nodes are loaded as handles — drag one to move it, drag or click the ◦
// between two to add one (or click the map: a node on the nearest leg),
// right-click one to delete it; the two ends stay on their boxes.
// ============================================================

import { useCallback, useEffect, useRef, useState } from 'react';
import type { GeoJSONSource, MapGeoJSONFeature, MapLayerMouseEvent, MapMouseEvent } from 'maplibre-gl';
import {
  Cable, GitFork, Move, Plus, Radius, Scissors, Spline, Trash2, Waypoints, type LucideIcon,
} from 'lucide-react';
import { designApi } from '../../../api/design.api';
import { useMapInstance } from '../mapContext';
import { ASSET_LAYER } from '../NetworkLayers';
import { MapContextMenu, type MenuAction } from '../MapContextMenu';
import { CableCard, type CableInfo } from './CableCard';
import { SELECT_COLOR } from '../symbology';
import { WS_ASSET_LAYER, WS_CABLE_LAYER, WS_DUCT_LAYER } from './DesignLayers';
import { DUCT_LAYER } from '../NetworkLayers';
import {
  EDITING, INITIAL, nodeEditing, pathOf, pickRank, snapTargets, wantFor, type EditState, type EditTarget, type EditTool,
} from './editMachine';
import { useDesignFeatures } from './designQueries';
import { toolColor } from '../toolColors';
import { useDesignMapStore } from './designStore';

const SOURCE = 'design-edit';
const NODE_LAYER = 'design-edit-node';
const MID_LAYER = 'design-edit-mid';
const LAYERS = ['design-edit-link', 'design-edit-path', 'design-edit-live', 'design-edit-point', 'design-edit-ring', MID_LAYER, NODE_LAYER];
const INK = '#0B1520';
const HOVER_PX = 8;
const INPUT_POINT_LAYERS = ['design-in-homepass-point', 'design-in-pole-point', 'design-in-existing_structure-point', 'design-in-pickup-point',
  'design-in-handhole-point', 'design-in-manhole-point'];

function assetFrom(f: MapGeoJSONFeature, live: boolean): EditTarget {
  const p = f.properties as Record<string, string>;
  const [lng, lat] = (f.geometry as GeoJSON.Point).coordinates;
  return { kind: 'asset', id: String(p.id), code: String(p.asset_code), assetType: String(p.asset_type), lng, lat, live };
}

export function EditLayer({ designId, editable }: { designId: string; editable: boolean }) {
  const { map } = useMapInstance();
  const { edit, send, setNote } = useDesignMapStore();
  const [cursor, setCursor] = useState<[number, number] | null>(null);
  const [hover, setHover] = useState<[number, number] | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; title: string; actions: MenuAction[] } | null>(null);
  const [cableCard, setCableCard] = useState<{ x: number; y: number; cable: CableInfo; target: EditTarget } | null>(null);
  // a node being dragged: the line as it looks mid-drag (committed on release)
  const [drag, setDrag] = useState<[number, number][] | null>(null);
  const features = useDesignFeatures(designId);
  const editRef = useRef(edit);
  useEffect(() => { editRef.current = edit; }, [edit]);
  const active = EDITING(edit.tool);

  // ── Preview source ───────────────────────────────────────
  useEffect(() => {
    map.addSource(SOURCE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    // a two-click tool's link (move, connect, extend, duct…): dashed, it is not a line being drawn
    map.addLayer({ id: 'design-edit-link', type: 'line', source: SOURCE, filter: ['==', ['get', 'role'], 'link'],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': INK, 'line-width': 2.5, 'line-dasharray': [2, 1.5] } });
    // the line laid so far: solid, in the cable's colour (Google Earth style)
    map.addLayer({ id: 'design-edit-path', type: 'line', source: SOURCE, filter: ['==', ['get', 'role'], 'path'],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': ['get', 'color'], 'line-width': 3.5 } });
    // its last leg, to the pointer: the same line, lighter until clicked
    map.addLayer({ id: 'design-edit-live', type: 'line', source: SOURCE, filter: ['==', ['get', 'role'], 'live'],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': ['get', 'color'], 'line-width': 2.5, 'line-opacity': 0.6 } });
    map.addLayer({ id: 'design-edit-point', type: 'circle', source: SOURCE, filter: ['==', ['get', 'role'], 'point'],
      paint: { 'circle-radius': 5, 'circle-color': '#FFFFFF', 'circle-stroke-color': ['get', 'color'], 'circle-stroke-width': 2.5 } });
    map.addLayer({ id: 'design-edit-ring', type: 'circle', source: SOURCE, filter: ['==', ['get', 'role'], 'ring'],
      paint: { 'circle-radius': 17, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': SELECT_COLOR, 'circle-stroke-width': 3 } });
    // editing a line: ◦ between nodes (drag or click to add one), and the nodes (drag; right-click deletes); ends filled
    map.addLayer({ id: MID_LAYER, type: 'circle', source: SOURCE, filter: ['==', ['get', 'role'], 'mid'],
      paint: { 'circle-radius': 4, 'circle-color': '#FFFFFF', 'circle-opacity': 0.85, 'circle-stroke-color': INK, 'circle-stroke-width': 1.5 } });
    map.addLayer({ id: NODE_LAYER, type: 'circle', source: SOURCE, filter: ['==', ['get', 'role'], 'node'],
      paint: { 'circle-radius': ['case', ['get', 'end'], 7, 6],
               'circle-color': ['case', ['get', 'end'], INK, '#FFFFFF'],
               'circle-stroke-color': ['case', ['get', 'end'], '#FFFFFF', SELECT_COLOR], 'circle-stroke-width': 2.5 } });
    return () => {
      if (!map.getStyle()) return;
      for (const id of [...LAYERS].reverse()) if (map.getLayer(id)) map.removeLayer(id);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
    };
  }, [map]);

  useEffect(() => {
    const feats: GeoJSON.Feature[] = [];
    const line = (role: string, coordinates: [number, number][], color = INK): GeoJSON.Feature =>
      ({ type: 'Feature', properties: { role, color }, geometry: { type: 'LineString', coordinates } });
    const first = edit.picks[0];
    const color = edit.tool === 'cable' ? toolColor(edit.subtype ?? 'BOX_TO_BOX') : INK;
    const path = pathOf(edit);
    if (nodeEditing(edit)) {
      const nodes = drag ?? edit.points;
      feats.push(line('path', nodes, SELECT_COLOR));
      nodes.forEach((p, i) => {
        if (i > 0) {
          const a = nodes[i - 1];
          feats.push({ type: 'Feature', properties: { role: 'mid', index: i },
            geometry: { type: 'Point', coordinates: [(a[0] + p[0]) / 2, (a[1] + p[1]) / 2] } });
        }
        feats.push({ type: 'Feature', properties: { role: 'node', index: i, end: i === 0 || i === nodes.length - 1 },
          geometry: { type: 'Point', coordinates: p } });
      });
      (map.getSource(SOURCE) as GeoJSONSource | undefined)?.setData({ type: 'FeatureCollection', features: feats });
      return;
    }
    if (path.length || edit.tool === 'cable' || edit.tool === 'redraw' || edit.tool === 'measure') {
      if (path.length >= 2) feats.push(line('path', path, color));
      const last = path[path.length - 1];
      if (active && cursor && last && edit.tool !== 'redraw') feats.push(line('live', [last, cursor], color));
    } else if (active && cursor && first && edit.tool !== 'ducts') {
      feats.push(line('link', [[first.lng, first.lat], cursor]));
    }
    for (const p of edit.picks) feats.push({ type: 'Feature', properties: { role: 'ring' }, geometry: { type: 'Point', coordinates: [p.lng, p.lat] } });
    for (const p of edit.points) feats.push({ type: 'Feature', properties: { role: 'point', color }, geometry: { type: 'Point', coordinates: p } });
    if (active && hover) feats.push({ type: 'Feature', properties: { role: 'ring' }, geometry: { type: 'Point', coordinates: hover } });
    (map.getSource(SOURCE) as GeoJSONSource | undefined)?.setData({ type: 'FeatureCollection', features: feats });
  }, [map, edit, cursor, hover, active, drag]);

  // ── Editing a line: load the cable's nodes ───────────────
  const editing = edit.tool === 'redraw' && edit.picks[0]?.kind === 'cable' ? edit.picks[0].id : null;
  useEffect(() => {
    if (!editing || edit.points.length || edit.past?.length) return;
    const f = features.data?.features.find(x => x.properties?.kind === 'cable' && String(x.properties?.id) === editing);
    if (f?.geometry.type === 'LineString') {
      send({ type: 'SET_POINTS', points: (f.geometry.coordinates as number[][]).map(c => [c[0], c[1]] as [number, number]), record: false });
    }
  }, [editing, edit.points.length, edit.past, features.data, send]);

  // ── Editing a line: drag a node or a ◦ between two ────────
  useEffect(() => {
    if (!editable || !editing) return;
    let moving: { index: number; points: [number, number][] } | null = null;
    const canvas = map.getCanvas();
    const start = (insert: boolean) => (e: MapLayerMouseEvent) => {
      const s = editRef.current;
      const index = Number(e.features?.[0]?.properties?.index);
      if (!nodeEditing(s) || !Number.isFinite(index)) return;
      if (!insert && (index === 0 || index === s.points.length - 1)) return;      // the ends stay on their boxes
      if (e.originalEvent.button !== 0) return;
      e.preventDefault();
      const here: [number, number] = [e.lngLat.lng, e.lngLat.lat];
      const points = insert ? [...s.points.slice(0, index), here, ...s.points.slice(index)] : [...s.points];
      moving = { index, points };
      map.dragPan.disable();
      canvas.style.cursor = 'grabbing';
      setDrag(points);
    };
    const onDown = start(false);
    const onMidDown = start(true);
    const onMove = (e: MapMouseEvent) => {
      if (!moving) return;
      moving.points = moving.points.map((p, i) => i === moving!.index ? [e.lngLat.lng, e.lngLat.lat] : p);
      setDrag(moving.points);
    };
    const onUp = () => {
      if (!moving) return;
      send({ type: 'SET_POINTS', points: moving.points });
      moving = null;
      setDrag(null);
      map.dragPan.enable();
      canvas.style.cursor = 'crosshair';
    };
    const over = () => { if (!moving) canvas.style.cursor = 'grab'; };
    const out = () => { if (!moving) canvas.style.cursor = 'crosshair'; };
    map.on('mousedown', NODE_LAYER, onDown);
    map.on('mousedown', MID_LAYER, onMidDown);
    map.on('mouseenter', NODE_LAYER, over);
    map.on('mouseenter', MID_LAYER, over);
    map.on('mouseleave', NODE_LAYER, out);
    map.on('mouseleave', MID_LAYER, out);
    map.on('mousemove', onMove);
    map.on('mouseup', onUp);
    return () => {
      map.off('mousedown', NODE_LAYER, onDown);
      map.off('mousedown', MID_LAYER, onMidDown);
      map.off('mouseenter', NODE_LAYER, over);
      map.off('mouseenter', MID_LAYER, over);
      map.off('mouseleave', NODE_LAYER, out);
      map.off('mouseleave', MID_LAYER, out);
      map.off('mousemove', onMove);
      map.off('mouseup', onUp);
      map.dragPan.enable();
      setDrag(null);
    };
  }, [map, editable, editing, send]);

  // ── Resolving a click ────────────────────────────────────
  const near = useCallback((e: MapMouseEvent, layers: string[]) => {
    const { x, y } = e.point;
    const present = layers.filter(l => map.getLayer(l));
    return present.length ? map.queryRenderedFeatures([[x - HOVER_PX, y - HOVER_PX], [x + HOVER_PX, y + HOVER_PX]], { layers: present }) : [];
  }, [map]);

  const resolve = useCallback(async (e: MapMouseEvent, s: EditState): Promise<EditTarget | null> => {
    const want = wantFor(s);
    const click: [number, number] = [e.lngLat.lng, e.lngLat.lat];
    if (want.includes('asset')) {
      const rank = (f: MapGeoJSONFeature) => pickRank(s, String(f.properties.asset_type));
      const own = near(e, [WS_ASSET_LAYER]).sort((a, b) => rank(a) - rank(b));
      if (own[0]) return assetFrom(own[0], false);
      const live = near(e, [ASSET_LAYER]);
      // live structures: a cable's end, what feeds; a duct's end, the pole a box is mounted on (chunk 5.2)
      if (live[0] && (s.tool === 'cable' || s.tool === 'connect' || s.tool === 'duct' || (s.tool === 'mount' && s.picks.length > 0))) {
        return assetFrom(live[0], true);
      }
    }
    if (want.includes('duct')) {
      const own = near(e, [WS_DUCT_LAYER])[0];
      const live = own ? undefined : near(e, [DUCT_LAYER])[0];
      const d = own ?? live;
      if (d) {
        const p = d.properties as Record<string, string>;
        return { kind: 'duct', id: String(p.id), code: String(p.asset_code), lng: click[0], lat: click[1], live: !own };
      }
    }
    if (want.includes('cable')) {
      const c = near(e, [WS_CABLE_LAYER])[0];
      if (c) {
        const p = c.properties as Record<string, string>;
        return { kind: 'cable', id: String(p.id), code: String(p.asset_code), category: String(p.cable_category), lng: click[0], lat: click[1] };
      }
    }
    if (!want.includes('point')) return null;
    const targets = snapTargets(s);
    if (!targets) return { kind: 'point', lng: click[0], lat: click[1] };
    try {
      const radius = Math.max(8, 40 / 2 ** Math.max(0, map.getZoom() - 16));       // ~a finger's width on screen
      const snap = await designApi.snap(designId, { lng: click[0], lat: click[1], radius_m: radius, targets });
      if (!snap.snapped) return { kind: 'point', lng: click[0], lat: click[1] };
      if (snap.kind === 'asset' || snap.kind === 'live_asset') {
        return { kind: 'asset', id: snap.id, code: snap.code, assetType: snap.sub, lng: snap.lng, lat: snap.lat, live: snap.kind === 'live_asset' };
      }
      return { kind: 'point', lng: snap.lng, lat: snap.lat, snappedTo: `${snap.kind === 'road' ? 'beside ' : ''}${snap.code}` };
    } catch {
      return { kind: 'point', lng: click[0], lat: click[1] };           // snapping is a help, never a blocker
    }
  }, [designId, map, near]);

  // ── Map events while a tool is on ────────────────────────
  useEffect(() => {
    if (!active || !editable) return;
    const canvas = map.getCanvas();
    canvas.style.cursor = 'crosshair';
    map.doubleClickZoom.disable();
    let busy = false;
    const onClick = async (e: MapMouseEvent) => {
      if (busy) return;
      // a press on a node or ◦ is handled on its own (a ◦ adds its node on release): not a click on the map
      if (nodeEditing(editRef.current) && near(e, [NODE_LAYER, MID_LAYER]).length) return;
      busy = true;
      try {
        const s = editRef.current;
        const t = await resolve(e, s);
        if (t) send({ type: 'CLICK', target: t });
        else setNote({ tone: 'error', text: wantFor(s).includes('duct') ? 'Click on a duct (zoom in to see the ducts)'
          : wantFor(s).includes('cable') ? 'Click on a cable of this design' : 'Click on a device of this design' });
      } finally {
        busy = false;
      }
    };
    const onMove = (e: MapMouseEvent) => {
      setCursor([e.lngLat.lng, e.lngLat.lat]);
      const s = editRef.current;
      const want = wantFor(s);
      const f = (want.includes('asset') ? near(e, [WS_ASSET_LAYER, ...INPUT_POINT_LAYERS]) : [])[0]
        ?? (want.includes('point') && snapTargets(s)?.some(k => k !== 'road') ? near(e, INPUT_POINT_LAYERS)[0] : undefined);
      setHover(f && f.geometry.type === 'Point' ? (f.geometry.coordinates as [number, number]) : null);
    };
    const onDbl = (e: MapMouseEvent) => {
      // double-click ends a line being laid (its two clicks landed one point: the second is ignored)
      const t = editRef.current.tool;
      if (t === 'redraw' || t === 'measure' || t === 'cable') { e.preventDefault(); send({ type: 'FINISH' }); }
    };
    map.on('click', onClick);
    map.on('mousemove', onMove);
    map.on('dblclick', onDbl);
    return () => {
      map.off('click', onClick);
      map.off('mousemove', onMove);
      map.off('dblclick', onDbl);
      canvas.style.cursor = '';
      map.doubleClickZoom.enable();
      setCursor(null);
      setHover(null);
    };
  }, [map, active, editable, resolve, near, send, setNote]);

  // ── Right-click: edit what is under the pointer ──────────
  useEffect(() => {
    if (!editable) return;
    const onMenu = (e: MapMouseEvent) => {
      e.preventDefault();
      if (nodeEditing(editRef.current)) {
        const node = near(e, [NODE_LAYER])[0];
        if (node) { send({ type: 'DELETE_NODE', index: Number(node.properties.index) }); return; }
      }
      const tool = (t: EditTool, start?: EditTarget, subtype?: string | null) => () => send({ type: 'TOOL', tool: t, start, subtype });
      const act = (id: string, label: string, icon: LucideIcon, run: () => void): MenuAction => ({ id, label, icon, run });
      const rank = (f: MapGeoJSONFeature) => pickRank(INITIAL, String(f.properties.asset_type));
      const asset = near(e, [WS_ASSET_LAYER]).sort((a, b) => rank(a) - rank(b)).find(f => f.properties.asset_type !== 'SPLITTER');
      const cable = near(e, [WS_CABLE_LAYER])[0];
      const at: EditTarget = { kind: 'point', lng: e.lngLat.lng, lat: e.lngLat.lat };
      if (asset) {
        const a = assetFrom(asset, false);
        setCableCard(null);
        setMenu({ x: e.point.x, y: e.point.y, title: a.kind === 'asset' ? a.code : '', actions: [
          act('move', 'Move', Move, tool('move', a)),
          act('cable', 'Draw a cable from here', Cable, tool('cable', a, 'BOX_TO_BOX')),
          act('drop', 'Draw a drop from here', Spline, tool('cable', a, 'DROP')),
          act('connect', 'Feeds…', GitFork, tool('connect', a)),
          act('delete', 'Delete', Trash2, () => { send({ type: 'TOOL', tool: 'delete' }); send({ type: 'CLICK', target: a }); }),
        ] });
      } else if (cable) {
        const p = cable.properties as Record<string, string>;
        const c: EditTarget = { kind: 'cable', id: String(p.id), code: String(p.asset_code), category: String(p.cable_category), lng: at.lng, lat: at.lat };
        // A cable: what it is first, then Edit / Delete (CableCard)
        setMenu(null);
        setCableCard({ x: e.point.x, y: e.point.y, target: c, cable: {
          code: String(p.asset_code), name: p.name ? String(p.name) : null, category: String(p.cable_category),
          length_m: p.length_m == null || p.length_m === '' ? null : Number(p.length_m),
        } });
        return;
      } else {
        const add = (type: string, label: string) => act(`add-${type}`, `Add ${label} here`, Plus, async () => {
          send({ type: 'TOOL', tool: 'add', subtype: type });
          const t = await resolve(e, { ...editRef.current, tool: 'add', subtype: type, picks: [] });
          if (t) send({ type: 'CLICK', target: t });
        });
        setCableCard(null);
        setMenu({ x: e.point.x, y: e.point.y, title: 'Here', actions: [
          add('FDT', 'an FDT'), add('FAT', 'a FAT'), add('CLOSURE', 'a closure'), add('POLE', 'a pole'),
          act('measure', 'Measure from here', Radius, () => { send({ type: 'TOOL', tool: 'measure' }); send({ type: 'CLICK', target: at }); }),
        ] });
      }
    };
    map.on('contextmenu', onMenu);
    return () => { map.off('contextmenu', onMenu); };
  }, [map, editable, near, send, resolve]);

  if (cableCard) {
    const c = cableCard.target;
    const pick = (t: EditTool, subtype?: string | null) => () => { send({ type: 'TOOL', tool: t, subtype }); send({ type: 'CLICK', target: c }); };
    return (
      <CableCard cable={cableCard.cable} x={cableCard.x} y={cableCard.y} onClose={() => setCableCard(null)}
        edits={[
          { id: 'split', label: 'Split here', icon: Scissors, run: pick('split') },
          { id: 'closure', label: 'Split here with a closure', icon: Scissors, run: pick('split', 'CLOSURE') },
          { id: 'extend', label: 'Extend', icon: Waypoints, run: () => send({ type: 'TOOL', tool: 'extend', start: c }) },
          { id: 'redraw', label: 'Edit the line (nodes)', icon: Spline, run: () => send({ type: 'TOOL', tool: 'redraw', start: c }) },
        ]}
        onDelete={pick('delete')} />
    );
  }
  return menu ? <MapContextMenu title={menu.title} x={menu.x} y={menu.y} actions={menu.actions} onClose={() => setMenu(null)} /> : null;
}
