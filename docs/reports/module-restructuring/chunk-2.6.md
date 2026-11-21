# Chunk 2.6: Master and child BOQ chain

**Status: implemented and verified; complete (browser ×3 green 2026-11-07).** Migration **0119**. Decisions DC-17, DC-18, DC-19, DC-22 (extended), DC-27.

**Decisions taken at this chunk (user, 2026-11-07):**
- **Every child BOQ uses today's catalogue prices**, not only the as-built child. The baseline writer already copies rates at submission.
- **Projects without a ticket number** are numbered `PRJ-` + the first 8 characters of the project id (DC-27).

## What changed

**The rule** (`app/modules/design/boq_numbering.py`, pure, shared by submission and the migration's backfill):
- one sequence per project, never reused;
- a BOQ submitted while the project has **no approved BOQ yet** is a **master**: `{project}-MBOQ-000k`;
- otherwise it is a **complete child** of the project's **latest approved** BOQ (the head of the chain): `{project}-BOQ-000k`;
- `{project}` is the project's ticket number (e.g. `PRJ-2026-0042`), else `PRJ-<8 of the id>`.

**Migration 0119** (`project_boq`):
- **Columns:** `role`, `parent_boq_id` (tenant-safe FK, RESTRICT; a check ties `role = child` to having a parent), `sequence` (unique per project), and
  `released_at` / `released_by`.
- **Constraints:** BOQ numbers are unique per tenant.
- **Permission:** `boq.receive`.
- **Backfill:** existing baselines are numbered by the same rule, project by project. On the dev DB, the reference project's ten existing BOQs
  became `PRJ-0A000000-MBOQ-0001` and children `-BOQ-0002…0010`.

**Submission** (`boq_baseline.write`) locks the project row (`FOR UPDATE`), so two submissions in one project are numbered one after the other,
then assigns the number, role and parent.

**Approval is release (DC-18):** `released_at` / `released_by` are set, and holders of `boq.receive` (granted by the admin to finance, stores,
audit and deployment staff) are notified: "BOQ released: …".

**Changes vs parent** (`boq_baseline.chain`):
- the project's whole chain in order;
- the BOQ's parent;
- line-by-line changes against it:
  - **priced**, per product: quantity, rate before and after, total before and after, added / removed / changed;
  - **engineering**, per line;
  - the amount before, after and changed.

`GET /boqs/{id}` returns it; the list gains role, sequence, parent number and release time.

**Screens:**
- The BOQ list has a *Kind* column (Master / Child of …).
- The detail page shows the chain (links, current one marked) and "released to finance, stores, audit and deployment on …".
- A **Changes vs parent** tab compares priced and engineering lines with the parent, with the amount change. A master says it has no parent.

## Evidence

- `tests/unit/test_boq_numbering.py` (3):
  - The ticket number or the short id is used.
  - Masters until something is approved, then children.
  - **Backfill in submission order:** a rejected first BOQ and BOQs submitted before any approval are masters; later ones are children of the
    latest approval. One sequence, no gaps, no reuse.
- `tests/integration/test_boq_chain_db.py` (4, real PostGIS, project numbered `PRJ-2026-0042`):
  - **Master:** the first BOQ is `PRJ-2026-0042-MBOQ-0001`. Approval sets `released_at/by` and **notifies the `boq.receive` holder**: "BOQ released:
    PRJ-2026-0042-MBOQ-0001".
  - **Child:** after a FAT rate rise (29,547 → 31,000) and a design adjustment (2 → 3 FATs), the new BOQ is the child `-BOQ-0002` of the master. It is
    **complete at today's rate**: 3 × 31,000 = 93,000.00. The changes against the parent show FAT 2 → 3, rate 29,547.00 → 31,000.00, total 59,094.00 →
    93,000.00, amount **+33,906.00**, and the engineering FAT line and the new cable.
  - **Rejection:** a rejected child **keeps its number**; the next submission is `-BOQ-0003`, whose parent is still the master (a rejected BOQ is never
    a parent). The list shows each one's role and parent.
  - **Database rules:** a duplicate sequence and a child without a parent are both refused by the DB.
- **Migration rehearsal** (`test_boq_backfill_migration_db.py` +1): upgrading on to head over 0114-era data numbers the rejected first BOQ
  `PRJ-0A000000-MBOQ-0001` and the approved second `-MBOQ-0002`, both masters with no parent (both were submitted before any approval); only the
  approved one is released.
- **Earlier BOQ suites** (baseline, priced): green. The list test now expects the new number format.
- **Browser** (`boq-manager.e2e.ts`, extended): the new BOQ is listed as **Child**. Its page shows the **BOQ chain** with itself marked and a
  `-BOQ-000k` number, and the **Changes vs parent** tab names the parent.
- See *Full runs* below.

## Full runs

- **Backend CI** (`docker-compose.test.yml`): **1348 passed**. Ruff and the lifecycle DB suites on `opsyn_gis_test` are green.
- **Frontend:** Vitest **323/323**; typecheck and lint clean.
- **Browser, full suite ×3 on a quiet stack:** **9 passed, 1 skipped in each of three runs** (6.9, 6.7 and 6.2 min). The skip is
  `fttx-consistency.e2e.ts`, which needs `FTTX_E2E_INPUTS` (the FTTx session's spec).

### The intermittent popup failure (open since 2.5): found and fixed

- **The click was hitting something else.** A popup action click sometimes did nothing. Playwright's log showed
  `<div class="_popupActions_…"> intercepts pointer events`: the popup re-laid itself out (its width followed its content) while the pointer was
  over the button.
- **The fix:**
  - The popup with live-asset actions has a fixed width (`.popupBodyFixed`, 280 px).
  - Its actions are stacked full-width (`.popupActionsStack`).
  - A timing probe then showed the submit click landing in about 100 ms, against about 24 s before.
- **Then the tests were waiting too briefly.** The next ×3 run failed `reuse-manual` twice. The trace showed the click and POST were fine, but the
  dev backend took 4.4 s to answer, and the refetch came after the test's 5 s expectation ran out.
  - `reuse-manual.e2e.ts` now waits for the release response, like its reuse step already did.
  - The suite's expect timeout is 15 s (`playwright.config.ts`). A wrong screen still fails; a slow right one doesn't.
- **Other changes made during the hunt:**
  - Map canvases read back pixels with `willReadFrequently` (`markerImages.ts`, `CompareLayer.tsx`).
  - The GPU "ReadPixels" warning turned out to be unrelated (most likely trace screenshots).
- **Fixed in the user's in-progress work** (shared tree):
  - a missing brace in `design/service.py` (backend down);
  - a type cast in `DesignLayers.tsx`;
  - the manual toolbar's hidden edit feedback, now an always-visible "Last change" card.
- **Security note:**
  - One diagnostic run used `DEBUG=pw:api`, which logs typed text, including the e2e login.
  - The log was deleted at once, and that flag is not to be used around logins.
  - The e2e account password was rotated on 2026-11-07 (old one refused).

## Notes

- A child's parent is the project's latest **approved** BOQ at submission. If two BOQs of one project are in review at the same time, both
  name the same parent. That is correct, because each is a complete restatement against the approved state.
- The as-built child (DC-17 b) is created by as-built acceptance (3.5) through this same path.
