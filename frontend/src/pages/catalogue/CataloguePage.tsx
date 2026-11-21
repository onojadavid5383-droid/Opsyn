// ============================================================
// OPSYN — Product catalogue (chunk 2.3; decisions DC-20, DC-21, DC-23)
//   Products        one item each: code, name, unit, rate (exact), category
//   Templates       folders of related products (e.g. a Pole template),
//                   optionally linked to a design feature type: a BOQ then
//                   brings all its items x that feature's count (2.4)
//   Mappings        which product a design feature IS (FAT 1:8 -> product)
//   Length classes  packaging hook for cables, empty until configured
//   Import keywords which imported poles / handholes / manholes are new or existing (C.7)
// Everyone with network.view can read; only holders of catalogue.manage
// (granted by the admin) see the edit controls. The server checks again.
// ============================================================

import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import type {
  CatalogueFeatureTypes, CatalogueProduct, CatalogueTemplate, CatalogueTemplateSummary, FeatureKind, ProductCategory,
} from '@shared';
import { catalogueApi } from '../../api/catalogue.api';
import { Button, DataTable, Input, Modal, Select, Tabs, Textarea, type Column } from '../../components/ui';
import { Page, PageHeader } from '../../components/layout/Page';
import { ImportKeywordsTab } from './ImportKeywordsTab';
import s from './Catalogue.module.css';

type Tab = 'products' | 'templates' | 'mappings' | 'classes' | 'keywords';
const keys = {
  access: ['catalogue', 'access'] as const,
  types: ['catalogue', 'feature-types'] as const,
  products: (q: string, all: boolean) => ['catalogue', 'products', q, all] as const,
  allProducts: ['catalogue', 'products'] as const,
  templates: (all: boolean) => ['catalogue', 'templates', all] as const,
  template: (id: string) => ['catalogue', 'template', id] as const,
  mappings: ['catalogue', 'mappings'] as const,
  classes: ['catalogue', 'length-classes'] as const,
};

const CATEGORY_LABEL: Record<ProductCategory, string> = {
  material: 'Material', labor: 'Labour', consumable: 'Consumable', equipment_rental: 'Equipment rental',
  permit: 'Permit', service: 'Service',
};

const PRODUCT_CLASSES = [
  { value: 'splitters', label: 'Splitters', prefix: 'SPL' },
  { value: 'cables', label: 'Cables', prefix: 'CAB' },
  { value: 'core', label: 'Core and active equipment', prefix: 'CORE' },
  { value: 'distribution', label: 'Distribution equipment', prefix: 'DIST' },
  { value: 'civil', label: 'Civil and support structures', prefix: 'CIV' },
];
const UNITS = [
  { value: 'each', label: 'Unit (pieces)' }, { value: 'm', label: 'Meter (m)' },
  { value: 'kg', label: 'Kilogram (kg)' }, { value: 'km', label: 'Kilometer (km)' },
  { value: 'g', label: 'Gram (g)' }, { value: 'l', label: 'Liter (l)' },

];

function errorText(err: unknown): string | null {
  if (!err) return null;
  const e = err as { status?: number; detail?: unknown; message?: string };
  if (e.status === 403) return "You don't have permission to change the catalogue. Ask an administrator for catalogue access.";
  return typeof e.detail === 'string' ? e.detail : e.message ?? 'The change could not be saved.';
}

const money = (v: string | null) =>
  v == null ? 'No rate' : Number(v).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const qty = (v: string) => Number(v).toLocaleString('en-GB', { maximumFractionDigits: 3 });
