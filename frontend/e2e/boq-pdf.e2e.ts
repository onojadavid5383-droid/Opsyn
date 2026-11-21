// Chunk 2.7 (DC-25): an approved BOQ downloads as a PDF from the BOQ Manager. The file is named after the BOQ number,
// carries the tenant's name and the BOQ's number and fingerprint, says nothing about "NOT APPROVED", and a second
// download is byte-identical. Real dev stack, read-only (any approved BOQ of the e2e tenant).
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 120_000 });

async function downloadPdf(page: Page): Promise<{ name: string; bytes: Buffer }> {
  const pending = page.waitForEvent('download', { timeout: 60_000 });
  await page.getByRole('button', { name: 'Download PDF' }).click();
  const dl = await pending;
  const path = await dl.path();
  return { name: dl.suggestedFilename(), bytes: await readFile(path!) };
}

test('an approved BOQ downloads as a branded PDF, identical on every download', async ({ page }) => {
  const api = await apiClient();
  const approved = (await (await api.get(`${API}/boqs`, { params: { status: 'approved' } })).json()).data as { request_id: string; boq_number: string }[];
  test.skip(approved.length === 0, 'no approved BOQ in the e2e tenant yet (boq-manager.e2e creates one)');
  const boq = approved[0];
  const detail = (await (await api.get(`${API}/boqs/${boq.request_id}`)).json()).data as { baseline: { content_hash: string } };
  const me = (await (await api.get(`${API}/auth/me`)).json()).data as { tenant_name?: string; tenant?: { name: string } };
  await api.dispose();

  await loginUi(page);
  await page.goto(`/boqs/${boq.request_id}`);
  await expect(page.getByRole('heading', { name: boq.boq_number })).toBeVisible({ timeout: 30_000 });

  const first = await downloadPdf(page);
  expect(first.name).toBe(`${boq.boq_number}.pdf`);
  expect(first.bytes.subarray(0, 5).toString()).toBe('%PDF-');
  const text = first.bytes.toString('latin1');
  expect(text).toContain(boq.boq_number);
  expect(text).toContain(detail.baseline.content_hash);
  expect(text).not.toContain('NOT APPROVED');
  const tenant = me.tenant?.name ?? me.tenant_name;
  if (tenant) expect(text).toContain(tenant);

  const second = await downloadPdf(page);
  const sha = (b: Buffer) => createHash('sha256').update(b).digest('hex');
  expect(sha(second.bytes)).toBe(sha(first.bytes));
});
