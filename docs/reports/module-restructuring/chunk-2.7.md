# Chunk 2.7: BOQ PDF (DC-25)

**Status: implemented and verified; complete.** No migration from this chunk. The
user's own migration **0120** (`products.product_class`) landed during it, was reviewed and applied to dev (see *User changes*).

## What changed

- **Dependency:** `reportlab>=4.2,<5.0` in `requirements.in`.
  - **Lock:** regenerated with `scripts/lock-deps.sh` in `python:3.12-slim` (linux/amd64). Only `reportlab==4.5.1` was added; its dependencies
    (Pillow, charset-normalizer) were already pinned, and no other pin moved.
  - **Images:** the backend, celery and celery-beat images and the CI test image were rebuilt.
- **`app/modules/design/boq_pdf.py`** (pure, with no DB, network or clock): `render(doc) -> bytes`. It prints the following from the **frozen
  baseline**:
  - **Header:**
    - the tenant name;
    - the logo, only from an embedded PNG/JPEG `data:` URI in the tenant brand. A remote URL is **never fetched**, because that would be a
      server-side request-forgery risk;
    - the BOQ number;
    - master, or child of its parent;
    - project, design and version, revision, rules, submitter, currency, status and release.
  - **Lines:** the priced products (code, product, group, quantity, unit, rate, rate date, total) with the **amount (no tax)**, then the engineering
    quantities.
  - **Trail and fingerprint:** the approval trail (step, decision, by, on, comment), and the **content fingerprint** (`project_boq.content_hash`).
  - **Not approved:** a BOQ that isn't approved carries "NOT APPROVED — not for procurement or release" on the page and in every footer.
  - **Determinism:** reportlab `invariant=1` plus frozen input, so **two downloads are byte-identical**. Pages are uncompressed, so the text is
    searchable.
- **`GET /boqs/{request_id}/pdf`** (`approval/router.py`):
  - **permission and tenancy** as `GET /boqs/{id}`: `network.view`, and the request resolved inside the caller's tenant;
  - **response:** `application/pdf`, `attachment; filename="<BOQ number>.pdf"`.
- **BOQ Manager** (`BoqDetailPage.tsx`):
  - **Download PDF**, next to *Open the design*. It fetches with the user's session, saves `<BOQ number>.pdf`, and shows a named error if it fails.

## Evidence

- **Unit** (`tests/unit/test_boq_pdf.py`, 4):
  - **Byte-identity:** two renders are identical.
  - **Content:** tenant, number, "Child BOQ of PRJ-…-MBOQ-0001", project, "Ikeja A, version 7", product code, rate, line total,
    "NGN 109,698.00", "Amount (no tax)", both trail steps and the comment, the engineering line and the fingerprint. No "NOT APPROVED".
  - **Not approved:** a submitted BOQ says "NOT APPROVED" and "In review".
  - **Logo:**
    - accepted only from a PNG/JPEG `data:` URI;
    - an `https://` URL, an SVG and a non-image are ignored;
    - with a logo the PDF has an image, and it is still identical on repeat.
  - **Red checks:** with invariant mode off, byte-identity fails. With "NOT APPROVED" printed always, the content and logo tests fail. Restored.
- **PostGIS** (`tests/integration/test_boq_pdf_db.py`, 3, real approved master BOQ `PRJ-2026-0077-MBOQ-0001`):
  - **Endpoint:** returns a PDF named after the BOQ, with the tenant name, number, "Master BOQ", the product, its rate, the approver's comment and
    the content hash, plus the tenant's logo (brand data URI) as an image.
  - **Frozen record:** two downloads are identical, **even after the catalogue rate is raised** (29,547 → 31,000), and the new rate never appears.
  - **Tenancy:** another tenant gets 404.
- **Browser** (`e2e/boq-pdf.e2e.ts`, read-only, any approved BOQ of the e2e tenant):
  - **Download PDF** saves `<number>.pdf`, which starts `%PDF-` and contains the number and the fingerprint, with no "NOT APPROVED";
  - a second download has the same SHA-256.
  - **Green.**
- **Typecheck and lint:** clean. **Ruff:** clean. **Vitest:** 363/363.

## User changes during this chunk (shared tree)

The user adjusted new-product creation while 2.7 was in progress:
- **Backend:** `catalogue/service.py` gained a `product_class` field (splitters, cables, core, distribution, civil). It auto-generates a code
  `<prefix>-XXXXXXXX` when none is given.
- **Migration:** `0120_product_class.py` (additive column with a check constraint, and a downgrade).
- **Tests:** `tests/unit/test_catalogue_product_class.py`.
- **Frontend:** `CataloguePage.tsx`.

**Review and verification:**
- The migration chains from 0119 and is reversible.
- `uuid` is imported for the code generation.
- The dev DB was **not yet migrated**, so creating any product on dev would have failed until it was. **Applied: dev DB 0119 → 0120.**
- The user's 16 unit tests pass, typecheck and lint are clean, and the catalogue browser journey passes.
- **No code fixes were needed.**

## Defect found and fixed during the runs (auth, pre-existing)

- **The defect:**
  - A browser run straddled the PC sleeping for about 4 hours. Afterwards the sessions had passed the 30-minute idle timeout, so several journeys
    landed on `/login`. That part is the correct security behaviour, not a defect.
  - But the backend log showed that **refresh-token reuse** (`auth.refresh_reuse`, which revokes the session family) wrote its audit row
    **without a tenant**. `audit_logs.tenant_id` is NOT NULL, so the write failed (`NotNullViolationError`) and left the request's DB session in a
    failed transaction.
- **The fix** (`auth/router.py` `_consume_refresh`): take the tenant from the user, as login already does, and write inside a savepoint.
- **Test:** `tests/integration/test_refresh_reuse_audit.py`. A reused token returns no session, revokes the family, and writes exactly one audit row
  with the user's tenant, and the session stays usable. **Red check:** without `tenant_id`, the audit row is missing (`0 == 1`); then restored.
- **Clean rerun:** the spoiled browser run was stopped and the set restarted on an awake host.

## Full runs

- **Backend CI:** **1431 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean. It includes the user's 0120 and product-class tests, and the auth fix.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, final set ×3** (2026-11-09 00:39–01:06): **17 passed, 1 skipped in each run** (8.9, 9.2 and 9.3 min).
- **Earlier sets, recorded honestly:**
  - **First set:** stopped. The PC slept for about 4 h, so the sessions passed the idle timeout.
  - **Second set (6 and 3 failures):** two suites overlapped. The stopped set's runner kept going, so two Playwright runs shared one stack and one
    artifacts folder (ENOENT on each other's traces). Run 3 of that set, after the overlap, was clean (17/17). Later runs were guarded against a
    concurrent Playwright run, and the guard's first pattern wrongly matched the Playwright MCP servers (`@playwright/mcp@latest`). Fixed.
  - **Recurring `asset-change` failure, found and fixed:**
    - **What happened:** the trace shows the popup **moving** while the test clicked "Propose retirement". The map was still flying to the pole
      and re-framing for the design. For about 7 s other elements kept intercepting the pointer (map status footer, actions, "Reuse"). The press
      that finally landed focused the button, but the release was elsewhere, so no click fired.
    - **The fix:** `openLivePopup` now waits until the popup's box is unchanged for about 750 ms (`settled()` in `e2e/helpers.ts`), as a person
      would. That makes `asset-change` and `reuse-manual` 3/3, then the final set 3/3.
