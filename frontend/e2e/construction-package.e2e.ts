// Chunks 3.1 (DC-9), 3.2 and 3.3: releasing a construction package, reviewing what the field submits, and a variation. In a design's Deployment panel, "Release construction package…"
// shows exactly what is released -- the design and version, the approved BOQ, the device/cable count and the BOQ's
// fingerprint -- and "Release package" makes the package {project}-PKG-000k, which the panel then shows with that BOQ.
// Real dev stack. Each run releases one small approved design in a dedicated engineering project ("E2E construction
// packages", found or created once): released designs can't be deleted, so they are kept there, apart from REF data.
import { expect, test, type APIRequestContext } from '@playwright/test';
import type { PromoteResult } from '../shared-types';
import { createHash } from 'node:crypto';
import { API, apiClient, loginUi, passFinalInspection } from './helpers';

test.describe.configure({ timeout: 240_000 });
const PROJECT = 'E2E construction packages';
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function releasableDesign(api: APIRequestContext): Promise<{ id: string; name: string; projectId: string }> {
  const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  const projectId = projects.items.find(p => p.name === PROJECT)?.id
    ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  const name = `Release ${RUN}`;
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name } }));
  const op = (b: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/operations`, { data: b })
    .then(r => data<{ operation: { asset_id: string } }>(r));
  const at = (dy: number) => ({ lng: 3.4265, lat: 6.4475 + dy });
  const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', ...at(0) })).operation.asset_id;
  const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0006) })).operation.asset_id;
  await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  for (const path of ['submit', 'boq/submit']) {
    const r = await data<{ id: string }>(await api.post(`${API}/designs/${design.id}/${path}`, { data: {} }));
    for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${r.id}/decide`, { data: { decision: 'APPROVE' } }));
  }
  return { id: design.id, name, projectId };
}