const day = (v: string | null) => (v ? new Date(v).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—');

function featureLabel(types: CatalogueFeatureTypes | undefined, kind: FeatureKind | null, type: string | null): string {
  if (!kind || !type) return 'Not linked';
  const label = types?.[kind].find(t => t.value === type)?.label ?? type;
  return `${label} (${kind === 'asset' ? 'device' : 'cable'})`;
}

export default function CataloguePage() {
  const [tab, setTab] = useState<Tab>('products');
  const access = useQuery({ queryKey: keys.access, queryFn: catalogueApi.access });
  const types = useQuery({ queryKey: keys.types, queryFn: catalogueApi.featureTypes });
  const canManage = !!access.data?.can_manage;
  return (
    <Page>
      <PageHeader title="Product catalogue"
        lede="Products with their rates, templates of related products, and the rules that price a design's BOQ." />
      {access.isSuccess && !canManage && (
        <p className={s.note} role="note">You can view the catalogue. Changing it needs catalogue access from an administrator.</p>
      )}
      <Tabs<Tab> label="Catalogue sections" idPrefix="catalogue" value={tab} onChange={setTab} items={[
        { value: 'products', label: 'Products' }, { value: 'templates', label: 'Templates' },
        { value: 'mappings', label: 'Design mappings' }, { value: 'classes', label: 'Cable length classes' },
        { value: 'keywords', label: 'Import keywords' },
      ]} />
      <div id="catalogue-panel" role="tabpanel" aria-labelledby={`catalogue-tab-${tab}`} className={s.panel}>
        {tab === 'products' && <ProductsTab canManage={canManage} canDelete={!!access.data?.can_delete} types={types.data} />}
        {tab === 'templates' && <TemplatesTab canManage={canManage} types={types.data} />}
        {tab === 'mappings' && <MappingsTab canManage={canManage} types={types.data} />}
        {tab === 'classes' && <ClassesTab canManage={canManage} types={types.data} />}
        {tab === 'keywords' && <ImportKeywordsTab canManage={canManage} />}
      </div>
    </Page>
  );
}

// ── Products ─────────────────────────────────────────────────

function ProductsTab({ canManage, canDelete, types }: { canManage: boolean; canDelete: boolean; types?: CatalogueFeatureTypes }) {
  const [q, setQ] = useState('');
  const [all, setAll] = useState(false);
  const [viewing, setViewing] = useState<CatalogueProduct | null>(null);
  const [editing, setEditing] = useState<CatalogueProduct | 'new' | null>(null);
  const list = useQuery({ queryKey: keys.products(q, all), queryFn: () => catalogueApi.products({ q, includeInactive: all }) });
  const columns: Column<CatalogueProduct>[] = [
    { key: 'product_code', header: 'Code', mono: true, mobile: 'title' },
    { key: 'product_name', header: 'Name' },
    { key: 'category', header: 'Category', render: v => CATEGORY_LABEL[v as ProductCategory] ?? v },
    { key: 'unit', header: 'Unit' },
    { key: 'standard_cost', header: 'Rate', numeric: true, render: v => money(v), sortValue: r => Number(r.standard_cost ?? -1) },
    { key: 'rate_updated_at', header: 'Rate set', render: v => day(v) },
    { key: 'is_active', header: 'State', render: v => (v ? 'In use' : 'Retired') },
  ];
  return (
    <>
      <div className={s.toolbar}>
        <Input ariaLabel="Search products" placeholder="Search code or name" value={q} onChange={setQ} />
        <label className={s.check}><input type="checkbox" checked={all} onChange={e => setAll(e.target.checked)} /> Show retired</label>
        {canManage && <Button variant="primary" leftIcon={<Plus size={16} aria-hidden />} onClick={() => setEditing('new')}>New product</Button>}
      </div>
      <DataTable caption="Products" columns={columns} data={list.data ?? []} rowKey={r => r.id} isLoading={list.isLoading}
        emptyTitle="No products yet" emptyMessage={canManage ? 'Add the items your projects use, with their rates.' : undefined}
        onRowClick={r => setViewing(r)} rowLabel={r => r.product_code} />
      {viewing && <ProductDetails product={viewing} canManage={canManage} canDelete={canDelete} onClose={() => setViewing(null)}
        onEdit={() => { setEditing(viewing); setViewing(null); }} />}
      {editing && <ProductDialog product={editing === 'new' ? null : editing} types={types} onClose={() => setEditing(null)}
        onSaved={saved => { setEditing(null); setViewing(saved); }} />}
    </>
  );
}

function ProductDetails({ product, canManage, canDelete, onClose, onEdit }: {
  product: CatalogueProduct; canManage: boolean; canDelete: boolean; onClose: () => void; onEdit: () => void;
}) {
  const qc = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const remove = useMutation({
    mutationFn: () => catalogueApi.deleteProduct(product.id),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: keys.allProducts }); onClose(); },
  });
  const details = [
    ['Name', product.product_name],
    ['Product class', PRODUCT_CLASSES.find(c => c.value === product.product_class)?.label ?? product.product_class ?? 'Not specified'],
    ['Code', product.product_code],
    ['Unit of measurement', UNITS.find(u => u.value === product.unit)?.label ?? product.unit],
    ['Category', CATEGORY_LABEL[product.category] ?? product.category],
    ['Rate per unit', money(product.standard_cost)],
    ['Rate set', day(product.rate_updated_at)],
    ['State', product.is_active ? 'In use' : 'Retired'],
    ['Description', product.description || 'Not specified'],
    ['Supplier', product.supplier || 'Not specified'],
    ['Lead time (days)', product.lead_time_days == null ? 'Not specified' : String(product.lead_time_days)],
    ['Last updated', day(product.updated_at)],
  ];
  return (
    <Modal open onClose={onClose} title={`Product ${product.product_code}`} footer={<>
      {canDelete && !confirmDelete && <Button variant="danger" className={s.actionIcon} aria-label="Delete product" title="Delete product" onClick={() => setConfirmDelete(true)}><Trash2 size={18} aria-hidden /></Button>}
      {canDelete && confirmDelete && <>
        <Button variant="ghost" disabled={remove.isPending} onClick={() => setConfirmDelete(false)}>Cancel deletion</Button>
        <Button variant="danger-solid" loading={remove.isPending} onClick={() => remove.mutate()}>Confirm delete</Button>
      </>}
      {canManage && !confirmDelete && <Button variant="primary" className={s.actionIcon} aria-label="Edit product" title="Edit product" onClick={onEdit}><Pencil size={18} aria-hidden /></Button>}
    </>}>
      {confirmDelete && <p role="alert">Permanently delete {product.product_code}? This cannot be undone. Products linked to BOQs or catalogue rules must be retired instead.</p>}
      {remove.isError && <p className={s.err} role="alert">{errorText(remove.error)}</p>}
      <dl className={s.details}>
        {details.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
    </Modal>
  );
}

