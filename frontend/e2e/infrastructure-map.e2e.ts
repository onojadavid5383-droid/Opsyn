import { expect, test } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';
import type { MapProjectDesign } from '../src/api/design.api';

test('a sidebar symbol opens and submits live Rack placement', async ({ page }) => {
  test.setTimeout(120_000);
  await loginUi(page);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Infrastructure' }).click();
  await page.getByRole('tab', { name: 'Map', exact: true }).click();
  const layers = page.getByRole('complementary', { name: 'Map layers' });
  const canvas = page.locator('canvas[aria-label="Network map"]');
  await layers.getByRole('button', { name: 'Add Cabinet', exact: true }).click();
  await expect(page.getByText('Click the map to place Cabinet.')).toBeVisible();
  await canvas.click();
  const cabinet = page.getByRole('dialog', { name: 'Cabinet attributes' });
  const capacity = cabinet.getByRole('combobox', { name: 'Design fibre capacity' });
  await expect(capacity).toHaveValue('');
  await capacity.selectOption('144');
  const desktop = page.viewportSize()!;
  await page.setViewportSize({ width: desktop.width, height: 600 });
  await expect.poll(async () => {
    const [map, popup] = await Promise.all([canvas.boundingBox(), cabinet.boundingBox()]);
    return !!map && !!popup && popup.y >= map.y && popup.y + popup.height <= map.y + map.height;
  }).toBe(true);
  await expect(cabinet).not.toHaveCSS('box-shadow', 'none');
  await expect(cabinet.getByRole('button', { name: 'Save', exact: true })).toBeInViewport();
  await cabinet.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.setViewportSize(desktop);
  const rack = layers.getByRole('checkbox', { name: /^Rack\b/i });
  await rack.uncheck();
  await layers.getByRole('button', { name: 'Add Rack', exact: true }).click();
  await expect(page.getByText('Click the map to place Rack.')).toBeVisible();
  await expect(rack).not.toBeChecked();
  await canvas.click();
  const dialog = page.getByRole('dialog', { name: 'Rack attributes' });
  await dialog.getByLabel('Name', { exact: true }).fill('Sidebar placement test');
  const api = await apiClient();
  let existing;
  try {
    const list = await api.get(`${API}/network/assets`, { params: { type: 'RACK', size: 1 } });
    expect(list.ok()).toBeTruthy();
    const { data } = await list.json();
    const detail = await api.get(`${API}/network/assets/${data.items[0].id}`);
    expect(detail.ok()).toBeTruthy();
    existing = (await detail.json()).data;
  } finally {
    await api.dispose();
  }
  // Exercise the creation request without leaving a live asset that requires a maintenance change set to retire.
  await page.route('**/network/assets', route => {
    if (route.request().method() !== 'POST') return route.fallback();
    return route.fulfill({ status: 201, json: { success: true, data: existing } });
  });
  const pending = page.waitForRequest(request =>
    new URL(request.url()).pathname.endsWith('/network/assets') && request.method() === 'POST');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  expect((await pending).postDataJSON()).toMatchObject({
    asset_type: 'RACK', name: 'Sidebar placement test', geometry: { type: 'Point' },
  });
  await expect(rack).toBeChecked();
  await expect(page.getByRole('complementary', { name: 'Asset details' })).toBeVisible();
});

