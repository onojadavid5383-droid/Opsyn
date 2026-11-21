import { beforeEach, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CataloguePage from '../pages/catalogue/CataloguePage';
import { catalogueApi } from '../api/catalogue.api';

const { access, deleteProduct } = vi.hoisted(() => ({ access: vi.fn(), deleteProduct: vi.fn() }));
vi.mock('../api/catalogue.api', () => ({ catalogueApi: {
  access,
  deleteProduct,
  updateProduct: vi.fn(),
  featureTypes: vi.fn().mockResolvedValue({}),
  products: vi.fn().mockResolvedValue([{
    id: 'p1', product_code: 'CAB-123', product_name: 'Box-to-Box cable 100m', product_class: 'cables',
    unit: 'each', category: 'material', standard_cost: '1500.00', rate_updated_at: null,
    description: 'Outdoor cable', supplier: 'Cable supplier', lead_time_days: 0,
    is_active: true, updated_at: '2026-11-09T00:00:00Z',
  }]),
} }));

beforeEach(() => { access.mockResolvedValue({ can_manage: true, can_delete: false }); deleteProduct.mockReset(); });

function renderPage() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <CataloguePage />
  </QueryClientProvider>);
}

it('opens product details first and opens the edit form only through Edit product', async () => {
  renderPage();
  await userEvent.click(await screen.findByText('CAB-123'));
  const details = screen.getByRole('dialog', { name: 'Product CAB-123' });
  expect(within(details).getByText('Outdoor cable')).toBeInTheDocument();
  expect(within(details).getByText('Cable supplier')).toBeInTheDocument();
  expect(within(details).getByText('0')).toBeInTheDocument();
  expect(within(details).queryByRole('textbox')).not.toBeInTheDocument();
  expect(within(details).queryByRole('button', { name: 'Delete product' })).not.toBeInTheDocument();
  await userEvent.click(within(details).getByRole('button', { name: 'Edit product' }));
  expect(screen.getByRole('form', { name: 'Edit product' })).toBeInTheDocument();
  expect(screen.getByLabelText(/^Name/)).toHaveValue('Box-to-Box cable 100m');
});

it('lets viewers open details without offering edit controls', async () => {
  access.mockResolvedValue({ can_manage: false });
  renderPage();
  await userEvent.click(await screen.findByText('CAB-123'));
  expect(screen.getByRole('dialog', { name: 'Product CAB-123' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Edit product' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Delete product' })).not.toBeInTheDocument();
});

it('shows saved edits in details, the list, and the reopened edit form', async () => {
  const original = (await catalogueApi.products({}))[0];
  const saved = { ...original, product_name: 'Updated cable', standard_cost: '2000.00' };
  vi.mocked(catalogueApi.updateProduct).mockResolvedValue(saved);
  renderPage();
  await userEvent.click(await screen.findByText('CAB-123'));
  await userEvent.click(screen.getByRole('button', { name: 'Edit product' }));
  await userEvent.clear(screen.getByLabelText(/^Name/));
  await userEvent.type(screen.getByLabelText(/^Name/), saved.product_name);
  await userEvent.clear(screen.getByLabelText('Rate per unit'));
  await userEvent.type(screen.getByLabelText('Rate per unit'), saved.standard_cost);
  vi.mocked(catalogueApi.products).mockResolvedValue([saved]);
  await userEvent.click(screen.getByRole('button', { name: 'Save product' }));
  const details = await screen.findByRole('dialog', { name: 'Product CAB-123' });
  expect(within(details).getByText('Updated cable')).toBeInTheDocument();
  expect(within(details).getByText('2,000.00')).toBeInTheDocument();
  expect(catalogueApi.updateProduct).toHaveBeenCalledWith('p1', expect.objectContaining({ product_name: 'Updated cable', standard_cost: '2000.00' }));
  await userEvent.click(within(details).getByRole('button', { name: 'Edit product' }));
  expect(screen.getByLabelText(/^Name/)).toHaveValue('Updated cable');
  expect(screen.getByLabelText('Rate per unit')).toHaveValue('2000.00');
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(screen.getByText('Updated cable')).toBeInTheDocument();
  vi.mocked(catalogueApi.products).mockResolvedValue([original]);
});

it('requires confirmation for admin deletion and closes details after success', async () => {
  access.mockResolvedValue({ can_manage: true, can_delete: true });
  deleteProduct.mockResolvedValue({ deleted: 'p1' });
  renderPage();
  await userEvent.click(await screen.findByText('CAB-123'));
  await userEvent.click(screen.getByRole('button', { name: 'Delete product' }));
  expect(deleteProduct).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', { name: 'Cancel deletion' }));
  expect(deleteProduct).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', { name: 'Delete product' }));
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }));
  expect(deleteProduct).toHaveBeenCalledWith('p1');
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('shows deletion conflicts and keeps the product details open', async () => {
  access.mockResolvedValue({ can_manage: true, can_delete: true });
  deleteProduct.mockRejectedValue({ status: 409, detail: 'Product is in use. Retire it instead.' });
  renderPage();
  await userEvent.click(await screen.findByText('CAB-123'));
  await userEvent.click(screen.getByRole('button', { name: 'Delete product' }));
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }));
  expect(await screen.findByText('Product is in use. Retire it instead.')).toBeInTheDocument();
  expect(screen.getByRole('dialog')).toBeInTheDocument();
});
