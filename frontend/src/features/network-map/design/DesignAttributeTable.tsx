// ============================================================
// OPSYN DESIGN — the attribute table opened from the design panel: an
// input layer (homepasses, poles…) or one of the design's own layers
// (FATs, drops…). A row click takes the map to that feature (above the
// table) and rings it, ready to be moved or redrawn with the manual tools.
// ============================================================

import { useMemo } from 'react';
import type { Design } from '@shared';
import { AttributeTable, type TableFeature } from '../AttributeTable';
import { INPUT_META, designError, geometryBounds } from './designFormat';
import { groupFeatures, outputGroup } from './designOutputs';
import { useDesignFeatures, useDesignInputFeatures } from './designQueries';
import { useDesignMapStore } from './designStore';

export function DesignAttributeTable({ design, onFit }: {
  design: Design;
  onFit:  (bbox: [number, number, number, number], coveredBottom?: number) => void;
}) {
  const { table, toggleTable, setFound } = useDesignMapStore();
  const inputKey = table?.source === 'input' ? table.key : null;
  const input = useDesignInputFeatures(design.id, inputKey ?? 'road', !!inputKey);
  const ws = useDesignFeatures(table?.source === 'output' ? design.id : null);
  const features = useMemo(() => {
    if (!table) return [];
    if (table.source === 'input') return input.data?.features ?? [];
    return groupFeatures(ws.data, table.key);
  }, [table, input.data, ws.data]);
  if (!table) return null;

  const q = table.source === 'input' ? input : ws;
  const label = table.source === 'input' ? INPUT_META[table.key].label : outputGroup(table.key)?.label ?? table.key;
  // Frame it above the table and ring it, so it stands out among its neighbours
  const goTo = (f: TableFeature, covered: number) => {
    const geometry = f.geometry as GeoJSON.Geometry | null;
    const box = geometryBounds(geometry as { coordinates: unknown } | null);
    if (!box || !geometry) return;
    setFound(geometry);
    onFit(box, covered);
  };
  return (
    <AttributeTable
      key={`${table.source}:${table.key}`}
      label={label}
      features={features}
      viewKey={`design-attributes-${table.source}-${table.key}`}
      isLoading={q.isLoading}
      error={q.isError ? designError(q.error, 'The layer could not be loaded.') ?? 'The layer could not be loaded.' : null}
      onRowClick={goTo}
      rowHint="click a row to find it on the map"
      onClose={() => toggleTable(null)}
    />
  );
}
