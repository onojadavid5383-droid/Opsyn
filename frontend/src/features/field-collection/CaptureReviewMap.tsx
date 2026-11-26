import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { useEffect, useMemo } from 'react';
import { CircleMarker, MapContainer, Marker, Polyline, Tooltip, useMap } from 'react-leaflet';
import { DEFAULT_BASEMAP } from '../../lib/basemap';
import { ResilientTileLayer } from '../../components/map/ResilientTileLayer';
import type { ReviewCapture } from './collection.api';

type LatLng = [number, number];
const ll = (p: { coordinates: number[] } | null | undefined): LatLng | null => p ? [p.coordinates[1], p.coordinates[0]] : null;

// Colour is never the only cue: each kind of point has its own shape and a tooltip naming it.
const pin = (label: string, fill: string) => L.divIcon({
  className: '', iconSize: [26, 26], iconAnchor: [13, 13],
  html: `<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><polygon points="13,2 24,13 13,24 2,13" fill="${fill}" stroke="#fff" stroke-width="2"/><text x="13" y="17" font-size="10" text-anchor="middle" fill="#fff" font-family="sans-serif">${label}</text></svg>`,
});

function Fit({ points }: { points: LatLng[] }) {
  const map = useMap();
  const key = points.map(p => p.join(',')).join(';');
  useEffect(() => {
    if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 20 });
  }, [map, key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

/** The designed point, each capture of the item, and (in move mode) a draggable point the reviewer places. */
export default function CaptureReviewMap({ captures, selected, draft, onDraft }: {
  captures: ReviewCapture[]; selected: ReviewCapture | null; draft: LatLng | null; onDraft: (p: LatLng) => void;
}) {
  const designed = ll(selected?.designed);
  const icons = useMemo(() => ({ moved: pin('M', '#c2410c'), draft: pin('?', '#7c3aed') }), []);
  const points = [designed, ...captures.flatMap(c => [ll(c.captured), ll(c.moved)]), draft].filter((p): p is LatLng => p !== null);
  return <MapContainer style={{ height: 420, width: '100%' }} center={points[0] ?? [0, 0]} zoom={18} scrollWheelZoom>
    <ResilientTileLayer basemap={DEFAULT_BASEMAP} />
    <Fit points={points} />
    {designed && <CircleMarker center={designed} radius={9} pathOptions={{ color: '#475569', dashArray: '4 3', fillOpacity: 0.15 }}>
      <Tooltip permanent direction="top">Designed {selected?.code}</Tooltip></CircleMarker>}
    {captures.map(c => {
      const at = ll(c.moved) ?? ll(c.captured);
      const captured = ll(c.captured);
      return <span key={c.id}>
        {captured && <CircleMarker center={captured} radius={6} pathOptions={{ color: c.id === selected?.id ? '#1d4ed8' : '#64748b', fillOpacity: 0.9 }}>
          <Tooltip>{`Captured by ${c.collector ?? 'collector'} — ${c.capture_status}`}</Tooltip></CircleMarker>}
        {c.moved && <Marker position={ll(c.moved)!} icon={icons.moved}><Tooltip>Moved by reviewer</Tooltip></Marker>}
        {designed && at && c.id === selected?.id && <Polyline positions={[designed, at]} pathOptions={{ color: '#1d4ed8', dashArray: '2 4' }} />}
      </span>;
    })}
    {draft && <Marker position={draft} icon={icons.draft} draggable
      eventHandlers={{ dragend: e => { const p = (e.target as L.Marker).getLatLng(); onDraft([p.lat, p.lng]); } }}>
      <Tooltip permanent direction="bottom">Drag to the right spot</Tooltip></Marker>}
  </MapContainer>;
}
