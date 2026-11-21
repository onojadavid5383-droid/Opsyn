// Chunk 1.4/1.5a: a pole the design REUSES from the live network is listed in the BOQ as already standing and is
// never bought. Real dev backend + the FTTx reference fixture (REF design A reuses live pole REF-POLE-EX1).
import { expect, test } from '@playwright/test';
import { apiClient, ensureReuseDesign, loginUi } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 240_000 });

test('the BOQ lists the reused pole as existing and not purchased, and keeps it after a reload', async ({ page }) => {
  const api = await apiClient();
  const designId = await ensureReuseDesign(api);
  const boqApi = (await (await api.get(`${process.env.OPSYN_E2E_API ?? 'http://localhost:8000/api/v1'}/designs/${designId}/boq`)).json()).data;
  const reused = boqApi.quantities.find((q: { item: string }) => q.item === 'Pole (reused from the network)');
  expect(reused, 'API: reused pole line').toMatchObject({ group: 'Existing, not purchased', quantity: 1, purchase: false });
  await api.dispose();

  const consoleErrors: string[] = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  await loginUi(page);

  const openBoq = async () => {
    // The drawer shows the BOQ once it has arrived: wait for that response (registered before navigating)
    const boqLoaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/boq`) && r.request().method() === 'GET');
    await page.goto(`/network?mode=design&design=${designId}`);
    await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'BOQ', exact: true }).click();
    await boqLoaded;
    const drawer = page.getByRole('complementary', { name: 'Bill of quantities' });
    await expect(drawer).toBeVisible();
    return drawer;
  };

  const drawer = await openBoq();
  const existing = drawer.getByRole('region', { name: 'Existing, not purchased' });
  await expect(existing).toBeVisible();
  await expect(existing.getByText('Already standing in the network or on site. Listed for the record; not bought.')).toBeVisible();
  const row = existing.getByRole('row', { name: /Pole \(reused from the network\)/ });
  await expect(row).toBeVisible();
  await expect(row.getByRole('cell').last()).toHaveText(/^1\b/);
  // Not among what is bought
  await expect(drawer.getByRole('region', { name: 'Devices' }).getByText('Pole (reused from the network)')).toHaveCount(0);

  const again = await openBoq();                                       // a fresh page load
  await expect(again.getByRole('region', { name: 'Existing, not purchased' })
    .getByRole('row', { name: /Pole \(reused from the network\)/ })).toBeVisible();

  test.info().annotations.push({ type: 'console-errors', description: JSON.stringify(consoleErrors) });
});