test('Infrastructure Map opens the live network and the operations map renders its markers', async ({ page }) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => {
    localStorage.setItem('opsyn-map-layers', JSON.stringify({ sites: false, olts: false, routes: false }));
    localStorage.setItem('opsyn-network-map', JSON.stringify({ hidden: ['POLE', 'CABINET'], panelOpen: true }));
  });
  await loginUi(page);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Infrastructure' }).click();
  await expect(page).toHaveURL(/\/infrastructure$/);

  const registry = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/gis/layers'));
  const bounds = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/gis/bounds'));
  const tile = page.waitForResponse(r => r.status() === 200 && r.url().includes('/gis/tiles/'));
  await page.getByRole('tab', { name: 'Map', exact: true }).click();
  const workspace = page.getByRole('region', { name: 'Infrastructure map workspace' });
  const main = page.getByRole('main');
  await expect(workspace).toBeVisible();
  await expect(page.getByLabel('Infrastructure pages', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('tablist', { name: 'Asset types' })).toHaveCount(0);
  await expect(main.getByRole('button', { name: 'Bulk upload', exact: true })).toHaveCount(0);
  await expect.poll(() => workspace.boundingBox()).toEqual(await main.boundingBox());
  expect((await registry).ok()).toBeTruthy();
  const boundsResponse = await bounds;
  expect(boundsResponse.ok()).toBeTruthy();
  expect((await boundsResponse.json()).data.feature_count).toBeGreaterThan(0);
  await expect(page.locator('canvas[aria-label="Network map"]')).toBeVisible();
  await expect.poll(() => page.evaluate(() => JSON.parse(localStorage.getItem('opsyn-network-map')!).hidden)).toEqual([]);
  await tile;

  const layers = page.getByRole('complementary', { name: 'Map layers' });
  await expect(layers).toBeVisible();
  const mapStatus = page.getByLabel('Map status');
  await expect(mapStatus).toBeVisible();
  const panelBox = (await layers.boundingBox())!;
  const statusBox = (await mapStatus.boundingBox())!;
  const workspaceBox = (await workspace.boundingBox())!;
  expect(panelBox.y + panelBox.height).toBeCloseTo(statusBox.y, 0);
  expect(statusBox.x).toBeCloseTo(workspaceBox.x, 0);
  expect(statusBox.width).toBeCloseTo(workspaceBox.width, 0);
  expect((await layers.boundingBox())!.width).toBeLessThanOrEqual(200);
  const modes = layers.getByRole('group', { name: 'Map mode' });
  await expect(modes.getByRole('button', { name: 'Network' })).toHaveAttribute('aria-pressed', 'true');
  await expect(modes.getByRole('button', { name: 'Design' })).toBeEnabled();
  await expect(modes.getByRole('button', { name: 'Deployment' })).toBeEnabled();
  await expect(layers.getByRole('heading', { name: 'Network map' })).toHaveCount(0);
  const rack = layers.getByRole('checkbox', { name: /^Rack\b/i });
  await expect(rack).toBeChecked();
  const rackIcon = rack.locator('..').locator('img');
  expect((await rack.boundingBox())!.x).toBeLessThan((await rackIcon.boundingBox())!.x);
  await rack.uncheck();
  await expect(rack).not.toBeChecked();
  await rack.check();
  await layers.getByRole('button', { name: 'Hide layer panel' }).click();
  await expect(layers).toBeHidden();
  await page.getByRole('button', { name: 'Show layer panel' }).click();
  await expect(layers).toBeVisible();

  // The live-network fixture can have an empty legacy register. Supply a point to exercise AssetMarkers.
  await page.route('**/api/v1/infrastructure/map', route => route.fulfill({
    json: {
      sites: [{ id: 'map-test-site', name: 'Map test site', site_type: 'hub', status: 'active', latitude: 6.52, longitude: 3.38 }],
      olts: [], cabinets: [], splitters: [], nodes: [], routes: [],
    },
  }));
  await page.getByRole('button', { name: 'Show incidents and utilisation' }).click();
  const operationsMap = page.getByRole('application', { name: /^Network map: 1 assets shown/ });
  await expect(operationsMap).toBeVisible();
  await expect.poll(() => operationsMap.boundingBox()).toEqual(await main.boundingBox());
  await expect(page.locator('.leaflet-marker-pane > *').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: "This page couldn't be displayed" })).toHaveCount(0);

  await page.setViewportSize({ width: 600, height: 800 });
  await expect(page.getByLabel('Infrastructure pages', { exact: true })).toHaveCount(0);
  await expect.poll(() => workspace.boundingBox()).toEqual(await main.boundingBox());
  await page.getByRole('button', { name: 'Asset registry' }).click();
  await expect(page).toHaveURL(/\/infrastructure$/);
  await expect(page.getByRole('tablist', { name: 'Asset types' })).toBeVisible();
  await expect(page.getByLabel('Infrastructure pages', { exact: true })).toBeVisible();
});

