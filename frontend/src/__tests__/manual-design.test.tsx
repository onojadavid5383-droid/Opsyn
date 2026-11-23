// ============================================================
// Network GIS Phase 6 — manual design UI: the tools' state machine (every
// tool's clicks → the operation it sends), what a click resolves to, the
// store's runner hand-off, and the palette (keyboard shortcuts, undo/redo
// on the server). Map interaction itself is checked in a browser.
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { useState } from 'react';
import { ShellSlotsContext } from '../layouts/ShellSlots';

vi.mock('../api/design.api', () => ({
  designApi: { operations: vi.fn(), undo: vi.fn(), redo: vi.fn(), operate: vi.fn(), snap: vi.fn() },
}));

import { designApi } from '../api/design.api';
import {
  INITIAL, drawingPath, hint, insertNode, nodeEditing, pathLength, pathOf, pickRank, reduce, snapTargets, wantFor,
  type EditState, type EditTarget,
} from '../features/network-map/design/editMachine';
import { useDesignMapStore } from '../features/network-map/design/designStore';
import { ManualToolbar } from '../features/network-map/design/ManualToolbar';

const api = vi.mocked(designApi);

const FDT: EditTarget = { kind: 'asset', id: 'fdt1', code: 'FDT-0001', assetType: 'FDT', lng: 3.39, lat: 6.63 };
const FAT: EditTarget = { kind: 'asset', id: 'fat1', code: 'FAT-0001', assetType: 'FAT', lng: 3.391, lat: 6.631 };
const LIVE: EditTarget = { ...FDT, id: 'olt', code: 'OLT-1', assetType: 'OLT', live: true };
const CABLE: EditTarget = { kind: 'cable', id: 'c1', code: 'B2B-0001', category: 'BOX_TO_BOX', lng: 3.3905, lat: 6.6305 };
const SPOT: EditTarget = { kind: 'point', lng: 3.392, lat: 6.632 };

function run(state: EditState, ...clicks: EditTarget[]) {
  let s = state;
  let last = reduce(s, { type: 'CANCEL' });
  for (const t of clicks) {
    last = reduce(s, { type: 'CLICK', target: t });
    s = last.state;
  }
  return last;
}
const tool = (t: EditState['tool'], subtype?: string | null) => reduce(INITIAL, { type: 'TOOL', tool: t, subtype }).state;

