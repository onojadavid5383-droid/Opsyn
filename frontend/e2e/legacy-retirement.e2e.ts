// Chunk 6.2 (DC-3: retire): the legacy infrastructure registers are read-only history and the live network is the one
// record -- in the browser, against the real dev backend:
//   - the Sites / Nodes / Routes tabs are marked retired, say so, offer no way to add, and lead back to the live network
//   - the server refuses a legacy write (410, with where to go instead), even when sent straight to the API; an
//     unknown record is still "not found"
//   - the infrastructure settings (monitoring configs, alert rules, port inventory) are read-only, with no add / edit /
//     delete / sync actions
//   - the dashboard's port utilisation and device capacity come from the live network, and agree with the API
// The database guard, provenance and live figures run against PostGIS in
// backend/tests/integration/test_legacy_retirement_db.py.
import { expect, test } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 180_000 });

test('the legacy registers are retired and read-only; the dashboard counts the live network', async ({ page }) => {
  const api = await apiClient();
  await loginUi(page);

  // ── Retired tabs ───────────────────────────────────────────
  for (const [tab, label] of [['sites', 'Sites (retired)'], ['nodes', 'Nodes (retired)'], ['routes', 'Routes (retired)']] as const) {
    await page.goto(`/infrastructure?tab=${tab}`);
    await expect(page.getByRole('tab', { name: label })).toHaveAttribute('aria-selected', 'true', { timeout: 15_000 });
    const note = page.getByRole('note', { name: 'Retired register' });
    await expect(note).toContainText('This register is retired and read-only.');
    await expect(page.getByRole('button', { name: /^Add (site|node|route)$/ })).toHaveCount(0);
  }
  await page.getByRole('note', { name: 'Retired register' }).getByRole('button', { name: 'Open the live network' }).click();
  await expect(page.getByRole('tab', { name: 'Network' })).toHaveAttribute('aria-selected', 'true');

  // ── The server refuses legacy writes ───────────────────────
  for (const [path, body] of [['sites', { name: 'E2E retired', site_type: 'POP' }], ['nodes', { name: 'E2E retired', node_type: 'OLT' }]] as const) {
    const res = await api.post(`${API}/infrastructure/${path}`, { data: body });
    expect(res.status(), await res.text()).toBe(410);
    const detail = (await res.json()).detail;
    expect(detail.code).toBe('LEGACY_RETIRED');
    expect(detail.message).toContain('live network');
  }
  expect((await api.post(`${API}/infrastructure/sync-ports`)).status()).toBe(410);
  expect((await api.post(`${API}/settings/infrastructure/monitoring`, { data: { entity_type: 'node', entity_id: crypto.randomUUID() } })).status()).toBe(410);
  expect((await api.delete(`${API}/infrastructure/sites/${crypto.randomUUID()}`)).status()).toBe(404);
  expect((await api.get(`${API}/infrastructure/sites`)).status()).toBe(200);                     // reads stay

  // ── Settings are read-only history ─────────────────────────
  await page.goto('/infrastructure/settings');
  await expect(page.getByRole('note', { name: 'Retired settings' })).toContainText('retired and read-only', { timeout: 15_000 });
  for (const tab of ['Monitoring configs', 'Alert rules', 'Port inventory']) {
    await page.getByRole('tab', { name: tab }).click();
    await expect(page.getByRole('button', { name: /New Config|New Rule|Sync Ports Now|^Edit$|^Delete$/ })).toHaveCount(0);
  }

  // ── The dashboard counts the live network ──────────────────
  const live = (await (await api.get(`${API}/network/utilisation`)).json()).data as { asset_code: string; used: number; total: number }[];
  const used = live.reduce((n, d) => n + d.used, 0);
  const total = live.reduce((n, d) => n + d.total, 0);
  await page.goto('/dashboard');
  const chart = page.getByText('Device capacity');
  await expect(chart).toBeVisible({ timeout: 20_000 });
  const kpi = page.getByRole('link', { name: /Port utilisation/ });
  if (total > 0) {
    await expect(kpi).toContainText(String(Math.round((used / total) * 100)), { timeout: 20_000 });
  }
  const summary = (await (await api.get(`${API}/dashboard/summary`)).json()).data.infrastructure;
  if (summary.total_nodes > 0) {
    await expect(page.getByText(`${summary.active_nodes} of ${summary.total_nodes} live devices active now`)).toBeVisible();
  }
});
