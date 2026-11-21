import { createPortal } from 'react-dom';
import { Cable, Split, Server, Box, Construction, House } from 'lucide-react';
import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { NetAssetType, NetCableCategory, NetTier } from '@shared';
import { useShellSlots } from '../../layouts/ShellSlots';
import { useLayerRegistry } from './queries';
import { useNetworkMapStore } from './store';
import { ToolDropdown } from './ToolDropdown';
import { markerDataUrl } from './markerImages';
import { useDesignMapStore } from './design/designStore';
import { useDesign } from './design/designQueries';
import { isEditable } from './design/designFormat';
import d from './design/Design.module.css';
import { toolColor } from './toolColors';
import type { LiveDrawSelection } from './LiveMapDraw';

const SPLITTERS = [
  { label: '1x2 FDT', type: 'FDT', outputs: 2, dual: false },
  { label: '1x2 dual FDT', type: 'FDT', outputs: 2, dual: true },
  { label: '1x4 FDT', type: 'FDT', outputs: 4, dual: false },
  { label: '1x4 dual FDT', type: 'FDT', outputs: 4, dual: true },
  { label: '1x8 FAT', type: 'FAT', outputs: 8, dual: false },
  { label: '1x9 FAT', type: 'FAT', outputs: 9, dual: false },
  { label: '1x16', type: 'SPLITTER', outputs: 16, dual: false },
] as const;
const GROUPS = [
  { key: 'core', label: 'Core and active equipment', icon: Server },
  { key: 'distribution', label: 'Distribution equipment', icon: Box },
  { key: 'civil', label: 'Civil and support structures', icon: Construction },
  { key: 'customer', label: 'Customer premises', icon: House },
] as const;
const CABLES: { label: string; category: NetCableCategory }[] = [
  { label: 'B2B cable', category: 'BOX_TO_BOX' }, { label: 'B2C cable', category: 'DROP' },
  { label: 'Feeder', category: 'FEEDER' }, { label: 'Pickup', category: 'PICKUP' },
  { label: 'Closure to FDT', category: 'CLOSURE_FDT' }, { label: 'Distribution', category: 'DISTRIBUTION' },
  { label: 'Internal', category: 'INTERNAL' },
];
const SPLITTER_TYPES = new Set<string>(['SPLITTER', 'FDT', 'FAT']);
const POLES = [
  { label: 'Concrete pole', material: 'CONCRETE' },
  { label: 'Galvanized pole', material: 'STEEL', finish: 'GALVANIZED' },
  { label: 'Wooden pole', material: 'WOOD' },
] as const;