test('project map defers approved design and deployment features until zooming in', async ({ page }) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => {
    localStorage.setItem('opsyn-network-map', JSON.stringify({ panelOpen: true }));
  });
  await loginUi(page);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Infrastructure' }).click();
  await page.getByRole('tab', { name: 'Map', exact: true }).click();

  const projectName = 'E2E containment';
  let detailRequests = 0;
  page.on('request', request => {
    if (/\/design-map\/projects\/[^/]+\/features$/.test(new URL(request.url()).pathname)) detailRequests++;
  });
  // Use real project data, with a single project to make camera and zoom assertions deterministic.
  await page.route('**/design-map/projects?*', async route => {
    const response = await route.fetch();
    const { data }: { data: MapProjectDesign[] } = await response.json();
    const project = data.filter(row => row.name === projectName);
    expect(project.length).toBeGreaterThan(0);
    expect(project.some(({ boundary, bbox }) => boundary || (bbox && bbox[0] < bbox[2] && bbox[1] < bbox[3]))).toBeTruthy();
    await route.fulfill({ response, json: { success: true, data: project.map(row => ({ ...row, regions: ['Lagos test region'] })) } });
  });

  const modes = page.getByRole('group', { name: 'Map mode' });
  const placemark = page.locator('.maplibregl-marker').and(page.getByRole('button', { name: projectName, exact: true }));
  const directory = page.getByRole('list', { name: 'Projects', exact: true });
  const projectResult = directory.getByRole('button', { name: new RegExp(projectName) });
  const nextDetails = (deployment: boolean) => page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/features') && url.pathname.includes('/design-map/projects/')
      && url.searchParams.get('deployment') === String(deployment);
  });
  const checkDetails = async (pending: ReturnType<typeof nextDetails>) => {
    const response = await pending;
    expect(response.ok()).toBeTruthy();
    const { data } = await response.json();
    expect(data.type).toBe('FeatureCollection');
    expect(data.features.length).toBeGreaterThan(0);
  };

  await modes.getByRole('button', { name: 'Design', exact: true }).click();
  await expect(projectResult).toHaveCount(1);
  const search = page.getByRole('searchbox', { name: 'Search projects' });
  await search.fill(projectName.toUpperCase());
  await expect(projectResult).toBeVisible();
  await expect(placemark).toHaveCount(1);
  await expect(placemark).toBeVisible();
  expect(detailRequests).toBe(0);
  const approved = nextDetails(false);
  const zoomIn = page.getByRole('button', { name: 'Zoom in', exact: true });
  await zoomIn.click();
  await expect(page.getByLabel('Map status')).toContainText('Zoom 14.0');
  await zoomIn.click();
  await checkDetails(approved);

  await modes.getByRole('button', { name: 'Deployment', exact: true }).click();
  await expect(placemark).toBeVisible();
  await search.fill('no matching region');
  await expect(projectResult).toHaveCount(0);
  await search.fill('lagos test region');
  await expect(projectResult).toBeVisible();
  expect(detailRequests).toBe(1);
  const deployed = nextDetails(true);
  await projectResult.click();
  await checkDetails(deployed);
  await page.getByRole('button', { name: 'Fit all projects' }).click();
  await expect(placemark).toBeVisible();
  await modes.getByRole('button', { name: 'Network', exact: true }).click();
  await expect(placemark).toHaveCount(0);
  await expect(page.getByRole('checkbox', { name: /^Rack\b/i }).first()).toBeVisible();
});
