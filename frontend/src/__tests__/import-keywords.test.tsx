// Chunk C.7 (DC-32): each organisation's import keywords, managed in the product catalogue.
import { beforeEach, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CataloguePage from '../pages/catalogue/CataloguePage';

const api = vi.hoisted(() => ({
  access: vi.fn(), importKeywords: vi.fn(), saveImportKeywords: vi.fn(), removeImportKeywords: vi.fn(),
}));
vi.mock('../api/catalogue.api', () => ({ catalogueApi: {
  ...api, featureTypes: vi.fn().mockResolvedValue({}), products: vi.fn().mockResolvedValue([]),
} }));

const none = (layer_key: string, label: string) => ({ layer_key, label, attribute: null, new_keywords: [],
  existing_keywords: [], code_attribute: null, updated_at: null, updated_by: null });
const pole = { layer_key: 'pole', label: 'Poles', attribute: 'Status', new_keywords: ['Proposed'],
  existing_keywords: ['Existing'], code_attribute: 'PoleID', updated_at: '2026-11-18T10:00:00Z', updated_by: 'admin' };

beforeEach(() => {
  Object.values(api).forEach(f => f.mockReset());
  api.access.mockResolvedValue({ can_manage: true, can_delete: false });
  api.importKeywords.mockResolvedValue([pole, none('handhole', 'Handholes'), none('manhole', 'Manholes')]);
});

async function openTab() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <CataloguePage />
  </QueryClientProvider>);
  await userEvent.click(await screen.findByRole('tab', { name: 'Import keywords' }));
}

it('shows each layer, with or without keywords, and no homepass layer', async () => {
  await openTab();
  const poles = await screen.findByRole('region', { name: 'Poles' });
  expect(within(poles).getByText('Status')).toBeInTheDocument();
  expect(within(poles).getByText('Proposed')).toBeInTheDocument();
  expect(within(poles).getByText('PoleID')).toBeInTheDocument();
  expect(within(screen.getByRole('region', { name: 'Handholes' })).getByText(/imported without being classified/)).toBeInTheDocument();
  expect(screen.queryByRole('region', { name: /Homepass/ })).not.toBeInTheDocument();
});

it('saves a layer\'s keywords as lists and shows the server\'s refusal in words', async () => {
  api.saveImportKeywords.mockRejectedValueOnce({ status: 422, detail: "A keyword can't mean both new and existing: built" });
  api.saveImportKeywords.mockResolvedValueOnce({ ...none('handhole', 'Handholes'), attribute: 'state' });
  await openTab();
  const hh = await screen.findByRole('region', { name: 'Handholes' });
  await userEvent.click(within(hh).getByRole('button', { name: 'Set keywords' }));
  await userEvent.type(within(hh).getByLabelText('Attribute that says new or existing'), 'state');
  await userEvent.type(within(hh).getByLabelText(/Keywords meaning new/), 'planned, built');
  await userEvent.type(within(hh).getByLabelText(/Keywords meaning existing/), 'built');
  await userEvent.type(within(hh).getByLabelText(/asset code/), 'code');
  await userEvent.click(within(hh).getByRole('button', { name: 'Save' }));
  expect(api.saveImportKeywords).toHaveBeenCalledWith('handhole', { attribute: 'state', code_attribute: 'code',
    new_keywords: ['planned', 'built'], existing_keywords: ['built'] });
  expect(await within(hh).findByRole('alert')).toHaveTextContent("can't mean both new and existing: built");
  await userEvent.clear(within(hh).getByLabelText(/Keywords meaning new/));
  await userEvent.type(within(hh).getByLabelText(/Keywords meaning new/), 'planned');
  await userEvent.click(within(hh).getByRole('button', { name: 'Save' }));
  expect(api.saveImportKeywords).toHaveBeenLastCalledWith('handhole', expect.objectContaining({ new_keywords: ['planned'] }));
  expect(await within(hh).findByRole('button', { name: 'Set keywords' })).toBeInTheDocument();     // form closed
});

it('offers no edit controls without catalogue access', async () => {
  api.access.mockResolvedValue({ can_manage: false, can_delete: false });
  await openTab();
  await screen.findByRole('region', { name: 'Poles' });
  expect(screen.queryByRole('button', { name: /keywords/ })).not.toBeInTheDocument();
});
