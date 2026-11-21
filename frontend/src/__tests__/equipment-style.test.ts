import { equipmentStyleKey, styleEquipmentFeatures } from '../features/network-map/equipmentStyle';
import { markerSvg } from '../features/network-map/markerImages';
import { toolColor } from '../features/network-map/toolColors';

it('uses the chosen splitter symbol and colour for a placed device', () => {
  const properties = { kind: 'asset', asset_type: 'FDT', lifecycle_status: 'PLANNED', attributes: { equipment_variant: '1x2 FDT' } };
  const data = styleEquipmentFeatures({ type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [3, 6] }, properties }] });
  expect(data.features[0].properties?.equipment_icon).toBe('equipment-1x2 FDT-ok');
  expect(markerSvg('FDT', 'ok', toolColor(equipmentStyleKey(properties)))).toContain(toolColor('1x2 FDT'));
  expect(properties).not.toHaveProperty('equipment_icon');
});

it('recognises saved variants and preserves lifecycle badges', () => {
  expect(equipmentStyleKey({ asset_type: 'FAT', attributes: { engine_splitter_type: '1x9' } })).toBe('1x9 FAT');
  expect(equipmentStyleKey({ asset_type: 'POLE', attributes: { material: 'WOOD' } })).toBe('Wooden pole');
  expect(equipmentStyleKey({ asset_type: 'FDT', capacity: 64 })).toBe('FDT');
  const data = styleEquipmentFeatures({ type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [3, 6] },
    properties: { kind: 'asset', asset_type: 'FDT', lifecycle_status: 'FAULTY', attributes: { equipment_variant: '1x4 dual FDT' } } }] });
  expect(data.features[0].properties?.equipment_icon).toBe('equipment-1x4 dual FDT-fault');
});
