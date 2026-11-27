// ============================================================
// OPSYN DESIGN — the design's own layers, as the FTTx run preview lists
// them (pure: no React, no map; tested in src/__tests__/design-outputs.test.ts).
//
// The working set is one GeoJSON source; these groups split it the way a
// planner thinks of it (FDTs, FATs, drops…). Each group can be hidden,
// drawn above or below the others, labelled by any field and opened as a
// table. On the map that is done with filters, sort keys and one label
// expression on the existing layers — the layer ids the editing tools
// query stay the same.
// ============================================================

import type { ExpressionSpecification } from 'maplibre-gl';
import type { NetAssetType } from '@shared';

export type OutputKind = 'asset' | 'cable' | 'duct';
export interface OutputGroup {
  key:   string;
  label: string;
  kind:  OutputKind;
  /** asset_type (devices) or cable_category (cables) values in the group; the "other" groups catch the rest */
  types: string[];
  /** the marker drawn in the panel (devices) */
  icon?: NetAssetType;
}

export const OUTPUT_GROUPS: OutputGroup[] = [
  { key: 'FDT', label: 'FDTs', kind: 'asset', types: ['FDT'], icon: 'FDT' },
  { key: 'FAT', label: 'FATs', kind: 'asset', types: ['FAT'], icon: 'FAT' },
  { key: 'CLOSURE', label: 'Closures', kind: 'asset', types: ['CLOSURE', 'ENCLOSURE'], icon: 'CLOSURE' },
  { key: 'POLE', label: 'Poles', kind: 'asset', types: ['POLE'], icon: 'POLE' },
  { key: 'CHAMBER', label: 'Handholes and manholes', kind: 'asset', types: ['HANDHOLE', 'MANHOLE'], icon: 'HANDHOLE' },
  { key: 'OTHER_ASSET', label: 'Other devices', kind: 'asset', types: [], icon: 'CABINET' },
  { key: 'FEEDER', label: 'Feeder cables', kind: 'cable', types: ['FEEDER', 'PICKUP'] },
  { key: 'CLOSURE_FDT', label: 'Closure-to-FDT cables', kind: 'cable', types: ['CLOSURE_FDT'] },
  { key: 'DISTRIBUTION', label: 'Distribution cables', kind: 'cable', types: ['DISTRIBUTION'] },
  { key: 'BOX_TO_BOX', label: 'Box-to-box cables', kind: 'cable', types: ['BOX_TO_BOX'] },
  { key: 'DROP', label: 'Drop cables', kind: 'cable', types: ['DROP'] },
  { key: 'OTHER_CABLE', label: 'Other cables', kind: 'cable', types: [] },
  { key: 'DUCT', label: 'Ducts', kind: 'duct', types: [] },
];
/** Top of the list = drawn on top */
export const OUTPUT_ORDER = OUTPUT_GROUPS.map(g => g.key);
export const outputGroup = (key: string) => OUTPUT_GROUPS.find(g => g.key === key);

type Props = Record<string, unknown> | null | undefined;

/** The group a visible working-set feature belongs to. Splitters are equipment inside the boxes. */
export function groupOf(p: Props): string | null {
  const kind = p?.kind;
  if (kind === 'duct') return 'DUCT';
  const field = kind === 'asset' ? p?.asset_type : p?.cable_category;
  if (kind === 'asset' && field === 'SPLITTER') return null;
  const hit = OUTPUT_GROUPS.find(g => g.kind === kind && g.types.includes(String(field)));
  return hit?.key ?? (kind === 'asset' ? 'OTHER_ASSET' : 'OTHER_CABLE');
}

function pairs(kind: OutputKind): unknown[] {
  return OUTPUT_GROUPS.filter(g => g.kind === kind).flatMap(g => g.types.flatMap(t => [t, g.key]));
}

/** groupOf() as a map expression */
export const groupExpr = [
  'case',
  ['==', ['get', 'kind'], 'duct'], 'DUCT',
  ['==', ['get', 'kind'], 'asset'], ['match', ['to-string', ['get', 'asset_type']], ...pairs('asset'), 'OTHER_ASSET'],
  ['match', ['to-string', ['get', 'cable_category']], ...pairs('cable'), 'OTHER_CABLE'],
] as unknown as ExpressionSpecification;

