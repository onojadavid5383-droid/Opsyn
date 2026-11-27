// ============================================================
// OPSYN DESIGN — the manual design tools as one state machine (pure: no
// React, no map; tested in src/__tests__/manual-design.test.tsx).
//
// reduce(state, event) → { state, op?, error? }. When a tool has what it
// needs, it returns the operation to send (POST /designs/{id}/operations)
// and keeps the tool on, ready for the next one.
//
//   select   click opens the usual popup (handled by the map layers)
//   pan      clicks do nothing
//   measure  click points; Finish/Esc clears (no operation)
//   add      click where the device goes                 → ADD_ASSET
//   move     click a device, then where it goes          → MOVE_ASSET
//   delete   click a device or cable                     → DELETE_ASSET / DELETE_CABLE
//   cable    click the start, then lay the line point by point (as in
//            Google Earth): every click adds a point — a spot, a pole, a
//            device. Double-click / Enter / Finish ends it at the last point;
//            when that point is a device (not a pole: a cable passes a pole,
//            it never ends on one) the cable connects to it. Named after its
//            ends, "FAT-01A-001 to FAT-01A-002"             → DRAW_CABLE (+ via, name)
//            A box-to-box cable joins two boxes: a click on the second box
//            ends it there at once (no double-click)
//            Undo / redo point (Ctrl+Z / Ctrl+Y, Backspace) takes the last
//            point back or puts it again, here and in redraw / measure
//   connect  click the feeding device, then the fed one  → CONNECT
//   split    click a cable where to cut                  → SPLIT_CABLE
//   redraw   click a cable, click its new points, Finish → EDIT_CABLE_GEOM
//   duct     click the start structure, then the end     → ADD_DUCT        (chunk 5.2: chamber, handhole, cabinet, pole…)
//   mount    click a box of the design, then its pole    → MOUNT
//   ducts    click a cable, then its ducts in order, Finish → ROUTE_IN_DUCTS
// Containment is recorded by these clicks only: nothing is related because it is drawn in the same place.
// ============================================================

import type { DesignCableEnd, DesignOperationBody, DesignSnapKind, NetAssetType, NetCableCategory } from '@shared';

export type EditTool = 'select' | 'pan' | 'measure' | 'add' | 'move' | 'delete' | 'cable' | 'connect' | 'split' | 'redraw'
  | 'duct' | 'mount' | 'ducts' | 'reconnect';
/** How a cable runs: along the roads, hung pole to pole (the auto design's aerial hop), or the user's own path */
export type RouteMode = 'road' | 'pole' | 'straight';

export type EditTarget =
  | { kind: 'asset'; id: string; code: string; assetType: string; lng: number; lat: number; live?: boolean }
  | { kind: 'cable'; id: string; code: string; category: string; lng: number; lat: number; expectedAssetId?: string | null }
  | { kind: 'duct'; id: string; code: string; lng: number; lat: number; live?: boolean }
  | { kind: 'point'; lng: number; lat: number; snappedTo?: string };

export interface EditState {
  preset?: { capacity?: number; fiber_count?: number; attributes?: Record<string, unknown> };
  tool:    EditTool;
  /** add: the asset type; cable: the cable category; split: a device to place at the cut (or null) */
  subtype: string | null;
  route:   RouteMode;
  /** the user's last choice of how cables run: kept from one cable to the next */
  choice?: RouteMode;
  picks:   EditTarget[];
  points:  [number, number][];
  /** points taken back with Undo point, newest last: Redo point puts them again */
  redo:    [number, number][];
  /** cable: the device (or customer) each point was laid on, by its spot — the end it connects to and names */
  pins?:   Record<string, EditTarget>;
  /** redraw (node editing): the cable's line as it was before each node edit, newest last, and the edits undone */
  past?:   [number, number][][];
  future?: [number, number][][];
}