test('Release construction package shows exactly what is released, then the package', async ({ page }) => {
  const api = await apiClient();
  const design = await releasableDesign(api);
  const before = await data<{ gate: { can_deploy: boolean; baseline: { boq_number: string; content_hash: string; version_no: number } }; items: number }>(
    await api.get(`${API}/designs/${design.id}/deployment`));
  expect(before.gate.can_deploy).toBe(true);
  const released = before.gate.baseline;

  await loginUi(page);
  // A page load fires several design requests at once; on a loaded dev stack the deployment read can queue behind
  // them for more than the 15 s expect timeout. Wait for that read itself before asserting what the drawer shows.
  const showDeployment = async (navigate: () => Promise<unknown>) => {
    const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`)
      && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
    await navigate();
    await loaded;
  };
  const deploymentUrl = `/network?mode=design&design=${design.id}&panel=deployment`;
  await showDeployment(() => page.goto(deploymentUrl));
  await page.getByRole('button', { name: 'Release construction package…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Release construction package' });
  await expect(dialog).toContainText(`${design.name}, version ${released.version_no}`);
  await expect(dialog).toContainText(released.boq_number);
  await expect(dialog).toContainText(released.content_hash.slice(0, 12));
  await expect(dialog).toContainText(`Devices and cables${before.items}`);

  await dialog.getByLabel('Note for the field (optional)').fill(`e2e ${RUN}`);
  const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  await dialog.getByRole('button', { name: 'Release package' }).click();
  expect((await done).status()).toBe(201);

  const pkg = page.getByLabel('Construction package', { exact: true });
  // The package number heads the Deployment drawer; the package section lists what was released
  await expect(page.getByRole('complementary', { name: 'Deployment' }).locator('header')).toContainText(/-PKG-\d{4}/, { timeout: 30_000 });
  await expect(pkg).toContainText(released.boq_number);
  const after = await data<{ deployment: { package_number: string; boq_number: string; boq_content_hash: string } }>(
    await api.get(`${API}/designs/${design.id}/deployment`));
  expect(after.deployment.boq_number).toBe(released.boq_number);
  expect(after.deployment.boq_content_hash).toBe(released.content_hash);
  await expect(page.getByRole('complementary', { name: 'Deployment' }).locator('header')).toContainText(after.deployment.package_number);

  // Chunk 3.2: what the field reports is a submission; nothing changes on the design until it is reviewed
  type Feature = { geometry: { coordinates: number[] }; properties: { kind: string; id: string; asset_type?: string; name?: string; asset_code?: string } };
  const features = async () => (await data<{ features: Feature[] }>(await api.get(`${API}/designs/${design.id}/features`))).features;
  const all = await features();
  await data(await api.post(`${API}/designs/${design.id}/deployment/progress`, {
    data: { items: all.map(f => ({ kind: f.properties.kind, id: f.properties.id })), action: 'install' } }));
  const fat = all.find(f => f.properties.asset_type === 'FAT')!;
  const sub = (body: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/deployment/submissions`, { data: body })
    .then(r => data<{ id: string; status: string }>(r));
  await sub({ kind: 'SUBSTITUTION', target_id: fat.properties.id, payload: { name: `FAT 1:16 ${RUN}`, reason: '1:8 out of stock' } });
  const [lng, lat] = fat.geometry.coordinates;
  await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,
              payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  const again = await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,       // a retried upload
                            payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  const fatNow = () => features().then(fs => fs.find(f => f.properties.id === fat.properties.id)!);
  expect((await fatNow()).properties.name).not.toBe(`FAT 1:16 ${RUN}`);                            // not applied yet

  await showDeployment(() => page.reload());
  const review = page.getByRole('region', { name: 'Field submissions' });
  await expect(review).toContainText('2 to review', { timeout: 30_000 });
  const substitution = review.getByRole('listitem', { name: /^Substitution/ });
  // Chunk 3.3: a substitution is a scope change -- it needs an approved variation before it can be accepted
  await expect(substitution.getByLabel('Variation')).toContainText('Outside tolerance');
  await expect(substitution.getByRole('button', { name: 'Accept' })).toBeDisabled();
  await substitution.getByRole('button', { name: 'Raise variation…' }).click();
  const raise = substitution.getByRole('form', { name: 'Raise variation' });
  await raise.getByLabel('Why is the change needed?').fill('1:8 unavailable for six weeks');
  await raise.getByLabel('Cost impact (optional)').fill('4500');
  await raise.getByLabel('Schedule impact in days (optional)').fill('0');
  const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  await raise.getByRole('button', { name: 'Raise variation' }).click();
  expect((await raised).status()).toBe(201);
  await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 is in review', { timeout: 30_000 });
  const variationId = (await data<{ id: string; variation: { id: string } | null }[]>(
    await api.get(`${API}/designs/${design.id}/deployment/submissions`))).find(s => s.variation)!.variation!.id;
  for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${variationId}/decide`, { data: { decision: 'APPROVE' } }));
  await showDeployment(() => page.reload());
  await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 approved', { timeout: 30_000 });
  await substitution.getByRole('button', { name: 'Accept' }).click();
  await expect(substitution).toContainText('Accepted', { timeout: 30_000 });
  expect((await fatNow()).properties.name).toBe(`FAT 1:16 ${RUN}`);                                 // applied on acceptance

  const position = review.getByRole('listitem', { name: /^Device position/ });
  await position.getByRole('button', { name: 'Reject…' }).click();
  await position.getByLabel('Why is it rejected?').fill('Photo shows it on the planned pole');
  await position.getByRole('button', { name: 'Reject', exact: true }).click();
  await expect(position).toContainText('Rejected: Photo shows it on the planned pole', { timeout: 30_000 });
  expect((await fatNow()).geometry.coordinates).toEqual([lng, lat]);                                // nothing applied
  const listed = await data<{ id: string }[]>(await api.get(`${API}/designs/${design.id}/deployment/submissions`));
  expect(listed.filter(s => s.id === again.id)).toHaveLength(1);                                    // the retry made no duplicate
  expect(listed).toHaveLength(2);

  // Chunk 3.4: an item is verified only with each required test passed and its evidence uploaded -- and not by its installer
  const tests = page.getByRole('region', { name: 'Tests and evidence' });
  const fatTests = tests.getByRole('listitem', { name: `Tests for ${(await fatNow()).properties.asset_code}` });
  await expect(fatTests).toContainText('Missing: no OPTICAL_POWER test');
  await fatTests.getByRole('button', { name: 'Record a test…' }).click();
  const form = fatTests.getByRole('form', { name: /^Record a test for / });
  await form.getByLabel('Result').selectOption('PASS');
  await form.getByLabel('Reading (optional)').fill('-18.4 dBm');
  await form.getByLabel('Evidence (photo or file)').setInputFiles({ name: 'meter.txt', mimeType: 'text/plain', buffer: Buffer.from(`power meter ${RUN}: -18.4 dBm`) });
  const saved = page.waitForResponse(r => /\/evidence\/[0-9a-f-]+\/content$/.test(new URL(r.url()).pathname) && r.request().method() === 'PUT');
  await form.getByRole('button', { name: 'Save test' }).click();
  expect((await saved).status()).toBe(200);
  await expect(fatTests).toContainText('Ready to verify', { timeout: 30_000 });
  await expect(fatTests).toContainText('OPTICAL_POWER PASS (1 evidence)');

  // the e2e administrator installed it: verifying their own work needs a recorded override
  const verify = (override?: string) => api.post(`${API}/designs/${design.id}/deployment/progress`, {
    data: { items: [{ kind: 'asset', id: fat.properties.id }], action: 'verify', override_reason: override ?? null } })
    .then(r => data<{ changed: unknown[]; refused: { reason: string }[] }>(r));
  const refused = await verify();
  expect(refused.refused[0].reason).toBe('You installed it, so someone else has to verify it (or give an override reason)');
  const verified = await verify(`Sole technician (e2e ${RUN})`);
  expect(verified.refused).toEqual([]);
  await showDeployment(() => page.reload());
  await expect(page.getByRole('region', { name: 'Tests and evidence' }).getByText(`verified by override: Sole technician (e2e ${RUN})`))
    .toBeVisible({ timeout: 30_000 });

  // Chunk 3.5: finish the remaining tests, then review and accept revision B through the UI.
  const progressUrl = `${API}/designs/${design.id}/deployment`;
  const pending = await data<{ quality: { kind: string; id: string; required: string[]; state: string }[] }>(await api.get(progressUrl));
  const bytes = Buffer.from(`Acceptance evidence ${RUN}`);
  for (const item of pending.quality.filter(i => i.state !== 'VERIFIED')) {
    for (const kind of item.required) {
      const recorded = await data<{ id: string }>(await api.post(`${progressUrl}/tests`, {
        data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' },
      }));
      const evidence = await data<{ id: string }>(await api.post(`${progressUrl}/evidence`, {
        data: { kind: item.kind, id: item.id, test_id: recorded.id, filename: 'acceptance.txt', content_type: 'text/plain',
          size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') },
      }));
      await data(await api.put(`${progressUrl}/evidence/${evidence.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
    }
  }
  const checked = await data<{ refused: unknown[] }>(await api.post(`${progressUrl}/progress`, {
    data: { items: pending.quality.filter(i => i.state !== 'VERIFIED').map(i => ({ kind: i.kind, id: i.id })),
      action: 'verify', override_reason: `Acceptance inspector override ${RUN}` },
  }));
  expect(checked.refused).toEqual([]);
  await passFinalInspection(await apiClient('inspector'), design.id);       // chunk 4.3: by someone other than the acceptor
  await showDeployment(() => page.reload());
  await page.getByRole('button', { name: 'Review as-built acceptance…' }).click();
  const acceptance = page.getByRole('dialog', { name: 'Accept as-built' });
  await expect(acceptance).toContainText('current prices');
  await expect(acceptance).toContainText(after.deployment.package_number);
  await acceptance.getByLabel('Acceptance note (optional)').fill(`Accepted ${RUN}`);
  const accepted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/deployment/accept') && r.request().method() === 'POST');
  await acceptance.getByRole('button', { name: 'Accept as-built', exact: true }).click();
  expect((await accepted).status()).toBe(200);
  await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('submitted');
  await showDeployment(() => page.reload());
  await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('is preserved');
  await expect(page.getByRole('region', { name: 'Field submissions' }).getByRole('button', { name: 'Accept', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Promote to the live network…' })).toBeVisible();
  const final = await data<{ deployment: { status: string; asbuilt_version_no: number; version_no: number; asbuilt_boq: { status: string } } }>(await api.get(progressUrl));
  expect(final.deployment.status).toBe('ACCEPTED');
  expect(final.deployment.asbuilt_version_no).toBeGreaterThan(final.deployment.version_no);
  expect(final.deployment.asbuilt_boq.status).toBe('submitted');
  await page.getByRole('region', { name: 'Accepted as-built' }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/asbuilt-accepted.png', fullPage: true });
  await page.goto(`/projects/${design.projectId}?tab=as-built`);
  const builtRow = page.getByRole('table', { name: 'As-built by design' }).getByRole('row').filter({ hasText: design.name });
  await expect(builtRow).toContainText(`Version ${final.deployment.asbuilt_version_no}`, { timeout: 30_000 });
  await expect(builtRow).toContainText('submitted');

  // Chunk 3.6: publish accepted B through the real UI; retry returns the same batch and identity map.
  await showDeployment(() => page.goto(deploymentUrl));
  await page.getByRole('button', { name: 'Promote to the live network…' }).click();
  const confirmation = page.getByRole('alertdialog', { name: 'Confirm promotion' });
  const publication = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
  await confirmation.getByRole('button', { name: 'Promote', exact: true }).click();
  const published = await data<PromoteResult>(await publication);
  expect(published.handover).toBeTruthy();
  const batch = published.handover!;
  expect(batch.id_map.filter(m => m.kind === 'asset' || m.kind === 'cable')).toHaveLength(3);
  expect(batch.id_map.every(m => m.proposed_id === m.operational_id)).toBe(true);
  await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  const repeated = await data<PromoteResult>(await api.post(`${API}/designs/${design.id}/promote`));
  expect(repeated).toEqual(published);
  await showDeployment(() => page.reload());
  await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  for (const item of batch.id_map.filter(m => m.kind === 'asset')) {
    const live = await data<{ id: string; lifecycle_status: string }>(await api.get(`${API}/network/assets/${item.operational_id}`));
    expect(live.id).toBe(item.proposed_id);
    expect(live.lifecycle_status).toBe('ACTIVE');
  }
  await page.getByLabel('Handover batch').scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/handover-batch.png', fullPage: true });
  await api.dispose();
});