/** The filter for one map layer: its kind, minus the hidden groups */
export function kindFilter(kind: OutputKind, hidden: string[]): ExpressionSpecification {
  const own: unknown[] = ['==', ['get', 'kind'], kind];
  const filters = [own];
  if (kind === 'asset') filters.push(['!=', ['get', 'asset_type'], 'SPLITTER']);
  if (hidden.length) filters.push(['match', groupExpr, hidden, false, true]);
  return (filters.length === 1 ? own : ['all', ...filters]) as ExpressionSpecification;
}

/** line-sort-key: higher = drawn on top. The first group in `order` gets the highest rank. */
export function rankExpr(order: string[]): ExpressionSpecification {
  return ['match', groupExpr, ...order.flatMap((k, i) => [k, order.length - i]), 0] as unknown as ExpressionSpecification;
}

/**
 * symbol-sort-key for the device plates: the other way round — with the
 * plates allowed to overlap, the LOWER key is drawn on top (checked in the
 * browser), so the first group in `order` gets 0.
 */
export function positionExpr(order: string[]): ExpressionSpecification {
  return ['match', groupExpr, ...order.flatMap((k, i) => [k, i]), order.length] as unknown as ExpressionSpecification;
}

/** The label of each feature: its group's chosen field, else nothing */
export function labelExpr(labels: Record<string, string>): ExpressionSpecification | string {
  const set = Object.entries(labels).filter(([, f]) => f);
  if (!set.length) return '';
  return ['match', groupExpr,
    ...set.flatMap(([k, f]) => [k, ['to-string', ['coalesce', ['get', f], '']]]), ''] as unknown as ExpressionSpecification;
}

/** Features per group */
export function countGroups(fc: GeoJSON.FeatureCollection | undefined): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of fc?.features ?? []) {
    const k = groupOf(f.properties);
    if (k !== null) out[k] = (out[k] ?? 0) + 1;
  }
  return out;
}

const HIDDEN_FIELDS = new Set(['kind', 'attributes', 'equipment_icon']);

/** Nested attributes as top-level `attributes.<name>` fields: the map can only read flat properties */
export function flattenAttributes(fc: GeoJSON.FeatureCollection): GeoJSON.FeatureCollection {
  return {
    ...fc,
    features: fc.features.map(f => {
      const a = f.properties?.attributes;
      if (!a || typeof a !== 'object' || Array.isArray(a)) return f;
      const flat: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(a as Record<string, unknown>)) {
        flat[`attributes.${k}`] = v !== null && typeof v === 'object' ? JSON.stringify(v) : v;
      }
      return { ...f, properties: { ...f.properties, ...flat } };
    }),
  };
}

/** A group's features, flattened, for its table */
export function groupFeatures(fc: GeoJSON.FeatureCollection | undefined, key: string): GeoJSON.Feature[] {
  if (!fc) return [];
  return flattenAttributes({ ...fc, features: fc.features.filter(f => groupOf(f.properties) === key) }).features
    .map(f => ({ ...f, properties: Object.fromEntries(Object.entries(f.properties ?? {}).filter(([k]) => !HIDDEN_FIELDS.has(k))) }));
}

/** The fields a group can be labelled by, the usual ones first */
export function labelFieldsOf(features: GeoJSON.Feature[]): string[] {
  const seen = new Set<string>();
  for (const f of features) for (const k of Object.keys(f.properties ?? {})) if (!HIDDEN_FIELDS.has(k)) seen.add(k);
  const first = ['asset_code', 'name'].filter(k => seen.has(k));
  return [...first, ...[...seen].filter(k => !first.includes(k) && k !== 'id').sort()];
}

/** A group's label fields from its first features (enough to know the fields; cheap on 1,000+ drops) */
export function sampleLabelFields(fc: GeoJSON.FeatureCollection | undefined, key: string, sample = 50): string[] {
  if (!fc) return [];
  const some = fc.features.filter(f => groupOf(f.properties) === key).slice(0, sample);
  return labelFieldsOf(groupFeatures({ ...fc, features: some }, key));
}

/** Move a group one place up (-1) or down (1) among the groups the design has */
export function moveGroup(order: string[], key: string, dir: -1 | 1, present: string[]): string[] {
  const shown = order.filter(k => present.includes(k));
  const at = shown.indexOf(key);
  const other = shown[at + dir];
  if (at < 0 || other === undefined) return order;
  const next = [...order];
  const i = next.indexOf(key);
  const j = next.indexOf(other);
  [next[i], next[j]] = [next[j], next[i]];
  return next;
}