export type EditEvent =
  | { type: 'TOOL'; tool: EditTool; subtype?: string | null; start?: EditTarget; preset?: EditState['preset'] }
  | { type: 'CLICK'; target: EditTarget }
  | { type: 'FINISH' }
  | { type: 'CANCEL' }
  | { type: 'ROUTE'; route: RouteMode }
  /** redraw: the cable's current line loaded as nodes (record: false), or a node moved, added or deleted */
  | { type: 'SET_POINTS'; points: [number, number][]; record?: boolean }
  | { type: 'DELETE_NODE'; index: number }
  | { type: 'UNDO_POINT' }
  | { type: 'REDO_POINT' }
  | { type: 'DONE' };

export interface Step { state: EditState; op?: DesignOperationBody; error?: string }

export const INITIAL: EditState = { tool: 'select', subtype: null, route: 'road', picks: [], points: [], redo: [] };

export const ADDABLE: { type: NetAssetType; label: string }[] = [
  { type: 'FDT', label: 'FDT' }, { type: 'FAT', label: 'FAT' }, { type: 'CLOSURE', label: 'Closure' },
  { type: 'POLE', label: 'Pole' }, { type: 'HANDHOLE', label: 'Handhole' }, { type: 'MANHOLE', label: 'Manhole' },
];
export const DRAWABLE: { category: NetCableCategory; label: string }[] = [
  { category: 'BOX_TO_BOX', label: 'Box to box' }, { category: 'DROP', label: 'Drop' },
  { category: 'DISTRIBUTION', label: 'Distribution' }, { category: 'CLOSURE_FDT', label: 'Closure to FDT' },
  { category: 'FEEDER', label: 'Feeder' },
];

/** chunk 5.2 (network/containment.py): what a duct runs between, and what can be mounted on a pole */
export const DUCT_ENDS: readonly string[] = ['MANHOLE', 'HANDHOLE', 'CABINET', 'FDT', 'SITE', 'POP', 'ROOM', 'POLE'];
export const MOUNTABLE: readonly string[] = ['FAT', 'FDT', 'CLOSURE', 'ENCLOSURE', 'CABINET'];

/** Tools that act on the map's clicks (the layers' own popup stays out of their way) */
export const EDITING = (t: EditTool) => t !== 'select' && t !== 'pan';

export function cableEnd(t: EditTarget): DesignCableEnd {
  return t.kind === 'asset' ? { asset_id: t.id } : { lng: t.lng, lat: t.lat };
}

/** Trunk cables: their cores are asked for as the type is picked (CorePrompt) and shared out as the auto run does */
export const TRUNK_CABLES: readonly string[] = ['FEEDER', 'PICKUP', 'CLOSURE_FDT', 'DISTRIBUTION', 'INTERNAL'];

/** Structures a cable passes along (a bend on them), never ends on: clicking one adds a point */
export const PASS_THROUGH: readonly string[] = ['POLE', 'HANDHOLE', 'MANHOLE'];

/** A cable starting on a pole starts at the pole's spot, not connected to it */
function cableStart(t: EditTarget): EditTarget {
  return t.kind === 'asset' && PASS_THROUGH.includes(t.assetType) ? { kind: 'point', lng: t.lng, lat: t.lat } : t;
}

const clear = (s: EditState): EditState => ({ ...s, picks: [], points: [], redo: [], pins: {} });

const spot = (p: [number, number]) => `${p[0].toFixed(9)},${p[1].toFixed(9)}`;

/** What a cable end is called in its name: a device's code, a customer's; a bare spot has none */
function endLabel(t: EditTarget | undefined): string | null {
  if (!t) return null;
  if (t.kind === 'asset') return t.code;
  if (t.kind === 'point' && t.snappedTo && !t.snappedTo.startsWith('beside ')) return t.snappedTo;
  return null;
}

/** A device a cable can end on: not a pole, handhole or manhole (it passes those) */
const endsOn = (t: EditTarget) => t.kind === 'asset' && !PASS_THROUGH.includes(t.assetType);

