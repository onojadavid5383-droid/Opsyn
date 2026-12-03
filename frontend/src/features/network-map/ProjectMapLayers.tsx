import { useCallback, useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { LngLatBounds, Marker } from 'maplibre-gl';
import type { GisBounds } from '@shared';
import { designApi, type MapProjectDesign } from '../../api/design.api';
import { useMapInstance } from './mapContext';
import { WorkingSet, type OutputLook } from './design/DesignLayers';
import { DeploymentStates } from './design/DeploymentLayer';
import type { Picked } from './NetworkLayers';
import s from './NetworkMap.module.css';

export type ProjectMapMode = 'network' | 'design' | 'deployment';
type Box = NonNullable<MapProjectDesign['bbox']>;
export type MapProject = {
  id: string; name: string; bbox: Box | null; abbreviation: string | null;
  ticketNumber: string | null; regions: string[]; searchText: string;
};
const NO_OUTPUT_FILTERS: OutputLook = { hidden: [], order: [], labels: {} };
const DETAIL_ZOOM = 15;
const SOURCE = 'project-map-boundaries';
const FILL = 'project-map-boundary-fill';
const LINE = 'project-map-boundary-line';
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };

function extend(a: Box, b: Box): Box {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
}

export function groupMapProjects(rows: MapProjectDesign[]): MapProject[] {
  const groups = new Map<string, MapProject>();
  for (const row of rows) {
    const locationNames = row.regions ?? [];
    const fields = [row.design_name, row.name, row.project_id, row.abbreviation, row.ticket_number, row.description, ...locationNames];
    const searchText = fields.filter(Boolean).join(' ').toLowerCase();
    const project = groups.get(row.project_id);
    if (project) {
      if (row.bbox) project.bbox = project.bbox ? extend(project.bbox, row.bbox) : row.bbox;
      project.regions = [...new Set([...project.regions, ...locationNames])];
      project.searchText += ` ${searchText}`;
    } else {
      groups.set(row.project_id, {
        id: row.project_id, name: row.name, bbox: row.bbox,
        abbreviation: row.abbreviation, ticketNumber: row.ticket_number, regions: locationNames, searchText,
      });
    }
  }
  return [...groups.values()];
}

export function projectMapBounds(projects: MapProject[]): GisBounds {
  let bbox: Box | null = null;
  let featureCount = 0;
  for (const project of projects) {
    if (!project.bbox) continue;
    bbox = bbox ? extend(bbox, project.bbox) : project.bbox;
    featureCount++;
  }
  return { bbox, feature_count: featureCount };
}

function boundary(row: MapProjectDesign): GeoJSON.Geometry | null {
  if (row.boundary) return row.boundary;
  if (!row.bbox) return null;
  const [west, south, east, north] = row.bbox;
  if (west === east || south === north) return null;
  return { type: 'Polygon', coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]] };
}

export function useProjectMapFeatures(id: string | null, deployment: boolean) {
  return useQuery({
    queryKey: ['design-map', 'features', id, deployment],
    queryFn: () => designApi.mapProjectFeatures(id!, deployment),
    enabled: !!id,
    staleTime: 30_000,
  });
}

export function ProjectMapLayers({ rows, projects, selection, deployment, onPick, onFocus }: {
  rows: MapProjectDesign[]; projects: MapProject[]; selection: { id: string } | null;
  deployment: boolean; onPick: (picked: Picked | null) => void; onFocus: (id: string | null) => void;
}) {
  const { map } = useMapInstance();
  const [focused, setFocused] = useState<MapProject | null>(null);
  const chosen = useRef<{ id: string; zoom: number } | null>(null);
  const framed = useRef(false);
  const zoomToProject = useCallback((project: MapProject) => {
    if (!project.bbox) return;
    const box = LngLatBounds.convert(project.bbox);
    const options = { padding: 60, maxZoom: 17 };
    const camera = map.cameraForBounds(box, options);
    chosen.current = { id: project.id, zoom: Math.min(DETAIL_ZOOM, camera?.zoom ?? DETAIL_ZOOM) };
    map.fitBounds(box, { ...options, duration: 500 });
  }, [map]);

  useEffect(() => {
    const data: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: rows.flatMap(row => {
        const geometry = boundary(row);
        return geometry ? [{ type: 'Feature' as const, properties: {}, geometry }] : [];
      }),
    };
    const color = deployment ? '#B45309' : '#2563EB';
    map.addSource(SOURCE, { type: 'geojson', data });
    map.addLayer({ id: FILL, type: 'fill', source: SOURCE, paint: { 'fill-color': color, 'fill-opacity': 0.12 } });
    map.addLayer({ id: LINE, type: 'line', source: SOURCE, paint: { 'line-color': color, 'line-width': 2 } });

    const mapped = projects.filter((p): p is MapProject & { bbox: Box } => p.bbox !== null);
    const markers = mapped.map(project => {
      const box = LngLatBounds.convert(project.bbox);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = s.projectPlacemark;
      button.textContent = project.name;
      button.addEventListener('click', event => {
        event.stopPropagation();
        zoomToProject(project);
      });
      return new Marker({ element: button, anchor: 'bottom' }).setLngLat(box.getCenter()).addTo(map);
    });

    const updateFocus = () => {
      const center = map.getCenter();
      const zoom = map.getZoom();
      const viewport = map.getBounds();
      const visible = (p: { bbox: Box }) => p.bbox[0] <= viewport.getEast() && p.bbox[2] >= viewport.getWest()
        && p.bbox[1] <= viewport.getNorth() && p.bbox[3] >= viewport.getSouth();
      const current = chosen.current;
      const selected = current && zoom >= current.zoom - 0.01
        ? mapped.find(p => p.id === current.id && visible(p))
        : undefined;
      if (!selected) chosen.current = null;
      const next = selected ?? (zoom >= DETAIL_ZOOM ? mapped.filter(visible)
        .map(project => ({
          project,
          distance: center.distanceTo(LngLatBounds.convert(project.bbox).getCenter()),
        }))
        .sort((a, b) => a.distance - b.distance)[0]?.project : undefined);
      setFocused(next ?? null);
    };
    const { bbox } = projectMapBounds(projects);
    if (!framed.current && bbox) {
      framed.current = true;
      map.fitBounds(bbox, { padding: 60, maxZoom: DETAIL_ZOOM - 2, duration: 0 });
    }
    updateFocus();
    map.on('moveend', updateFocus);
    return () => {
      map.off('moveend', updateFocus);
      markers.forEach(marker => marker.remove());
      if (map.getLayer(LINE)) map.removeLayer(LINE);
      if (map.getLayer(FILL)) map.removeLayer(FILL);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
    };
  }, [map, rows, projects, deployment, zoomToProject]);

  useEffect(() => {
    const project = projects.find(p => p.id === selection?.id);
    if (project) zoomToProject(project);
  }, [projects, selection, zoomToProject]);

  useEffect(() => { onPick(null); }, [focused?.id, onPick]);
  useEffect(() => { onFocus(focused?.id ?? null); }, [focused?.id, onFocus]);
  const details = useProjectMapFeatures(focused?.id ?? null, deployment);
  const features = details.data ?? EMPTY;

  return focused && (
    <>
      <WorkingSet features={features} look={NO_OUTPUT_FILTERS} onPick={onPick} />
      {deployment && <DeploymentStates features={features} />}
      {(details.isPending || details.isError) && (
        <div className={s.notice} role="status">
          {details.isError ? 'Could not load project details.' : 'Loading project details…'}
        </div>
      )}
    </>
  );
}
