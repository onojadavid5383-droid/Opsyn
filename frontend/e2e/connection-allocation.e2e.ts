import { expect, test, type APIResponse } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import type { NetAsset, NetAssetConnections, NetCable, NetConnectionConfirmation, NetConnectionPreview, NetFibre, NetTrace } from '../shared-types';
import { API, apiClient, loginUi } from './helpers';

async function data<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()} returned ${response.status()}: ${await response.text()}`).toBeTruthy();
  return (await response.json()).data as T;
}

// Run on a disposable network fixture. The created in-service records are retained as audit evidence.
test('guides both ends of a cable allocation and shows the saved core after reload', async ({ page }) => {
  const api = await apiClient();
  const suffix = Date.now().toString(36).toUpperCase();
  const left = [3.431, 6.465];
  const right = [3.433, 6.465];
  // Adjacent tiers of the tenant's connection cascade (OLT → ODF → CABINET …): the form only offers the next tier.
  const device = (type: 'OLT' | 'ODF', end: string, coordinates: number[]) => api.post(`${API}/network/assets`, { data: {
    asset_code: `${type}-${end}-${suffix}`, asset_type: type, lifecycle_status: 'ACTIVE', capacity: 4,
    geometry: { type: 'Point', coordinates },
  } }).then(data<NetAsset>);
  const source = await device('OLT', 'A', left);
  const dest = await device('ODF', 'B', right);
  const other = await device('ODF', 'C', [3.435, 6.465]);
  const cable = await data<NetCable>(await api.post(`${API}/network/cables`, { data: {
    asset_code: `CBL-${suffix}`, cable_category: 'DISTRIBUTION', lifecycle_status: 'ACTIVE', fiber_count: 4,
    geometry: { type: 'LineString', coordinates: [left, right] },
  } }));
  try {
    await loginUi(page);
    await page.goto('/network');
    const open = async () => {
      await page.getByRole('button', { name: 'Open asset search' }).click();
      await page.getByRole('combobox', { name: 'Find an asset' }).fill(source.asset_code);
      await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(source.asset_code) }).click();
      await page.getByRole('button', { name: 'Show details' }).click();
      return page.getByRole('complementary', { name: 'Asset details' });
    };
    let inspector = await open();
    await inspector.getByRole('button', { name: 'Add connection' }).click();
    const form = inspector.getByRole('form', { name: 'Add a connection' });
    await form.getByLabel(`${source.asset_code} feeds`).check();
    await form.getByLabel('To device', { exact: true }).fill(dest.asset_code);
    await form.getByRole('button', { name: new RegExp(dest.asset_code) }).click();
    await expect(form.getByRole('button', { name: 'Add connection' })).toBeDisabled();
    await form.getByLabel('Cable', { exact: true }).fill(cable.asset_code);
    await form.getByRole('button', { name: new RegExp(cable.asset_code) }).click();
    await form.getByRole('checkbox', { name: 'Core 1 · Blue' }).check();
    await form.getByRole('button', { name: 'Review endpoint assignments' }).click();
    await expect(form.getByRole('group', { name: dest.asset_code }).getByRole('combobox', { name: 'Port', exact: true })).not.toHaveValue('');
    await form.getByRole('checkbox', { name: /I verified both physical ends/ }).check();
    const saved = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/network/connections/confirm'));
    await form.getByRole('button', { name: 'Add connection' }).click();
    expect((await saved).status()).toBe(201);
    await expect(form).toBeHidden();

    await page.reload();
    inspector = await open();
    // The source feeds the destination: it shows under the source's Downstream connection view.
    await inspector.getByRole('tablist', { name: 'Connection views' }).getByRole('tab', { name: 'Downstream' }).click();
    await expect(inspector.getByRole('table', { name: 'Downstream connections' })).toContainText(dest.asset_code);
    const links = await data<NetAssetConnections>(await api.get(`${API}/network/assets/${dest.id}/connections`));
    expect(links.upstream.some(link => link.peer.id === source.id && link.via_cable?.id === cable.id)).toBe(true);
    const cores = await data<NetFibre[]>(await api.get(`${API}/network/cables/${cable.id}/fibers`));
    expect(cores.find(core => core.fiber_no === 1)?.ends?.map(end => end.asset_code)).toEqual([source.asset_code, dest.asset_code]);

    const span = { source_asset_id: source.id, dest_asset_id: dest.id, cable_id: cable.id };
    const previewUrl = `${API}/network/connections/preview`;
    const confirmUrl = `${API}/network/connections/confirm`;
    const preview = await data<NetConnectionPreview>(await api.post(previewUrl, { data: { ...span, fiber_nos: [2] } }));
    expect(preview.usage).toMatchObject({ total: 4, used: 1, available: 3 });
    const conflict = await data<NetConnectionPreview>(await api.post(previewUrl, { data: { ...span, dest_asset_id: other.id } }));
    expect(conflict.cable_problem).toContain(dest.asset_code);
    const proposal = preview.proposals[0];
    const request: NetConnectionConfirmation = {
      ...span, connection_type: 'FEED', confirmed: true, operation_id: randomUUID(),
      assignments: [{ fiber_no: 2, source: { port_id: proposal.source_port_id! },
        destination: { port_id: proposal.destination_port_id! } }],
    };
    const requests = [request, { ...request, operation_id: randomUUID() }];
    const results = await Promise.all(requests.map(request => api.post(confirmUrl, { data: request })));
    expect(results.map(response => response.status()).sort()).toEqual([201, 409]);
    const accepted = results.findIndex(response => response.status() === 201);
    const original = await data<NetConnectionConfirmation & { connection_id: string }>(results[accepted]);
    const retried = await data<NetConnectionConfirmation & { connection_id: string }>(
      await api.post(confirmUrl, { data: requests[accepted] }),
    );
    expect(retried).toEqual(original);
    const after = await data<NetConnectionPreview>(await api.post(previewUrl, { data: span }));
    expect(after.usage).toMatchObject({ used: 2, available: 2 });
    const afterLinks = await data<NetAssetConnections>(await api.get(`${API}/network/assets/${dest.id}/connections`));
    expect(afterLinks.upstream.filter(link => link.via_cable?.id === cable.id)).toHaveLength(1);
    const remaining = await data<NetConnectionPreview>(await api.post(previewUrl, { data: { ...span, fiber_nos: [3, 4] } }));
    await data(await api.post(confirmUrl, { data: { ...request, operation_id: randomUUID(),
      assignments: remaining.proposals.map(item => ({ fiber_no: item.fiber_no,
        source: { port_id: item.source_port_id }, destination: { port_id: item.destination_port_id } })),
    } }));
    const exhausted = await data<NetConnectionPreview>(await api.post(previewUrl, { data: { ...span, fiber_nos: [1] } }));
    expect(exhausted.usage).toMatchObject({ used: 4, available: 0 });
    expect(exhausted.proposals).toHaveLength(0);
    for (const [start, end, direction] of [[source, dest, 'downstream'], [dest, source, 'upstream']] as const) {
      const trace = await data<NetTrace>(await api.get(`${API}/network/assets/${start.id}/trace`, { params: { direction } }));
      expect(trace.hops.find(hop => hop.asset.id === end.id)?.via_cable?.id).toBe(cable.id);
      expect(trace.geometry.features).not.toHaveLength(0);
    }
  } finally {
    await api.dispose();
  }
});