/** The line being laid point by point: a cable from its start, a redraw, a measurement */
export function pathOf(s: EditState): [number, number][] {
  const first = s.picks[0];
  if (s.tool === 'cable') return first ? [[first.lng, first.lat], ...s.points] : [];
  if (s.tool === 'redraw' || s.tool === 'measure') return s.points;
  return [];
}

/** A line is being laid: undo / redo then act on its points, Enter / double-click finish it */
export function drawingPath(s: EditState): boolean {
  if (s.tool === 'cable' || s.tool === 'redraw') return s.picks.length > 0;
  return s.tool === 'measure' && (s.points.length > 0 || s.redo.length > 0);
}

/** The redraw tool is editing a cable's nodes (its line is loaded) */
export function nodeEditing(s: EditState): boolean {
  return s.tool === 'redraw' && s.picks[0]?.kind === 'cable' && s.points.length >= 2;
}

/** The line with p added as a node on its nearest leg (never before the start or after the end) */
export function insertNode(points: [number, number][], p: [number, number]): [number, number][] {
  const k = Math.cos((p[1] * Math.PI) / 180);       // metres east-west shrink with latitude
  let best = 0;
  let bestD = Infinity;
  for (let i = 0; i < points.length - 1; i++) {
    const [ax, ay] = [points[i][0] * k, points[i][1]];
    const [bx, by] = [points[i + 1][0] * k, points[i + 1][1]];
    const [px, py] = [p[0] * k, p[1]];
    const len = (bx - ax) ** 2 + (by - ay) ** 2;
    const t = len ? Math.max(0, Math.min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / len)) : 0;
    const dist = (ax + t * (bx - ax) - px) ** 2 + (ay + t * (by - ay) - py) ** 2;
    if (dist < bestD) { bestD = dist; best = i; }
  }
  return [...points.slice(0, best + 1), p, ...points.slice(best + 1)];
}

/** A new point (not the same spot twice: a double-click lands two clicks there); it ends the redo list */
function addPoint(s: EditState, p: [number, number]): Step {
  const last = s.points[s.points.length - 1];
  if (last && Math.abs(last[0] - p[0]) < 1e-9 && Math.abs(last[1] - p[1]) < 1e-9) return { state: s };
  return { state: { ...s, points: [...s.points, p], redo: [] } };
}

/** The cable runs as chosen: along the roads or pole to pole (through the points laid on the way, each leg
 *  routed), or as the user's own path (straight legs through the points, hand-drawn) */
function drawCable(s: EditState, from: EditTarget, to: DesignCableEnd, via: [number, number][], name: string | null): DesignOperationBody {
  return {
    op: 'DRAW_CABLE', cable_category: s.subtype ?? 'BOX_TO_BOX', route: s.route, from: cableEnd(from), to,
    ...(via.length ? { via } : {}), ...(name ? { name } : {}), ...s.preset,
  };
}

