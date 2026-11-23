// ============================================================
// OPSYN DESIGN — the right-click card on a cable of the design: what it
// is (name, type, length), then two icon buttons — Edit and Delete.
// Edit swaps the card to the ways a cable is edited (split here, split
// with a closure, extend, redraw the line; ← back to the info). Delete
// deletes at once, as the Delete tool does; Undo brings it back.
// A WAI-ARIA menu like MapContextMenu: focus starts on the first button,
// ←/→ or ↑/↓ move, Enter or click chooses, Esc or a click elsewhere closes
// (Esc on the edit list steps back to the info first). It is kept inside
// the map: opened near an edge, it shifts so all of it shows.
// ============================================================

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowLeft, PencilLine, Trash2, type LucideIcon } from 'lucide-react';
import { formatKm } from './designFormat';
import d from './Design.module.css';

export interface CableEditAction { id: string; label: string; icon: LucideIcon; run: () => void }

export interface CableInfo {
  code:     string;
  name:     string | null;
  /** cable_category, e.g. BOX_TO_BOX */
  category: string;
  length_m: number | null;
}

const TYPE_LABEL: Record<string, string> = {
  BOX_TO_BOX: 'Box to box', DROP: 'Drop', DISTRIBUTION: 'Distribution', CLOSURE_FDT: 'Closure to FDT',
  FEEDER: 'Feeder', PICKUP: 'Pickup', INTERNAL: 'Internal',
};

const cableTypeLabel = (category: string) =>
  TYPE_LABEL[category] ?? category.toLowerCase().replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());

export function CableCard({ cable, x, y, edits, onDelete, onClose }: {
  cable: CableInfo; x: number; y: number;
  /** what Edit offers */
  edits: CableEditAction[];
  onDelete: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [editing, setEditing] = useState(false);
  const [pos, setPos] = useState({ left: x, top: y });

  // Keep all of it on the map: shift left / up when it would run past the right or bottom edge
  useLayoutEffect(() => {
    const el = ref.current;
    const box = el?.offsetParent as HTMLElement | null;
    if (!el || !box) return;
    const pad = 8;
    const left = Math.max(pad, Math.min(x, box.clientWidth - el.offsetWidth - pad));
    const top = Math.max(pad, Math.min(y, box.clientHeight - el.offsetHeight - pad));
    setPos(p => (p.left === left && p.top === top ? p : { left, top }));
  }, [x, y, editing]);

  // Focus the first choice of whichever face is showing; a click outside closes
  useEffect(() => {
    ref.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
  }, [editing]);
  useEffect(() => {
    const onDown = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) onClose(); };
    document.addEventListener('pointerdown', onDown);
    return () => document.removeEventListener('pointerdown', onDown);
  }, [onClose]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    const items = [...(ref.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])];
    const i = items.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { e.preventDefault(); items[(i + 1) % items.length]?.focus(); }
    else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { e.preventDefault(); items[(i - 1 + items.length) % items.length]?.focus(); }
    else if (e.key === 'Escape') { e.preventDefault(); if (editing) setEditing(false); else onClose(); }
  };

  const length = cable.length_m == null ? '—' : formatKm(cable.length_m / 1000);
  return (
    <div ref={ref} className={d.cableCard} role="menu" aria-label={`Cable ${cable.code}`} style={pos} onKeyDown={onKeyDown}>
      {!editing ? (
        <>
          <p className={d.cableCardTitle}>Cable</p>
          <dl className={d.cableCardInfo}>
            <dt>Name</dt><dd>{cable.name || cable.code}</dd>
            {cable.name && cable.name !== cable.code && <><dt>Code</dt><dd>{cable.code}</dd></>}
            <dt>Type</dt><dd>{cableTypeLabel(cable.category)}</dd>
            <dt>Length</dt><dd>{length}</dd>
          </dl>
          <div className={d.cableCardActions}>
            <button type="button" role="menuitem" className={d.cableCardBtn} onClick={() => setEditing(true)}
              aria-label="Edit" title="Edit: split, extend or redraw">
              <PencilLine size={17} aria-hidden />
            </button>
            <button type="button" role="menuitem" className={d.cableCardBtn} data-danger onClick={() => { onDelete(); onClose(); }}
              aria-label="Delete" title="Delete (Undo brings it back)">
              <Trash2 size={17} aria-hidden />
            </button>
          </div>
        </>
      ) : (
        <>
          <div className={d.cableCardHead}>
            <button type="button" role="menuitem" className={d.cableCardBack} onClick={() => setEditing(false)} aria-label="Back to the cable info">
              <ArrowLeft size={15} aria-hidden />
            </button>
            <p className={d.cableCardTitle}>Edit {cable.code}</p>
          </div>
          {edits.map(a => (
            <button key={a.id} type="button" role="menuitem" className={d.cableCardItem} onClick={() => { a.run(); onClose(); }}>
              <a.icon size={15} aria-hidden /> {a.label}
            </button>
          ))}
        </>
      )}
    </div>
  );
}
