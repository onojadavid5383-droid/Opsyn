// ============================================================
// Underground catalogue page (underground plan Phase 9, P9-E05 / P9-S02 in jsdom):
//   - viewers see the catalogue without any editing control; managers get the forms
//   - mapping a cost item posts the item code and the product only (never a rate: P6-S03)
//   - saving an optical spec posts typed numbers; the page shows preliminary without an active spec
//   - deactivate, not delete
// Mocked APIs; the reload-persists journey and the "completed run unchanged" check are Playwright (testing session).
// ============================================================

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

vi.mock('../api/fttx-designer.api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../api/fttx-designer.api')>();
  return { ...real, fttxDesignerApi: { getCivilCatalogue: vi.fn(), getOpticalSpecs: vi.fn(), createCatalogueItem: vi.fn(),
    updateCatalogueItem: vi.fn(), deactivateCatalogueItem: vi.fn(), saveOpticalSpec: vi.fn(), retireOpticalSpec: vi.fn() } };
});
vi.mock('../api/catalogue.api', () => ({ catalogueApi: { access: vi.fn(), products: vi.fn() } }));

import { fttxDesignerApi } from '../api/fttx-designer.api';
import { catalogueApi } from '../api/catalogue.api';
import FttxCataloguePage from '../pages/fttx-designer/FttxCataloguePage';

const api = vi.mocked(fttxDesignerApi);
const cat = vi.mocked(catalogueApi);

const CATALOGUE = {
  chambers: [{ id: 'c1', code: 'HH-M', name: 'Medium handhole', kind: 'handhole', size_class: 'MEDIUM',
               internal_length_mm: 900, internal_width_mm: 800, internal_depth_mm: 700,
               device_slots: 4, duct_entries: 6, reserve_pct: 25, is_active: true },
             { id: 'c2', code: 'HH-OLD', kind: 'handhole', size_class: 'SMALL', device_slots: 2, reserve_pct: 25, is_active: false }],
  ducts: [], cost_items: [], source: 'tenant' as const, currency: 'NGN',
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><FttxCataloguePage /></QueryClientProvider>);
}

beforeEach(() => {
  vi.clearAllMocks();
  api.getCivilCatalogue.mockResolvedValue(CATALOGUE as never);
  api.getOpticalSpecs.mockResolvedValue({ specs: [], active: null, mode: 'preliminary' });
  cat.products.mockResolvedValue([{ id: 'p1', product_code: 'TR-01', product_name: 'Trench', standard_cost: '45.50' }] as never);
});

it('viewers see the catalogue without editing controls', async () => {
  cat.access.mockResolvedValue({ can_manage: false, can_delete: false });
  renderPage();
  await screen.findByText('HH-M');
  expect(screen.getByText(/View only/)).toBeInTheDocument();
  expect(screen.getByText(/optical results are preliminary/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Add chamber type|Save as the active spec|Deactivate|Edit HH-M/ })).toBeNull();
});

it('a cost item is mapped to a product, never given a rate', async () => {
  cat.access.mockResolvedValue({ can_manage: true, can_delete: true });
  api.createCatalogueItem.mockResolvedValue({});
  renderPage();
  await waitFor(() => expect(cat.products).toHaveBeenCalled());
  await userEvent.click(await screen.findByRole('combobox', { name: /Product for Trench and duct laying \(pulled cable\)/ }));
  await userEvent.click(await screen.findByRole('option', { name: /TR-01/ }));
  await waitFor(() => expect(api.createCatalogueItem).toHaveBeenCalledWith('cost-items', { item_code: 'TRENCH_DUCT', product_id: 'p1' }));
});

it('an optical spec is saved with typed numbers', async () => {
  cat.access.mockResolvedValue({ can_manage: true, can_delete: true });
  api.saveOpticalSpec.mockResolvedValue({});
  renderPage();
  await userEvent.type(await screen.findByLabelText('Code'), 'OS-1');
  await userEvent.type(screen.getAllByLabelText('Name')[0], 'Datasheets');
  await userEvent.click(screen.getByRole('button', { name: 'Save as the active spec' }));
  await waitFor(() => expect(api.saveOpticalSpec).toHaveBeenCalled());
  const body = api.saveOpticalSpec.mock.calls[0][0] as Record<string, unknown>;
  expect(body).toMatchObject({ code: 'OS-1', name: 'Datasheets', optical_budget_class: 'B+', olt_launch_power_dbm: 5 });
  expect(typeof body.splitter_1x9_local_db).toBe('number');
});

it('only active types can be deactivated', async () => {
  cat.access.mockResolvedValue({ can_manage: true, can_delete: true });
  api.deactivateCatalogueItem.mockResolvedValue({});
  renderPage();
  await screen.findByText('HH-OLD');
  const buttons = screen.getAllByRole('button', { name: 'Deactivate' });
  expect(buttons).toHaveLength(1);
  await userEvent.click(buttons[0]);
  await waitFor(() => expect(api.deactivateCatalogueItem).toHaveBeenCalledWith('chambers', 'c1'));
});

it('updates an existing chamber with its editable fields and reloads the catalogue', async () => {
  cat.access.mockResolvedValue({ can_manage: true, can_delete: true });
  api.updateCatalogueItem.mockImplementation(async () => {
    api.getCivilCatalogue.mockResolvedValue({
      ...CATALOGUE,
      chambers: [{ ...CATALOGUE.chambers[0], internal_length_mm: 1200 }, CATALOGUE.chambers[1]],
    });
    return {};
  });
  renderPage();
  await userEvent.click(await screen.findByRole('button', { name: 'Edit HH-M' }));
  const length = screen.getByLabelText('Length (mm)');
  expect(length).toHaveValue(900);
  await userEvent.clear(length);
  await userEvent.type(length, '1200');
  await userEvent.click(screen.getByRole('button', { name: 'Save chamber changes' }));
  expect(await screen.findByText('1200 x 800 x 700')).toBeInTheDocument();
  expect(api.updateCatalogueItem).toHaveBeenCalledWith('chambers', 'c1', {
    name: 'Medium handhole', internal_length_mm: 1200, internal_width_mm: 800, internal_depth_mm: 700,
    device_slots: 4, duct_entries: 6, reserve_pct: 25, product_id: null,
  });
});