export function reduce(s: EditState, e: EditEvent): Step {
  switch (e.type) {
    case 'TOOL': {
      const subtype = e.subtype ?? (e.tool === 'cable' ? 'BOX_TO_BOX' : e.tool === 'add' ? 'FAT' : null);
      const chosen = s.choice ?? 'road';
      const route: RouteMode = e.tool === 'cable' && subtype === 'DROP' ? 'straight'
        : e.tool === 'cable' ? chosen : chosen === 'pole' ? 'road' : chosen;
      const start = e.start && e.tool === 'cable' ? cableStart(e.start) : e.start;
      return { state: { tool: e.tool, subtype, route, choice: s.choice, picks: start ? [start] : [], points: [], redo: [], pins: {}, ...(e.preset ? { preset: e.preset } : {}) } };
    }
    case 'ROUTE':
      return { state: { ...s, route: e.route, choice: e.route } };
    case 'SET_POINTS':
      if (e.record === false) return { state: { ...s, points: e.points, redo: [], past: [], future: [] } };
      return { state: { ...s, points: e.points, redo: [], past: [...(s.past ?? []), s.points], future: [] } };
    case 'DELETE_NODE': {
      // the two ends stay on their boxes; a line keeps at least its two ends
      if (!nodeEditing(s) || e.index <= 0 || e.index >= s.points.length - 1) {
        return { state: s, error: 'The ends stay on their boxes: delete a node between them' };
      }
      return reduce(s, { type: 'SET_POINTS', points: s.points.filter((_, i) => i !== e.index) });
    }
    case 'DONE':
      return { state: s.tool === 'reconnect' ? { ...clear(s), tool: 'select', subtype: null } : clear(s) };
    case 'UNDO_POINT': {
      if (nodeEditing(s)) {
        const before = s.past?.[s.past.length - 1];
        if (!before) return { state: s };
        return { state: { ...s, points: before, past: s.past!.slice(0, -1), future: [...(s.future ?? []), s.points] } };
      }
      if (s.points.length) {
        const last = s.points[s.points.length - 1];
        return { state: { ...s, points: s.points.slice(0, -1), redo: [...s.redo, last] } };
      }
      // nothing laid yet: take back the start itself
      if ((s.tool === 'cable' || s.tool === 'redraw') && s.picks.length) return { state: clear(s) };
      return { state: s };
    }
    case 'REDO_POINT': {
      if (nodeEditing(s)) {
        const after = s.future?.[s.future.length - 1];
        if (!after) return { state: s };
        return { state: { ...s, points: after, future: s.future!.slice(0, -1), past: [...(s.past ?? []), s.points] } };
      }
      if (!s.redo.length || !drawingPath(s)) return { state: s };
      const back = s.redo[s.redo.length - 1];
      return { state: { ...s, points: [...s.points, back], redo: s.redo.slice(0, -1) } };
    }
    case 'CANCEL':
      if (s.tool === 'reconnect') return { state: { ...clear(s), tool: 'select', subtype: null } };
      return { state: s.picks.length || s.points.length ? clear(s) : INITIAL };
    case 'FINISH':
      if (s.tool === 'cable' && s.picks[0]) {
        const first = s.picks[0];
        const [last] = s.points.slice(-1);
        if (!last) return { state: s, error: 'Click where the cable goes first, then double-click the device it ends on' };
        // the last point laid on a device: the cable ends there, connected
        const pin = s.pins?.[spot(last)];
        const device = pin && endsOn(pin) ? pin : undefined;
        if (device && first.kind === 'asset' && first.id === (device.kind === 'asset' ? device.id : '') && s.points.length === 1) {
          return { state: s, error: 'The cable needs two different ends' };
        }
        const a = endLabel(first);
        const b = endLabel(pin);
        return { state: s, op: drawCable(s, first, device ? cableEnd(device) : { lng: last[0], lat: last[1] }, s.points.slice(0, -1),
          a && b ? `${a} to ${b}` : null) };
      }
      if (s.tool === 'redraw' && s.picks[0]?.kind === 'cable') {
        if (s.points.length < 2) return { state: s, error: 'Place at least two points for the new line' };
        return { state: s, op: { op: 'EDIT_CABLE_GEOM', id: s.picks[0].id, coordinates: s.points } };
      }
      if (s.tool === 'ducts' && s.picks[0]?.kind === 'cable') {
        return { state: s, op: { op: 'ROUTE_IN_DUCTS', cable_id: s.picks[0].id,
          ducts: s.picks.slice(1).map(d => ({ duct_id: d.kind === 'duct' ? d.id : '' })) } };
      }
      return { state: clear(s) };
    case 'CLICK':
      return click(s, e.target);
  }
}

