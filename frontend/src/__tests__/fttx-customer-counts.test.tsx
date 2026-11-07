import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { FttxRelationshipPanel } from '../features/network-map/FttxRunPreview';
import { aggregateCustomers, fatLocalCustomers, parseCustomerCount, reach } from '../features/network-map/fttxCustomerCounts';
import type { FttxDesignRunResults } from '../api/fttx-designer.api';

type P = Record<string, unknown>;
const fc = (props: P[]) => ({ type: 'FeatureCollection' as const, features: props.map(properties => ({ type: 'Feature' as const, geometry: null, properties })) });
// One drop per allocated customer; several drops can share a building id.
const drops = (fat: string, buildings: Record<number, number>) =>
  Object.entries(buildings).flatMap(([building, n]) => Array.from({ length: n }, (_, i) => ({ name: `DROP_${fat}_C${building}_${i + 1}`, fat_name: fat, customer_id: Number(building) })));

// FAT-AAA-03B-01 serves 8 customers in 4 buildings; three FATs follow it in
// the B-wing cascade, 8 customers each (32 allocations, 15 buildings in all).
function cascade(): FttxDesignRunResults {
  const wing = ['FAT-AAA-03B-01', 'FAT-AAA-03B-02', 'FAT-AAA-03B-03', 'FAT-AAA-03B-04'];
  const buildings: Record<number, number>[] = [{ 1: 2, 2: 2, 3: 2, 4: 2 }, { 4: 1, 5: 3, 6: 4 }, { 7: 2, 8: 2, 9: 2, 10: 2 }, { 11: 2, 12: 2, 13: 2, 14: 1, 15: 1 }];
  return {
    run_id: 'r', boq_rows: null, boq_fdt_rows: null,
    output_layers: {
      fdt: fc([{ Name: 'FDT-AAA-03' }]),
      fat: fc([
        ...wing.map((Name, i) => ({ Name, parent_fdt: 'FDT-AAA-03', total_customers: 8, from_device: i ? wing[i - 1] : 'FDT-AAA-03' })),
        { Name: 'FAT-AAA-21B-04', parent_fdt: 'FDT-AAA-21', total_customers: '7' },
      ]),
      b2b: fc([
        { start_device: 'FDT-AAA-03', end_device: wing[0] },
        ...wing.slice(1).map((end, i) => ({ start_device: wing[i], end_device: end })),
        { start_device: wing[1], end_device: wing[2] },                  // repeated edge
        { start_device: wing[3], end_device: wing[1] },                  // cycle
      ]),
      b2c: fc([...wing.flatMap((f, i) => drops(f, buildings[i])), ...drops('FAT-AAA-21B-04', { 90: 4, 91: 3 })]),
    },
  } as unknown as FttxDesignRunResults;
}

function panel(layer: string, name: string, results = cascade()) {
  const props = (results.output_layers[layer].features.find(f => f.properties?.Name === name)?.properties ?? {}) as P;
  render(<FttxRelationshipPanel selected={{ layer, properties: props }} results={results} onClose={() => {}} />);
  return screen.getByRole('complementary', { name: 'Device connections' });
}

const metric = (root: HTMLElement, label: string) => within(root).getByText(label).previousElementSibling?.textContent;

describe('FAT customer metric', () => {
  it('shows 7 for a FAT whose two buildings hold 7 allocated customers', () => {
    expect(metric(panel('fat', 'FAT-AAA-21B-04'), 'Customers downstream')).toBe('7');
  });

  it('shows the 8 direct allocations, not later FATs, while listing the 3 downstream FATs', () => {
    const root = panel('fat', 'FAT-AAA-03B-01');
    expect(metric(root, 'Customers downstream')).toBe('8');
    expect(metric(root, 'Devices downstream')).toBe('3');
    expect(within(root).getByText('Downstream devices').textContent).toContain('(3)');
  });

  it('aggregates distinct FATs once for an FDT despite repeated and cyclic edges', () => {
    expect(metric(panel('fdt', 'FDT-AAA-03'), 'Customers served by downstream FATs')).toBe('32');
  });

  it('shows unavailable rather than guessing when the saved count is missing', () => {
    const results = cascade();
    const fat = results.output_layers.fat.features[0].properties as P;
    delete fat.total_customers;
    results.output_layers.b2c = fc([]);
    expect(metric(panel('fat', 'FAT-AAA-03B-01', results), 'Customers downstream')).toBe('Unavailable');
  });
});

describe('count helpers', () => {
  it('parses counts deliberately', () => {
    expect(parseCustomerCount(0)).toBe(0);
    expect(parseCustomerCount('8')).toBe(8);
    expect(parseCustomerCount(' 7 ')).toBe(7);
    for (const bad of [null, undefined, '', 'eight', -1, 2.5, NaN, Infinity, true]) expect(parseCustomerCount(bad)).toBeNull();
  });

  it('keeps a legitimate zero for a relay FAT', () => {
    expect(fatLocalCustomers({ Name: 'FAT-R', total_customers: 0 })).toBe(0);
  });

  it('falls back to drop records scoped to the FAT for older outputs', () => {
    const d = drops('FAT-X', { 1: 5, 2: 2 }).map(properties => ({ properties }));
    expect(fatLocalCustomers({ Name: 'FAT-X' }, d)).toBe(7);
    expect(fatLocalCustomers({ Name: 'FAT-X', total_customers: 'n/a' }, d)).toBe(7);
    expect(fatLocalCustomers({ Name: 'FAT-Y' }, d)).toBeNull();
  });

  it('splits a ten-customer building 7/3 between FATs and aggregates it as 10', () => {
    const fats = new Map<string, P>([['F1', { Name: 'F1', total_customers: 7 }], ['F2', { Name: 'F2', total_customers: 3 }]]);
    const d = [...drops('F1', { 10: 7 }), ...drops('F2', { 10: 3 })].map(properties => ({ properties }));
    expect(fatLocalCustomers(fats.get('F1')!, d)).toBe(7);
    expect(fatLocalCustomers(fats.get('F2')!, d)).toBe(3);
    expect(aggregateCustomers(['F1', 'F2', 'F1'], fats, d)).toBe(10);
  });

  it('terminates on cycles', () => {
    expect(reach('A', [{ from: 'A', to: 'B' }, { from: 'B', to: 'A' }, { from: 'B', to: 'C' }, { from: 'B', to: 'C' }], false)).toEqual(['B', 'C']);
  });
});
