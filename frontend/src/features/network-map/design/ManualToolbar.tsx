// ============================================================
// OPSYN DESIGN — manual design tools (Phase 6): a vertical tool rail on
// the map's left edge, what-to-do-next card, undo / redo (on the server,
// so they survive a reload) and the keyboard: V select, H pan, R measure,
// A add, M move, D delete, C cable, K connect, X split, E extend,
// G redraw; Ctrl+Z undo, Ctrl+Shift+Z / Ctrl+Y redo; Enter finishes a
// redraw, Esc steps back (then back to Select), Delete / Backspace picks
// the Delete tool.
// While a line is being laid (cable, redraw, measure) the draw bar is out
// over the map — undo / redo point, its length, Finish, Cancel — and the
// keys act on the line: Ctrl+Z / Backspace take the last point back,
// Ctrl+Y / Ctrl+Shift+Z put it again, Enter (or a double-click) finishes.
// ============================================================

import { useCallback, useEffect } from 'react';
import { createPortal } from 'react-dom';
import {
  Cable, Check, Cylinder, GitFork, Hand, MousePointer2, Move, PencilLine, Plus, Radius, Redo2, Route, Scissors, Trash2, Undo2,
  UtilityPole, Waypoints, X,
  type LucideIcon,
} from 'lucide-react';
import { formatKm } from './designFormat';
import { ADDABLE, DRAWABLE, SHORTCUTS, drawingPath, hint, nodeEditing, pathLength, pathOf, type EditTool } from './editMachine';
import { useDesignMapStore } from './designStore';
import { CorePrompt } from './CorePrompt';
import { CascadeSetting } from './CascadeSetting';
import { RouteChoice } from './RouteChoice';
import { useOperationLog, useUndoRedo } from './designQueries';
import d from './Design.module.css';
import { ToolDropdown } from '../ToolDropdown';
import { markerDataUrl } from '../markerImages';
import { CABLE_STYLE } from '../symbology';
import { useShellSlots } from '../../../layouts/ShellSlots';

const TOOLS: { tool: EditTool; label: string; icon: LucideIcon; key: string }[] = [
  { tool: 'select', label: 'Select', icon: MousePointer2, key: 'V' },
  { tool: 'pan', label: 'Pan', icon: Hand, key: 'H' },
  { tool: 'measure', label: 'Measure', icon: Radius, key: 'R' },
  { tool: 'add', label: 'Add a device', icon: Plus, key: 'A' },
  { tool: 'move', label: 'Move', icon: Move, key: 'M' },
  { tool: 'delete', label: 'Delete', icon: Trash2, key: 'D' },
  { tool: 'cable', label: 'Draw a cable', icon: Cable, key: 'C' },
  { tool: 'connect', label: 'Connect (feeds)', icon: GitFork, key: 'K' },
  { tool: 'split', label: 'Split a cable', icon: Scissors, key: 'X' },
  { tool: 'extend', label: 'Extend a cable', icon: Waypoints, key: 'E' },
  { tool: 'redraw', label: 'Edit a cable line', icon: PencilLine, key: 'G' },
  { tool: 'duct', label: 'Draw a duct', icon: Cylinder, key: '' },
  { tool: 'mount', label: 'Mount on a pole', icon: UtilityPole, key: '' },
  { tool: 'ducts', label: 'Run a cable through ducts', icon: Route, key: '' },
];

function typing(t: EventTarget | null) {
  return t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement
    || (t instanceof HTMLElement && t.isContentEditable);
}

