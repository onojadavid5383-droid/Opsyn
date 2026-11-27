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

Locator: getByRole('region', { name: 'Field submissions' }).getByRole('listitem', { name: /^Device position/ })
Expected substring: "Rejected: Photo shows it on the planned pole"
Received string:    "Device position · FAT-1218 — Where it was really installedAwaiting review · Changed since it was captured: reject it and capture it againMoved 11.06 m (tolerance 2 m)Outside tolerance: raise a variation before it can be accepted.AcceptRaise variation…Reject…"
Timeout: 30000ms

Call log:
  - Expect "toContainText" getByRole('region', { name: 'Field submissions' }).getByRole('listitem', { name: /^Device position/ }) with timeout 30000ms
  - waiting for getByRole('region', { name: 'Field submissions' }).getByRole('listitem', { name: /^Device position/ })
    2 × locator resolved to <li data-status="SUBMITTED" aria-label="Device position FAT-1218">…</li>
      - unexpected value "Device position · FAT-1218 — Where it was really installedAwaiting review · Changed since it was captured: reject it and capture it againMoved 11.06 m (tolerance 2 m)Outside tolerance: raise a variation before it can be accepted.Why is it rejected?RejectCancel"
    59 × locator resolved to <li data-status="SUBMITTED" aria-label="Device position FAT-1218">…</li>
       - unexpected value "Device position · FAT-1218 — Where it was really installedAwaiting review · Changed since it was captured: reject it and capture it againMoved 11.06 m (tolerance 2 m)Outside tolerance: raise a variation before it can be accepted.AcceptRaise variation…Reject…"

```

```yaml
- listitem "Device position FAT-1218":
  - paragraph:
    - strong: Device position
    - text: ·
    - code: FAT-1218
    - text: — Where it was really installed
  - paragraph:
    - text: Awaiting review
    - strong: "· Changed since it was captured: reject it and capture it again"
  - paragraph: Moved 11.06 m (tolerance 2 m)
  - paragraph: "Outside tolerance: raise a variation before it can be accepted."
  - button "Accept" [disabled]
  - button "Raise variation…"
  - button "Reject…"
```

# Test source

```ts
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
  71  |   // The package number heads the Deployment drawer; the package section lists what was released
  72  |   await expect(page.getByRole('complementary', { name: 'Deployment' }).locator('header')).toContainText(/-PKG-\d{4}/, { timeout: 30_000 });
  73  |   await expect(pkg).toContainText(released.boq_number);
  74  |   const after = await data<{ deployment: { package_number: string; boq_number: string; boq_content_hash: string } }>(
  75  |     await api.get(`${API}/designs/${design.id}/deployment`));
  76  |   expect(after.deployment.boq_number).toBe(released.boq_number);
  77  |   expect(after.deployment.boq_content_hash).toBe(released.content_hash);
  78  |   await expect(page.getByRole('complementary', { name: 'Deployment' }).locator('header')).toContainText(after.deployment.package_number);
  79  | 
  80  |   // Chunk 3.2: what the field reports is a submission; nothing changes on the design until it is reviewed
  81  |   type Feature = { geometry: { coordinates: number[] }; properties: { kind: string; id: string; asset_type?: string; name?: string; asset_code?: string } };
  82  |   const features = async () => (await data<{ features: Feature[] }>(await api.get(`${API}/designs/${design.id}/features`))).features;
  83  |   const all = await features();
  84  |   await data(await api.post(`${API}/designs/${design.id}/deployment/progress`, {
  85  |     data: { items: all.map(f => ({ kind: f.properties.kind, id: f.properties.id })), action: 'install' } }));
  86  |   const fat = all.find(f => f.properties.asset_type === 'FAT')!;
  87  |   const sub = (body: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/deployment/submissions`, { data: body })
  88  |     .then(r => data<{ id: string; status: string }>(r));
  89  |   await sub({ kind: 'SUBSTITUTION', target_id: fat.properties.id, payload: { name: `FAT 1:16 ${RUN}`, reason: '1:8 out of stock' } });
  90  |   const [lng, lat] = fat.geometry.coordinates;
  91  |   await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,
  92  |               payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  93  |   const again = await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,       // a retried upload
  94  |                             payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  95  |   const fatNow = () => features().then(fs => fs.find(f => f.properties.id === fat.properties.id)!);
  96  |   expect((await fatNow()).properties.name).not.toBe(`FAT 1:16 ${RUN}`);                            // not applied yet
  97  | 
  98  |   await showDeployment(() => page.reload());
  99  |   const review = page.getByRole('region', { name: 'Field submissions' });
  100 |   await expect(review).toContainText('2 to review', { timeout: 30_000 });
  101 |   const substitution = review.getByRole('listitem', { name: /^Substitution/ });
  102 |   // Chunk 3.3: a substitution is a scope change -- it needs an approved variation before it can be accepted
  103 |   await expect(substitution.getByLabel('Variation')).toContainText('Outside tolerance');
  104 |   await expect(substitution.getByRole('button', { name: 'Accept' })).toBeDisabled();
  105 |   await substitution.getByRole('button', { name: 'Raise variation…' }).click();
  106 |   const raise = substitution.getByRole('form', { name: 'Raise variation' });
  107 |   await raise.getByLabel('Why is the change needed?').fill('1:8 unavailable for six weeks');
  108 |   await raise.getByLabel('Cost impact (optional)').fill('4500');
  109 |   await raise.getByLabel('Schedule impact in days (optional)').fill('0');
  110 |   const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  111 |   await raise.getByRole('button', { name: 'Raise variation' }).click();
  112 |   expect((await raised).status()).toBe(201);
  113 |   await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 is in review', { timeout: 30_000 });
  114 |   const variationId = (await data<{ id: string; variation: { id: string } | null }[]>(
  115 |     await api.get(`${API}/designs/${design.id}/deployment/submissions`))).find(s => s.variation)!.variation!.id;
  116 |   for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${variationId}/decide`, { data: { decision: 'APPROVE' } }));
  117 |   await showDeployment(() => page.reload());
  118 |   await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 approved', { timeout: 30_000 });
  119 |   await substitution.getByRole('button', { name: 'Accept' }).click();
  120 |   await expect(substitution).toContainText('Accepted', { timeout: 30_000 });
  121 |   expect((await fatNow()).properties.name).toBe(`FAT 1:16 ${RUN}`);                                 // applied on acceptance
  122 | 
  123 |   const position = review.getByRole('listitem', { name: /^Device position/ });
  124 |   await position.getByRole('button', { name: 'Reject…' }).click();
  125 |   await position.getByLabel('Why is it rejected?').fill('Photo shows it on the planned pole');
  126 |   await position.getByRole('button', { name: 'Reject', exact: true }).click();
