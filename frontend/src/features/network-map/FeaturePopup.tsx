// ============================================================
// OPSYN NETWORK MAP — popup for the clicked asset or cable.
// A real maplibregl.Popup (anchored, follows the map) whose content is
// React, portalled into the popup's own element. Values come straight
// from the tile feature; "Details" opens the inspector, which fetches the
// authoritative record.
// ============================================================

import { useEffect, useMemo, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import * as maplibregl from 'maplibre-gl';
import { ArrowDown, ArrowUp, ArrowUpRight, Cable, Copy, History, Waypoints, X } from 'lucide-react';
import type { NetAssetType, NetCableCategory, NetTraceDirection } from '@shared';
import { useMapInstance } from './mapContext';
import { formatLength } from './mapMath';
import type { Picked } from './NetworkLayers';
import { markerDataUrl } from './markerImages';
import { iconVariant } from './symbology';
import { toolColor } from './toolColors';
import { LifecycleState } from './LifecycleState';
import { LiveAssetChange, type LiveAssetChangeProps } from './LiveAssetChange';
import s from './NetworkMap.module.css';

const ROUTE_SHORT: Record<string, string> = {
  ROAD_GRAPH: 'Follows the roads', IMPORTED: 'As built', MANUAL_GEOMETRY: 'Drawn by hand',
  DIRECT: 'Direct to the premises',
};

interface Props {
  picked:     Picked;
  typeLabel:  (t: NetAssetType) => string;
  cableLabel: (c: NetCableCategory) => string;
  /** Omitted for design features: the inspector reads the live network only */
  onDetails?: (id: string, kind: 'asset' | 'cable' | 'duct') => void;
  onTrace?: (id: string, direction: NetTraceDirection) => void;
  /** Design features (Phase 8): open this feature's audit trail */
  onHistory?: () => void;
  /** Design mode, a live asset: reuse it (poles), propose changing or retiring it (chunks 1.5b, 1.5c) */
  liveChange?: LiveAssetChangeProps;
  children?: ReactNode;
  onClose:    () => void;
}

export function FeaturePopup({ picked, typeLabel, cableLabel, onDetails, onTrace, onHistory, liveChange, children, onClose }: Props) {
  const { map } = useMapInstance();
  const el = useMemo(() => document.createElement('div'), []);

  useEffect(() => {
    const popup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,     // map clicks are handled by NetworkLayers (select / clear)
      maxWidth: '300px',
      offset: picked.kind === 'asset' ? 18 : 8,
      className: s.popup,
      focusAfterOpen: false,
    }).setLngLat(picked.lngLat).setDOMContent(el).addTo(map);

    // Keep the whole popup inside the map. Its content grows (a form opens in it, details arrive), and MapLibre neither
    // limits a popup's height nor pans to it: the lower part -- with the form's submit button -- could end up outside
    // the map, reachable only by dragging the map. So the popup is never taller than the map (it scrolls inside
    // instead), and whenever its size changes the map pans just enough to show all of it. While the map is still
    // moving (flying to a searched asset) nothing is done; the check runs once it has arrived.
    const MARGIN = 12;
    const fit = () => {
      const node = popup.getElement();
      if (!node || !popup.isOpen()) return;
      if (map.isMoving()) { map.once('moveend', fit); return; }
      const c = map.getContainer().getBoundingClientRect();
      el.style.setProperty('--popup-max-height', `${Math.max(160, Math.floor(c.height - 2 * MARGIN - 24))}px`);
      const p = node.getBoundingClientRect();
      const dy = p.bottom > c.bottom - MARGIN ? p.bottom - (c.bottom - MARGIN) : p.top < c.top + MARGIN ? p.top - (c.top + MARGIN) : 0;
      const dx = p.right > c.right - MARGIN ? p.right - (c.right - MARGIN) : p.left < c.left + MARGIN ? p.left - (c.left + MARGIN) : 0;
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) map.panBy([dx, dy], { duration: 150 });
    };
    let frame = 0;
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(fit);
    });
    observer?.observe(el);
    return () => {
      observer?.disconnect();
      cancelAnimationFrame(frame);
      map.off('moveend', fit);
      popup.remove();
    };
  }, [map, el, picked]);

  const title = picked.asset_code;
  return createPortal(
    // A fixed width while the design actions show: content arriving later (the asset's details, the design's changes)
    // must not re-flow the buttons under the pointer
    <div className={liveChange ? `${s.popupBody} ${s.popupBodyFixed}` : s.popupBody} role="dialog" aria-label={title}>
      <header className={s.popupHead}>
        <span className={s.popupSymbol} aria-hidden="true">
          {picked.kind === 'asset'
            ? <img src={markerDataUrl(picked.asset_type, iconVariant(picked.lifecycle_status),
              toolColor(picked.equipmentKey ?? picked.asset_type))} alt="" width={30} height={30} />
            : picked.kind === 'cable' ? <Cable size={18} /> : <Waypoints size={18} />}
        </span>
        <div className={s.popupIdentity}>
          <p className={s.popupCode}>{title}</p>
          <p className={s.popupType}>
            {picked.kind === 'asset' ? typeLabel(picked.asset_type)
              : picked.kind === 'duct' ? `Duct${picked.size_mm ? `, ${picked.size_mm} mm` : ''}`
              : `${cableLabel(picked.cable_category)} cable`}
          </p>
        </div>
        <button type="button" className={s.iconBtn} onClick={onClose} aria-label="Close">
          <X size={16} aria-hidden />
        </button>
      </header>

      <dl className={s.popupFacts}>
        <dt>Status</dt>
        <dd><span className={s.popupStatus}><LifecycleState status={picked.lifecycle_status} /></span></dd>
        {picked.kind !== 'duct' && picked.name && picked.name !== picked.asset_code && (<>
          <dt>Name</dt><dd>{picked.name}</dd>
        </>)}
        {picked.kind === 'cable' && (<>
          <dt>Length</dt><dd>{formatLength(picked.length_m)}</dd>
          <dt>Fibres</dt><dd>{picked.fiber_count ?? 'Unknown'}</dd>
          <dt>Route</dt><dd>{ROUTE_SHORT[picked.route_method] ?? picked.route_method}</dd>
        </>)}
        {picked.kind === 'duct' && (<>
          <dt>Length</dt><dd>{formatLength(picked.length_m)}</dd>
          <dt>Sub-ducts</dt><dd>{picked.subduct_count}</dd>
          <dt>Cables in it</dt><dd>{picked.cables || 'None recorded'}</dd>
        </>)}
      </dl>

      {picked.kind === 'asset' && onTrace && (
        <div className={s.popupTrace} role="group" aria-label="Network trace">
          <button type="button" className={s.linkBtn} onClick={() => onTrace(picked.id, 'upstream')}>
            <ArrowUp size={14} aria-hidden /> Upstreams
          </button>
          <button type="button" className={s.linkBtn} onClick={() => onTrace(picked.id, 'downstream')}>
            <ArrowDown size={14} aria-hidden /> Downstreams
          </button>
        </div>
      )}

      {liveChange && <LiveAssetChange {...liveChange} />}
      {children}

      {(onDetails || onHistory || (picked.kind === 'asset' && onTrace)) && (
        <div className={s.popupActions}>
          {onDetails && <button type="button" className={s.popupAction} onClick={() => onDetails(picked.id, picked.kind)}>
            Show details <ArrowUpRight size={15} aria-hidden />
          </button>}
          {onHistory && <button type="button" className={`${s.popupEditOption} ${s.popupHistory}`}
            aria-label="History" title="History" onClick={onHistory}>
            <History size={17} aria-hidden />
          </button>}
          {picked.kind === 'asset' && onTrace && (
            <button type="button" className={s.popupAction} onClick={() => { void navigator.clipboard?.writeText(picked.asset_code); }}>
              Copy code <Copy size={15} aria-hidden />
            </button>
          )}
        </div>
      )}
    </div>,
    el,
  );
}
