import type { NetAssetType, NetLifecycleStatus } from '@shared';
import type { ExpressionSpecification } from 'maplibre-gl';
import { ASSET_TYPES, iconVariant } from './symbology';

export const EQUIPMENT_SYMBOLS: { key: string; type: NetAssetType }[] = [
  ...ASSET_TYPES.map(type => ({ key: type, type })),
  ...['1x2 FDT', '1x2 dual FDT', '1x4 FDT', '1x4 dual FDT'].map(key => ({ key, type: 'FDT' as const })),
  ...['1x8 FAT', '1x9 FAT', '1x16 FAT'].map(key => ({ key, type: 'FAT' as const })),
  { key: '1x16', type: 'SPLITTER' },
  ...['Concrete pole', 'Galvanized pole', 'Wooden pole'].map(key => ({ key, type: 'POLE' as const })),
];

export function equipmentStyleKey(properties: Record<string, unknown>): string {
  const attrs = (properties.attributes ?? {}) as Record<string, unknown>;
  const type = String(properties.asset_type);
  const explicit = EQUIPMENT_SYMBOLS.find(item => item.type === type && item.key === attrs.equipment_variant);
  if (explicit) return explicit.key;
  const ratio = String(attrs.engine_splitter_type || attrs.splitter_ratio || attrs.split_ratio || '').match(/1[:x](\d+)/i)?.[1];
  if (type === 'FAT' && (ratio === '8' || ratio === '9' || ratio === '16')) return `1x${ratio} FAT`;
  if (type === 'SPLITTER' && (ratio === '16' || attrs.output_ports === 16 || properties.capacity === 16)) return '1x16';
  if (type === 'FDT') {
    const ports = ratio ?? String(properties.capacity ?? '');
    if (ports === '2' || ports === '4') return `1x${ports}${attrs.dual === true || attrs.pon_architecture === 'DUAL' ? ' dual' : ''} FDT`;
  }
  if (type === 'POLE') {
    if (attrs.material === 'CONCRETE') return 'Concrete pole';
    if (attrs.material === 'WOOD') return 'Wooden pole';
    if (attrs.material === 'STEEL' && attrs.finish === 'GALVANIZED') return 'Galvanized pole';
  }
  return type;
}

export function equipmentIconName(key: string, variant: string): string { return `equipment-${key}-${variant}`; }

export const liveEquipmentIcon: ExpressionSpecification = [
  'concat', 'equipment-', ['coalesce', ['get', 'equipment_key'], ['get', 'asset_type']], '-',
  ['match', ['get', 'lifecycle_status'], 'FAULTY', 'fault', 'VERIFIED', 'verify', 'ok'],
];

export function styleEquipmentFeatures(data: GeoJSON.FeatureCollection): GeoJSON.FeatureCollection {
  return { ...data, features: data.features.map(feature => {
    const props = feature.properties ?? {};
    if (props.kind !== 'asset') return feature;
    return { ...feature, properties: { ...props, equipment_icon: equipmentIconName(equipmentStyleKey(props), iconVariant(props.lifecycle_status as NetLifecycleStatus)) } };
  }) };
}