function ProductDialog({ product, types, onClose, onSaved }: { product: CatalogueProduct | null; types?: CatalogueFeatureTypes; onClose: () => void; onSaved: (saved: CatalogueProduct) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({
    product_class: product?.product_class ?? '', product_code: product?.product_code ?? '', product_name: product?.product_name ?? '', unit: product?.unit ?? 'each',
    category: (product?.category ?? 'material') as ProductCategory, standard_cost: product?.standard_cost ?? '',
    description: product?.description ?? '', supplier: product?.supplier ?? '', is_active: product?.is_active ?? true,
  });
  const set = (k: keyof typeof f) => (v: string | boolean) => setF(x => ({ ...x, [k]: v }));
  const save = useMutation({
    mutationFn: () => {
      if (!f.product_name.trim() || !f.unit || (!product && !f.product_class)) throw new Error('Enter a product name and select a product class and unit.');
      const body = { ...f, product_class: f.product_class || null, standard_cost: f.standard_cost === '' ? null : f.standard_cost,
                     description: f.description || null, supplier: f.supplier || null };
      return product ? catalogueApi.updateProduct(product.id, body) : catalogueApi.createProduct(body);
    },
    onSuccess: async saved => {
      await qc.cancelQueries({ queryKey: keys.allProducts });
      qc.setQueriesData<CatalogueProduct[]>({ queryKey: keys.allProducts }, old =>
        old?.map(item => item.id === saved.id ? saved : item));
      await qc.invalidateQueries({ queryKey: keys.allProducts });
      if (product) onSaved(saved);
      else onClose();
    },
  });
  return (
    <Modal open onClose={onClose} title={product ? `Edit ${product.product_code}` : 'New product'} footer={<>
      <Button variant="ghost" onClick={onClose}>Cancel</Button>
      <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save product</Button>
    </>}>
      <form className={s.form} aria-label={product ? 'Edit product' : 'New product'} onSubmit={e => { e.preventDefault(); save.mutate(); }}>
        <Input label="Name" value={f.product_name} onChange={set('product_name')} required maxLength={200} />
        <Select label="Product class" value={f.product_class} required={!product} placeholder="Choose a product class"
          options={PRODUCT_CLASSES} onChange={value => setF(x => ({ ...x, product_class: value,
            product_code: product ? x.product_code : `${PRODUCT_CLASSES.find(c => c.value === value)!.prefix}-${crypto.randomUUID().slice(0, 8).toUpperCase()}` }))} />
        <div className={s.pair}>
          <Input label="Code" value={f.product_code} onChange={set('product_code')} readOnly={!product} required maxLength={100}
            hint={!product ? 'Automatically generated from the selected product class.' : undefined} />
          <Select label="Unit of measurement" value={f.unit} onChange={set('unit')} required
            options={UNITS.some(u => u.value === f.unit) ? UNITS : [...UNITS, { value: f.unit, label: f.unit }]} />
        </div>
        <div className={s.pair}>
          <Select label="Category" value={f.category} onChange={set('category')}
            options={(types?.categories ?? Object.keys(CATEGORY_LABEL) as ProductCategory[]).map(c => ({ value: c, label: CATEGORY_LABEL[c] }))} />
          <Input label="Rate per unit" value={f.standard_cost} onChange={set('standard_cost')} inputMode="decimal"
            hint="Exact, up to 2 decimals. Changing it records today's date." />
        </div>
        {product && <label className={s.check}><input type="checkbox" checked={f.is_active} onChange={e => set('is_active')(e.target.checked)} /> In use (untick to retire it)</label>}
        {save.isError && <p className={s.err} role="alert">{errorText(save.error)}</p>}
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}

// ── Templates ────────────────────────────────────────────────

function TemplatesTab({ canManage, types }: { canManage: boolean; types?: CatalogueFeatureTypes }) {
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | 'new' | null>(null);
  const list = useQuery({ queryKey: keys.templates(all), queryFn: () => catalogueApi.templates(all) });
  const columns: Column<CatalogueTemplateSummary>[] = [
    { key: 'name', header: 'Template', mobile: 'title' },
    { key: 'feature_type', header: 'Linked to', render: (_, r) => featureLabel(types, r.feature_kind, r.feature_type) },
    { key: 'items', header: 'Products', numeric: true },
    { key: 'is_active', header: 'State', render: v => (v ? 'In use' : 'Retired') },
  ];
  return (
    <>
      <div className={s.toolbar}>
        <p className={s.help}>A template is a folder of related products. Linked to a design feature type, a BOQ brings all its products for each such feature; unneeded ones are removed there.</p>
        <label className={s.check}><input type="checkbox" checked={all} onChange={e => setAll(e.target.checked)} /> Show retired</label>
        {canManage && <Button variant="primary" leftIcon={<Plus size={16} aria-hidden />} onClick={() => setOpen('new')}>New template</Button>}
      </div>
      <DataTable caption="Templates" columns={columns} data={list.data ?? []} rowKey={r => r.id} isLoading={list.isLoading}
        emptyTitle="No templates yet" onRowClick={r => setOpen(r.id)} rowLabel={r => r.name} />
      {open && <TemplateDialog id={open === 'new' ? null : open} canManage={canManage} types={types} onClose={() => setOpen(null)} />}
    </>
  );
}

interface DraftItem { product_id: string; quantity: string; note: string }

function TemplateDialog({ id, canManage, types, onClose }: { id: string | null; canManage: boolean; types?: CatalogueFeatureTypes; onClose: () => void }) {
  const tpl = useQuery({ queryKey: keys.template(id ?? ''), queryFn: () => catalogueApi.template(id!), enabled: !!id });
  if (id && !tpl.data) return null;
  return <TemplateForm key={id ?? 'new'} tpl={tpl.data ?? null} canManage={canManage} types={types} onClose={onClose} />;
}

function TemplateForm({ tpl, canManage, types, onClose }: { tpl: CatalogueTemplate | null; canManage: boolean; types?: CatalogueFeatureTypes; onClose: () => void }) {
  const qc = useQueryClient();
  const products = useQuery({ queryKey: keys.products('', false), queryFn: () => catalogueApi.products({}) });
  const [name, setName] = useState(tpl?.name ?? '');
  const [description, setDescription] = useState(tpl?.description ?? '');
  const [link, setLink] = useState(tpl?.feature_kind && tpl.feature_type ? `${tpl.feature_kind}:${tpl.feature_type}` : '');
  const [active, setActive] = useState(tpl?.is_active ?? true);
  const [items, setItems] = useState<DraftItem[]>(
    tpl?.items.map(i => ({ product_id: i.product_id, quantity: qty(i.quantity), note: i.note ?? '' })) ?? []);
  const known = useMemo(() => {
    const m = new Map<string, { code: string; name: string; unit: string }>();
    for (const i of tpl?.items ?? []) m.set(i.product_id, { code: i.product_code, name: i.product_name, unit: i.unit });
    for (const p of products.data ?? []) m.set(p.id, { code: p.product_code, name: p.product_name, unit: p.unit });
    return m;
  }, [tpl, products.data]);
  const linkOptions = [{ value: '', label: 'Not linked (load by hand)' },
    ...(types?.asset ?? []).map(t => ({ value: `asset:${t.value}`, label: `Device: ${t.label}` })),
    ...(types?.cable ?? []).map(t => ({ value: `cable:${t.value}`, label: `Cable: ${t.label}` }))];
  const addable = (products.data ?? []).filter(p => !items.some(i => i.product_id === p.id));
  const save = useMutation({
    mutationFn: () => {
      const [kind, type] = link ? link.split(':') : [null, null];
      const body = { name, description: description || null, feature_kind: kind, feature_type: type, is_active: active,
                     items: items.map(i => ({ product_id: i.product_id, quantity: i.quantity.replace(/,/g, ''), note: i.note || null })) };
      return tpl ? catalogueApi.updateTemplate(tpl.id, body) : catalogueApi.createTemplate(body);
    },
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['catalogue'] }); onClose(); },
  });
  const ro = !canManage;
  return (
    <Modal open size="lg" onClose={onClose} title={tpl ? tpl.name : 'New template'} footer={<>
      <Button variant="ghost" onClick={onClose}>{ro ? 'Close' : 'Cancel'}</Button>
      {!ro && <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save template</Button>}
    </>}>
      <form className={s.form} aria-label={tpl ? 'Edit template' : 'New template'} onSubmit={e => { e.preventDefault(); if (!ro) save.mutate(); }}>
        <div className={s.pair}>
          <Input label="Name" value={name} onChange={setName} required maxLength={120} disabled={ro} />
          <Select label="Linked design feature" value={link} onChange={setLink} options={linkOptions} disabled={ro}
            hint="Linked: a BOQ brings these products for every such feature in the design." />
        </div>
        <Textarea label="Description (optional)" value={description} onChange={setDescription} rows={2} maxLength={2000} disabled={ro} />
        <table className={s.items} aria-label="Products in this template">
          <thead><tr><th scope="col">Product</th><th scope="col" className={s.num}>Quantity</th><th scope="col">Note</th>{!ro && <th scope="col"><span className={s.sr}>Remove</span></th>}</tr></thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={4} className={s.help}>No products in this template yet.</td></tr>}
            {items.map((it, n) => {
              const p = known.get(it.product_id);
              return (
                <tr key={it.product_id}>
                  <td><code>{p?.code}</code> {p?.name}</td>
                  <td className={s.num}>
                    <input className={s.cellInput} aria-label={`Quantity of ${p?.code}`} inputMode="decimal" value={it.quantity} disabled={ro}
                      onChange={e => setItems(xs => xs.map((x, k) => (k === n ? { ...x, quantity: e.target.value } : x)))} /> {p?.unit}
                  </td>
                  <td><input className={s.cellInput} aria-label={`Note for ${p?.code}`} value={it.note} disabled={ro} maxLength={500}
                    onChange={e => setItems(xs => xs.map((x, k) => (k === n ? { ...x, note: e.target.value } : x)))} /></td>
                  {!ro && <td><button type="button" className={s.iconBtn} aria-label={`Remove ${p?.code}`}
                    onClick={() => setItems(xs => xs.filter((_, k) => k !== n))}><Trash2 size={15} aria-hidden /></button></td>}
                </tr>
              );
            })}
          </tbody>
        </table>
        {!ro && (
          <Select ariaLabel="Add a product to the template" value="" placeholder="Add a product…"
            onChange={v => v && setItems(xs => [...xs, { product_id: v, quantity: '1', note: '' }])}
            options={addable.map(p => ({ value: p.id, label: `${p.product_code} · ${p.product_name}` }))} />
        )}
        {tpl && !ro && <label className={s.check}><input type="checkbox" checked={active} onChange={e => setActive(e.target.checked)} /> In use (untick to retire it)</label>}
        {save.isError && <p className={s.err} role="alert">{errorText(save.error)}</p>}
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}