> 127 |   await expect(position).toContainText('Rejected: Photo shows it on the planned pole', { timeout: 30_000 });
      |                          ^ Error: expect(locator).toContainText(expected) failed
  128 |   expect((await fatNow()).geometry.coordinates).toEqual([lng, lat]);                                // nothing applied
  129 |   const listed = await data<{ id: string }[]>(await api.get(`${API}/designs/${design.id}/deployment/submissions`));
  130 |   expect(listed.filter(s => s.id === again.id)).toHaveLength(1);                                    // the retry made no duplicate
  131 |   expect(listed).toHaveLength(2);
  132 | 
  133 |   // Chunk 3.4: an item is verified only with each required test passed and its evidence uploaded -- and not by its installer
  134 |   const tests = page.getByRole('region', { name: 'Tests and evidence' });
  135 |   const fatTests = tests.getByRole('listitem', { name: `Tests for ${(await fatNow()).properties.asset_code}` });
  136 |   await expect(fatTests).toContainText('Missing: no OPTICAL_POWER test');
  137 |   await fatTests.getByRole('button', { name: 'Record a test…' }).click();
  138 |   const form = fatTests.getByRole('form', { name: /^Record a test for / });
  139 |   await form.getByLabel('Result').selectOption('PASS');
  140 |   await form.getByLabel('Reading (optional)').fill('-18.4 dBm');
  141 |   await form.getByLabel('Evidence (photo or file)').setInputFiles({ name: 'meter.txt', mimeType: 'text/plain', buffer: Buffer.from(`power meter ${RUN}: -18.4 dBm`) });
  142 |   const saved = page.waitForResponse(r => /\/evidence\/[0-9a-f-]+\/content$/.test(new URL(r.url()).pathname) && r.request().method() === 'PUT');
  143 |   await form.getByRole('button', { name: 'Save test' }).click();
  144 |   expect((await saved).status()).toBe(200);
  145 |   await expect(fatTests).toContainText('Ready to verify', { timeout: 30_000 });
  146 |   await expect(fatTests).toContainText('OPTICAL_POWER PASS (1 evidence)');
  147 | 
  148 |   // the e2e administrator installed it: verifying their own work needs a recorded override
  149 |   const verify = (override?: string) => api.post(`${API}/designs/${design.id}/deployment/progress`, {
  150 |     data: { items: [{ kind: 'asset', id: fat.properties.id }], action: 'verify', override_reason: override ?? null } })
  151 |     .then(r => data<{ changed: unknown[]; refused: { reason: string }[] }>(r));
  152 |   const refused = await verify();
  153 |   expect(refused.refused[0].reason).toBe('You installed it, so someone else has to verify it (or give an override reason)');
  154 |   const verified = await verify(`Sole technician (e2e ${RUN})`);
  155 |   expect(verified.refused).toEqual([]);
  156 |   await showDeployment(() => page.reload());
  157 |   await expect(page.getByRole('region', { name: 'Tests and evidence' }).getByText(`verified by override: Sole technician (e2e ${RUN})`))
  158 |     .toBeVisible({ timeout: 30_000 });
  159 | 
  160 |   // Chunk 3.5: finish the remaining tests, then review and accept revision B through the UI.
  161 |   const progressUrl = `${API}/designs/${design.id}/deployment`;
  162 |   const pending = await data<{ quality: { kind: string; id: string; required: string[]; state: string }[] }>(await api.get(progressUrl));
  163 |   const bytes = Buffer.from(`Acceptance evidence ${RUN}`);
  164 |   for (const item of pending.quality.filter(i => i.state !== 'VERIFIED')) {
  165 |     for (const kind of item.required) {
  166 |       const recorded = await data<{ id: string }>(await api.post(`${progressUrl}/tests`, {
  167 |         data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' },
  168 |       }));
  169 |       const evidence = await data<{ id: string }>(await api.post(`${progressUrl}/evidence`, {
  170 |         data: { kind: item.kind, id: item.id, test_id: recorded.id, filename: 'acceptance.txt', content_type: 'text/plain',
  171 |           size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') },
  172 |       }));
  173 |       await data(await api.put(`${progressUrl}/evidence/${evidence.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  174 |     }
  175 |   }
  176 |   const checked = await data<{ refused: unknown[] }>(await api.post(`${progressUrl}/progress`, {
  177 |     data: { items: pending.quality.filter(i => i.state !== 'VERIFIED').map(i => ({ kind: i.kind, id: i.id })),
  178 |       action: 'verify', override_reason: `Acceptance inspector override ${RUN}` },
  179 |   }));
  180 |   expect(checked.refused).toEqual([]);
  181 |   await passFinalInspection(await apiClient('inspector'), design.id);       // chunk 4.3: by someone other than the acceptor
  182 |   await showDeployment(() => page.reload());
  183 |   await page.getByRole('button', { name: 'Review as-built acceptance…' }).click();
  184 |   const acceptance = page.getByRole('dialog', { name: 'Accept as-built' });
  185 |   await expect(acceptance).toContainText('current prices');
  186 |   await expect(acceptance).toContainText(after.deployment.package_number);
  187 |   await acceptance.getByLabel('Acceptance note (optional)').fill(`Accepted ${RUN}`);
  188 |   const accepted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/deployment/accept') && r.request().method() === 'POST');
  189 |   await acceptance.getByRole('button', { name: 'Accept as-built', exact: true }).click();
  190 |   expect((await accepted).status()).toBe(200);
  191 |   await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('submitted');
  192 |   await showDeployment(() => page.reload());
  193 |   await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('is preserved');
  194 |   await expect(page.getByRole('region', { name: 'Field submissions' }).getByRole('button', { name: 'Accept', exact: true })).toHaveCount(0);
  195 |   await expect(page.getByRole('button', { name: 'Promote to the live network…' })).toBeVisible();
  196 |   const final = await data<{ deployment: { status: string; asbuilt_version_no: number; version_no: number; asbuilt_boq: { status: string } } }>(await api.get(progressUrl));
  197 |   expect(final.deployment.status).toBe('ACCEPTED');
  198 |   expect(final.deployment.asbuilt_version_no).toBeGreaterThan(final.deployment.version_no);
  199 |   expect(final.deployment.asbuilt_boq.status).toBe('submitted');
  200 |   await page.getByRole('region', { name: 'Accepted as-built' }).scrollIntoViewIfNeeded();
  201 |   await page.screenshot({ path: 'e2e/.artifacts/asbuilt-accepted.png', fullPage: true });
  202 |   await page.goto(`/projects/${design.projectId}?tab=as-built`);
  203 |   const builtRow = page.getByRole('table', { name: 'As-built by design' }).getByRole('row').filter({ hasText: design.name });
  204 |   await expect(builtRow).toContainText(`Version ${final.deployment.asbuilt_version_no}`, { timeout: 30_000 });
  205 |   await expect(builtRow).toContainText('submitted');
  206 | 
  207 |   // Chunk 3.6: publish accepted B through the real UI; retry returns the same batch and identity map.
  208 |   await showDeployment(() => page.goto(deploymentUrl));
  209 |   await page.getByRole('button', { name: 'Promote to the live network…' }).click();
  210 |   const confirmation = page.getByRole('alertdialog', { name: 'Confirm promotion' });
  211 |   const publication = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
  212 |   await confirmation.getByRole('button', { name: 'Promote', exact: true }).click();
  213 |   const published = await data<PromoteResult>(await publication);
  214 |   expect(published.handover).toBeTruthy();
  215 |   const batch = published.handover!;
  216 |   expect(batch.id_map.filter(m => m.kind === 'asset' || m.kind === 'cable')).toHaveLength(3);
  217 |   expect(batch.id_map.every(m => m.proposed_id === m.operational_id)).toBe(true);
  218 |   await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  219 |   const repeated = await data<PromoteResult>(await api.post(`${API}/designs/${design.id}/promote`));
  220 |   expect(repeated).toEqual(published);
  221 |   await showDeployment(() => page.reload());
  222 |   await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  223 |   for (const item of batch.id_map.filter(m => m.kind === 'asset')) {
  224 |     const live = await data<{ id: string; lifecycle_status: string }>(await api.get(`${API}/network/assets/${item.operational_id}`));
  225 |     expect(live.id).toBe(item.proposed_id);
  226 |     expect(live.lifecycle_status).toBe('ACTIVE');
  227 |   }
```