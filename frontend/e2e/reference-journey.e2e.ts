// Chunk 3.7: the review plan's reference scenario (§15) as one browser journey on the reference fixture's live plant
// (scripts/seed_fttx_reference.py: REF-OLT-01 → feeder REF-FDR-01 → closure REF-CLO-01, and the pole REF-POLE-EX1).
// A new design is fed from the LIVE closure and references the LIVE pole; it is reviewed, reopened while its BOQ is in
// review (the BOQ is withdrawn as superseded), approved again, released, changed in the field twice (both variations in
// review at once), blocked from acceptance until everything is verified, accepted as built, published, and published
// again with the same result. The live pole keeps its identity and the new FAT traces back to the live OLT.
// Decisions and the user-visible states are driven and read in the UI and re-read after a reload; bulk data entry
// (devices, field reports, test evidence) goes through the API, as the other journeys do.
// The complete negative matrix runs against PostGIS in backend/tests/integration/test_reference_scenario_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { createHash } from 'node:crypto';
import type { PromoteResult } from '../shared-types';
import { API, apiClient, loginUi, passFinalInspection } from './helpers';

test.describe.configure({ timeout: 420_000 });                      // the whole §15 journey: ~5 min on this host
const PROJECT = 'E2E reference journey';
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function live(api: APIRequestContext, code: string): Promise<string> {
  const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: code, field: 'code' } }));
  const hit = hits.find(h => h.asset_code === code);
  expect(hit, `${code} is in the live network (scripts/seed_fttx_reference.py)`).toBeTruthy();
  return hit!.id;
}

