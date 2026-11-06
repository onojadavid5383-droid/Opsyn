// ============================================================
// OPSYN DESIGN — highlight a BOQ line's features from a link (chunk 2.5)
// /network?mode=design&design=…&focus=<feature ids> (from the BOQ Manager):
// once the design's features are loaded, the ones listed are ringed and
// the map fits them, through the same focus the validation panel uses.
// Ids no longer in the working set are counted, not guessed.
// ============================================================

import { useEffect, useRef, useState } from 'react';
import type { DesignIssue } from '@shared';
import { useDesignFeatures } from './designQueries';
import { useDesignMapStore } from './designStore';
import s from './PricedBoq.module.css';

export function BoqFocus({ designId, ids }: { designId: string; ids: string[] }) {
  const features = useDesignFeatures(designId);
  const setFocusIssue = useDesignMapStore(st => st.setFocusIssue);
  const done = useRef(false);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    if (done.current || !features.data) return;
    done.current = true;
    const want = new Set(ids);
    const gs = features.data.features.filter(f => want.has(String(f.properties?.id))).map(f => f.geometry);
    const points = gs.filter(g => g?.type === 'Point').map(g => (g as GeoJSON.Point).coordinates);
    const lines = gs.filter(g => g?.type === 'LineString').map(g => (g as GeoJSON.LineString).coordinates);
    const found = points.length + lines.length;
    if (found) {
      const geometry = lines.length ? { type: 'MultiLineString', coordinates: lines } : { type: 'MultiPoint', coordinates: points };
      setFocusIssue({ id: 'boq:link', severity: 'INFO', code: 'BOQ_LINE', rule: null, message: 'BOQ line', asset_id: null,
                      cable_id: null, geometry, metadata: {} } as unknown as DesignIssue);
    }
    const missing = ids.length - found;
    setNote(`Showing ${found} BOQ ${found === 1 ? 'feature' : 'features'} on the map${missing ? `; ${missing} no longer in the working set` : ''}.`);
  }, [features.data, ids, setFocusIssue]);
  return note ? <p className={s.focusNote} role="status">{note}</p> : null;
}
