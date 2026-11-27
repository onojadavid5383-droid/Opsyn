// ============================================================
// Design mode's "Design layers" list (designOutputs.ts + the store):
// grouping the working set the way the FTTx run preview lists it, the map
// filters / sort keys / labels built from the panel's choices, and moving
// a layer up or down among the ones the design has.
// ============================================================

import {
  OUTPUT_ORDER, countGroups, flattenAttributes, groupFeatures, groupOf, kindFilter, labelExpr, labelFieldsOf, moveGroup, positionExpr, rankExpr,
  sampleLabelFields,
} from '../features/network-map/design/designOutputs';
import { useDesignMapStore } from '../features/network-map/design/designStore';

const pt = (props: Record<string, unknown>): GeoJSON.Feature => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [3.27, 6.59] }, properties: props });
const ln = (props: Record<string, unknown>): GeoJSON.Feature => ({ type: 'Feature', geometry: { type: 'LineString', coordinates: [[3.27, 6.59], [3.28, 6.6]] }, properties: props });

const WS: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [
  pt({ kind: 'asset', id: 'a1', asset_code: 'FDT-01', asset_type: 'FDT' }),
  pt({ kind: 'asset', id: 'a2', asset_code: 'FAT-01', asset_type: 'FAT', attributes: { wing: 'A', road_name: 'Ayoola Street', nested: { x: 1 } } }),
  pt({ kind: 'asset', id: 'a3', asset_code: 'FAT-02', asset_type: 'FAT', attributes: { wing: 'B' } }),
  pt({ kind: 'asset', id: 'a4', asset_code: 'FAT-01-SPL', asset_type: 'SPLITTER' }),
  pt({ kind: 'asset', id: 'a5', asset_code: 'NP-01', asset_type: 'POLE' }),
  pt({ kind: 'asset', id: 'a6', asset_code: 'CAB-01', asset_type: 'CABINET' }),
  ln({ kind: 'cable', id: 'c1', asset_code: 'B2B-1', cable_category: 'BOX_TO_BOX' }),
  ln({ kind: 'cable', id: 'c2', asset_code: 'DROP-1', cable_category: 'DROP' }),
  ln({ kind: 'cable', id: 'c3', asset_code: 'DROP-2', cable_category: 'DROP' }),
  ln({ kind: 'cable', id: 'c4', asset_code: 'PU-1', cable_category: 'PICKUP' }),
  ln({ kind: 'cable', id: 'c5', asset_code: 'INT-1', cable_category: 'INTERNAL' }),
  ln({ kind: 'duct', id: 'd1', asset_code: 'DUCT-1' }),
] };

