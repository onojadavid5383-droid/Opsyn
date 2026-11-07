// ============================================================
// OPSYN — fttxCustomerCounts
// Customer quantities for the FTTx run preview's device panel.
//
// One homepass point is a building whose attribute holds its number of
// potential customers; a building's demand can be split between FATs. Each
// FAT feature carries the engine's authoritative `total_customers` -- the
// sum of the allocations it serves directly. Counting drop endpoints or
// building IDs instead would collapse split buildings and pull in the
// customers of later FATs in the cascade.
// ============================================================

type Props = Record<string, unknown>;
interface FeatureLike { properties?: Props | null }

/** A non-negative whole count from a saved attribute, or null when the
 * value cannot establish one. Numbers and numeric strings are accepted; a
 * legitimate 0 stays 0. */
export function parseCustomerCount(value: unknown): number | null {
  if (typeof value === 'number') return Number.isFinite(value) && value >= 0 && Number.isInteger(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '') {
    const n = Number(value.trim());
    return Number.isFinite(n) && n >= 0 && Number.isInteger(n) ? n : null;
  }
  return null;
}

export const deviceId = (p: Props) => String(p.Name ?? p.name ?? p.asset_id ?? p.id ?? '').trim();

/** Customers served directly by one FAT. Prefers the saved
 * `total_customers`; for older outputs without it, falls back to this
 * output format's one-drop-per-allocated-customer records scoped to the
 * FAT. Null when neither establishes the quantity. */
export function fatLocalCustomers(fat: Props, drops: FeatureLike[] = []): number | null {
  const saved = parseCustomerCount(fat.total_customers);
  if (saved !== null) return saved;
  const name = deviceId(fat);
  if (!name) return null;
  let count = 0;
  for (const drop of drops) if (String(drop.properties?.fat_name ?? '').trim() === name) count += 1;
  return count > 0 ? count : null;
}

/** Sum of directly served customers over distinct FATs (each counted once,
 * whatever route reached it). Null if any FAT's quantity is unavailable. */
export function aggregateCustomers(fatIds: Iterable<string>, fatsById: Map<string, Props>, drops: FeatureLike[] = []): number | null {
  let total = 0;
  for (const id of new Set(fatIds)) {
    const fat = fatsById.get(id);
    if (!fat) continue;
    const local = fatLocalCustomers(fat, drops);
    if (local === null) return null;
    total += local;
  }
  return total;
}

/** Breadth-first reach over directed edges; terminates on cycles and
 * repeated edges, excludes the start. */
export function reach(start: string, edges: { from: string; to: string }[], reverse: boolean): string[] {
  const next = new Map<string, Set<string>>();
  for (const e of edges) {
    const [a, b] = reverse ? [e.to, e.from] : [e.from, e.to];
    if (!next.has(a)) next.set(a, new Set());
    next.get(a)!.add(b);
  }
  const seen = new Set<string>([start]);
  const order: string[] = [];
  const queue = [start];
  while (queue.length) {
    for (const n of next.get(queue.shift()!) ?? []) {
      if (!seen.has(n)) { seen.add(n); order.push(n); queue.push(n); }
    }
  }
  return order;
}