function click(s: EditState, t: EditTarget): Step {
  const [first] = s.picks;
  switch (s.tool) {
    case 'select':
    case 'pan':
      return { state: s };
    case 'measure':
      return addPoint(s, [t.lng, t.lat]);
    case 'add':
      if (t.kind === 'asset' && !t.live) return { state: s, error: `${t.code} is already there; pick an empty spot` };
      return { state: s, op: { op: 'ADD_ASSET', asset_type: s.subtype ?? 'FAT', lng: t.lng, lat: t.lat, ...s.preset } };
    case 'move':
      if (!first) {
        if (t.kind !== 'asset' || t.live) return { state: s, error: 'Click a device of this design to move' };
        return { state: { ...s, picks: [t] } };
      }
      return { state: s, op: { op: 'MOVE_ASSET', id: first.kind === 'asset' ? first.id : '', lng: t.lng, lat: t.lat } };
    case 'delete':
      if (t.kind === 'asset' && !t.live) return { state: s, op: { op: 'DELETE_ASSET', id: t.id } };
      if (t.kind === 'cable') return { state: s, op: { op: 'DELETE_CABLE', id: t.id } };
      return { state: s, error: 'Click a device or cable of this design to delete' };
    case 'cable':
      if (t.kind === 'cable') return { state: s, error: 'Start and end on a device or an empty spot, not on a cable' };
      if (!first) return { state: { ...s, picks: [cableStart(t)], points: [], redo: [], pins: {} } };
      // A box-to-box cable joins two boxes: clicking the second one ends it there at once, connected
      if (s.subtype === 'BOX_TO_BOX' && endsOn(t) && !(first.kind === 'asset' && t.kind === 'asset' && first.id === t.id)) {
        const a = endLabel(first);
        return { state: s, op: drawCable(s, first, cableEnd(t), s.points, a ? `${a} to ${endLabel(t)}` : null) };
      }
      // every click lays a point; one on a device (or a customer) is remembered: finishing there connects / names it
      {
        const step = addPoint(s, [t.lng, t.lat]);
        // a pole is only a point on the way: it is not remembered, so it never ends, connects or names the cable
        if (step.state === s || !(endsOn(t) || (t.kind === 'point' && endLabel(t)))) return step;
        return { state: { ...step.state, pins: { ...s.pins, [spot([t.lng, t.lat])]: t } } };
      }
    case 'connect':
      if (t.kind !== 'asset') return { state: s, error: 'Click a device' };
      if (!first) return { state: { ...s, picks: [t] } };
      if (first.kind === 'asset' && first.id === t.id) return { state: s, error: 'Pick a different device to feed' };
      if (t.live) return { state: s, error: 'The fed device must belong to this design' };
      return { state: s, op: { op: 'CONNECT', source_id: first.kind === 'asset' ? first.id : '', dest_id: t.id, connection_type: 'FEED' } };
    case 'reconnect':
      if (first?.kind !== 'cable' || (s.subtype !== 'start' && s.subtype !== 'end')) return { state: s };
      if (t.kind !== 'asset' || t.live || !BOX_CABLE_END_TYPES.includes(t.assetType)) {
        return { state: s, error: 'Click a box in this design.' };
      }
      return { state: s, op: { op: 'SET_CABLE_END', id: first.id, end: s.subtype,
        asset_id: t.id, expected_asset_id: first.expectedAssetId } };
    case 'split':
      if (t.kind !== 'cable') return { state: s, error: 'Click a cable where it should be cut' };
      return { state: s, op: { op: 'SPLIT_CABLE', id: t.id, lng: t.lng, lat: t.lat, ...(s.subtype ? { insert_asset_type: s.subtype } : {}) } };
    case 'redraw':
      if (!first) {
        if (t.kind !== 'cable') return { state: s, error: 'Click the cable to redraw' };
        return { state: { ...s, picks: [t], points: [], redo: [], past: [], future: [] } };
      }
      if (s.points.length >= 2) return reduce(s, { type: 'SET_POINTS', points: insertNode(s.points, [t.lng, t.lat]) });
      return addPoint(s, [t.lng, t.lat]);
    case 'duct':
      if (t.kind !== 'asset' || !DUCT_ENDS.includes(t.assetType)) {
        return { state: s, error: 'A duct runs between chambers, handholes, cabinets, buildings or poles: click one' };
      }
      if (!first) return { state: { ...s, picks: [t] } };
      if (first.kind === 'asset' && first.id === t.id) return { state: s, error: 'A duct runs between two different structures' };
      return { state: s, op: { op: 'ADD_DUCT', from: { asset_id: first.kind === 'asset' ? first.id : '' }, to: { asset_id: t.id }, route: s.route } };
    case 'mount':
      if (t.kind !== 'asset') return { state: s, error: 'Click a box, then the pole it is fixed to' };
      if (!first) {
        if (t.live || !MOUNTABLE.includes(t.assetType)) return { state: s, error: 'Click a FAT, FDT, closure or cabinet of this design' };
        return { state: { ...s, picks: [t] } };
      }
      if (t.assetType !== 'POLE') return { state: s, error: 'Now click the pole it is fixed to' };
      return { state: s, op: { op: 'MOUNT', asset_id: first.kind === 'asset' ? first.id : '', host_id: t.id } };
    case 'ducts':
      if (!first) {
        if (t.kind !== 'cable') return { state: s, error: 'Click the cable that runs through the ducts' };
        return { state: { ...s, picks: [t] } };
      }
      if (t.kind !== 'duct') return { state: s, error: 'Click the next duct the cable runs through' };
      if (s.picks.some(p => p.kind === 'duct' && p.id === t.id)) return { state: s, error: `${t.code} is already in the list` };
      return { state: { ...s, picks: [...s.picks, t] } };
  }
}

