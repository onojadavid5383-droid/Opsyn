// Chunk 1.2/1.5a: the review screen sends the step it shows. Two reviewers looking at the same step: the first
// decision lands; the second is refused with the server's explanation instead of silently deciding the next step.
// Real dev backend + reference fixture; the design is returned to an editable state afterwards.
import { expect, test, type Page } from '@playwright/test';
import { API, apiClient, ensureReuseDesign, loginUi, makeEditable } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 240_000 });

/** The review drawer, once the approvals it shows have arrived (registered before navigating, so it can't be missed). */
async function showReview(page: Page, designId: string, navigate: () => Promise<unknown>) {
  const approvals = page.waitForResponse(r => r.url().includes(`/designs/${designId}/approvals`) && r.request().method() === 'GET');
  await navigate();
  await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Review' }).click();
  await approvals;
}

async function openReview(page: Page, designId: string) {
  await showReview(page, designId, () => page.goto(`/network?mode=design&design=${designId}`));
  return page.getByRole('button', { name: /Pass engineering review/i });
}

test('a second reviewer on an already-decided step is refused, not applied to the next step', async ({ browser }) => {
  const api = await apiClient();
  const designId = await ensureReuseDesign(api);
  const submitted = await api.post(`${API}/designs/${designId}/submit`, { data: { note: 'e2e: stale step' } });
  expect(submitted.status(), await submitted.text()).toBe(201);
  const requestId = (await submitted.json()).data.id as string;

  const a = await (await browser.newContext()).newPage();
  const b = await (await browser.newContext()).newPage();
  try {
    await loginUi(a);
    await loginUi(b);
    const passA = await openReview(a, designId);
    const passB = await openReview(b, designId);
    await expect(passA).toBeVisible();
    await expect(passB).toBeVisible();                                  // both reviewers see step 1 open

    const sentA = a.waitForRequest(r => new URL(r.url()).pathname.endsWith(`/approvals/${requestId}/decide`));
    const doneA = a.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/approvals/${requestId}/decide`));
    await passA.click();
    expect((await sentA).postDataJSON()).toMatchObject({ decision: 'APPROVE', step_no: 1 });
    expect((await doneA).status()).toBe(200);

    const doneB = b.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/approvals/${requestId}/decide`));
    await passB.click();                                                // B still shows step 1
    expect((await doneB).status()).toBe(409);
    await expect(b.getByRole('alert')).toContainText('already been decided');

    // Persisted: step 1 approved once, step 2 still open (B's click did not decide it)
    const req = (await (await api.get(`${API}/designs/${designId}/approvals`)).json()).data.requests
      .find((r: { id: string }) => r.id === requestId);
    expect(req.steps.map((s: { step_no: number; status: string }) => [s.step_no, s.status])).toEqual([[1, 'APPROVED'], [2, 'PENDING']]);

    await showReview(b, designId, () => b.reload());
    try {
      await expect(b.getByRole('button', { name: /^Approve$/ })).toBeVisible();   // after reload B sees the real open step
    } catch (e) {
      // B's screen at the moment of failure (the automatic screenshot is taken after the clean-up below)
      await test.info().attach('reviewer-b-after-reload', { body: await b.screenshot({ fullPage: true }), contentType: 'image/png' });
      throw e;
    }
  } finally {
    await makeEditable(api, designId);
    await api.dispose();
    await a.context().close();
    await b.context().close();
  }
});
