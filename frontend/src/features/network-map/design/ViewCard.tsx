// ============================================================
// OPSYN DESIGN — the card shown while looking back (Network GIS Phase 8):
// which version is on the map (read-only), or what changed between two
// with a key to the compare overlay and the lists (click one to go there).
// ============================================================

import { ArrowLeft, RotateCcw } from 'lucide-react';
import type { DesignChangeClass, DesignClassifiedItem, DesignCompare } from '@shared';
import { CMP } from './compareFeatures';
import type { DesignView } from './designStore';
import d from './Design.module.css';

interface Props {
  view:      Exclude<DesignView, null>;
  label:     string | null;
  compare:   DesignCompare | undefined;
  loading:   boolean;
  error:     boolean;
  canRestore: boolean;
  onBack:    () => void;
  onCompare: () => void;
  onRestore: () => void;
  onGo:      (lng: number, lat: number) => void;
}

function center(f: GeoJSON.Feature): [number, number] | null {
  const g = f.geometry;
  if (g?.type === 'Point') return g.coordinates as [number, number];
  if (g?.type === 'LineString') return g.coordinates[Math.floor(g.coordinates.length / 2)] as [number, number];
  return null;
}

const CLASS_TITLE: Record<DesignChangeClass, string> = { add: 'Added', modify: 'Modified', reuse: 'Reused', remove: 'Removed' };
const CLASS_ORDER: DesignChangeClass[] = ['add', 'modify', 'reuse', 'remove'];
const WITHDRAWN: Record<DesignChangeClass, string> = { add: 'addition', modify: 'change', reuse: 'reuse', remove: 'retirement' };
const PER_GROUP = 6;

/** Where an item is on the map, when the compare carries it (the design's own features; live assets are not in it) */
function whereIs(c: DesignCompare, i: DesignClassifiedItem): [number, number] | null {
  if (i.scope !== 'design') return null;
  if (i.class === 'modify') return c.moved.find(m => m.id === i.id)?.to ?? null;
  const f = (i.class === 'add' ? c.added : c.removed).find(x => x.properties?.id === i.id);
  return f ? center(f) : null;
}

function itemText(i: DesignClassifiedItem): string {
  return [i.scope === 'live' ? 'existing' : null, i.detail].filter(Boolean).join(' · ');
}

export function ViewCard({ view, label, compare, loading, error, canRestore, onBack, onCompare, onRestore, onGo }: Props) {
  return (
    <section className={d.viewCard} aria-label={view.mode === 'version' ? `Viewing version ${view.no}` : 'Comparing versions'}>
      {view.mode === 'version' ? (<>
        <p className={d.viewTitle}>Viewing version {view.no} <span className={d.readOnly}>read-only</span></p>
        {label && <p className={d.versionLabel}>{label}</p>}
        <p className={d.toolHint}>This is how the design was then. Nothing you see here can be edited.</p>
        <div className={d.choiceBtns}>
          <button type="button" className={d.miniBtn} onClick={onCompare}>Compare with current</button>
          {canRestore && <button type="button" className={d.miniBtn} onClick={onRestore}><RotateCcw size={13} aria-hidden />Restore…</button>}
          <button type="button" className={d.miniBtn} data-strong onClick={onBack}><ArrowLeft size={13} aria-hidden />Back to current</button>
        </div>
      </>) : (<>
        <p className={d.viewTitle}>Version {view.from} → version {view.to}</p>
        {loading && <div className={d.skel} />}
        {error && <p className={d.err} role="alert">Couldn't compare these versions.</p>}
        {compare && (<>
          <ul className={d.cmpKey}>
            <li><span className={d.keyAdded} style={{ ['--k' as string]: CMP.added }} aria-hidden />{compare.counts.added} added</li>
            <li><span className={d.keyRemoved} style={{ ['--k' as string]: CMP.removed }} aria-hidden />{compare.counts.removed} removed</li>
            <li><span className={d.keyMoved} aria-hidden>→</span>{compare.counts.moved} moved</li>
            <li><span className={d.keyRerouted} style={{ ['--k' as string]: CMP.rerouted }} aria-hidden />{compare.counts.changed} changed</li>
          </ul>
          {/* Every difference as one of four kinds: the design's own features and the live assets it references */}
          <ul className={d.cmpClasses} aria-label="Changes by kind">
            {CLASS_ORDER.map(k => <li key={k}><strong>{compare.classified.counts[k]}</strong> {CLASS_TITLE[k].toLowerCase()}</li>)}
          </ul>
          <div className={d.cmpLists}>
            {CLASS_ORDER.map(k => {
              const items = compare.classified.items.filter(i => i.class === k);
              if (!items.length) return null;
              return (
                <section key={k} aria-label={CLASS_TITLE[k]} className={d.cmpGroup}>
                  <h4 className={d.cmpGroupTitle}>{CLASS_TITLE[k]}</h4>
                  {items.slice(0, PER_GROUP).map(i => {
                    const at = whereIs(compare, i);
                    const body = <><code>{i.code}</code> {itemText(i)}</>;
                    return at
                      ? <button key={i.scope + i.id} type="button" className={d.cmpItem} onClick={() => onGo(at[0], at[1])}>{body}</button>
                      : <p key={i.scope + i.id} className={d.cmpItem}>{body}</p>;
                  })}
                  {items.length > PER_GROUP && <p className={d.cmpItem}>and {items.length - PER_GROUP} more</p>}
                </section>
              );
            })}
            {compare.classified.withdrawn.length > 0 && (
              <section aria-label="Withdrawn" className={d.cmpGroup}>
                <h4 className={d.cmpGroupTitle}>Withdrawn</h4>
                {compare.classified.withdrawn.map(w => (
                  <p key={w.id} className={d.cmpItem}><code>{w.code}</code> existing · {WITHDRAWN[w.class]} withdrawn</p>
                ))}
              </section>
            )}
            {compare.classified.items.length + compare.classified.withdrawn.length === 0 && (
              <p className={d.blockNote}>The two versions hold the same network.</p>
            )}
          </div>
        </>)}
        <div className={d.choiceBtns}>
          <button type="button" className={d.miniBtn} data-strong onClick={onBack}><ArrowLeft size={13} aria-hidden />Back to current</button>
        </div>
      </>)}
    </section>
  );
}
