# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: connection-allocation.e2e.ts >> guides both ends of a cable allocation and shows the saved core after reload
- Location: e2e\connection-allocation.e2e.ts:11:1

# Error details

```
Error: http://localhost:8000/api/v1/network/assets returned 500: {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Test source

```ts
  1  | import { expect, test, type APIResponse } from '@playwright/test';
  2  | import type { NetAsset, NetAssetConnections, NetCable, NetFibre } from '../shared-types';
  3  | import { API, apiClient, loginUi } from './helpers';
  4  | 
  5  | async function data<T>(response: APIResponse): Promise<T> {
> 6  |   expect(response.ok(), `${response.url()} returned ${response.status()}: ${await response.text()}`).toBeTruthy();
     |                                                                                                      ^ Error: http://localhost:8000/api/v1/network/assets returned 500: {"success":false,"detail":"Internal server error."}
  7  |   return (await response.json()).data as T;
  8  | }
  9  | 
  10 | // Run on a disposable network fixture. The created in-service records are retained as audit evidence.
  11 | test('guides both ends of a cable allocation and shows the saved core after reload', async ({ page }) => {
  12 |   const api = await apiClient();
  13 |   const suffix = Date.now().toString(36).toUpperCase();
  14 |   const left = [3.431, 6.465];
  15 |   const right = [3.433, 6.465];
  16 |   const device = (end: string, coordinates: number[]) => api.post(`${API}/network/assets`, { data: {
  17 |     asset_code: `ODF-${end}-${suffix}`, asset_type: 'ODF', lifecycle_status: 'ACTIVE', capacity: 4,
  18 |     geometry: { type: 'Point', coordinates },
  19 |   } }).then(data<NetAsset>);
  20 |   const source = await device('A', left);
  21 |   const dest = await device('B', right);
  22 |   const cable = await data<NetCable>(await api.post(`${API}/network/cables`, { data: {
  23 |     asset_code: `CBL-${suffix}`, cable_category: 'DISTRIBUTION', lifecycle_status: 'ACTIVE', fiber_count: 4,
  24 |     geometry: { type: 'LineString', coordinates: [left, right] },
  25 |   } }));
  26 |   try {
  27 |     await loginUi(page);
  28 |     await page.goto('/network');
  29 |     const open = async () => {
  30 |       await page.getByRole('combobox', { name: 'Find an asset' }).fill(source.asset_code);
  31 |       await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(source.asset_code) }).click();
  32 |       await page.getByRole('button', { name: 'Show details' }).click();
  33 |       return page.getByRole('complementary', { name: 'Asset details' });
  34 |     };
  35 |     let inspector = await open();
  36 |     await inspector.getByRole('button', { name: 'Add connection' }).click();
  37 |     const form = inspector.getByRole('form', { name: 'Add a connection' });
  38 |     await form.getByLabel(`${source.asset_code} feeds`).check();
  39 |     await form.getByLabel('To device', { exact: true }).fill(dest.asset_code);
  40 |     await form.getByRole('button', { name: new RegExp(dest.asset_code) }).click();
  41 |     await expect(form.getByRole('button', { name: 'Add connection' })).toBeDisabled();
  42 |     await form.getByLabel('Cable', { exact: true }).fill(cable.asset_code);
  43 |     await form.getByRole('button', { name: new RegExp(cable.asset_code) }).click();
  44 |     await form.getByRole('checkbox', { name: 'Core 1 · Blue' }).check();
  45 |     await form.getByRole('button', { name: 'Review endpoint assignments' }).click();
  46 |     await expect(form.getByRole('group', { name: dest.asset_code }).getByLabel('Port', { exact: true })).not.toHaveValue('');
  47 |     await form.getByRole('checkbox', { name: /I verified both physical ends/ }).check();
  48 |     const saved = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/network/connections/confirm'));
  49 |     await form.getByRole('button', { name: 'Add connection' }).click();
  50 |     expect((await saved).status()).toBe(201);
  51 |     await expect(form).toBeHidden();
  52 | 
  53 |     await page.reload();
  54 |     inspector = await open();
  55 |     await expect(inspector.getByRole('table', { name: 'Connections' })).toContainText(dest.asset_code);
  56 |     const links = await data<NetAssetConnections>(await api.get(`${API}/network/assets/${dest.id}/connections`));
  57 |     expect(links.upstream.some(link => link.peer.id === source.id && link.via_cable?.id === cable.id)).toBe(true);
  58 |     const cores = await data<NetFibre[]>(await api.get(`${API}/network/cables/${cable.id}/fibers`));
  59 |     expect(cores.find(core => core.fiber_no === 1)?.ends?.map(end => end.asset_code)).toEqual([source.asset_code, dest.asset_code]);
  60 |   } finally {
  61 |     await api.dispose();
  62 |   }
  63 | });
  64 | 
```