describe('edit state machine', () => {
  it('keeps splitter variants and cable core counts in drawing operations', () => {
    const splitter = reduce(INITIAL, { type: 'TOOL', tool: 'add', subtype: 'FDT',
      preset: { capacity: 8, attributes: { splitter_ratio: '1:4', dual: true, equipment_variant: '1x4 dual FDT' } } }).state;
    expect(run(splitter, SPOT).op).toMatchObject({ op: 'ADD_ASSET', asset_type: 'FDT', capacity: 8,
      attributes: { splitter_ratio: '1:4', dual: true, equipment_variant: '1x4 dual FDT' } });
    const cable = reduce(INITIAL, { type: 'TOOL', tool: 'cable', subtype: 'BOX_TO_BOX', preset: { fiber_count: 96 } }).state;
    expect(run(cable, FDT, FAT).op).toMatchObject({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', fiber_count: 96 });
    expect(reduce(splitter, { type: 'TOOL', tool: 'add', subtype: 'POLE' }).state.preset).toBeUndefined();
  });
  it('adds a device where clicked, not on top of another', () => {
    expect(run(tool('add', 'FDT'), SPOT).op).toEqual({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.392, lat: 6.632 });
    expect(run(tool('add'), FAT).error).toMatch(/already there/);
  });

  it('moves in two clicks and stays on for the next', () => {
    const s1 = reduce(tool('move'), { type: 'CLICK', target: FAT });
    expect(s1.op).toBeUndefined();
    const s2 = reduce(s1.state, { type: 'CLICK', target: SPOT });
    expect(s2.op).toEqual({ op: 'MOVE_ASSET', id: 'fat1', lng: 3.392, lat: 6.632 });
    expect(reduce(s2.state, { type: 'DONE' }).state).toMatchObject({ tool: 'move', picks: [] });
    expect(run(tool('move'), LIVE).error).toMatch(/device of this design/);
  });

  it('ends a box-to-box cable on its second box at once, connected and named after both', () => {
    expect(run(tool('cable'), FDT, FAT).op).toEqual({
      op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'road', from: { asset_id: 'fdt1' }, to: { asset_id: 'fat1' },
      name: 'FDT-0001 to FAT-0001',
    });
    expect(hint(run(tool('cable'), FDT).state)).toMatch(/click the box it goes to and it ends there/);
    // the first box again is not a second box: it stays a point
    expect(run(tool('cable'), FDT, FDT).op).toBeUndefined();
  });

  it('ends other cables on the device it was finished on (double-click), connected and named after its ends', () => {
    const finish = (st: EditState) => reduce(st, { type: 'FINISH' });
    // a single click on a device only lays a point; finishing there (the double-click) connects it
    const laid = run(tool('cable', 'DISTRIBUTION'), FDT, FAT);
    expect(laid.op).toBeUndefined();
    expect(finish(laid.state).op).toEqual({
      op: 'DRAW_CABLE', cable_category: 'DISTRIBUTION', route: 'road', from: { asset_id: 'fdt1' }, to: { asset_id: 'fat1' },
      name: 'FDT-0001 to FAT-0001',
    });
    const drop = tool('cable', 'DROP');
    expect(drop.route).toBe('straight');
    // a bare spot: the drop ends there, unconnected and unnamed
    expect(finish(run(drop, FAT, SPOT).state).op).toEqual({
      op: 'DRAW_CABLE', cable_category: 'DROP', route: 'straight', from: { asset_id: 'fat1' }, to: { lng: 3.392, lat: 6.632 },
    });
    // a customer it snapped to names it, but a customer is not a device: no asset end
    const HP: EditTarget = { kind: 'point', lng: 3.3925, lat: 6.6325, snappedTo: 'C380' };
    expect(finish(run(drop, FAT, HP).state).op).toMatchObject({ to: { lng: 3.3925, lat: 6.6325 }, name: 'FAT-0001 to C380' });
    expect(finish(run(tool('cable', 'DISTRIBUTION'), FDT, FDT).state).error).toMatch(/two different ends/);
    expect(run(tool('cable'), CABLE).error).toMatch(/not on a cable/);
    const straight = reduce(tool('cable', 'DISTRIBUTION'), { type: 'ROUTE', route: 'straight' }).state;
    expect(finish(run(straight, LIVE, FAT).state).op).toMatchObject({ route: 'straight', from: { asset_id: 'olt' }, name: 'OLT-1 to FAT-0001' });
  });

  it('lays a cable point by point; a pole takes a point but is never an end', () => {
    const POLE: EditTarget = { kind: 'asset', id: 'p1', code: 'NP-01', assetType: 'POLE', lng: 3.3912, lat: 6.6305 };
    const A: EditTarget = { kind: 'point', lng: 3.3905, lat: 6.6302 };
    const laid = run(tool('cable'), FDT, A, POLE);
    expect(laid.op).toBeUndefined();
    expect(laid.state.points).toEqual([[3.3905, 6.6302], [3.3912, 6.6305]]);
    expect(pathOf(laid.state)).toEqual([[3.39, 6.63], [3.3905, 6.6302], [3.3912, 6.6305]]);
    expect(drawingPath(laid.state)).toBe(true);
    expect(hint(laid.state)).toMatch(/2 points.*click the box it goes to/);
    // finished on the pole: the cable ends at the pole's spot, not connected to the pole, not named after it
    const onPole = reduce(laid.state, { type: 'FINISH' }).op;
    expect(onPole).not.toHaveProperty('name');                                       // nor named after the pole
    expect(onPole).toMatchObject({
      op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'road', from: { asset_id: 'fdt1' }, to: { lng: 3.3912, lat: 6.6305 },
      via: [[3.3905, 6.6302]],
    });
    // on to a box: every point placed is kept, the box is the connected end (box-to-box: at once)
    const toBox = run(laid.state, FAT).op;
    expect(toBox).toEqual({
      op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'road', from: { asset_id: 'fdt1' }, to: { asset_id: 'fat1' },
      via: [[3.3905, 6.6302], [3.3912, 6.6305]], name: 'FDT-0001 to FAT-0001',
    });
    // points keep the chosen route (each leg routed); the choice carries to the next cable, drops stay straight
    const poles = reduce(tool('cable'), { type: 'ROUTE', route: 'pole' }).state;
    expect(run(poles, FDT, A, FAT).op).toMatchObject({ route: 'pole', via: [[3.3905, 6.6302]] });
    const next = reduce(poles, { type: 'TOOL', tool: 'cable' }).state;
    expect(next.route).toBe('pole');
    expect(reduce(poles, { type: 'TOOL', tool: 'cable', subtype: 'DROP' }).state.route).toBe('straight');
    expect(reduce(poles, { type: 'TOOL', tool: 'duct' }).state.route).toBe('road');
    // a cable started on a pole starts at its spot, not on the pole
    expect(run(tool('cable'), POLE).state.picks[0]).toEqual({ kind: 'point', lng: 3.3912, lat: 6.6305 });
    expect(reduce(run(tool('cable'), FDT).state, { type: 'FINISH' }).error).toMatch(/Click where the cable goes/);
    // a double-click lands its two clicks on one spot: one point
    expect(run(tool('cable'), FDT, A, A).state.points).toHaveLength(1);
  });

  it('takes the last point back and puts it again; a new point ends the redo list', () => {
    const B: EditTarget = { kind: 'point', lng: 3.391, lat: 6.631 };
    let s = run(tool('cable'), FDT, SPOT, B).state;
    s = reduce(s, { type: 'UNDO_POINT' }).state;
    expect(s.points).toEqual([[3.392, 6.632]]);
    expect(s.redo).toEqual([[3.391, 6.631]]);
    s = reduce(s, { type: 'REDO_POINT' }).state;
    expect(s.points).toEqual([[3.392, 6.632], [3.391, 6.631]]);
    s = reduce(reduce(s, { type: 'UNDO_POINT' }).state, { type: 'CLICK', target: { kind: 'point', lng: 3.3915, lat: 6.6315 } }).state;
    expect(s.redo).toEqual([]);
    // with no point left, undo takes back the start
    s = reduce(reduce(s, { type: 'UNDO_POINT' }).state, { type: 'UNDO_POINT' }).state;
    expect(s.points).toEqual([]);
    s = reduce(s, { type: 'UNDO_POINT' }).state;
    expect(s).toMatchObject({ tool: 'cable', picks: [], points: [] });
    expect(drawingPath(s)).toBe(false);
    // measure and redraw too
    const m = reduce(run(tool('measure'), SPOT, B).state, { type: 'UNDO_POINT' }).state;
    expect(m.points).toEqual([[3.392, 6.632]]);
  });

  it('deletes devices and cables', () => {
    expect(run(tool('delete'), FAT).op).toEqual({ op: 'DELETE_ASSET', id: 'fat1' });
    expect(run(tool('delete'), CABLE).op).toEqual({ op: 'DELETE_CABLE', id: 'c1' });
    expect(run(tool('delete'), SPOT).error).toBeTruthy();
  });

  it('connects a feeder to a design device', () => {
    expect(run(tool('connect'), LIVE, FAT).op).toEqual({ op: 'CONNECT', source_id: 'olt', dest_id: 'fat1', connection_type: 'FEED' });
    expect(run(tool('connect'), FAT, LIVE).error).toMatch(/belong to this design/);
  });

  it('splits, with or without a closure at the cut', () => {
    expect(run(tool('split'), CABLE).op).toEqual({ op: 'SPLIT_CABLE', id: 'c1', lng: 3.3905, lat: 6.6305 });
    expect(run(tool('split', 'CLOSURE'), CABLE).op).toMatchObject({ insert_asset_type: 'CLOSURE' });
    expect(run(tool('split'), FAT).error).toBeTruthy();
  });

  it('extends from a cable to a device or spot', () => {
    expect(run(tool('extend'), CABLE, FAT).op).toEqual({ op: 'EXTEND_CABLE', id: 'c1', to: { asset_id: 'fat1' }, route: 'road' });
    expect(run(tool('extend'), FAT).error).toMatch(/cable to extend/);
  });

  it('redraws a line point by point and finishes with at least two', () => {
    let s = run(tool('redraw'), CABLE, SPOT).state;
    expect(reduce(s, { type: 'FINISH' }).error).toMatch(/at least two/);
    s = reduce(s, { type: 'CLICK', target: { kind: 'point', lng: 3.393, lat: 6.633 } }).state;
    expect(hint(s)).toMatch(/2 nodes/);
    expect(reduce(s, { type: 'FINISH' }).op).toEqual({ op: 'EDIT_CABLE_GEOM', id: 'c1', coordinates: [[3.392, 6.632], [3.393, 6.633]] });
  });

  it('edits a cable line node by node, like Google Earth Pro', () => {
    const line: [number, number][] = [[3.39, 6.63], [3.391, 6.63], [3.392, 6.631]];
    let s = reduce(run(tool('redraw'), CABLE).state, { type: 'SET_POINTS', points: line, record: false }).state;
    expect(nodeEditing(s)).toBe(true);
    expect(hint(s)).toMatch(/3 nodes.*Drag a node.*right-click a node to delete/);
    // a node dragged, one added on the nearest leg by a click, one deleted
    s = reduce(s, { type: 'SET_POINTS', points: [[3.39, 6.63], [3.391, 6.6305], [3.392, 6.631]] }).state;
    s = reduce(s, { type: 'CLICK', target: { kind: 'point', lng: 3.3905, lat: 6.6301 } }).state;
    expect(s.points).toEqual([[3.39, 6.63], [3.3905, 6.6301], [3.391, 6.6305], [3.392, 6.631]]);
    s = reduce(s, { type: 'DELETE_NODE', index: 2 }).state;
    expect(s.points).toEqual([[3.39, 6.63], [3.3905, 6.6301], [3.392, 6.631]]);
    // the ends stay on their boxes
    expect(reduce(s, { type: 'DELETE_NODE', index: 0 }).error).toMatch(/ends stay on their boxes/);
    // undo and redo whole node edits
    s = reduce(s, { type: 'UNDO_POINT' }).state;
    expect(s.points).toHaveLength(4);
    s = reduce(s, { type: 'REDO_POINT' }).state;
    expect(s.points).toHaveLength(3);
    expect(reduce(s, { type: 'FINISH' }).op).toEqual({ op: 'EDIT_CABLE_GEOM', id: 'c1', coordinates: s.points });
    expect(insertNode([[0, 0], [1, 0], [1, 1]], [1.1, 0.5])).toEqual([[0, 0], [1, 0], [1.1, 0.5], [1, 1]]);
  });

  it('measures without sending anything; Esc steps back, then to Select', () => {
    const s = run(tool('measure'), SPOT, { kind: 'point', lng: 3.393, lat: 6.632 });
    expect(s.op).toBeUndefined();
    expect(pathLength(s.state.points)).toBeCloseTo(110.45, 1);          // 0.001° of longitude at 6.6°N
    const back = reduce(s.state, { type: 'CANCEL' }).state;
    expect(back).toMatchObject({ tool: 'measure', points: [] });
    expect(reduce(back, { type: 'CANCEL' }).state.tool).toBe('select');
  });

  it('knows what a click should mean', () => {
    expect(wantFor(tool('split'))).toEqual(['cable']);
    expect(wantFor(run(tool('extend'), CABLE).state)).toEqual(['point']);
    expect(snapTargets(tool('add'))).toEqual(['pole_input', 'road', 'boundary']);
    expect(snapTargets(tool('cable', 'DROP'))).toContain('homepass');
    expect(snapTargets(tool('measure'))).toBeNull();
  });

  it('picks the box, not the pole it stands on, unless the tool wants the pole', () => {
    // An engine design puts every FDT, FAT and closure within a few metres of a pole
    const order = (s: EditState, types: string[]) => [...types].sort((a, b) => pickRank(s, a) - pickRank(s, b));
    const stack = ['POLE', 'SPLITTER', 'FAT'];
    for (const t of ['move', 'delete', 'connect', 'cable'] as const) expect(order(tool(t), stack)[0]).toBe('FAT');
    expect(order(tool('move'), ['POLE', 'FDT'])[0]).toBe('FDT');
    expect(order(tool('move'), ['MANHOLE', 'CLOSURE'])[0]).toBe('CLOSURE');
    expect(order(INITIAL, stack)).toEqual(['FAT', 'POLE', 'SPLITTER']);          // the right-click menu
    expect(order(run(tool('mount'), FAT).state, ['FAT', 'POLE'])[0]).toBe('POLE');  // mount: then the pole
    expect(order(tool('duct'), ['SPLITTER', 'POLE'])[0]).toBe('POLE');
  });
});

describe('design store edit hand-off', () => {
  beforeEach(() => useDesignMapStore.setState({ designId: 'd1', manual: false, edit: INITIAL, note: null, runner: null }));

  it('gives a finished operation to the runner and opens the palette from a menu tool', () => {
    const runner = vi.fn();
    useDesignMapStore.getState().setRunner(runner);
    useDesignMapStore.getState().send({ type: 'TOOL', tool: 'delete' });
    expect(useDesignMapStore.getState().manual).toBe(true);
    useDesignMapStore.getState().send({ type: 'CLICK', target: FAT });
    expect(runner).toHaveBeenCalledWith({ op: 'DELETE_ASSET', id: 'fat1' });
  });

  it('shows a refusal as a note', () => {
    useDesignMapStore.getState().send({ type: 'TOOL', tool: 'split' });
    useDesignMapStore.getState().send({ type: 'CLICK', target: FAT });
    expect(useDesignMapStore.getState().note).toMatchObject({ tone: 'error' });
  });
});

describe('ManualToolbar', () => {
  function wrap(ui: ReactNode) {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
  }
  beforeEach(() => {
    vi.clearAllMocks();
    useDesignMapStore.setState({ designId: 'd1', manual: true, edit: INITIAL, note: null, runner: null });
  });

  it('switches tools from the rail and the keyboard', async () => {
    api.operations.mockResolvedValue({ can_undo: false, can_redo: false, undo_label: null, redo_label: null, applied: 0, operations: [] });
    wrap(<ManualToolbar designId="d1" busy={false} />);
    await userEvent.click(screen.getByRole('button', { name: 'Draw a cable' }));
    expect(screen.getByRole('radio', { name: 'Box to box' })).toHaveAttribute('aria-checked', 'true');
    await userEvent.click(screen.getByRole('radio', { name: 'Drop' }));
    expect(useDesignMapStore.getState().edit).toMatchObject({ tool: 'cable', subtype: 'DROP', route: 'straight' });
    expect(screen.queryByRole('radiogroup', { name: 'Cable' })).not.toBeInTheDocument();
    await userEvent.keyboard('m');
    expect(screen.getByRole('button', { name: 'Move' })).toHaveAttribute('aria-pressed', 'true');
    await userEvent.keyboard('{Escape}');
    expect(screen.getByRole('button', { name: 'Draw a cable' })).toHaveAttribute('aria-expanded', 'false');
    await userEvent.keyboard('{Escape}');
    expect(useDesignMapStore.getState().edit.tool).toBe('select');
  });

  it('keeps device choices in the toolbar dropdown instead of an always-visible card', async () => {
    api.operations.mockResolvedValue({ can_undo: false, can_redo: false, undo_label: null, redo_label: null, applied: 0, operations: [] });
    wrap(<ManualToolbar designId="d1" busy={false} />);
    expect(screen.queryByRole('radiogroup', { name: 'Device' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Add a device' }));
    await userEvent.click(screen.getByRole('radio', { name: 'Pole' }));
    expect(useDesignMapStore.getState().edit).toMatchObject({ tool: 'add', subtype: 'POLE' });
    expect(screen.queryByRole('radiogroup', { name: 'Device' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add a device' })).toHaveAttribute('aria-expanded', 'false');
  });

  it('moves the tools into the sidebar when its mounting point becomes available', async () => {
    api.operations.mockResolvedValue({ can_undo: false, can_redo: false, undo_label: null, redo_label: null, applied: 0, operations: [] });
    function Workspace() {
      const [manualTools, setManualTools] = useState<HTMLDivElement | null>(null);
      return <ShellSlotsContext.Provider value={{ manualTools, designToolbar: null, designTitle: null }}>
        <aside aria-label="Design sidebar"><div ref={setManualTools} /></aside>
        <main><ManualToolbar designId="d1" busy={false} /></main>
      </ShellSlotsContext.Provider>;
    }
    wrap(<Workspace />);
    await waitFor(() => expect(screen.getByLabelText('Design sidebar')).toContainElement(screen.getByRole('navigation', { name: 'Manual design tools' })));
    expect(screen.getByRole('main')).not.toContainElement(screen.getByRole('navigation', { name: 'Manual design tools' }));
    expect(screen.queryByRole('button', { name: 'Add a device' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Draw a cable' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Move' }));
    expect(useDesignMapStore.getState().edit.tool).toBe('move');
  });

  it('shows the draw bar while a cable is laid; undo / redo act on its points, not the saved design', async () => {
    api.operations.mockResolvedValue({ can_undo: true, can_redo: false, undo_label: 'Add FAT-0003', redo_label: null, applied: 1, operations: [] });
    useDesignMapStore.setState({ edit: { ...INITIAL, tool: 'cable', subtype: 'BOX_TO_BOX', picks: [FDT], points: [[3.391, 6.631], [3.392, 6.632]], redo: [] } });
    wrap(<ManualToolbar designId="d1" busy={false} />);
    const bar = within(screen.getByRole('toolbar', { name: 'Drawing' }));
    expect(bar.getByText('2 points', { exact: false })).toBeInTheDocument();
    await userEvent.click(bar.getByRole('button', { name: 'Undo point' }));
    expect(useDesignMapStore.getState().edit.points).toHaveLength(1);
    await userEvent.keyboard('{Control>}y{/Control}');
    expect(useDesignMapStore.getState().edit.points).toHaveLength(2);
    await userEvent.keyboard('{Control>}z{/Control}');
    expect(useDesignMapStore.getState().edit.points).toHaveLength(1);
    expect(api.undo).not.toHaveBeenCalled();
    await userEvent.click(bar.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('toolbar', { name: 'Drawing' })).not.toBeInTheDocument();
  });

  it('undoes and redoes on the server, labelled with what they undo', async () => {
    api.operations.mockResolvedValue({ can_undo: true, can_redo: true, undo_label: 'Add FAT-0003', redo_label: 'Move FAT-0001',
      applied: 3, operations: [] });
    const res = { operation: { seq: 3, op: 'ADD_ASSET', label: 'Undid: Add FAT-0003' }, history: { can_undo: true, can_redo: true,
      undo_label: 'x', redo_label: 'y', applied: 2 }, summary: {}, validation: { errors: 0, warnings: 0, info: 0 },
      delta: { boq: [], issues: { new: [], resolved: [] }, features: [], removed: { assets: ['fat3'], cables: [] } } };
    api.undo.mockResolvedValue(res as never);
    api.redo.mockResolvedValue(res as never);
    wrap(<ManualToolbar designId="d1" busy={false} />);
    const undo = await screen.findByRole('button', { name: 'Undo' });
    await waitFor(() => expect(undo).toBeEnabled());
    expect(undo).toHaveAttribute('title', 'Undo: Add FAT-0003 (Ctrl+Z)');
    await userEvent.click(undo);
    await waitFor(() => expect(api.undo).toHaveBeenCalledWith('d1'));
    await userEvent.keyboard('{Control>}{Shift>}z{/Shift}{/Control}');
    await waitFor(() => expect(api.redo).toHaveBeenCalledWith('d1'));
  });
});