const CABLE_NAME: Record<string, string> = Object.fromEntries(DRAWABLE.map(d => [d.category, d.label.toLowerCase()]));

/** What to do next, in words */
export function hint(s: EditState): string {
  const [first] = s.picks;
  switch (s.tool) {
    case 'select': return 'Click a device or cable to see it.';
    case 'pan': return 'Drag to move around; clicks change nothing.';
    case 'measure': return s.points.length ? 'Click the next point; Esc clears.' : 'Click where to measure from.';
    case 'add': return `Click where the ${ADDABLE.find(a => a.type === s.subtype)?.label ?? s.subtype} goes; it snaps beside the nearest road or onto a pole.`;
    case 'move': return first ? `Click where ${first.kind === 'asset' ? first.code : ''} goes; its cables follow.` : 'Click the device to move.';
    case 'delete': return 'Click a device or cable to delete it. Undo brings it back.';
    case 'cable': {
      const name = CABLE_NAME[s.subtype ?? ''] ?? 'cable';
      if (!first) return `Click where the ${name} cable starts: a device or a spot.`;
      const how = s.route === 'road' ? ' It follows the roads, through any points you click.'
        : s.route === 'pole' ? ' It hops pole to pole, through any points you click.' : ' It runs exactly as you click it.';
      if (s.subtype === 'BOX_TO_BOX') {
        return `${s.points.length ? `${s.points.length} ${s.points.length === 1 ? 'point' : 'points'}. ` : ''}Click spots or poles on the way; click the box it goes to and it ends there, connected.${how}`;
      }
      return s.points.length
        ? `${s.points.length} ${s.points.length === 1 ? 'point' : 'points'}. Click to add a point; double-click the device the ${name} cable ends on to connect it (or Enter to end at the last point).`
        : `Click the next point (a spot, a pole, a device). Double-click the device it ends on to connect.${how}`;
    }
    case 'connect': return first ? `Click the device ${first.kind === 'asset' ? first.code : ''} feeds.` : 'Click the device that feeds.';
    case 'reconnect': return `Click the box to connect to the ${s.subtype} of ${first?.kind === 'cable' ? first.code : 'the cable'}. Esc cancels.`;
    case 'split': return s.subtype ? `Click a cable to cut it and place a ${s.subtype.toLowerCase()} there.` : 'Click a cable where to cut it.';
    case 'redraw':
      return !first ? 'Click the cable to edit.'
        : s.points.length < 2 ? 'Loading the line…'
        : `${s.points.length} nodes. Drag a node to move it; drag or click ◦ between nodes (or click the map) to add one; `
          + 'right-click a node to delete it. The ends stay on their boxes. Enter saves, Esc cancels.';
    case 'duct':
      return first ? 'Click the structure where the duct ends.' : 'Click the chamber, handhole, cabinet or pole where the duct starts.';
    case 'mount':
      return first ? `Click the pole ${first.kind === 'asset' ? first.code : ''} is fixed to.` : 'Click the box to mount on a pole.';
    case 'ducts': {
      if (!first) return 'Click the cable that runs through ducts.';
      const ducts = s.picks.slice(1).map(p => (p.kind === 'duct' ? p.code : '')).filter(Boolean);
      return ducts.length
        ? `${ducts.join(' → ')}. Click the next duct, or Finish to save (Finish with none takes it out of ducts).`
        : 'Click the ducts it runs through, in order, then Finish. Finish now takes it out of ducts.';
    }
  }
}

