// Chunk 2.3: an admin creates a product with an exact rate and a template (a folder of related products) linked to the
// "Pole" design feature type; both persist across a fresh load. Real dev backend. Each run uses its own codes and retires
// what it made at the end (products are never deleted, only retired), so runs stay independent.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 180_000 });
const RUN = Date.now().toString(36).toUpperCase();
let CODE: string;
const TEMPLATE = `E2E pole template ${RUN}`;

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function openTab(page: Page, name: string) {
  await page.getByRole('tab', { name }).click();
  await expect(page.getByRole('tab', { name, selected: true })).toBeVisible();
}

test('an admin creates a product and a template linked to poles; both persist', async ({ page }) => {
  const api = await apiClient();
  await loginUi(page);
  await page.goto('/catalogue');
  // a lazily loaded page: Vite dev compiles it on first visit (several seconds), so the first paint gets 15 s
  await expect(page.getByRole('heading', { name: 'Product catalogue' })).toBeVisible({ timeout: 15_000 });

  // A product with an exact rate
  await page.getByRole('button', { name: 'New product' }).click();
  const form = page.getByRole('form', { name: 'New product' });
  await form.getByRole('combobox', { name: /^Product class/ }).click();
  await page.getByRole('option', { name: 'Civil and support structures', exact: true }).click();
  const code = form.getByRole('textbox', { name: 'Code', exact: true });
  await expect(code).toHaveAttribute('readonly', '');
  CODE = await code.inputValue();
  expect(CODE).toMatch(/^CIV-/);
  await form.getByRole('textbox', { name: 'Name', exact: true }).fill(`Pole 9 m (${RUN})`);
  await form.getByRole('textbox', { name: 'Rate per unit' }).fill('1250.50');
  const created = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/catalogue/products') && r.request().method() === 'POST');
  await page.getByRole('button', { name: 'Save product' }).click();
  expect((await created).status()).toBe(201);
  const products = page.getByRole('table', { name: 'Products' });
  await expect(products.getByRole('row', { name: new RegExp(CODE) })).toContainText('1,250.50');

  // A template: Pole feature type, our product x 2
  await openTab(page, 'Templates');
  await page.getByRole('button', { name: 'New template' }).click();
  const tform = page.getByRole('form', { name: 'New template' });
  await tform.getByRole('textbox', { name: 'Name', exact: true }).fill(TEMPLATE);
  await tform.getByRole('combobox', { name: /^Linked design feature/ }).click();
  await page.getByRole('option', { name: 'Device: Pole', exact: true }).click();
  await tform.getByRole('combobox', { name: /^Add a product to the template/ }).click();
  await page.getByRole('option', { name: new RegExp(`^${CODE} · `) }).click();
  await tform.getByLabel(`Quantity of ${CODE}`).fill('2');
  const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/catalogue/templates') && r.request().method() === 'POST');
  await page.getByRole('button', { name: 'Save template' }).click();
  expect((await saved).status()).toBe(201);
  const row = page.getByRole('table', { name: 'Templates' }).getByRole('row', { name: new RegExp(TEMPLATE) });
  await expect(row).toContainText('Pole (device)');

  // A fresh load: both still there, as saved
  await page.reload();
  await page.getByLabel('Search products').fill(CODE);
  await expect(page.getByRole('table', { name: 'Products' }).getByRole('row', { name: new RegExp(CODE) })).toContainText('1,250.50');
  await openTab(page, 'Templates');
  await page.getByRole('table', { name: 'Templates' }).getByRole('row', { name: new RegExp(TEMPLATE) }).click();
  const edit = page.getByRole('form', { name: 'Edit template' });
  await expect(edit.getByLabel(`Quantity of ${CODE}`)).toHaveValue('2');
  await expect(edit.getByRole('combobox', { name: /^Linked design feature Device: Pole/ })).toBeVisible();

  // Persisted exactly (API), then retire what this run made
  const tpls = await data<{ id: string; name: string }[]>(await api.get(`${API}/catalogue/templates`));
  const tpl = tpls.find(t => t.name === TEMPLATE)!;
  const full = await data<{ feature_kind: string; feature_type: string; items: { product_code: string; quantity: string }[] }>(
    await api.get(`${API}/catalogue/templates/${tpl.id}`));
  expect([full.feature_kind, full.feature_type, full.items.map(i => [i.product_code, i.quantity])])
    .toEqual(['asset', 'POLE', [[CODE, '2.000']]]);
  const prod = (await data<{ id: string; product_code: string; standard_cost: string }[]>(
    await api.get(`${API}/catalogue/products`, { params: { q: CODE } }))).find(p => p.product_code === CODE)!;
  expect(prod.standard_cost).toBe('1250.50');
  await data(await api.patch(`${API}/catalogue/templates/${tpl.id}`, { data: { is_active: false } }));
  await data(await api.patch(`${API}/catalogue/products/${prod.id}`, { data: { is_active: false } }));
  await api.dispose();
});
