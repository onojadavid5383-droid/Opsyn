// Chunk 5.4: capacity measures and reservations, in the browser, on the live reference OLT REF-OLT-01.
//   - its capacity measures read apart, each with its source
//   - PON-3 is reserved in the UI for a customer until a date; a second claim for someone else is refused by the
//     server (whoever asks); the same customer's allocation turns the reservation into an allocation (UI)
//   - an observation (NMS) is recorded in the UI; after a reload the allocation, the counts and the observation's
//     source read back; the port is released in the UI
// The test releases what it claimed (before and after), so it can run again.
// The complete rules run against PostGIS in backend/tests/integration/test_capacity_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import type { NetClaim, NetPortList } from '../shared-types';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 240_000 });
const RUN = Date.now().toString(36).toUpperCase();
const CUSTOMER = `E2E customer ${RUN}`;

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function openOlt(page: Page) {
  await page.getByRole('button', { name: 'Open asset search' }).click();
  await page.getByRole('combobox', { name: 'Find an asset' }).fill('REF-OLT-01');
  await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: /REF-OLT-01/ }).click();
  await page.getByRole('button', { name: 'Show details' }).click();
  const details = page.getByRole('complementary', { name: 'Asset details' });
  await expect(details.getByRole('heading', { name: 'REF-OLT-01' })).toBeVisible({ timeout: 30_000 });
  return details;
}

test('a port is reserved, allocated to the same customer, observed and released, with every measure sourced', async ({ page }) => {
  const api = await apiClient();
  const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-OLT-01', field: 'code' } }));
  const olt = hits.find(h => h.asset_code === 'REF-OLT-01')!.id;
  const pon3 = (await data<NetPortList>(await api.get(`${API}/network/assets/${olt}/ports`))).ports.find(p => p.label === 'PON-3')!;
  const clear = async () => {
    for (const c of Object.values(await data<Record<string, NetClaim>>(await api.get(`${API}/network/assets/${olt}/claims`)))) {
      await data(await api.delete(`${API}/network/claims/${c.id}`));
    }
  };
  await clear();
  try {
    await loginUi(page);
    await page.goto('/network');
    let details = await openOlt(page);
    await details.getByRole('tab', { name: 'Capacity measures' }).click();
    const measures = details.getByRole('table', { name: 'Capacity in ports' });
    await expect(measures.getByRole('row', { name: /^Installed/ })).toContainText('4 ports recorded on the device');
    const row = () => details.getByRole('rowgroup', { name: 'Port PON-3' });

    // ── Reserve in the UI
    await details.getByRole('tab', { name: 'Connection' }).click();
    await row().getByRole('button', { name: 'Reservation of PON-3' }).click();
    await details.getByRole('group', { name: 'Claim on PON-3' }).getByRole('button', { name: 'Reserve' }).click();
    const reserve = details.getByRole('form', { name: 'Reserve PON-3' });
    await reserve.getByLabel('For whom').fill(CUSTOMER);
    await reserve.getByLabel('Purpose (optional)').fill('New business connection');
    const reserved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/network/claims') && r.request().method() === 'POST');
    await reserve.getByRole('button', { name: 'Reserve' }).click();
    expect((await reserved).status()).toBe(201);
    const box = details.getByRole('group', { name: 'Claim on PON-3' });
    await expect(box).toContainText(`Reserved for ${CUSTOMER} until`, { timeout: 30_000 });
    await details.getByRole('tab', { name: 'Capacity measures' }).click();
    await expect(measures.getByRole('row', { name: /^Reserved/ })).toContainText('1');

    // ── Someone else can't take it (the server refuses, whoever asks)
    const other = await api.post(`${API}/network/claims`, { data: { port_id: pon3.id, kind: 'ALLOCATED', owner: 'Somebody else' } });
    expect(other.status()).toBe(409);
    expect((await other.json()).detail).toContain(`already reserved for ${CUSTOMER}`);

    // ── The same customer's allocation (owner carried over), in the UI
    await details.getByRole('tab', { name: 'Connection' }).click();
    await box.getByRole('button', { name: 'Allocate' }).click();
    const allocate = details.getByRole('form', { name: 'Allocate PON-3' });
    await expect(allocate.getByLabel('For whom')).toHaveValue(CUSTOMER);
    await allocate.getByRole('button', { name: 'Allocate' }).click();
    await expect(box).toContainText(`Allocated to ${CUSTOMER}`, { timeout: 30_000 });
    await details.getByRole('tab', { name: 'Capacity measures' }).click();
    await expect(measures.getByRole('row', { name: /^Allocated/ })).toContainText('1');
    await expect(measures.getByRole('row', { name: /^Reserved/ })).toContainText('0');

    // ── An observation from the NMS, in the UI
    await details.getByRole('button', { name: 'Record an observation' }).click();
    const obs = details.getByRole('form', { name: 'Record an observation' });
    await obs.getByLabel('Ports in use').fill('2');
    await obs.getByLabel('Source').selectOption('nms');
    await obs.getByRole('button', { name: 'Save observation' }).click();
    await expect(measures.getByRole('row', { name: /^Observed in use/ })).toContainText('NMS, observed', { timeout: 30_000 });

    // ── After a reload: the allocation, the counts and the observation's source; then released in the UI
    await page.reload();
    details = await openOlt(page);
    await expect(row().getByRole('button', { name: 'Reservation of PON-3' })).toHaveText('Allocated');
    await details.getByRole('tab', { name: 'Capacity measures' }).click();
    const after = details.getByRole('table', { name: 'Capacity in ports' });
    await expect(after.getByRole('row', { name: /^Allocated/ })).toContainText('1');
    await expect(after.getByRole('row', { name: /^Observed in use/ })).toContainText(/2\s*NMS, observed .* recorded by/);
    await details.getByRole('tab', { name: 'Connection' }).click();
    await row().getByRole('button', { name: 'Reservation of PON-3' }).click();
    await details.getByRole('group', { name: 'Claim on PON-3' }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: 'e2e/.artifacts/capacity.png' });
    await details.getByRole('group', { name: 'Claim on PON-3' }).getByRole('button', { name: 'Release' }).click();
    await expect(details.getByRole('group', { name: 'Claim on PON-3' })).toContainText('Free: not reserved or allocated', { timeout: 30_000 });
    await details.getByRole('tab', { name: 'Capacity measures' }).click();
    await expect(after.getByRole('row', { name: /^Allocated/ })).toContainText('0');
  } finally {
    await clear();
  }
});
