// ============================================================
// OPSYN — FttxCataloguePage (underground plan Phase 9, P9-E05)
// The tenant's underground design catalogue:
//   optical equipment spec   one active spec; without it every optical result is preliminary
//   construction cost items  each civil-works item bought as a product (its rate is the product's price)
//   chamber and duct types   the sizes the engine designs with (deactivated, never deleted)
// Everyone with FTTx view sees it; editing controls show for catalogue managers only. The server checks every
// write (catalogue.manage); the page is a convenience, not a gate.
// ============================================================
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fttxDesignerApi, FTTX_COST_ITEMS } from '../../api/fttx-designer.api';
import { catalogueApi } from '../../api/catalogue.api';
import { Badge, Button, Input, Select } from '../../components/ui';
import type { ApiError } from '../../api/client';

const SPEC_FIELDS: [string, string, number, number, number][] = [
  ['olt_launch_power_dbm', 'OLT launch power (dBm)', -10, 15, 0.1],
  ['atten_1310_db_per_km', 'Attenuation 1310 nm (dB/km)', 0.1, 1.5, 0.01],
  ['atten_1490_db_per_km', 'Attenuation 1490 nm (dB/km)', 0.1, 1.5, 0.01],
  ['splice_loss_db', 'Splice loss (dB)', 0, 1, 0.01], ['connector_loss_db', 'Connector loss (dB)', 0, 2, 0.01],
  ['engineering_margin_db', 'Engineering margin (dB)', 0, 10, 0.1],
  ['splitter_1x2_db', 'Splitter 1x2 (dB)', 0, 10, 0.1], ['splitter_1x8_db', 'Splitter 1x8 (dB)', 0, 25, 0.1],
  ['splitter_1x9_cascade_db', 'Splitter 1x9 cascade port (dB)', 0, 10, 0.1],
  ['splitter_1x9_local_db', 'Splitter 1x9 local port (dB)', 0, 25, 0.1],
];
const SPEC_DEFAULTS: Record<string, string> = {
  code: '', name: '', optical_budget_class: 'B+', olt_launch_power_dbm: '5', atten_1310_db_per_km: '0.35',
  atten_1490_db_per_km: '0.25', splice_loss_db: '0.05', connector_loss_db: '0.3', engineering_margin_db: '2',
  splitter_1x2_db: '3.6', splitter_1x8_db: '10.5', splitter_1x9_cascade_db: '2.1', splitter_1x9_local_db: '16.3',
};
const CHAMBER_DEFAULTS: Record<string, string> = {
  code: '', name: '', kind: 'handhole', size_class: 'MEDIUM', internal_length_mm: '900', internal_width_mm: '900',
  internal_depth_mm: '900', device_slots: '4', duct_entries: '6', reserve_pct: '25', product_id: '',
};
const DUCT_DEFAULTS: Record<string, string> = {
  code: '', name: '', material: 'HDPE', internal_diameter_mm: '41', external_diameter_mm: '50', ways: '4',
  permissible_fill_pct: '40', product_id: '',
};
const TEXT_FIELDS = new Set(['code', 'name', 'kind', 'size_class', 'material', 'optical_budget_class', 'product_id']);

function toBody(form: Record<string, string>) {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(form)) {
    if (k === 'product_id') { if (v) out[k] = v; continue; }
    out[k] = TEXT_FIELDS.has(k) ? v.trim() : Number(v);
  }
  return out;
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return <section style={{ display: 'grid', gap: 10 }} aria-labelledby={`h-${title}`}>
    <h2 id={`h-${title}`}>{title}</h2>{note && <p style={{ margin: 0, fontSize: 13 }}>{note}</p>}{children}
  </section>;
}