test('reference journey: live plant reused, reviewed, released, changed in the field, accepted and published once', async ({ page }) => {
  const api = await apiClient();
  const [olt, closure, pole] = [await live(api, 'REF-OLT-01'), await live(api, 'REF-CLO-01'), await live(api, 'REF-POLE-EX1')];
  const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  const projectId = projects.items.find(p => p.name === PROJECT)?.id
    ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  const name = `Reference ${RUN}`;
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name } }));
  const base = `${API}/designs/${design.id}`;
  const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<{ operation: { asset_id: string } }>(r));
  const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };

  // 1–2. Fed from the live closure; the live pole is referenced, not copied. The feeder route is then adjusted by hand.
  const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4204, lat: 6.44125 })).operation.asset_id;
  const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4212, lat: 6.44125 })).operation.asset_id;
  await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt } });
  await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  await op({ op: 'REUSE_ASSET', asset_id: pole });
  type Feature = { geometry: { type: string; coordinates: number[] | number[][] }; properties: { kind: string; id: string; asset_type?: string; cable_category?: string; asset_code?: string } };
  const features = async () => (await data<{ features: Feature[] }>(await api.get(`${base}/features`))).features;
  const feeder = (await features()).find(f => f.properties.cable_category === 'CLOSURE_FDT')!;
  const [a, b] = [(feeder.geometry.coordinates as number[][])[0], (feeder.geometry.coordinates as number[][]).at(-1)!];
  const bend = [(a[0] + b[0]) / 2, a[1] + 0.0002];
  await data(await api.post(`${base}/operations`, { data: { op: 'EDIT_CABLE_GEOM', id: feeder.properties.id, coordinates: [a, bend, b] } }));

  // 3. Review in the UI: submit, approve, submit the BOQ, then reopen -- the BOQ in review is withdrawn as superseded
  await loginUi(page);
  const review = page.getByRole('complementary', { name: 'Review and approval' });
  const openReview = async (navigate: () => Promise<unknown>) => {     // Review opens from the design toolbar
    const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/approvals`) && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
    await navigate();
    await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Review', exact: true }).waitFor();
    if (!(await review.isVisible())) await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Review', exact: true }).click();
    await loaded;
    await expect(review).toBeVisible();
  };
  await openReview(() => page.goto(`/network?mode=design&design=${design.id}`));
  const submitBox = review.getByRole('region', { name: 'Submit the design' });
  const checked = page.waitForResponse(r => /\/designs\/[0-9a-f-]+\/validat/.test(r.url()) && r.request().method() === 'POST' && r.ok());
  await submitBox.getByRole('button', { name: 'Check the design first' }).click();      // the shared validation, in the UI
  await checked;
  const submitted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/submit`) && r.request().method() === 'POST');
  await submitBox.getByRole('button', { name: /^Submit/ }).click({ timeout: 30_000 });
  expect((await submitted).status()).toBeLessThan(300);
  const firstDesignReq = (await data<{ requests: { id: string; subject_type: string; status: string }[] }>(await api.get(`${base}/approvals`)))
    .requests.find(r => r.subject_type === 'DESIGN_VERSION' && r.status === 'PENDING')!;
  await approve(firstDesignReq.id);
  await openReview(() => page.reload());
  const boqSubmitted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/boq/submit`) && r.request().method() === 'POST');
  await review.getByRole('button', { name: 'Submit the BOQ' }).click();
  expect((await boqSubmitted).status()).toBeLessThan(300);
  await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('pending', { timeout: 30_000 });
  const reopened = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/reopen`) && r.request().method() === 'POST');
  await review.getByRole('button', { name: /Reopen for changes/ }).click();
  expect((await reopened).status()).toBe(200);
  await openReview(() => page.reload());
  await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('withdrawn', { timeout: 30_000 });
  // approved again on the new version, and its BOQ can now be submitted (it used to fail on the stale request)
  await data(await api.post(`${base}/submit`, { data: { note: `Design A ${RUN}` } }));
  const designA = (await data<{ requests: { id: string; subject_type: string; status: string }[] }>(await api.get(`${base}/approvals`)))
    .requests.find(r => r.subject_type === 'DESIGN_VERSION' && r.status === 'PENDING')!;
  await approve(designA.id);
  const boq = await data<{ id: string }>(await api.post(`${base}/boq/submit`, { data: {} }));
  await approve(boq.id);
  await openReview(() => page.reload());
  await expect(review.getByRole('region', { name: 'BOQ revision 2 review' })).toContainText('approved', { timeout: 30_000 });
  await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('withdrawn');
  const gate = await data<{ gate: { can_deploy: boolean; baseline: { id: string; boq_number: string } } }>(await api.get(`${base}/deployment`));
  expect(gate.gate.can_deploy).toBe(true);

  // 4. Release exactly those approvals through the UI
  const showDeployment = async (navigate: () => Promise<unknown>) => {
    const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`) && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
    await navigate();
    await loaded;
  };
  await showDeployment(() => page.goto(`/network?mode=design&design=${design.id}&panel=deployment`));
  await page.getByRole('button', { name: 'Release construction package…' }).click();
  const release = page.getByRole('dialog', { name: 'Release construction package' });
  await expect(release).toContainText(gate.gate.baseline.boq_number);
  const deployed = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  await release.getByRole('button', { name: 'Release package' }).click();
  expect((await deployed).status()).toBe(201);
  await expect(page.getByLabel('Construction package')).toContainText(gate.gate.baseline.boq_number, { timeout: 30_000 });

  // Chunk 4.2: stores issue 150 m of the feeder cable to the package, in the UI
  const materialsBox = page.getByRole('region', { name: 'Materials issued and returned' });
  const recordMaterial = async (line: RegExp, movement: string, amount: string) => {
    const form = materialsBox.getByRole('form', { name: 'Record material' });
    const option = form.getByLabel('BOQ line').locator('option', { hasText: line });
    await expect(option).toHaveCount(1);                                            // the section has loaded its lines
    await form.getByLabel('BOQ line').selectOption({ label: (await option.textContent())! });
    const kind = form.getByLabel('Movement');
    if (await kind.isEnabled()) await kind.selectOption({ label: movement });
    else await expect(kind.locator('option:checked')).toHaveText(movement);          // after acceptance: returns only
    await form.getByLabel(/^Quantity/).fill(amount);
    const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/materials`) && r.request().method() === 'POST');
    await form.getByRole('button', { name: 'Record' }).click();
    return (await saved).status();
  };
  expect(await recordMaterial(/Closure to FDT cable/, 'Issued from stores', '150')).toBe(201);

  // 5. Field: the feeder went further round; the FAT got a 1:16 splitter. Both need a variation.
  const items = (await features()).map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  await data(await api.post(`${base}/deployment/progress`, { data: { items, action: 'install' } }));
  const report = (body: Record<string, unknown>) => api.post(`${base}/deployment/submissions`, { data: body }).then(r => data<{ id: string; needs_variation: boolean }>(r));
  const route = await report({ kind: 'CABLE_ROUTE', target_id: feeder.properties.id,
    payload: { geometry: { type: 'LineString', coordinates: [a, [bend[0], bend[1] + 0.0004], b] } } });
  const swap = await report({ kind: 'SUBSTITUTION', target_id: fat, payload: { capacity: 16, reason: '1:8 out of stock; 1:16 fitted' } });
  expect(route.needs_variation && swap.needs_variation).toBe(true);

  // 6. Both variations raised in the UI and in review at the same time (one per submission, chunk 3.7)
  await showDeployment(() => page.reload());
  const field = page.getByRole('region', { name: 'Field submissions' });
  const raiseFor = async (item: ReturnType<Page['getByRole']>, why: string) => {
    await item.getByRole('button', { name: 'Raise variation…' }).click();
    const form = item.getByRole('form', { name: 'Raise variation' });
    await form.getByLabel('Why is the change needed?').fill(why);
    const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
    await form.getByRole('button', { name: 'Raise variation' }).click();
    expect((await raised).status()).toBe(201);
    await expect(item.getByLabel('Variation')).toContainText('is in review', { timeout: 30_000 });
  };
  const routeItem = field.getByRole('listitem', { name: /^Cable route/ });
  const swapItem = field.getByRole('listitem', { name: /^Substitution/ });
  await raiseFor(routeItem, `Detour round a culvert (${RUN})`);
  await raiseFor(swapItem, `1:16 splitter fitted (${RUN})`);
  await showDeployment(() => page.reload());
  await expect(routeItem.getByLabel('Variation')).toContainText('is in review');
  await expect(swapItem.getByLabel('Variation')).toContainText('is in review');
  const acceptance = page.getByRole('region', { name: 'As-built acceptance' });
  await expect(acceptance).toContainText('still to verify');                                      // blocked
  const refused = await api.post(`${base}/deployment/accept`, { data: {} });
  expect(refused.status()).toBe(409);
  for (const s of (await data<{ id: string; variation: { id: string } | null }[]>(await api.get(`${base}/deployment/submissions`)))) {
    await approve(s.variation!.id);
  }
  await showDeployment(() => page.reload());
  for (const item of [routeItem, swapItem]) {
    await expect(item.getByLabel('Variation')).toContainText('approved', { timeout: 30_000 });
    await item.getByRole('button', { name: 'Accept', exact: true }).click();
    await expect(item).toContainText('Accepted', { timeout: 30_000 });
  }
  // tests with complete evidence, then verification
  const progress = await data<{ quality: { kind: string; id: string; required: string[]; state: string }[] }>(await api.get(`${base}/deployment`));
  const bytes = Buffer.from(`Reference journey evidence ${RUN}`);
  for (const item of progress.quality.filter(i => i.state !== 'VERIFIED')) {
    for (const kind of item.required) {
      const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
      const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
        filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
      await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
    }
  }
  const verified = await data<{ refused: unknown[] }>(await api.post(`${base}/deployment/progress`, {
    data: { items, action: 'verify', override_reason: `Inspector override ${RUN}` } }));                // every released item, tested or not
  expect(verified.refused).toEqual([]);

  // Chunk 4.3 (DC-38, DC-39): inspections and defects, in the UI; the inspector account is the second person
  const inspector = await apiClient('inspector');
  await showDeployment(() => page.reload());
  const checks = page.getByRole('region', { name: 'Inspections and defects' });
  await expect(checks).toContainText('Still needed: no FINAL inspection.');
  // a blocking defect: raised and fixed (with evidence) by the engineer, verified by the inspector
  const what = `FDT door does not lock (${RUN})`;
  await checks.getByRole('button', { name: 'Raise a defect…' }).click();
  const raiseForm = checks.getByRole('form', { name: 'Raise a defect' });
  await raiseForm.getByLabel('What is wrong?').fill(what);
  const raisedDefect = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/defects`) && r.request().method() === 'POST');
  await raiseForm.getByRole('button', { name: 'Raise defect' }).click();
  expect((await raisedDefect).status()).toBe(201);
  const defectItem = checks.getByRole('listitem', { name: `Blocking defect: ${what}` });
  await expect(defectItem).toContainText('open', { timeout: 30_000 });
  await defectItem.getByRole('button', { name: 'Record fix…' }).click();
  const fixForm = defectItem.getByRole('form', { name: 'Record fix' });
  await fixForm.getByLabel('How was it fixed?').fill('Hinge and lock replaced');
  await fixForm.getByLabel('Evidence of the fix').setInputFiles({ name: 'door.txt', mimeType: 'text/plain', buffer: Buffer.from(`door fixed ${RUN}`) });
  const fixed = page.waitForResponse(r => /[/]defects[/][0-9a-f-]+[/]fix$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  await fixForm.getByRole('button', { name: 'Save fix' }).click();
  expect((await fixed).status()).toBe(200);
  await expect(defectItem).toContainText('fixed, to verify', { timeout: 30_000 });
  const defectId = (await data<{ inspections: { defects: { id: string; description: string }[] } }>(await api.get(`${base}/deployment`)))
    .inspections.defects.find(x => x.description === what)!.id;
  expect((await api.post(`${base}/deployment/defects/${defectId}/verify`, { data: {} })).status()).toBe(403);   // not the fixer
  await data(await inspector.post(`${base}/deployment/defects/${defectId}/verify`, { data: {} }));
  // the engineer (who will accept) records the FINAL inspection in the UI: it doesn't count for them
  const insForm = checks.getByRole('form', { name: 'Record an inspection' });
  await insForm.getByLabel('Evidence (photo or report)').setInputFiles({ name: 'final.txt', mimeType: 'text/plain', buffer: Buffer.from(`final ${RUN}`) });
  const inspected = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/inspections`) && r.request().method() === 'POST');
  // the file is uploaded after the inspection is saved: wait for the upload itself before leaving the page
  const uploaded = page.waitForResponse(r => /[/]evidence[/][0-9a-f-]+[/]content$/.test(new URL(r.url()).pathname) && r.request().method() === 'PUT');
  await insForm.getByRole('button', { name: 'Record inspection' }).click();
  expect((await inspected).status()).toBe(201);
  expect((await uploaded).status()).toBe(200);
  await showDeployment(() => page.reload());
  await expect(checks.getByRole('listitem', { name: 'FINAL inspection PASS' }).first()).toContainText('1 evidence', { timeout: 30_000 });
  await expect(checks.getByRole('listitem', { name: `Blocking defect: ${what}` })).toContainText('fix verified');

  // U14: evidence is downloadable by the project's assigned people (here an administrator): the file the browser saves
  // is byte for byte what was uploaded; over HTTP it is an attachment, and never served without a login
  const finalItem = checks.getByRole('listitem', { name: 'FINAL inspection PASS' }).first();
  const saved = page.waitForEvent('download');
  await finalItem.getByRole('button', { name: 'Download final.txt' }).click();
  const file = await saved;
  expect(file.suggestedFilename()).toBe('final.txt');
  const { readFileSync } = await import('node:fs');
  expect(readFileSync(await file.path(), 'utf-8')).toBe(`final ${RUN}`);
  const fixFile = (await data<{ inspections: { defects: { id: string; files: { id: string; filename: string }[] }[] } }>(
    await api.get(`${base}/deployment`))).inspections.defects.find(x => x.id === defectId)!.files[0];
  const got = await api.get(`${base}/deployment/evidence/${fixFile.id}/content`);
  expect(got.status()).toBe(200);
  expect(got.headers()['content-disposition']).toContain("attachment; filename*=UTF-8''door.txt");
  expect(got.headers()['x-content-type-options']).toBe('nosniff');
  expect((await got.body()).toString()).toBe(`door fixed ${RUN}`);
  const { request: anonymous } = await import('@playwright/test');
  const nobody = await anonymous.newContext();
  expect((await nobody.get(`${base}/deployment/evidence/${fixFile.id}/content`)).status()).toBe(401);
  await nobody.dispose();
  const ownInspection = await api.post(`${base}/deployment/accept`, { data: {} });
  expect(ownInspection.status()).toBe(409);
  expect(await ownInspection.text()).toContain('recorded by the person accepting');
  await passFinalInspection(inspector, design.id);

  // 7. Accept revision B in the UI
  await showDeployment(() => page.reload());
  await page.getByRole('button', { name: 'Review as-built acceptance…' }).click();
  const accepted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/deployment/accept') && r.request().method() === 'POST');
  await page.getByRole('dialog', { name: 'Accept as-built' }).getByRole('button', { name: 'Accept as-built', exact: true }).click();
  expect((await accepted).status()).toBe(200);
  await showDeployment(() => page.reload());
  await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('is preserved', { timeout: 30_000 });

  // Chunk 4.1: per baseline line, reported / verified / accepted as built, read back after the reload
  type QLine = { line_key: string; item: string; code: string | null; existing: boolean; baseline: string; reported: string | null;
                 verified: string | null; accepted: string | null; difference: string | null };
  const q = await data<{ lines: QLine[]; as_built: { boq_number: string } | null }>(await api.get(`${base}/deployment/quantities`));
  expect(q.as_built).not.toBeNull();
  const feederLine = q.lines.find(l => l.line_key.startsWith('cable|CLOSURE_FDT|'))!;
  expect(Number(feederLine.accepted)).toBeGreaterThan(Number(feederLine.baseline));                // installed further round
  expect(feederLine.verified).toBe(feederLine.accepted);
  const table = page.getByRole('table', { name: 'Quantities by BOQ line' });
  const rowOf = (l: QLine) => table.getByRole('row', { name: `${l.code ? `${l.code} ` : ''}${l.item}`, exact: true });
  await expect(rowOf(feederLine)).toContainText(`+${Number(feederLine.difference).toLocaleString('en-GB', { maximumFractionDigits: 2 })} m`);
  for (const key of ['asset|FDT', 'asset|FAT']) {
    const l = q.lines.find(x => x.line_key === key)!;
    expect([l.reported, l.verified, l.accepted, l.difference]).toEqual(['1.000', '1.000', '1.000', '0.000']);
  }
  await expect(rowOf(q.lines.find(l => l.existing)!)).toContainText('existing, not built');
  await expect(page.getByRole('region', { name: 'Quantities against the baseline' })).toContainText(q.as_built!.boq_number);

  // Chunk 4.2: after acceptance only returns; more than is out is refused; then the reconciliation after a reload
  expect(await recordMaterial(/Closure to FDT cable/, 'Returned to stores', '1000')).toBe(409);
  await expect(materialsBox.getByRole('alert')).toContainText('is issued and not returned');
  expect(await recordMaterial(/Closure to FDT cable/, 'Returned to stores', '20')).toBe(201);
  await showDeployment(() => page.reload());
  const m = (await data<{ lines: (QLine & { materials: { issued: string; returned: string; installed: string; unaccounted: string } | null })[] }>(
    await api.get(`${base}/deployment/quantities`))).lines.find(l => l.line_key.startsWith('cable|CLOSURE_FDT|'))!.materials!;
  expect([m.issued, m.returned]).toEqual(['150.000', '20.000']);
  expect(Number(m.unaccounted)).toBeCloseTo(150 - 20 - Number(m.installed), 3);
  const matRow = materialsBox.getByRole('table', { name: 'Materials by BOQ line' })
    .getByRole('row', { name: `${feederLine.code ? `${feederLine.code} ` : ''}${feederLine.item}`, exact: true });
  await expect(matRow).toContainText('150 m');
  await expect(matRow).toContainText('20 m');

  // 8. Publish in the UI; the repeat returns the same batch
  await page.getByRole('button', { name: 'Promote to the live network…' }).click();
  const publication = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
  await page.getByRole('alertdialog', { name: 'Confirm promotion' }).getByRole('button', { name: 'Promote', exact: true }).click();
  const published = await data<PromoteResult>(await publication);
  const batch = published.handover!;
  await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  expect(await data<PromoteResult>(await api.post(`${base}/promote`))).toEqual(published);
  await showDeployment(() => page.reload());
  await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });

  // 9. The live pole keeps its identity; the new FAT traces through the live closure to the live OLT
  expect(await live(api, 'REF-POLE-EX1')).toBe(pole);
  expect(batch.id_map.filter(m => m.change_kind === 'REUSE').map(m => m.operational_id)).toEqual([pole]);
  const trace = await data<{ reached_root: boolean; root: { id: string } | null; path_ids: string[] }>(
    await api.get(`${API}/network/assets/${fat}/trace`, { params: { direction: 'upstream' } }));
  expect(trace.reached_root && trace.root?.id).toBe(olt);
  expect(trace.path_ids).toContain(closure);
  const liveFat = await data<{ capacity: number | null; lifecycle_status: string }>(await api.get(`${API}/network/assets/${fat}`));
  expect([liveFat.capacity, liveFat.lifecycle_status]).toEqual([16, 'ACTIVE']);                 // the substitution went live
  await page.getByLabel('Handover batch').scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/reference-journey.png', fullPage: true });

  // 10. Chunk 5.1: the live FAT's details read its life -- the design, the package, acceptance, the handover -- with
  // who and when, found from the live map's search, and the same after a reload
  const fatCode = (await data<{ asset_code: string }>(await api.get(`${API}/network/assets/${fat}`))).asset_code;
  const openLiveFat = async () => {
    await page.getByRole('button', { name: 'Open asset search' }).click();
    const search = page.getByRole('combobox', { name: 'Find an asset' });
    await search.fill(fatCode);
    const timeline = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/assets/${fat}/timeline`) && r.ok(), { timeout: 60_000 });
    await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(fatCode) }).click();
    await page.getByRole('button', { name: 'Show details' }).click();                      // the map popup, then details
    await timeline;
    const details = page.getByRole('complementary', { name: 'Asset details' });
    await details.getByRole('tab', { name: 'Details', exact: true }).click();
    await details.getByRole('tab', { name: 'Timeline' }).click();
    return details.getByRole('list', { name: 'Life of this record, oldest first' });
  };
  const steps = [`Designed in ${name}`, `Released in package ${batch.package_number}`, 'Installed',
    `Accepted as built with ${batch.package_number}`, `Put in service by handover of ${batch.package_number}`];
  for (const navigate of [() => page.goto('/network'), () => page.reload()]) {
    await navigate();
    const life = await openLiveFat();
    const titles = await life.locator('li strong').allTextContents();
    expect(titles.filter(t => steps.includes(t))).toEqual(steps);                                // all there, in order
    await expect(life.getByRole('listitem').filter({ hasText: `Put in service by handover of ${batch.package_number}` }))
      .not.toContainText('Unknown person');
  }
  await page.getByRole('complementary', { name: 'Asset details' }).getByRole('heading', { name: 'Timeline' }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/asset-timeline.png' });
});