// ── Mappings ─────────────────────────────────────────────────

function MappingsTab({ canManage, types }: { canManage: boolean; types?: CatalogueFeatureTypes }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: keys.mappings, queryFn: catalogueApi.mappings });
  const products = useQuery({ queryKey: keys.products('', false), queryFn: () => catalogueApi.products({}) });
  const [f, setF] = useState({ feature: '', fiber: '', attrKey: '', attrValue: '', product: '' });
  const add = useMutation({
    mutationFn: () => {
      const [kind, type] = f.feature.split(':');
      return catalogueApi.createMapping({ feature_kind: kind, feature_type: type, product_id: f.product,
        fiber_count: f.fiber ? Number(f.fiber) : null,
        attribute_match: f.attrKey ? { [f.attrKey]: f.attrValue } : {} });
    },
    onSuccess: () => { void qc.invalidateQueries({ queryKey: keys.mappings }); setF({ feature: '', fiber: '', attrKey: '', attrValue: '', product: '' }); },
  });
  const del = useMutation({ mutationFn: catalogueApi.deleteMapping, onSuccess: () => qc.invalidateQueries({ queryKey: keys.mappings }) });
  const featureOptions = [...(types?.asset ?? []).map(t => ({ value: `asset:${t.value}`, label: `Device: ${t.label}` })),
                          ...(types?.cable ?? []).map(t => ({ value: `cable:${t.value}`, label: `Cable: ${t.label}` }))];
  return (
    <>
      <p className={s.help}>Which product each design feature is. The most specific rule wins: a fibre count or an attribute (e.g. splitter_ratio = 1:8) beats a general rule.</p>
      <DataTable caption="Design mappings" data={list.data ?? []} rowKey={r => r.id} isLoading={list.isLoading}
        emptyTitle="No mappings yet" columns={[
          { key: 'feature_type', header: 'Design feature', render: (_, r) => featureLabel(types, r.feature_kind, r.feature_type) },
          { key: 'fiber_count', header: 'Fibres', numeric: true, render: v => v ?? 'Any' },
          { key: 'attribute_match', header: 'When', render: v => Object.entries(v as object).map(([k, x]) => `${k} = ${x}`).join(', ') || 'Always' },
          { key: 'product_code', header: 'Product', render: (_, r) => <><code>{r.product_code}</code> {r.product_name}</> },
          ...(canManage ? [{ key: 'id', header: '', render: (_: unknown, r: { id: string; product_code: string }) =>
            <button type="button" className={s.iconBtn} aria-label={`Delete mapping to ${r.product_code}`} onClick={() => del.mutate(r.id)}><Trash2 size={15} aria-hidden /></button> }] : []),
        ]} />
      {canManage && (
        <form className={s.inline} aria-label="Add a mapping" onSubmit={e => { e.preventDefault(); add.mutate(); }}>
          <Select label="Design feature" value={f.feature} onChange={v => setF(x => ({ ...x, feature: v }))} options={featureOptions} placeholder="Choose…" />
          <Input label="Fibres (optional)" value={f.fiber} onChange={v => setF(x => ({ ...x, fiber: v }))} inputMode="numeric" />
          <Input label="Attribute (optional)" value={f.attrKey} onChange={v => setF(x => ({ ...x, attrKey: v }))} placeholder="splitter_ratio" />
          <Input label="Equals" value={f.attrValue} onChange={v => setF(x => ({ ...x, attrValue: v }))} placeholder="1:8" />
          <Select label="Product" value={f.product} onChange={v => setF(x => ({ ...x, product: v }))} placeholder="Choose…"
            options={(products.data ?? []).map(p => ({ value: p.id, label: `${p.product_code} · ${p.product_name}` }))} />
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!f.feature || !f.product}>Add mapping</Button>
          {add.isError && <p className={s.err} role="alert">{errorText(add.error)}</p>}
        </form>
      )}
    </>
  );
}