export default function FttxCataloguePage() {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const access = useQuery({ queryKey: ['catalogue', 'access'], queryFn: catalogueApi.access });
  const canManage = Boolean(access.data?.can_manage);
  const civil = useQuery({ queryKey: ['fttx-designer', 'catalogue'], queryFn: fttxDesignerApi.getCivilCatalogue });
  const optical = useQuery({ queryKey: ['fttx-designer', 'optical-specs'], queryFn: fttxDesignerApi.getOpticalSpecs });
  const products = useQuery({ queryKey: ['catalogue', 'products', 'fttx'], queryFn: () => catalogueApi.products({}),
                              enabled: canManage });
  const productOptions = [{ label: 'No product', value: '' },
    ...(products.data ?? []).map(p => ({ label: `${p.product_code} · ${p.product_name}${p.standard_cost ? ` (${p.standard_cost})` : ''}`, value: p.id }))];

  const [spec, setSpec] = useState(SPEC_DEFAULTS);
  const [chamber, setChamber] = useState(CHAMBER_DEFAULTS);
  const [editingChamberId, setEditingChamberId] = useState<string | null>(null);
  const resetChamber = () => {
    setEditingChamberId(null);
    setChamber(CHAMBER_DEFAULTS);
  };
  const editChamber = (row: Record<string, unknown> & { id: string }) => {
    setError(null);
    setEditingChamberId(row.id);
    setChamber(Object.fromEntries(Object.keys(CHAMBER_DEFAULTS).map(key => [key, String(row[key] ?? '')])));
  };
  const [duct, setDuct] = useState(DUCT_DEFAULTS);
  const refresh = () => { setError(null); qc.invalidateQueries({ queryKey: ['fttx-designer'] }); };
  const fail = (e: ApiError) => setError(typeof e?.detail === 'string' ? e.detail : 'The change was refused.');

  const saveSpec = useMutation({ mutationFn: () => fttxDesignerApi.saveOpticalSpec(toBody(spec)), onSuccess: () => { setSpec(SPEC_DEFAULTS); refresh(); }, onError: fail });
  const retireSpec = useMutation({ mutationFn: fttxDesignerApi.retireOpticalSpec, onSuccess: refresh, onError: fail });
  const saveChamber = useMutation({
    mutationFn: () => {
      const body = toBody(chamber);
      if (!editingChamberId) return fttxDesignerApi.createCatalogueItem('chambers', body);
      delete body.code;
      delete body.kind;
      delete body.size_class;
      return fttxDesignerApi.updateCatalogueItem('chambers', editingChamberId, {
        ...body, product_id: chamber.product_id || null,
      });
    },
    onSuccess: () => { resetChamber(); refresh(); },
    onError: fail,
  });
  const addDuct = useMutation({ mutationFn: () => fttxDesignerApi.createCatalogueItem('ducts', toBody(duct)), onSuccess: () => { setDuct(DUCT_DEFAULTS); refresh(); }, onError: fail });
  const deactivate = useMutation({ mutationFn: ({ kind, id }: { kind: 'chambers' | 'ducts' | 'cost-items'; id: string }) =>
    fttxDesignerApi.deactivateCatalogueItem(kind, id), onSuccess: refresh, onError: fail });
  const setCost = useMutation({
    mutationFn: ({ code, productId }: { code: string; productId: string }) => {
      const existing = civil.data?.cost_items.find(c => c.item_code === code);
      if (existing && !productId) return fttxDesignerApi.deactivateCatalogueItem('cost-items', existing.id);
      if (existing) return fttxDesignerApi.updateCatalogueItem('cost-items', existing.id, { product_id: productId, is_active: true });
      return fttxDesignerApi.createCatalogueItem('cost-items', { item_code: code, product_id: productId });
    },
    onSuccess: refresh, onError: fail,
  });

  const active = optical.data?.active;
  const field = (form: Record<string, string>, set: (f: Record<string, string>) => void, key: string, label: string,
                 extra: { min?: number; max?: number; step?: number } = {}) =>
    <Input key={key} label={label} value={form[key]} onChange={v => set({ ...form, [key]: v })}
           type={TEXT_FIELDS.has(key) ? 'text' : 'number'} {...extra} disabled={!canManage} />;

  return <div style={{ display: 'grid', gap: 28, padding: 16, maxWidth: 1100 }}>
    <header><h1>Underground catalogue</h1>
      <p>What the underground design engine designs and prices with. {canManage ? '' : 'View only: catalogue managers can edit.'}</p>
      {error && <p role="alert" style={{ color: 'var(--danger, #c0392b)' }}>{error}</p>}
    </header>

    <Section title="Optical equipment spec" note="Runs traced without an active spec are preliminary and can't be approved.">
      <p><Badge variant={optical.data?.mode === 'final' ? 'resolved' : 'warning'} dot>
        {optical.data?.mode === 'final' ? `Active: ${active?.code} · ${active?.name}` : 'No active spec: optical results are preliminary'}
      </Badge></p>
      {canManage && <>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
          {field(spec, setSpec, 'code', 'Code')}{field(spec, setSpec, 'name', 'Name')}
          <Select label="Budget class" value={spec.optical_budget_class} onChange={v => setSpec({ ...spec, optical_budget_class: v })}
                  options={['B+', 'C+', 'D'].map(c => ({ label: c, value: c }))} />
          {SPEC_FIELDS.map(([k, label, min, max, step]) => field(spec, setSpec, k, label, { min, max, step }))}
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <Button variant="primary" onClick={() => saveSpec.mutate()} disabled={saveSpec.isPending || !spec.code || !spec.name}>Save as the active spec</Button>
          {active && <Button variant="secondary" onClick={() => retireSpec.mutate()} disabled={retireSpec.isPending}>Retire the active spec</Button>}
        </div>
      </>}
    </Section>

    <Section title="Construction cost items" note={`Each item's rate is its product's standard cost (${civil.data?.currency ?? 'tenant currency'}). Rates change on the product; finished runs keep the rates they were costed with.`}>
      <div style={{ overflowX: 'auto' }}><table aria-label="Construction cost items"><thead><tr><th>Item</th><th>Product</th><th>Rate</th></tr></thead>
        <tbody>{FTTX_COST_ITEMS.map(([code, label]) => {
          const row = civil.data?.cost_items.find(c => c.item_code === code && c.is_active);
          return <tr key={code}><td>{label}</td>
            <td>{canManage
              ? <Select ariaLabel={`Product for ${label}`} value={row?.product_id ?? ''} options={productOptions}
                        onChange={v => setCost.mutate({ code, productId: v })} />
              : row ? `${row.product_code} · ${row.product_name}` : 'Not set'}</td>
            <td>{row?.standard_cost ?? '—'}</td></tr>;
        })}</tbody></table></div>
    </Section>

    <Section title="Chamber types" note={civil.data?.source === 'default' ? 'No tenant types yet: runs use the planning defaults.' : undefined}>
      <div style={{ overflowX: 'auto' }}><table aria-label="Chamber types"><thead><tr><th>Code</th><th>Kind</th><th>Size</th><th>Internal L x W x D (mm)</th><th>Slots</th><th>Reserve %</th><th>Status</th><th /></tr></thead>
        <tbody>{(civil.data?.chambers ?? []).map(c => <tr key={c.id}><td>{c.code}</td><td>{String(c.kind)}</td><td>{String(c.size_class)}</td>
          <td>{[c.internal_length_mm, c.internal_width_mm, c.internal_depth_mm].join(' x ')}</td>
          <td>{String(c.device_slots)}</td><td>{String(c.reserve_pct)}</td><td>{c.is_active ? 'active' : 'inactive'}</td>
          <td>{canManage && c.is_active && <>
            <Button size="sm" variant="ghost" disabled={saveChamber.isPending || deactivate.isPending}
              onClick={() => editChamber(c)}>Edit {c.code}</Button>
            <Button size="sm" variant="ghost" disabled={saveChamber.isPending || deactivate.isPending || editingChamberId === c.id}
              onClick={() => deactivate.mutate({ kind: 'chambers', id: c.id })}>Deactivate</Button>
          </>}</td></tr>)}
        </tbody></table></div>
      {canManage && <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
        {editingChamberId ? <h3>Editing {chamber.code}</h3> : <>
          {field(chamber, setChamber, 'code', 'Code')}
          <Select label="Kind" value={chamber.kind} onChange={v => setChamber({ ...chamber, kind: v })} options={[{ label: 'Handhole', value: 'handhole' }, { label: 'Manhole', value: 'manhole' }]} />
          <Select label="Size class" value={chamber.size_class} onChange={v => setChamber({ ...chamber, size_class: v })} options={['SMALL', 'MEDIUM', 'LARGE'].map(v => ({ label: v, value: v }))} />
        </>}
        {field(chamber, setChamber, 'name', 'Name')}
        {field(chamber, setChamber, 'internal_length_mm', 'Length (mm)', { min: 200, max: 10000, step: 1 })}
        {field(chamber, setChamber, 'internal_width_mm', 'Width (mm)', { min: 200, max: 10000, step: 1 })}
        {field(chamber, setChamber, 'internal_depth_mm', 'Depth (mm)', { min: 200, max: 10000, step: 1 })}
        {field(chamber, setChamber, 'device_slots', 'Device slots', { min: 0, max: 64, step: 1 })}
        {field(chamber, setChamber, 'duct_entries', 'Duct entries', { min: 1, max: 64, step: 1 })}
        {field(chamber, setChamber, 'reserve_pct', 'Reserve (%)', { min: 0, max: 90, step: 1 })}
        <Select label="Product" value={chamber.product_id} onChange={v => setChamber({ ...chamber, product_id: v })} options={productOptions} />
        <Button variant="primary" onClick={() => saveChamber.mutate()}
          disabled={saveChamber.isPending || !chamber.code.trim() || !chamber.name.trim()}>
          {editingChamberId ? 'Save chamber changes' : 'Add chamber type'}
        </Button>
        {editingChamberId && <Button variant="secondary" disabled={saveChamber.isPending}
          onClick={() => { resetChamber(); setError(null); }}>Cancel chamber edit</Button>}
      </div>}
    </Section>

    <Section title="Duct types">
      <div style={{ overflowX: 'auto' }}><table aria-label="Duct types"><thead><tr><th>Code</th><th>Material</th><th>Ways</th><th>ID / OD (mm)</th><th>Fill %</th><th>Status</th><th /></tr></thead>
        <tbody>{(civil.data?.ducts ?? []).map(d => <tr key={d.id}><td>{d.code}</td><td>{String(d.material)}</td><td>{String(d.ways)}</td>
          <td>{String(d.internal_diameter_mm)} / {String(d.external_diameter_mm)}</td><td>{String(d.permissible_fill_pct)}</td>
          <td>{d.is_active ? 'active' : 'inactive'}</td>
          <td>{canManage && d.is_active && <Button size="sm" variant="ghost" onClick={() => deactivate.mutate({ kind: 'ducts', id: d.id })}>Deactivate</Button>}</td></tr>)}
        </tbody></table></div>
      {canManage && <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
        {field(duct, setDuct, 'code', 'Code')}{field(duct, setDuct, 'name', 'Name')}
        <Select label="Material" value={duct.material} onChange={v => setDuct({ ...duct, material: v })} options={['HDPE', 'uPVC', 'GI', 'Microduct'].map(v => ({ label: v, value: v }))} />
        {field(duct, setDuct, 'internal_diameter_mm', 'Inside diameter (mm)', { min: 1, max: 500, step: 0.1 })}
        {field(duct, setDuct, 'external_diameter_mm', 'Outside diameter (mm)', { min: 1, max: 600, step: 0.1 })}
        {field(duct, setDuct, 'ways', 'Ways', { min: 1, max: 48, step: 1 })}
        {field(duct, setDuct, 'permissible_fill_pct', 'Permissible fill (%)', { min: 1, max: 100, step: 1 })}
        <Select label="Product" value={duct.product_id} onChange={v => setDuct({ ...duct, product_id: v })} options={productOptions} />
        <Button variant="primary" onClick={() => addDuct.mutate()} disabled={addDuct.isPending || !duct.code || !duct.name}>Add duct type</Button>
      </div>}
    </Section>
  </div>;
}
