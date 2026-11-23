// ============================================================
// OPSYN DESIGN — how a cable runs, asked whenever one is drawn or extended:
//   Follow the roads   routed along the design's roads (through any
//                      points clicked on the way)
//   Pole to pole       hung on the pole line like the auto design's
//                      pole-to-pole mode, every pole carrying it
//   My own path        exactly as clicked: hand-drawn
// The choice is kept from one cable to the next. With no roads uploaded only
// "My own path" can work, so it is chosen and the gap is said up front.
// ============================================================

import { useEffect, useId } from 'react';
import { MapPinOff, PencilLine, Route, UtilityPole } from 'lucide-react';
import { useDesign } from './designQueries';
import type { EditEvent, RouteMode } from './editMachine';
import d from './Design.module.css';

const CHOICES: { mode: RouteMode; label: string; icon: typeof Route }[] = [
  { mode: 'road', label: 'Follow the roads', icon: Route },
  { mode: 'pole', label: 'Pole to pole', icon: UtilityPole },
  { mode: 'straight', label: 'My own path', icon: PencilLine },
];

export function RouteChoice({ designId, route, poles = true, send }: {
  designId: string | null; route: RouteMode; poles?: boolean; send: (e: EditEvent) => void;
}) {
  const name = useId();                          // two copies can be open (tool panel, Cables menu)
  const design = useDesign(designId);
  const counts = design.data?.input_counts;
  const noRoads = !!counts && !counts.road;
  useEffect(() => {
    if (noRoads && route !== 'straight') send({ type: 'ROUTE', route: 'straight' });
  }, [noRoads, route, send]);
  return (
    <fieldset className={d.routeChoice}>
      <legend>How should the cable run?</legend>
      {CHOICES.filter(c => poles || c.mode !== 'pole').map(c => (
        <label key={c.mode}>
          <input type="radio" name={name} checked={route === c.mode} disabled={noRoads && c.mode !== 'straight'}
            onChange={() => send({ type: 'ROUTE', route: c.mode })} />
          <c.icon size={15} aria-hidden />{c.label}
        </label>
      ))}
      {noRoads && (
        <p className={d.routeWarn} role="status"><MapPinOff size={14} aria-hidden />
          No roads uploaded: cables can only follow your own path. Upload roads to route them.</p>
      )}
    </fieldset>
  );
}