/** Metres along a path (spherical; for the measure tool) */
export function pathLength(points: [number, number][]): number {
  let m = 0;
  for (let i = 1; i < points.length; i++) {
    const [x1, y1] = points[i - 1];
    const [x2, y2] = points[i];
    const r = Math.PI / 180;
    const a = Math.sin(((y2 - y1) * r) / 2) ** 2 + Math.cos(y1 * r) * Math.cos(y2 * r) * Math.sin(((x2 - x1) * r) / 2) ** 2;
    m += 2 * 6_371_000 * Math.asin(Math.sqrt(a));
  }
  return m;
}

export const SHORTCUTS: Record<string, EditTool> = {
  v: 'select', h: 'pan', r: 'measure', a: 'add', m: 'move', d: 'delete', c: 'cable', k: 'connect', x: 'split', g: 'redraw',
};

// ── What a click means (EditLayer) ───────────────────────────

export type Want = 'asset' | 'cable' | 'duct' | 'point';

/** What a click should resolve to for the current tool and step */
export function wantFor(s: EditState): Want[] {
  const first = s.picks[0];
  switch (s.tool) {
    case 'delete': return ['asset', 'cable'];
    case 'split': return ['cable'];
    case 'redraw': return first ? ['point'] : ['cable'];
    case 'move': return first ? ['point'] : ['asset'];
    case 'connect': case 'reconnect': return ['asset'];
    case 'duct': case 'mount': return ['asset'];
    case 'ducts': return first ? ['duct'] : ['cable'];
    case 'measure': return ['point'];
    default: return ['asset', 'point'];
  }
}

/** Structures a box is fixed to or sits beside: an engine design puts every box within a few metres of one */
const STRUCTURES: readonly string[] = ['POLE', 'HANDHOLE', 'MANHOLE'];
export const BOX_CABLE_END_TYPES: readonly string[] = ['FDT', 'FAT', 'CABINET', 'CLOSURE', 'ENCLOSURE'];

/**
 * Which of the design's devices under the pointer a click means (lowest first).
 * Boxes win over the pole they stand on — otherwise Move, Delete, Connect and
 * cable ends grab the pole and the box never moves — except where the tool
 * asks for the pole (mount's second click). Splitters always come last: they
 * ride on their box.
 */
export function pickRank(s: EditState, assetType: string): number {
  if (assetType === 'SPLITTER') return 3;
  if (s.tool === 'mount' && s.picks.length > 0) return assetType === 'POLE' ? 0 : 1;
  if (s.tool === 'duct') return DUCT_ENDS.includes(assetType) ? 0 : 1;
  if (MOUNTABLE.includes(assetType)) return 0;
  return STRUCTURES.includes(assetType) ? 2 : 1;
}

/** Server snap targets for a point click */
export function snapTargets(s: EditState): DesignSnapKind[] | null {
  switch (s.tool) {
    case 'add': case 'move': return ['pole_input', 'road', 'boundary'];
    case 'cable':
      return s.subtype === 'DROP' ? ['asset', 'homepass', 'pole_input', 'road']
        : ['asset', 'live_asset', 'pickup', 'pole_input', 'vertex', 'road'];
    default: return null;                 // measure, redraw: the click itself
  }
}
