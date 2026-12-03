import { randomUUID } from 'node:crypto';
import { expect, test, type APIRequestContext, type APIResponse, type Locator, type Page } from '@playwright/test';
import type { NetAsset, NetCable, NetCapacity, NetPortList, NetSpliceList } from '../shared-types';
import { API, apiClient, credentials } from './helpers';

async function record<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()).data;
}

async function placeCabinet(page: Page) {
  await page.goto('/network');
  await signIn(page);
  await expect(page).toHaveURL(/\/network$/);
  await page.getByRole('button', { name: 'Distribution equipment' }).click();
  await page.getByRole('region', { name: 'Distribution equipment' }).getByRole('button', { name: 'Cabinet', exact: true }).click();
  await expect(page.getByText('Click the map to place Cabinet.')).toBeVisible();
  await page.locator('canvas.maplibregl-canvas').first().click();
  const dialog = page.getByRole('dialog', { name: 'Cabinet attributes' });
  await expect(dialog).toHaveCSS('position', 'fixed');
  await expect(dialog.getByRole('button', { name: 'Save', exact: true })).toBeInViewport();
  return dialog;
}

async function signIn(page: Page) {
  const { email, password } = credentials();
  await page.getByLabel('Email Address').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign In to Opsyn' }).click();
}

async function verifyCabinetViews(inspector: Locator, inventory: NetPortList, capacity: number) {
  const mapping = inspector.getByRole('table', { name: 'Ports' });
  await expect(mapping.getByRole('rowgroup', { name: /^Port P/ })).toHaveCount(capacity);
  await expect(mapping.getByRole('rowgroup', { name: 'Port P001' })).toContainText('T01 · A01');
  await inspector.getByRole('tab', { name: 'Virtual cabinet' }).click();
  const modules = inspector.getByRole('group', { name: 'Termination trays' });
  await expect(modules.getByRole('button')).toHaveCount(inventory.cabinet!.modules.length);
  await expect(inspector.getByRole('button', { name: 'P001 Available' })).toBeVisible();
  await inspector.getByRole('tab', { name: 'Capacity measures' }).click();
  const measures = inspector.getByRole('table', { name: 'Capacity in ports' });
  for (const name of ['Design', 'Installed']) {
    await expect(measures.getByRole('row', { name: new RegExp(`^${name}\\b`) })
      .getByRole('cell').first()).toHaveText(String(capacity));
  }
}

async function connectThroughCabinet(api: APIRequestContext, cabinet: NetAsset, inventory: NetPortList) {
  const createPeer = (type: 'ODF' | 'FDT', offset: number) => api.post(`${API}/network/assets`, { data: {
    asset_type: type, lifecycle_status: 'ACTIVE',
    geometry: { type: 'Point', coordinates: [cabinet.lng + offset, cabinet.lat] },
  }}).then(record<NetAsset>);
  const upstream = await createPeer('ODF', -0.001);
  const downstream = await createPeer('FDT', 0.001);
  const createCable = (source: NetAsset, dest: NetAsset) => api.post(`${API}/network/cables`, { data: {
    source_asset_id: source.id, dest_asset_id: dest.id, fiber_count: 24, lifecycle_status: 'ACTIVE',
    cable_category: 'FEEDER', route_method: 'MANUAL_GEOMETRY',
    geometry: { type: 'LineString', coordinates: [[source.lng, source.lat], [dest.lng, dest.lat]] },
  }}).then(record<NetCable>);
  const incoming = await createCable(upstream, cabinet);
  const outgoing = await createCable(cabinet, downstream);
  const [first, second] = inventory.ports;
  for (const [port, cable, core] of [[first, incoming, 2], [second, outgoing, 3]] as const) {
    await record<NetPortList>(await api.put(`${API}/network/ports/${port.id}/fibre`, {
      data: { cable_id: cable.id, fiber_no: core },
    }));
  }
  return { upstream, downstream, incoming, outgoing };
}

