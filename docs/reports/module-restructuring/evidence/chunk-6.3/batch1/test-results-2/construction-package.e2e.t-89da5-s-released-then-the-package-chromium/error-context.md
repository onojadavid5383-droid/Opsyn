# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: construction-package.e2e.ts >> Release construction package shows exactly what is released, then the package
- Location: e2e\construction-package.e2e.ts:39:1

# Error details

```
Error: expect(locator).toContainText(expected) failed

Locator: getByLabel('Construction package', { exact: true })
Expected pattern: /-PKG-\d{4}/
Received string:  "Package detailsDesign version1BOQPRJ-2026-0002-BOQ-0218Fingerprintaf81a7db55e2"
Timeout: 30000ms

Call log:
  - Expect "toContainText" getByLabel('Construction package', { exact: true }) with timeout 30000ms
  - waiting for getByLabel('Construction package', { exact: true })
    56 × locator resolved to <section class="_deployDetails_3svwp_815" aria-label="Construction package">…</section>
       - unexpected value "Package detailsDesign version1BOQPRJ-2026-0002-BOQ-0218Fingerprintaf81a7db55e2"

```

```yaml
- region "Construction package":
  - heading "Package details" [level=3]
  - term: Design version
  - definition: "1"
  - term: BOQ
  - definition:
    - code: PRJ-2026-0002-BOQ-0218
  - term: Fingerprint
  - definition:
    - code: af81a7db55e2
```

# Test source

```ts
  1   | // Chunks 3.1 (DC-9), 3.2 and 3.3: releasing a construction package, reviewing what the field submits, and a variation. In a design's Deployment panel, "Release construction package…"
  2   | // shows exactly what is released -- the design and version, the approved BOQ, the device/cable count and the BOQ's
  3   | // fingerprint -- and "Release package" makes the package {project}-PKG-000k, which the panel then shows with that BOQ.
  4   | // Real dev stack. Each run releases one small approved design in a dedicated engineering project ("E2E construction
  5   | // packages", found or created once): released designs can't be deleted, so they are kept there, apart from REF data.
  6   | import { expect, test, type APIRequestContext } from '@playwright/test';
  7   | import type { PromoteResult } from '../shared-types';
  8   | import { createHash } from 'node:crypto';
  9   | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  10  | 
  11  | test.describe.configure({ timeout: 240_000 });
  12  | const PROJECT = 'E2E construction packages';
  13  | const RUN = Date.now().toString(36).toUpperCase();
  14  | 
  15  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  16  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  17  |   return (await res.json()).data as T;
  18  | }
  19  | 
  20  | async function releasableDesign(api: APIRequestContext): Promise<{ id: string; name: string; projectId: string }> {
  21  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  22  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  23  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  24  |   const name = `Release ${RUN}`;
  25  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name } }));
  26  |   const op = (b: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/operations`, { data: b })
  27  |     .then(r => data<{ operation: { asset_id: string } }>(r));
  28  |   const at = (dy: number) => ({ lng: 3.4265, lat: 6.4475 + dy });
  29  |   const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', ...at(0) })).operation.asset_id;
  30  |   const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0006) })).operation.asset_id;
  31  |   await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  32  |   for (const path of ['submit', 'boq/submit']) {
  33  |     const r = await data<{ id: string }>(await api.post(`${API}/designs/${design.id}/${path}`, { data: {} }));
  34  |     for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${r.id}/decide`, { data: { decision: 'APPROVE' } }));
  35  |   }
  36  |   return { id: design.id, name, projectId };
  37  | }
  38  | 
  39  | test('Release construction package shows exactly what is released, then the package', async ({ page }) => {
  40  |   const api = await apiClient();
  41  |   const design = await releasableDesign(api);
  42  |   const before = await data<{ gate: { can_deploy: boolean; baseline: { boq_number: string; content_hash: string; version_no: number } }; items: number }>(
  43  |     await api.get(`${API}/designs/${design.id}/deployment`));
  44  |   expect(before.gate.can_deploy).toBe(true);
  45  |   const released = before.gate.baseline;
  46  | 
  47  |   await loginUi(page);
  48  |   // A page load fires several design requests at once; on a loaded dev stack the deployment read can queue behind
  49  |   // them for more than the 15 s expect timeout. Wait for that read itself before asserting what the drawer shows.
  50  |   const showDeployment = async (navigate: () => Promise<unknown>) => {
  51  |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`)
  52  |       && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
  53  |     await navigate();
  54  |     await loaded;
  55  |   };
  56  |   const deploymentUrl = `/network?mode=design&design=${design.id}&panel=deployment`;
  57  |   await showDeployment(() => page.goto(deploymentUrl));
  58  |   await page.getByRole('button', { name: 'Release construction package…' }).click();
  59  |   const dialog = page.getByRole('dialog', { name: 'Release construction package' });
  60  |   await expect(dialog).toContainText(`${design.name}, version ${released.version_no}`);
  61  |   await expect(dialog).toContainText(released.boq_number);
  62  |   await expect(dialog).toContainText(released.content_hash.slice(0, 12));
  63  |   await expect(dialog).toContainText(`Devices and cables${before.items}`);
  64  | 
  65  |   await dialog.getByLabel('Note for the field (optional)').fill(`e2e ${RUN}`);
  66  |   const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  67  |   await dialog.getByRole('button', { name: 'Release package' }).click();
  68  |   expect((await done).status()).toBe(201);
  69  | 
  70  |   const pkg = page.getByLabel('Construction package', { exact: true });