describe('design layers', () => {
  it('groups the working set without adding internal splitters to any layer', () => {
    expect(countGroups(WS)).toEqual({
      FDT: 1, FAT: 2, POLE: 1, OTHER_ASSET: 1, BOX_TO_BOX: 1, DROP: 2, FEEDER: 1, OTHER_CABLE: 1, DUCT: 1,
    });
    expect(OUTPUT_ORDER.slice(0, 4)).toEqual(['FDT', 'FAT', 'CLOSURE', 'POLE']);
    expect(OUTPUT_ORDER).not.toContain('SPLITTER');
    expect(groupOf({ kind: 'asset', asset_type: 'SPLITTER' })).toBeNull();
    expect(groupOf({ kind: 'asset', asset_type: 'ENCLOSURE' })).toBe('CLOSURE');
    expect(groupOf({ kind: 'asset', asset_type: 'MANHOLE' })).toBe('CHAMBER');
    expect(countGroups(undefined)).toEqual({});
  });

  it('flattens attributes so the map can label by them, and the table shows them', () => {
    const fat = flattenAttributes(WS).features[1].properties!;
    expect(fat['attributes.wing']).toBe('A');
    expect(fat['attributes.nested']).toBe('{"x":1}');
    const rows = groupFeatures(WS, 'FAT');
    expect(rows.map(f => f.properties!.asset_code)).toEqual(['FAT-01', 'FAT-02']);
    expect(rows[0].properties).not.toHaveProperty('kind');
    expect(rows[0].properties).not.toHaveProperty('attributes');
    expect(labelFieldsOf(rows).slice(0, 1)).toEqual(['asset_code']);
    expect(sampleLabelFields(WS, 'FAT')).toEqual(expect.arrayContaining(['asset_code', 'attributes.road_name', 'attributes.wing']));
    expect(sampleLabelFields(WS, 'FAT')).not.toContain('id');
  });

  it('builds the map filters, draw order and labels from the panel', () => {
    expect(kindFilter('asset', [])).toEqual(['all', ['==', ['get', 'kind'], 'asset'], ['!=', ['get', 'asset_type'], 'SPLITTER']]);
    expect(kindFilter('asset', ['FAT'])).toEqual(['all', ['==', ['get', 'kind'], 'asset'],
      ['!=', ['get', 'asset_type'], 'SPLITTER'], ['match', expect.anything(), ['FAT'], false, true]]);
    const f = kindFilter('cable', ['DROP']) as unknown[];
    expect(f[0]).toBe('all');
    expect(f[2]).toEqual(['match', expect.anything(), ['DROP'], false, true]);
    // first in the list = highest rank = drawn on top
    expect(rankExpr(['FAT', 'FDT'])).toEqual(['match', expect.anything(), 'FAT', 2, 'FDT', 1, 0]);
    // device plates sort the other way: the first in the list gets the lowest key
    expect(positionExpr(['FAT', 'FDT'])).toEqual(['match', expect.anything(), 'FAT', 0, 'FDT', 1, 2]);
    expect(labelExpr({})).toBe('');
    expect(labelExpr({ FAT: '' })).toBe('');
    expect(labelExpr({ FAT: 'asset_code' })).toEqual(['match', expect.anything(), 'FAT', ['to-string', ['coalesce', ['get', 'asset_code'], '']], '']);
  });

  it('moves a layer past the next one the design has, skipping absent ones', () => {
    const present = ['FDT', 'FAT', 'DROP'];
    const down = moveGroup(OUTPUT_ORDER, 'FAT', 1, present);
    expect(down.filter(k => present.includes(k))).toEqual(['FDT', 'DROP', 'FAT']);
    expect(moveGroup(OUTPUT_ORDER, 'FDT', -1, present)).toBe(OUTPUT_ORDER);           // already on top
    expect(moveGroup(OUTPUT_ORDER, 'DUCT', 1, present)).toBe(OUTPUT_ORDER);           // not in the design
  });
});

describe('design layers in the store', () => {
  beforeEach(() => useDesignMapStore.setState({ designId: null }));

  it('hides, reorders, labels and opens one table at a time; a new design starts fresh', () => {
    const st = () => useDesignMapStore.getState();
    st().open('d1');
    st().toggleOutput('DROP');
    st().moveOutput('DROP', -1, ['FAT', 'DROP']);
    st().setOutputLabel('FAT', 'asset_code');
    st().toggleTable({ source: 'output', key: 'FAT' });
    expect(st()).toMatchObject({ hiddenOutputs: ['DROP'], outputLabels: { FAT: 'asset_code' }, table: { source: 'output', key: 'FAT' } });
    expect(st().outputOrder.indexOf('DROP')).toBeLessThan(st().outputOrder.indexOf('FAT'));
    st().setFound({ type: 'Point', coordinates: [3.27, 6.59] });                       // a row took the map there
    st().toggleTable({ source: 'input', key: 'pole' });
    expect(st().table).toEqual({ source: 'input', key: 'pole' });
    expect(st().found).toBeNull();                                                     // the ring goes with its table
    st().toggleTable({ source: 'input', key: 'pole' });                                // same button again closes it
    expect(st().table).toBeNull();
    st().toggleOutput('DROP');
    expect(st().hiddenOutputs).toEqual([]);
    st().open('d2');
    expect(st()).toMatchObject({ hiddenOutputs: [], outputOrder: OUTPUT_ORDER, outputLabels: {}, table: null });
  });
});