// ── Cable length classes (DC-23) ─────────────────────────────

function ClassesTab({ canManage, types }: { canManage: boolean; types?: CatalogueFeatureTypes }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: keys.classes, queryFn: catalogueApi.lengthClasses });
  const products = useQuery({ queryKey: keys.products('', false), queryFn: () => catalogueApi.products({}) });
  const [f, setF] = useState({ category: '', fiber: '', max: '', spare: '0', product: '' });
  const add = useMutation({
    mutationFn: () => catalogueApi.createLengthClass({ cable_category: f.category, fiber_count: f.fiber ? Number(f.fiber) : null,
      max_length_m: f.max === '' ? null : f.max, min_spare_m: f.spare || '0', product_id: f.product }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: keys.classes }); setF(x => ({ ...x, max: '', product: '' })); },
  });
  const del = useMutation({ mutationFn: catalogueApi.deleteLengthClass, onSuccess: () => qc.invalidateQueries({ queryKey: keys.classes }) });
  const cable = (v: string) => types?.cable.find(t => t.value === v)?.label ?? v;
  return (
    <>
      <p className={s.help}>A cable run uses the smallest piece that fits its actual route length plus the minimum spare allowance. Other engineering allowances are not added again. Runs are never split. Leave the length empty to configure the fallback product in meters, with its own minimum spare. Runs beyond the available sizes use that product and show a BOQ notification. Configure a fallback for each cable and fibre group. Fixed-length products must use pieces; fallback products must use meters.</p>
      <DataTable caption="Cable length classes" data={list.data ?? []} rowKey={r => r.id} isLoading={list.isLoading}
        emptyTitle="No length classes" emptyMessage="Cables are counted in metres until classes are set." columns={[
          { key: 'cable_category', header: 'Cable', render: v => cable(v) },
          { key: 'fiber_count', header: 'Fibres', numeric: true, render: v => v ?? 'Any' },
          { key: 'max_length_m', header: 'Up to', numeric: true, render: v => (v == null ? 'Bulk, per metre' : `${qty(v)} m`) },
          { key: 'min_spare_m', header: 'Min. spare', numeric: true, render: v => `${qty(v)} m` },
          { key: 'product_code', header: 'Product', render: (_, r) => <><code>{r.product_code}</code> {r.product_name}</> },
          ...(canManage ? [{ key: 'id', header: '', render: (_: unknown, r: { id: string; product_code: string }) =>
            <button type="button" className={s.iconBtn} aria-label={`Delete length class ${r.product_code}`} onClick={() => del.mutate(r.id)}><Trash2 size={15} aria-hidden /></button> }] : []),
        ]} />
      {canManage && (
        <form className={s.inline} aria-label="Add a length class" onSubmit={e => { e.preventDefault(); add.mutate(); }}>
          <Select label="Cable" value={f.category} onChange={v => setF(x => ({ ...x, category: v }))} placeholder="Choose…"
            options={(types?.cable ?? []).map(t => ({ value: t.value, label: t.label }))} />
          <Input label="Fibres (optional)" value={f.fiber} onChange={v => setF(x => ({ ...x, fiber: v }))} inputMode="numeric" />
          <Input label="Up to (m)" value={f.max} onChange={v => setF(x => ({ ...x, max: v, product: '' }))} inputMode="decimal" placeholder="empty = bulk" />
          <Input label="Min. spare (m)" value={f.spare} onChange={v => setF(x => ({ ...x, spare: v }))} inputMode="decimal" />
          <Select label="Product" value={f.product} onChange={v => setF(x => ({ ...x, product: v }))} placeholder="Choose…"
            options={(products.data ?? []).map(p => ({ value: p.id, label: `${p.product_code} · ${p.product_name}` }))} />
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!f.category || !f.product}>Add class</Button>
          {add.isError && <p className={s.err} role="alert">{errorText(add.error)}</p>}
        </form>
      )}
    </>
  );
}