> 71  |   await expect(pkg).toContainText(/-PKG-\d{4}/, { timeout: 30_000 });
      |                     ^ Error: expect(locator).toContainText(expected) failed
  72  |   await expect(pkg).toContainText(released.boq_number);
  73  |   const after = await data<{ deployment: { package_number: string; boq_number: string; boq_content_hash: string } }>(
  74  |     await api.get(`${API}/designs/${design.id}/deployment`));
  75  |   expect(after.deployment.boq_number).toBe(released.boq_number);
  76  |   expect(after.deployment.boq_content_hash).toBe(released.content_hash);
  77  |   await expect(pkg).toContainText(after.deployment.package_number);
  78  | 
  79  |   // Chunk 3.2: what the field reports is a submission; nothing changes on the design until it is reviewed
  80  |   type Feature = { geometry: { coordinates: number[] }; properties: { kind: string; id: string; asset_type?: string; name?: string; asset_code?: string } };
  81  |   const features = async () => (await data<{ features: Feature[] }>(await api.get(`${API}/designs/${design.id}/features`))).features;
  82  |   const all = await features();
  83  |   await data(await api.post(`${API}/designs/${design.id}/deployment/progress`, {
  84  |     data: { items: all.map(f => ({ kind: f.properties.kind, id: f.properties.id })), action: 'install' } }));
  85  |   const fat = all.find(f => f.properties.asset_type === 'FAT')!;
  86  |   const sub = (body: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/deployment/submissions`, { data: body })
  87  |     .then(r => data<{ id: string; status: string }>(r));
  88  |   await sub({ kind: 'SUBSTITUTION', target_id: fat.properties.id, payload: { name: `FAT 1:16 ${RUN}`, reason: '1:8 out of stock' } });
  89  |   const [lng, lat] = fat.geometry.coordinates;
  90  |   await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,
  91  |               payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  92  |   const again = await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,       // a retried upload
  93  |                             payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  94  |   const fatNow = () => features().then(fs => fs.find(f => f.properties.id === fat.properties.id)!);
  95  |   expect((await fatNow()).properties.name).not.toBe(`FAT 1:16 ${RUN}`);                            // not applied yet
  96  | 
  97  |   await showDeployment(() => page.reload());
  98  |   const review = page.getByRole('region', { name: 'Field submissions' });
  99  |   await expect(review).toContainText('2 to review', { timeout: 30_000 });
  100 |   const substitution = review.getByRole('listitem', { name: /^Substitution/ });
  101 |   // Chunk 3.3: a substitution is a scope change -- it needs an approved variation before it can be accepted
  102 |   await expect(substitution.getByLabel('Variation')).toContainText('Outside tolerance');
  103 |   await expect(substitution.getByRole('button', { name: 'Accept' })).toBeDisabled();
  104 |   await substitution.getByRole('button', { name: 'Raise variation…' }).click();
  105 |   const raise = substitution.getByRole('form', { name: 'Raise variation' });
  106 |   await raise.getByLabel('Why is the change needed?').fill('1:8 unavailable for six weeks');
  107 |   await raise.getByLabel('Cost impact (optional)').fill('4500');
  108 |   await raise.getByLabel('Schedule impact in days (optional)').fill('0');
  109 |   const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  110 |   await raise.getByRole('button', { name: 'Raise variation' }).click();
  111 |   expect((await raised).status()).toBe(201);
  112 |   await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 is in review', { timeout: 30_000 });
  113 |   const variationId = (await data<{ id: string; variation: { id: string } | null }[]>(
  114 |     await api.get(`${API}/designs/${design.id}/deployment/submissions`))).find(s => s.variation)!.variation!.id;
  115 |   for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${variationId}/decide`, { data: { decision: 'APPROVE' } }));
  116 |   await showDeployment(() => page.reload());
  117 |   await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 approved', { timeout: 30_000 });
  118 |   await substitution.getByRole('button', { name: 'Accept' }).click();
  119 |   await expect(substitution).toContainText('Accepted', { timeout: 30_000 });
  120 |   expect((await fatNow()).properties.name).toBe(`FAT 1:16 ${RUN}`);                                 // applied on acceptance
  121 | 
  122 |   const position = review.getByRole('listitem', { name: /^Device position/ });
  123 |   await position.getByRole('button', { name: 'Reject…' }).click();
  124 |   await position.getByLabel('Why is it rejected?').fill('Photo shows it on the planned pole');
  125 |   await position.getByRole('button', { name: 'Reject', exact: true }).click();
  126 |   await expect(position).toContainText('Rejected: Photo shows it on the planned pole', { timeout: 30_000 });
  127 |   expect((await fatNow()).geometry.coordinates).toEqual([lng, lat]);                                // nothing applied
  128 |   const listed = await data<{ id: string }[]>(await api.get(`${API}/designs/${design.id}/deployment/submissions`));
  129 |   expect(listed.filter(s => s.id === again.id)).toHaveLength(1);                                    // the retry made no duplicate
  130 |   expect(listed).toHaveLength(2);
  131 | 
  132 |   // Chunk 3.4: an item is verified only with each required test passed and its evidence uploaded -- and not by its installer
  133 |   const tests = page.getByRole('region', { name: 'Tests and evidence' });
  134 |   const fatTests = tests.getByRole('listitem', { name: `Tests for ${(await fatNow()).properties.asset_code}` });
  135 |   await expect(fatTests).toContainText('Missing: no OPTICAL_POWER test');
  136 |   await fatTests.getByRole('button', { name: 'Record a test…' }).click();
  137 |   const form = fatTests.getByRole('form', { name: /^Record a test for / });
  138 |   await form.getByLabel('Result').selectOption('PASS');
  139 |   await form.getByLabel('Reading (optional)').fill('-18.4 dBm');
  140 |   await form.getByLabel('Evidence (photo or file)').setInputFiles({ name: 'meter.txt', mimeType: 'text/plain', buffer: Buffer.from(`power meter ${RUN}: -18.4 dBm`) });
  141 |   const saved = page.waitForResponse(r => /\/evidence\/[0-9a-f-]+\/content$/.test(new URL(r.url()).pathname) && r.request().method() === 'PUT');
  142 |   await form.getByRole('button', { name: 'Save test' }).click();
  143 |   expect((await saved).status()).toBe(200);
  144 |   await expect(fatTests).toContainText('Ready to verify', { timeout: 30_000 });
  145 |   await expect(fatTests).toContainText('OPTICAL_POWER PASS (1 evidence)');
  146 | 
  147 |   // the e2e administrator installed it: verifying their own work needs a recorded override
  148 |   const verify = (override?: string) => api.post(`${API}/designs/${design.id}/deployment/progress`, {
  149 |     data: { items: [{ kind: 'asset', id: fat.properties.id }], action: 'verify', override_reason: override ?? null } })
  150 |     .then(r => data<{ changed: unknown[]; refused: { reason: string }[] }>(r));
  151 |   const refused = await verify();
  152 |   expect(refused.refused[0].reason).toBe('You installed it, so someone else has to verify it (or give an override reason)');
  153 |   const verified = await verify(`Sole technician (e2e ${RUN})`);
  154 |   expect(verified.refused).toEqual([]);
  155 |   await showDeployment(() => page.reload());
  156 |   await expect(page.getByRole('region', { name: 'Tests and evidence' }).getByText(`verified by override: Sole technician (e2e ${RUN})`))
  157 |     .toBeVisible({ timeout: 30_000 });
  158 | 
  159 |   // Chunk 3.5: finish the remaining tests, then review and accept revision B through the UI.
  160 |   const progressUrl = `${API}/designs/${design.id}/deployment`;
  161 |   const pending = await data<{ quality: { kind: string; id: string; required: string[]; state: string }[] }>(await api.get(progressUrl));
  162 |   const bytes = Buffer.from(`Acceptance evidence ${RUN}`);
  163 |   for (const item of pending.quality.filter(i => i.state !== 'VERIFIED')) {
  164 |     for (const kind of item.required) {
  165 |       const recorded = await data<{ id: string }>(await api.post(`${progressUrl}/tests`, {
  166 |         data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' },
  167 |       }));
  168 |       const evidence = await data<{ id: string }>(await api.post(`${progressUrl}/evidence`, {
  169 |         data: { kind: item.kind, id: item.id, test_id: recorded.id, filename: 'acceptance.txt', content_type: 'text/plain',
  170 |           size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') },
  171 |       }));
```