export function EquipmentTools({ zoom: _zoom, onLiveDraw }: { zoom: number; onLiveDraw?: (selection: LiveDrawSelection) => void }) {
  const { manualTools } = useShellSlots();
  const registry = useLayerRegistry();
  const { send, edit, manual } = useDesignMapStore();
  const [params] = useSearchParams();
  const designId = params.get('design');
  const design = useDesign(designId);
  const { hidden, toggleLayer } = useNetworkMapStore();
  const [cores, setCores] = useState(12);
  const editable = !!designId && !!design.data && isEditable(design.data.status);
  const canPlace = editable || !!onLiveDraw;
  if (!manualTools || (designId && !manual)) return null;
  const asset = (type: NetAssetType) => {
    if (onLiveDraw) onLiveDraw({ mode: 'device', type });
    else send({ type: 'TOOL', tool: 'add', subtype: type });
  };
  return createPortal(<div className={d.equipmentRail} aria-label="Network equipment tools">
    <ToolDropdown label="Splitters" active={edit.tool === 'add' && SPLITTER_TYPES.has(edit.subtype ?? '')} icon={<Split size={18} aria-hidden />}>
      <strong>Splitters</strong>
      <div className={d.equipmentChoices}>{SPLITTERS.map(item => <button type="button" key={item.label} disabled={!canPlace}
        aria-pressed={edit.tool === 'add' && edit.preset?.attributes?.equipment_variant === item.label}
        onClick={() => onLiveDraw ? onLiveDraw({
          mode: 'device', type: item.type, capacity: item.outputs * (item.dual ? 2 : 1),
          attributes: item.type === 'SPLITTER' ? { split_ratio: `1:${item.outputs}`, output_ports: item.outputs } : {
            splitter_ratio: `1:${item.outputs}`,
            ...(item.type === 'FDT' ? { pon_architecture: item.dual ? 'DUAL' : 'SINGLE' } : {}),
          },
        }) : send({ type: 'TOOL', tool: 'add', subtype: item.type,
          preset: { capacity: item.outputs * (item.dual ? 2 : 1), attributes: { splitter_ratio: `1:${item.outputs}`, dual: item.dual, equipment_variant: item.label } } })}>
        <img src={markerDataUrl(item.type, 'ok', toolColor(item.label))} alt="" />{item.label}
      </button>)}</div>
      {!canPlace && <p>Open an editable design to place equipment.</p>}
    </ToolDropdown>
    <ToolDropdown label="Cables" active={edit.tool === 'cable'} icon={<Cable size={18} aria-hidden />}>
      <strong>Cables</strong>
      {editable && <label className={d.coreSelector}>Cable cores<select aria-label="Cable cores" value={cores} onChange={event => {
        const count = Number(event.target.value); setCores(count);
        if (edit.tool === 'cable') send({ type: 'TOOL', tool: 'cable', subtype: edit.subtype, preset: { fiber_count: count } });
      }}>{[1,4,8,12,24,48,96].map(count => <option key={count} value={count}>{count} {count === 1 ? 'core' : 'cores'}</option>)}</select></label>}
      <div className={d.equipmentChoices}>{CABLES.map(item => <button type="button" key={item.category} disabled={!canPlace}
        aria-pressed={edit.tool === 'cable' && edit.subtype === item.category}
        onClick={() => onLiveDraw ? onLiveDraw({ mode: 'cable', type: item.category }) : send({ type: 'TOOL', tool: 'cable', subtype: item.category, preset: { fiber_count: cores } })}>
        <Cable size={20} color={toolColor(item.category)} aria-hidden />{item.label}
      </button>)}</div>
      {editable && <label className={d.routeToggle}><input type="checkbox" checked={edit.route === 'road'}
        onChange={event => send({ type: 'ROUTE', route: event.target.checked ? 'road' : 'straight' })} />Follow the roads</label>}
      {onLiveDraw && <p>Select a cable to draw a planned route.</p>}
      {!canPlace && <p>Open an editable design to draw cables.</p>}
    </ToolDropdown>
    {GROUPS.filter(group => registry.isLoading || registry.isError || registry.data?.groups.some(g => g.key === group.key && g.layers.some(layer => !SPLITTER_TYPES.has(layer.key)))).map(group => <ToolDropdown key={group.key} label={group.label} icon={<group.icon size={18} aria-hidden />}>
      <strong>{group.label}</strong>
      {registry.isLoading && <p role="status">Loading equipment…</p>}
      {registry.isError && <button type="button" onClick={() => registry.refetch()}>Retry equipment list</button>}
      <div className={d.equipmentChoices}>{registry.data?.groups.filter(g => g.key === (group.key as NetTier)).flatMap(g => g.layers).filter(layer => !SPLITTER_TYPES.has(layer.key)).map(layer => layer.key === 'POLE' ? <div key={layer.key}>
        <label className={d.coreSelector}>Poles<input type="checkbox" aria-label="Show poles" checked={!hidden.includes('POLE')} onChange={() => toggleLayer('POLE')} /></label>
        {POLES.map(pole => <button type="button" key={pole.label} disabled={!canPlace}
          aria-pressed={edit.tool === 'add' && edit.subtype === 'POLE' && edit.preset?.attributes?.equipment_variant === pole.label}
          onClick={() => onLiveDraw ? onLiveDraw({ mode: 'device', type: 'POLE', attributes: {
            material: pole.material, ...('finish' in pole ? { finish: pole.finish } : {}),
          } }) : send({ type: 'TOOL', tool: 'add', subtype: 'POLE', preset: { attributes: {
            material: pole.material, ...('finish' in pole ? { finish: pole.finish } : {}), equipment_variant: pole.label,
          } } })}>
          <img src={markerDataUrl('POLE', 'ok', toolColor(pole.label))} alt="" />{pole.label}
        </button>)}
      </div> : <div key={layer.key} className={d.equipmentRow}>
        <button type="button" disabled={!canPlace} aria-pressed={edit.tool === 'add' && edit.subtype === layer.key} onClick={() => asset(layer.key as NetAssetType)}>
          <img src={markerDataUrl(layer.key as NetAssetType, 'ok', toolColor(layer.key))} alt="" />{layer.label}
        </button>
        <input type="checkbox" aria-label={`Show ${layer.label}`} checked={!hidden.includes(layer.key)} onChange={() => toggleLayer(layer.key)} />
      </div>)}</div>
      {onLiveDraw && <p>Select an equipment symbol to place it. Checkboxes control visibility.</p>}
      {!canPlace && <p>Open an editable design to place equipment. Checkboxes control visibility.</p>}
    </ToolDropdown>)}
  </div>, manualTools);
}
