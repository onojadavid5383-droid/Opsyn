import { useEffect } from 'react';
import { LngLatBounds, Popup, type MapLayerMouseEvent } from 'maplibre-gl';
import type { NetPortPath } from '@shared';
import { useMapInstance } from './mapContext';
import { SELECT_COLOR } from './symbology';

const ID = 'fibre-trace-route';

export function FibreTraceLayer({ path }: { path: NetPortPath }) {
  const { map } = useMapInstance();
  useEffect(() => {
    const features = new Map<string, GeoJSON.Feature<GeoJSON.LineString | GeoJSON.MultiLineString>>();
    const bounds = new LngLatBounds();
    for (const branch of path.paths) {
      for (const hop of branch) {
        if (hop.kind !== 'fibre') continue;
        const geometry = path.routes?.[hop.cable_id];
        if (!geometry) continue;
        const detail = `Fibre ${hop.fiber_no} (${hop.colour}) · Tube ${hop.tube_no} (${hop.tube_colour})`;
        const existing = features.get(hop.cable_id);
        if (existing) {
          const labels = String(existing.properties?.fibres).split('\n');
          if (!labels.includes(detail)) existing.properties = { ...existing.properties, fibres: [...labels, detail].join('\n') };
          continue;
        }
        features.set(hop.cable_id, { type: 'Feature', geometry, properties: { cable: hop.cable_code, fibres: detail } });
        const lines = geometry.type === 'LineString' ? [geometry.coordinates] : geometry.coordinates;
        for (const line of lines) for (const [lng, lat] of line) bounds.extend([lng, lat]);
      }
    }
    if (!features.size) return;
    map.addSource(ID, { type: 'geojson', data: { type: 'FeatureCollection', features: [...features.values()] } });
    map.addLayer({ id: ID, source: ID, type: 'line', layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-width': 5, 'line-color': SELECT_COLOR } });
    const popup = new Popup({ closeOnClick: true, maxWidth: '340px', className: 'opsyn-fibre-trace-popup' });
    const show = (event: MapLayerMouseEvent) => {
      const properties = event.features?.[0]?.properties;
      if (!properties) return;
      const content = document.createElement('div');
      content.style.whiteSpace = 'pre-line';
      content.textContent = `${properties.cable}\n${properties.fibres}`;
      popup.setLngLat(event.lngLat).setDOMContent(content).addTo(map);
    };
    map.on('click', ID, show);
    if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 80, maxZoom: 18, duration: 500 });
    return () => {
      popup.remove();
      map.off('click', ID, show);
      if (!map.getStyle()) return;
      if (map.getLayer(ID)) map.removeLayer(ID);
      if (map.getSource(ID)) map.removeSource(ID);
    };
  }, [map, path]);
  return null;
}