for (const capacity of [144, 288, 576]) {
  for (const connector of ['SC', 'LC'] as const) {
    test(`${capacity}F ${connector} cabinet preview matches installed infrastructure`, async ({ page }) => {
      test.setTimeout(120_000);
      const dialog = await placeCabinet(page);
      const code = `CAB-E2E-${randomUUID().slice(0, 8)}`;
      await dialog.getByLabel('Asset code').fill(code);
      await dialog.getByRole('combobox', { name: 'Design fibre capacity' }).selectOption(String(capacity));
      await dialog.getByRole('button', { name: connector, exact: true }).click();
      const perTray = connector === 'SC' ? 12 : 24;
      const trays = capacity / perTray;
      const previewName = `Termination tray preview: 12 adapters, ${perTray} fibre positions`;
      await expect(dialog.getByRole('img', { name: previewName })).toBeVisible();
      await dialog.getByRole('button', { name: 'UPC', exact: true }).click();
      await expect(dialog.getByRole('img', { name: previewName })).toBeVisible();
      await expect(dialog.getByRole('region', { name: 'Configuration summary' })).toContainText(`${connector}/UPC`);
      const saved = page.waitForResponse(response => response.request().method() === 'POST' &&
        new URL(response.url()).pathname.endsWith('/network/assets'));
      await dialog.getByRole('button', { name: 'Save', exact: true }).click();
      const result = await saved;
      expect(result.ok(), await result.text()).toBeTruthy();
      const asset = (await result.json()).data as NetAsset;
      const inspector = page.getByRole('complementary', { name: 'Asset details' });
      await expect(inspector).toContainText(code);

      const api = await apiClient();
      try {
        const inventory = await record<NetPortList>(await api.get(`${API}/network/assets/${asset.id}/ports`));
        const splices = await record<NetSpliceList>(await api.get(`${API}/network/assets/${asset.id}/splices`));
        expect(asset.capacity).toBe(capacity);
        expect(inventory.cabinet?.configuration).toMatchObject({
          connector, polish: 'UPC', termination_trays: trays, total_adapters: trays * 12, installed_ports: capacity,
        });
        expect(inventory.cabinet?.modules).toHaveLength(trays);
        expect(inventory.cabinet?.modules[0].adapters?.[0]).toMatchObject({
          label: 'A01', port_position_ids: inventory.ports.slice(0, connector === 'LC' ? 2 : 1).map(port => port.id),
        });
        expect(inventory.ports).toHaveLength(capacity);
        expect(new Set(inventory.ports.map(port => port.id)).size).toBe(capacity);
        expect(inventory.ports.every(port => port.connector === `${connector}_UPC` && !port.fibre)).toBe(true);
        expect(inventory.ports[0]).toMatchObject({ label: 'P001', tray_label: 'T01', adapter_label: 'A01' });
        if (connector === 'LC') {
          expect(inventory.ports.slice(0, 2).map(port => port.adapter_position)).toEqual(['A01-A', 'A01-B']);
        }
        expect(splices.trays).toHaveLength(capacity / 24);
        expect(splices.trays?.[0].label).toBe('ST01');
        expect(splices.trays?.every(tray => tray.capacity === 24 && tray.occupied === 0)).toBe(true);
        const measures = await record<NetCapacity>(await api.get(`${API}/network/assets/${asset.id}/capacity`));
        expect(measures.measures.filter(m => ['design', 'installed'].includes(m.measure)).map(m => m.value))
          .toEqual([capacity, capacity]);
        await verifyCabinetViews(inspector, inventory, capacity);
        if (capacity === 144 && connector === 'LC') {
          const retry = await api.post(`${API}/network/assets`, { data: result.request().postDataJSON() });
          expect((await record<NetAsset>(retry)).id).toBe(asset.id);
          const duplicate = await api.post(`${API}/network/assets`, {
            data: { ...result.request().postDataJSON(), cabinet_request_id: randomUUID() },
          });
          expect(duplicate.status()).toBe(409);
          expect(await record<NetPortList>(await api.get(`${API}/network/assets/${asset.id}/ports`))).toEqual(inventory);
          const { upstream, downstream, incoming, outgoing } = await connectThroughCabinet(api, asset, inventory);
          await page.goto(`/network?asset=${asset.id}`);
          const login = page.getByRole('button', { name: 'Sign In to Opsyn' });
          await expect(inspector.or(login).first()).toBeVisible();
          if (await login.isVisible()) await signIn(page);
          await inspector.getByRole('tab', { name: 'Upstream', exact: true }).click();
          await expect(inspector.getByRole('table', { name: 'Upstream connections' })).toContainText(upstream.asset_code);
          await inspector.getByRole('tab', { name: 'Downstream', exact: true }).click();
          await expect(inspector.getByRole('table', { name: 'Downstream connections' })).toContainText(downstream.asset_code);
          await inspector.getByRole('tab', { name: 'Overview', exact: true }).click();
          const port = inspector.getByRole('rowgroup', { name: 'Port P001' });
          await port.getByRole('button', { name: 'Record patch cord' }).click();
          await port.getByLabel('Other installed port').selectOption(inventory.ports[1].id);
          await port.getByRole('button', { name: 'Record patch', exact: true }).click();
          await expect(port).toContainText(`Upstream · ${incoming.asset_code} fibre 2 (tube 1, group 1, Blue; position 2, Orange)`);
          await expect(port).toContainText(`Downstream · ${outgoing.asset_code} fibre 3 (tube 1, group 1, Blue; position 3, Green)`);
          await inspector.getByRole('tab', { name: 'Virtual cabinet' }).click();
          await inspector.getByRole('tab', { name: 'Layout', exact: true }).click();
          await inspector.getByRole('button', { name: 'P001 Occupied' }).click();
          await inspector.getByRole('button', { name: 'Trace downstream' }).click();
          await expect(inspector.getByText(`Patch cord in ${asset.asset_code}`)).toBeVisible();
          await inspector.getByRole('button', { name: 'P002 Occupied' }).click();
          const layout = inspector.getByRole('tabpanel', { name: 'Layout' });
          await expect(layout.getByText('T01 · A01-B', { exact: true })).toBeVisible();
          await inspector.getByRole('button', { name: 'Position 1, Available' }).click();
          await inspector.getByRole('button', { name: 'Record fusion splice here' }).click();
          const spliceForm = inspector.getByRole('form', { name: 'Record a splice' });
          await spliceForm.getByLabel('From cable').selectOption(incoming.id);
          await spliceForm.getByLabel('To cable').selectOption(outgoing.id);
          await spliceForm.getByLabel('Fibre', { exact: true }).nth(0).fill('4');
          await spliceForm.getByLabel('Fibre', { exact: true }).nth(1).fill('5');
          await spliceForm.getByRole('button', { name: 'Save splice' }).click();
          await expect(inspector.getByRole('button', { name: 'Position 1, Spliced' })).toBeVisible();
          await inspector.getByRole('button', { name: 'Edit splice', exact: true }).click();
          const edit = inspector.getByRole('form', { name: 'Edit splice' });
          await edit.getByLabel('Measured loss (dB)').fill('0.25');
          await edit.getByRole('button', { name: 'Save measurements' }).click();
          await expect(layout.getByText('0.25 dB', { exact: true })).toBeVisible();
          await inspector.getByRole('button', { name: 'Trace incoming fibre' }).click();
          await expect(inspector.getByRole('region', { name: 'Fibre path' }).getByText(/Splice in/)).toBeVisible();
          await inspector.getByRole('button', { name: 'Remove splice', exact: true }).click();
          await expect(inspector.getByRole('button', { name: 'Position 1, Available' })).toBeVisible();
          await inspector.getByRole('tab', { name: 'Details', exact: true }).click();
          await expect(inspector.getByRole('region', { name: 'Cabinet configuration' })).toContainText('LC/UPC');
          await inspector.getByRole('tab', { name: 'Maintenance', exact: true }).click();
          await expect(inspector.getByRole('tabpanel', { name: 'Maintenance' })).toBeVisible();
          await inspector.getByRole('button', { name: 'Propose a change' }).click();
          await expect(inspector.getByRole('option', { name: 'Configure cabinet modules' })).toHaveCount(0);
        }
      } finally {
        await api.dispose();
      }
    });
  }
}

