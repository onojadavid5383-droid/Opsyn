import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { Cable, MapPin, X } from 'lucide-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { GeoJSONSource, Map as MapLibreMap, MapMouseEvent } from 'maplibre-gl';
import type { NetAssetType, NetCableCategory, NetCatalogue } from '@shared';
import { FieldInput } from './AttributeFields';
import { mergeDraft, toDraft } from './attributeFormat';
import { equipmentStyleKey } from './equipmentStyle';
import { toolColor } from './toolColors';
import { markerDataUrl } from './markerImages';
import { networkApi } from '../../api/network.api';
import { designError } from './design/designFormat';
import { networkKeys } from './queries';
import { CabinetCreationFields, CabinetCreationSummary, cabinetSummary, DEFAULT_CABINET_CONFIG } from './CabinetCreationFields';
import mapStyles from './NetworkMap.module.css';
import s from './MapCreationForm.module.css';

export type LiveDrawSelection =
  | { mode: 'device'; type: NetAssetType; capacity?: number; attributes?: Record<string, unknown> }
  | { mode: 'cable'; type: NetCableCategory };
type Coordinate = [number, number];
const sourceId = 'live-map-drawing';

export function LiveMapDraw({ map, catalogue, selection, onClose, onSaved }: {
  map: MapLibreMap;
  catalogue: NetCatalogue;
  selection: LiveDrawSelection;
  onClose: () => void;
  onSaved: (id: string, kind: 'asset' | 'cable') => void;
}) {
  const qc = useQueryClient();
  const isDevice = selection.mode === 'device';
  const type = selection.type;
  const cabinet = isDevice && type === 'CABINET';
  const spec = (isDevice ? catalogue.asset_types : catalogue.cable_categories).find(item => item.code === type);
  const fields = spec?.attributes.filter(field => field.key !== 'map_placeholder' &&
    (!cabinet || !['connector', 'number_tray'].includes(field.key))) ?? [];
  const cabinetType = cabinet ? fields.find(field => field.key === 'cabinet_kind') : undefined;
  const equipmentFields = fields.filter(field => field !== cabinetType);
  const preset = isDevice ? selection.attributes ?? {} : {};
  const drawColor = isDevice ? toolColor(equipmentStyleKey({
    asset_type: type, attributes: preset, capacity: selection.capacity,
  })) : '#007f87';
  const [draft, setDraft] = useState(() => toDraft(fields, preset));
  const [assetCode, setAssetCode] = useState('');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [cabinetCapacity, setCabinetCapacity] = useState(isDevice && [144, 288, 576].includes(selection.capacity ?? 0) ? String(selection.capacity) : '');
  const [cabinetConfig, setCabinetConfig] = useState(DEFAULT_CABINET_CONFIG);
  const cabinetRequest = useRef<string | undefined>(undefined);
  const cabinetError = cabinet && cabinetCapacity ? cabinetSummary(Number(cabinetCapacity), cabinetConfig).error : '';
  const [points, setPoints] = useState<Coordinate[]>([]);
  const [finished, setFinished] = useState(false);
  const showAttributes = isDevice ? points.length > 0 : finished;
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const save = useMutation<{ id: string }>({
    mutationFn: () => {
      if (cabinet) cabinetRequest.current ??= crypto.randomUUID();
      const details = { name: name.trim() || undefined, description: description.trim() || undefined,
        attributes: mergeDraft(fields, preset, draft) };
      return isDevice
        ? networkApi.createDevice({
          ...details, asset_type: type, asset_code: assetCode.trim() || undefined, lifecycle_status: 'ACTIVE',
          capacity: cabinet ? (cabinetCapacity ? Number(cabinetCapacity) : undefined) : selection.capacity,
          cabinet_configuration: cabinet && cabinetCapacity ? cabinetConfig : undefined,
          cabinet_request_id: cabinet ? cabinetRequest.current : undefined,
          geometry: { type: 'Point', coordinates: points[0] },
        }).then(asset => {
          qc.setQueryData(networkKeys.asset(asset.id), asset);
          return asset;
        })
        : networkApi.createCablePlaceholder({ ...details, cable_category: type, coordinates: points });
    },
    onSuccess: async record => {
      await qc.invalidateQueries({ queryKey: networkKeys.all });
      if (isDevice) map.easeTo({ center: points[0], zoom: Math.max(map.getZoom(), 17) });
      onSaved(record.id, isDevice ? 'asset' : 'cable');
    },
  });

  useEffect(() => {
    const canvas = map.getCanvas();
    const previousCursor = canvas.style.cursor;
    canvas.style.cursor = 'crosshair';
    map.addSource(sourceId, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({
      id: sourceId + '-line', source: sourceId, type: 'line', filter: ['==', '$type', 'LineString'],
      paint: { 'line-color': drawColor, 'line-width': 4 },
    });
    map.addLayer({
      id: sourceId + '-points', source: sourceId, type: 'circle', filter: ['==', '$type', 'Point'],
      paint: { 'circle-color': drawColor, 'circle-radius': 6, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
    });
    return () => {
      canvas.style.cursor = previousCursor;
      if (!map.getStyle()) return;
      map.removeLayer(sourceId + '-points');
      map.removeLayer(sourceId + '-line');
      map.removeSource(sourceId);
    };
  }, [map, drawColor]);

  useEffect(() => {
    if (save.isPending || showAttributes) return;
    const click = (event: MapMouseEvent) => {
      const { lng, lat } = event.lngLat.wrap();
      setPoints(previous => {
        if (isDevice) return [[lng, lat]];
        const last = previous.at(-1);
        return last?.[0] === lng && last[1] === lat ? previous : [...previous, [lng, lat]];
      });
    };
    map.on('click', click);
    return () => { map.off('click', click); };
  }, [isDevice, map, save.isPending, showAttributes]);

  useEffect(() => {
    const features: GeoJSON.Feature[] = points.map(coordinates => ({
      type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates },
    }));
    if (points.length > 1) features.unshift({
      type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: points },
    });
    (map.getSource(sourceId) as GeoJSONSource).setData({ type: 'FeatureCollection', features });
  }, [map, points]);

  useLayoutEffect(() => {
    const element = dialog.current;
    if (!showAttributes || !element) return;
    const container = map.getContainer();
    const fitDialog = () => {
      const rect = container.getBoundingClientRect();
      element.style.setProperty('--creation-top', `${Math.max(0, rect.top)}px`);
      element.style.setProperty('--creation-bottom', `${Math.max(0, window.innerHeight - rect.bottom)}px`);
    };
    fitDialog();
    if (!element.open) {
      if (typeof element.showModal === 'function') element.showModal();
      else element.setAttribute('open', '');
    }
    const observer = new ResizeObserver(fitDialog);
    observer.observe(container);
    window.addEventListener('resize', fitDialog);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', fitDialog);
    };
  }, [map, showAttributes]);

  if (!showAttributes) return (
    <div className={`${mapStyles.drawPanel} ${mapStyles.placementPrompt}`} aria-label="Place map feature">
      <p role="status">{isDevice ? `Click the map to place ${spec?.label ?? type}.` : `Click along the route. ${points.length} points selected.`}</p>
      <div className={mapStyles.drawActions}>
        <button type="button" onClick={onClose}>Cancel</button>
        {!isDevice && <>
          <button type="button" disabled={!points.length} onClick={() => setPoints(previous => previous.slice(0, -1))}>Undo point</button>
          <button type="button" disabled={points.length < 2} onClick={() => setFinished(true)}>Finish route</button>
        </>}
      </div>
    </div>
  );

  return (
    <dialog ref={dialog} className={s.attributeDialog} data-cabinet={cabinet}
      data-configured={cabinet && !!cabinetCapacity} aria-labelledby={titleId} onCancel={event => {
      event.preventDefault();
      if (!save.isPending) onClose();
    }}>
      <form className={s.attributeForm} onSubmit={event => {
        event.preventDefault();
        if (!save.isPending && !cabinetError) save.mutate();
      }}>
        <header className={s.attributeHeader}>
          {isDevice ? <img src={markerDataUrl(selection.type, 'ok', drawColor)} width={36} height={36} alt="" />
            : <Cable size={24} aria-hidden="true" />}
          <h2 id={titleId}>{spec?.label ?? type} attributes</h2>
          <button type="button" aria-label="Close" onClick={onClose} disabled={save.isPending}><X size={18} /></button>
        </header>
        <div className={s.attributeBody}>
          <div className={s.attributeLocation}>
            <MapPin size={16} aria-hidden="true" />
            <span>{isDevice ? `${points[0][1].toFixed(6)} lat · ${points[0][0].toFixed(6)} lon` : `${points.length} route points`}</span>
            <button type="button" disabled={save.isPending} onClick={() => isDevice ? setPoints([]) : setFinished(false)}>
              {isDevice ? 'Move point' : 'Edit route'}
            </button>
          </div>
          <div className={s.attributeLayout}>
            <div className={s.attributeInputs}>
              <fieldset className={s.attributeFields} disabled={save.isPending}>
                <legend>Identification</legend>
                <div className={s.attributeColumns}>
                  <label>Name<input value={name} onChange={event => setName(event.target.value)} maxLength={200} /></label>
                  {isDevice && <label>Asset code<input value={assetCode} onChange={event => setAssetCode(event.target.value)}
                    maxLength={100} placeholder="Auto-generated if blank" /></label>}
                </div>
              </fieldset>
              {cabinet && <CabinetCreationFields capacity={cabinetCapacity} onCapacity={setCabinetCapacity}
                config={cabinetConfig} onConfig={setCabinetConfig} disabled={save.isPending}
                typeField={cabinetType && { spec: cabinetType, value: draft[cabinetType.key] ?? '',
                  onChange: value => setDraft(previous => ({ ...previous, [cabinetType.key]: value })) }} />}
              {equipmentFields.length > 0 && <fieldset className={s.attributeFields} disabled={save.isPending}>
                <legend>{cabinet ? 'Equipment and location' : isDevice ? 'Equipment details' : 'Cable details'}</legend>
                <div className={s.attributeColumns}>
                  {equipmentFields.map(field => <FieldInput key={field.key} spec={field} value={draft[field.key] ?? ''}
                    onChange={value => setDraft(previous => ({ ...previous, [field.key]: value }))} />)}
                </div>
              </fieldset>}
              <label className={s.attributeNotes}>Notes<textarea value={description} onChange={event => setDescription(event.target.value)}
                rows={2} disabled={save.isPending} /></label>
            </div>
            {cabinet && cabinetCapacity && <CabinetCreationSummary capacity={cabinetCapacity} config={cabinetConfig} />}
          </div>
        </div>
        <footer className={s.attributeFooter}>
          {save.isError && <p className={s.attributeError} role="alert">{(save.error as { status?: number }).status === 403
            ? 'You need network editing permission to save this feature.'
            : designError(save.error, 'Could not save the map feature.')}</p>}
          <button type="button" onClick={onClose} disabled={save.isPending}>Cancel</button>
          <button type="submit" className={s.attributeSave} disabled={save.isPending || !!cabinetError}>{save.isPending ? 'Saving…' : 'Save'}</button>
        </footer>
      </form>
    </dialog>
  );
}