export function ManualToolbar({ designId, busy, canGenerate = true }: { designId: string; busy: boolean; canGenerate?: boolean }) {
  const { edit, send, note, setNote, change, setDrawer, askCores, pickCable, answerCores } = useDesignMapStore();
  const log = useOperationLog(designId);
  const { undo, redo } = useUndoRedo(designId);
  const canUndo = !!log.data?.can_undo && !undo.isPending && !redo.isPending && !busy;
  const canRedo = !!log.data?.can_redo && !undo.isPending && !redo.isPending && !busy;
  // Say what was undone / redone: the map change alone can be easy to miss
  const { mutate: undoMutate } = undo;
  const { mutate: redoMutate } = redo;
  const doUndo = useCallback(() => undoMutate(undefined, {
    onSuccess: res => setNote({ tone: 'ok', text: res.operation.label }),
  }), [undoMutate, setNote]);
  const doRedo = useCallback(() => redoMutate(undefined, {
    onSuccess: res => setNote({ tone: 'ok', text: res.operation.label }),
  }), [redoMutate, setNote]);

  const drawing = drawingPath(edit);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (typing(e.target)) return;
      const k = e.key.toLowerCase();
      // A line being laid: undo / redo act on its points, not on the saved design
      if (drawing) {
        const ctrl = e.ctrlKey || e.metaKey;
        if ((ctrl && k === 'z' && !e.shiftKey) || (!ctrl && (k === 'backspace' || k === 'delete'))) {
          e.preventDefault(); send({ type: 'UNDO_POINT' }); return;
        }
        if (ctrl && (k === 'y' || (k === 'z' && e.shiftKey))) { e.preventDefault(); send({ type: 'REDO_POINT' }); return; }
      }
      if ((e.ctrlKey || e.metaKey) && k === 'z') {
        e.preventDefault();
        if (e.shiftKey) { if (canRedo) doRedo(); } else if (canUndo) doUndo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); if (canRedo) doRedo(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (k === 'escape') { send({ type: 'CANCEL' }); return; }
      if (k === 'enter') { send({ type: 'FINISH' }); return; }
      if (k === 'delete' || k === 'backspace') { send({ type: 'TOOL', tool: 'delete' }); return; }
      const tool = SHORTCUTS[k];
      if (tool) send({ type: 'TOOL', tool });
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [send, canUndo, canRedo, doUndo, doRedo, drawing]);

  const mutError = (undo.error ?? redo.error) as { detail?: string; message?: string } | null;
  const measured = (edit.tool === 'measure' || nodeEditing(edit)) && edit.points.length >= 2 ? pathLength(edit.points) : null;
  const { manualTools: slot } = useShellSlots();
  const options = (
      <section className={d.toolOptions} aria-label="Tool" aria-live="polite">
        <p className={d.toolTitle}>{TOOLS.find(t => t.tool === edit.tool)?.label}</p>

        {edit.tool === 'add' && (
          <div className={d.chips} role="radiogroup" aria-label="Device">
            {ADDABLE.map(a => (
              <button key={a.type} type="button" role="radio" aria-checked={edit.subtype === a.type} className={d.chip}
                onClick={() => send({ type: 'TOOL', tool: 'add', subtype: a.type })}><img src={markerDataUrl(a.type)} alt="" width={24} height={24} />{a.label}</button>
            ))}
          </div>
        )}
        {edit.tool === 'cable' && (
          <div className={d.chips} role="radiogroup" aria-label="Cable">
            {DRAWABLE.map(c => (
              <button key={c.category} type="button" role="radio" aria-checked={edit.subtype === c.category} className={d.chip}
                onClick={() => pickCable(c.category, Number(edit.preset?.fiber_count ?? 12))}>
                <svg width={24} height={24} viewBox="0 0 24 24" aria-hidden><path d="M2 19 10 5 22 5" fill="none" stroke={CABLE_STYLE[c.category].color} strokeWidth={3} /></svg>
                {c.label}</button>
            ))}
          </div>
        )}
        {edit.tool === 'split' && (
          <div className={d.chips} role="radiogroup" aria-label="At the cut">
            <button type="button" role="radio" aria-checked={!edit.subtype} className={d.chip}
              onClick={() => send({ type: 'TOOL', tool: 'split', subtype: null })}>Just cut</button>
            <button type="button" role="radio" aria-checked={edit.subtype === 'CLOSURE'} className={d.chip}
              onClick={() => send({ type: 'TOOL', tool: 'split', subtype: 'CLOSURE' })}>Place a closure</button>
          </div>
        )}
        {((edit.tool === 'cable' && edit.subtype !== 'DROP') || edit.tool === 'extend' || edit.tool === 'duct') && (
          <RouteChoice designId={designId} route={edit.route} poles={edit.tool !== 'duct'} send={send} />
        )}

        <p className={d.toolHint}>{hint(edit)}</p>
        {(edit.tool === 'add' || edit.tool === 'cable' || edit.tool === 'connect' || edit.tool === 'extend') && (
          <CascadeSetting designId={designId} />
        )}
        {measured !== null && <p className={d.toolMeasure}>{formatKm(measured / 1000)} over {edit.points.length} points</p>}
        {edit.tool === 'ducts' && edit.picks.length > 0 && (
          <div className={d.choiceBtns}>
            <button type="button" className={d.miniBtn} data-strong onClick={() => send({ type: 'FINISH' })}>Finish</button>
            <button type="button" className={d.miniBtn} onClick={() => send({ type: 'CANCEL' })}>Cancel</button>
          </div>
        )}
      </section>
  );
  // What the last edit did (busy, done, failed, cables recalculated): always visible, never inside a closed tool menu
  const hasFeedback = busy || !!note || !!mutError || !!change && (change.rerouted.length > 0 || change.delta.issues.new.length > 0);
  const feedback = hasFeedback ? (
      <section className={d.toolOptions} aria-label="Last change" aria-live="polite">
        {busy && <p className={d.toolHint} role="status">Working…</p>}
        {note && <p className={note.tone === 'error' ? d.err : d.toolOk} role={note.tone === 'error' ? 'alert' : 'status'}>{note.text}</p>}
        {mutError && <p className={d.err} role="alert">{mutError.detail ?? mutError.message}</p>}
        {change && change.rerouted.length > 0 && (
          <div className={d.rerouted}>
            <p>Recalculated {change.rerouted.length} {change.rerouted.length === 1 ? 'cable' : 'cables'}:</p>
            <ul>
              {change.rerouted.slice(0, 5).map(c => (
                <li key={c.id}>
                  <span>{c.code}</span>
                  <span className={d.num}>{Math.round(c.before_m)} → {Math.round(c.after_m)} m</span>
                  {c.note && <em>{c.note}</em>}
                </li>
              ))}
              {change.rerouted.length > 5 && <li>…and {change.rerouted.length - 5} more</li>}
            </ul>
          </div>
        )}
        {canGenerate && change && change.delta.issues.new.length > 0 && (
          // Local recalculation never re-assigns customers or re-places boxes (D7): that is a full engine run
          <p className={d.toolHint}>
            Customers to re-assign or boxes to re-place?{' '}
            <button type="button" className={d.linkish} onClick={() => setDrawer('auto')}>Regenerate with the engine</button>
            {' '}(a new version; this one is kept).
          </p>
        )}
      </section>
  ) : null;
  const palette = (
      <nav className={`${d.palette} ${slot ? d.paletteDocked : ''}`} aria-label="Manual design tools">
        {TOOLS.filter(t => !slot || (t.tool !== 'add' && t.tool !== 'cable')).map(t => (
          <ToolDropdown key={t.tool} label={t.label}
            active={edit.tool === t.tool}
            icon={<t.icon size={17} aria-hidden />}
            onActivate={() => send({ type: 'TOOL', tool: t.tool })}>
            {options}
          </ToolDropdown>
        ))}
        <span className={d.paletteRule} aria-hidden />
        <button type="button" className={d.paletteBtn} onClick={doUndo} disabled={!canUndo}
          title={log.data?.undo_label ? `Undo: ${log.data.undo_label} (Ctrl+Z)` : 'Nothing to undo'} aria-label="Undo" aria-keyshortcuts="Control+Z"><Undo2 size={17} aria-hidden /></button>
        <button type="button" className={d.paletteBtn} onClick={doRedo} disabled={!canRedo}
          title={log.data?.redo_label ? `Redo: ${log.data.redo_label} (Ctrl+Shift+Z)` : 'Nothing to redo'} aria-label="Redo" aria-keyshortcuts="Control+Shift+Z"><Redo2 size={17} aria-hidden /></button>
      </nav>
  );

  // The line being laid: always in view over the map, whatever the tool menus do
  const path = pathOf(edit);
  const length = path.length >= 2 ? pathLength(path) : 0;
  const placed = edit.tool === 'cable' ? edit.points.length : path.length;
  const editingNodes = nodeEditing(edit);
  const drawBar = drawing ? (
    <div className={d.drawBar} role="toolbar" aria-label="Drawing">
      <button type="button" className={d.drawBtn} onClick={() => send({ type: 'UNDO_POINT' })}
        disabled={editingNodes ? !edit.past?.length : !edit.points.length && !edit.picks.length}
        aria-label={editingNodes ? 'Undo node edit' : 'Undo point'} title={`${editingNodes ? 'Undo node edit' : 'Undo point'} (Ctrl+Z)`} aria-keyshortcuts="Control+Z">
        <Undo2 size={17} aria-hidden />
      </button>
      <button type="button" className={d.drawBtn} onClick={() => send({ type: 'REDO_POINT' })}
        disabled={editingNodes ? !edit.future?.length : !edit.redo.length}
        aria-label={editingNodes ? 'Redo node edit' : 'Redo point'} title={`${editingNodes ? 'Redo node edit' : 'Redo point'} (Ctrl+Y)`} aria-keyshortcuts="Control+Y">
        <Redo2 size={17} aria-hidden />
      </button>
      <span className={d.drawSep} aria-hidden />
      <p className={d.drawText} aria-live="polite">
        <strong>{TOOLS.find(t => t.tool === edit.tool)?.label}</strong>
        <span>{placed} {editingNodes ? 'nodes' : placed === 1 ? 'point' : 'points'}{length ? ` · ${formatKm(length / 1000)}` : ''}</span>
      </p>
      <span className={d.drawSep} aria-hidden />
      {edit.tool !== 'measure' && (
        <button type="button" className={d.drawBtn} data-strong onClick={() => send({ type: 'FINISH' })}
          aria-label="Finish" title="Finish (Enter or double-click)" aria-keyshortcuts="Enter">
          <Check size={17} aria-hidden />
        </button>
      )}
      <button type="button" className={d.drawBtn} onClick={() => send({ type: 'CANCEL' })}
        aria-label={edit.tool === 'measure' ? 'Clear' : 'Cancel'} title={`${edit.tool === 'measure' ? 'Clear' : 'Cancel'} (Esc)`} aria-keyshortcuts="Escape">
        <X size={17} aria-hidden />
      </button>
    </div>
  ) : null;

  return (
    <>
      {slot ? createPortal(palette, slot) : palette}
      {drawBar}
      {askCores && <CorePrompt key={askCores} category={askCores} onChoose={answerCores} onCancel={() => answerCores(null)} />}
      {feedback}



    </>
  );
}