test('custom cabinet rejects insufficient trays and saves spare positions after moving the point', async ({ page }) => {
  test.setTimeout(90_000);
  const dialog = await placeCabinet(page);
  await dialog.getByLabel('Name', { exact: true }).fill('Custom Playwright cabinet');
  await dialog.getByRole('combobox', { name: 'Design fibre capacity' }).selectOption('144');
  await dialog.getByLabel('Configuration mode').selectOption('custom');
  await dialog.getByLabel('Adapters per termination tray').fill('10');
  await dialog.getByLabel('Termination tray count').fill('14');
  await expect(dialog.getByRole('alert')).toContainText('Termination positions must cover design capacity');
  await expect(dialog.getByRole('button', { name: 'Save', exact: true })).toBeDisabled();
  await dialog.getByLabel('Termination tray count').fill('15');
  await dialog.getByLabel('Distribution splice trays').fill('1');
  await expect(dialog.getByRole('alert')).toContainText('Distribution splice trays');
  await dialog.getByLabel('Distribution splice trays').fill('6');
  await dialog.getByLabel('Additional feeder splice trays').fill('2');
  await dialog.getByLabel('Tray arrangement').selectOption('integrated');
  const before = await dialog.getByText(/lat · .* lon/).textContent();
  await dialog.getByRole('button', { name: 'Move point' }).click();
  await page.locator('canvas.maplibregl-canvas').first().click({ position: { x: 200, y: 220 } });
  await expect(dialog.getByText(/lat · .* lon/)).not.toHaveText(before ?? '');
  await expect(dialog.getByLabel('Name', { exact: true })).toHaveValue('Custom Playwright cabinet');
  const saved = page.waitForResponse(response => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith('/network/assets'));
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  const response = await saved;
  expect(response.ok(), await response.text()).toBeTruthy();
  const asset = (await response.json()).data as NetAsset;
  expect(asset.asset_code).toMatch(/^CAB-/);
  const api = await apiClient();
  try {
    const inventory = await record<NetPortList>(await api.get(`${API}/network/assets/${asset.id}/ports`));
    expect(inventory.ports).toHaveLength(144);
    expect(inventory.cabinet?.configuration).toMatchObject({
      total_positions: 150, spare_positions: 6, splice_trays: 8, physical_trays: 17,
    });
    expect(inventory.cabinet?.modules.flatMap(module => module.positions)).toHaveLength(150);
    const splices = await record<NetSpliceList>(await api.get(`${API}/network/assets/${asset.id}/splices`));
    expect(splices.trays?.[0]).toMatchObject({ label: 'ST01', termination_tray_label: 'T01' });
    expect(splices.trays?.[7]).toMatchObject({ label: 'ST08', termination_tray_label: null });
    const inspector = page.getByRole('complementary', { name: 'Asset details' });
    await verifyCabinetViews(inspector, inventory, 144);
    await inspector.getByRole('tab', { name: 'Layout', exact: true }).click();
    await inspector.getByRole('group', { name: 'Termination trays' }).getByRole('button', { name: /^T15\b/ }).click();
    await expect(inspector.getByRole('list', { name: 'Positions in T15' })
      .getByRole('button', { name: /Uninstalled/ })).toHaveCount(6);
  } finally {
    await api.dispose();
  }
});

test('a survey cabinet can be saved unconfigured without generating infrastructure', async ({ page }) => {
  test.setTimeout(90_000);
  const dialog = await placeCabinet(page);
  await expect(dialog.getByRole('combobox', { name: 'Design fibre capacity' })).toHaveValue('');
  await expect(dialog.getByRole('region', { name: 'Configuration summary' })).toHaveCount(0);
  const saved = page.waitForResponse(response => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith('/network/assets'));
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  const response = await saved;
  expect(response.ok(), await response.text()).toBeTruthy();
  const asset = (await response.json()).data as NetAsset;
  const api = await apiClient();
  try {
    const inventory = await record<NetPortList>(await api.get(`${API}/network/assets/${asset.id}/ports`));
    expect(inventory).toMatchObject({ ports: [], cabinet: { layout_recorded: false, modules: [] } });
    const splices = await record<NetSpliceList>(await api.get(`${API}/network/assets/${asset.id}/splices`));
    expect(splices.trays).toEqual([]);
  } finally {
    await api.dispose();
  }
});
