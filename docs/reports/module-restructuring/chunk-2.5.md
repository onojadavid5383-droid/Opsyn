# Chunk 2.5: BOQ Manager screens

**Status: implemented and verified; complete.** No migration.

## What changed

**Preparing a BOQ, in the design** (BOQ drawer, new `design/PricedBoq.tsx`):
- The amount (with currency, "no tax") and the named warnings, then the priced lines in three groups: *From the design*, *From templates*,
  *Added by hand*. Each shows quantity, rate and total; template lines show their template, manual lines their reason.
- **Show on the map:** each line's features are ringed and the map fits them, through the focus the validation panel uses (its layers now
  also draw MultiPoint and MultiLineString).
- In an editable design:
  - **Load a template** (a list of catalogue templates) and unload it.
  - **Remove…** a template item, with a reason. It stays listed under *Removed from templates*, with **Put back**.
  - **Add an item…**: product, quantity and a reason, with undo.

  All of these call the 2.4 API, so the choices are design data.

**The BOQ Manager** (new navigation entry *Engineer → BOQs*):
- `/boqs`: every submitted BOQ (number, project, design and version, status, amount with currency, number of warnings, date). Search by
  number, project or design; filter by status.
- `/boqs/:requestId`: the frozen record.
  - Summary: status, amount, revision, who submitted and approved, and when, and the rule version. Approved BOQs carry a note that quantities and
    rates are frozen. Warnings appear too.
  - Tabs:
    - **Products:** priced lines, with source group, rate, rate date, total, and a total with no tax.
    - **Engineering:** what was measured, the rule, whether it is bought, and the allowances used.
    - **Changes:** against the previous revision.
    - **Approval:** the step trail with comments, and the content fingerprint.
  - **On map** links open the design with the line's features highlighted: `?focus=` with up to 100 feature ids, handled by
    `design/BoqFocus.tsx`. Ids no longer in the working set are counted, not guessed.

**Backend:** `GET /boqs` (`boq_baseline.list_baselines`: status, search, project filters, tenant-scoped) and `GET /boqs/{request_id}` (baseline +
approval request with steps + design and project + diff). The priced working set now returns each line's `feature_ids` (capped at 500).

## Evidence

- **Browser** `frontend/e2e/boq-manager.e2e.ts`, on the real dev backend:
  1. In the design's BOQ drawer the two FATs are priced through a mapping: **59,094.00**.
  2. *Show on the map* reports "Showing 2 features of … on the map".
  3. A FAT-linked template is loaded: clamps **8**, brackets **2**. The bracket is removed with a reason; it disappears and is listed as removed
     with the reason.
  4. A permit is added with a reason. The amount reads **NGN 109,698.00** (2 × 29,547 + 8 × 75.50 + 50,000).
  5. Design and BOQ are approved (API).
  6. `/boqs` lists it as Approved with that amount; opening it shows the summary and the FAT at 29,547.00.
  7. The catalogue FAT rate is raised to 31,000 and the page reloaded: the BOQ still shows **29,547.00** and **NGN 109,698.00**.
  8. *On map* opens the design and reports "Showing 2 BOQ features on the map."
  9. Cleanup: the run's mapping is deleted, its products and template retired, and the design reopened with its choices cleared. Checked in the DB
     afterwards.
- **Backend:** `test_priced_boq_db.py` +1: the BOQ is listed with its approved amount, currency and 0 warnings; a status filter excludes it;
  another tenant sees none.
- **Dev data:** three `E2E-POLE-*` products left active by the catalogue journey's failed runs in 2.3 were retired.
- See *Full runs* below.

## Full runs

Verified after fixing the user's in-progress errors too, at their request:
- `design/service.py`: a missing `}` had kept the dev backend down from 17:36 for about 4.5 h.
- `DesignLayers.tsx`: a typecheck cast, using the same `as unknown as ExpressionSpecification` as `symbology.ts`.
- `ManualToolbar.tsx`: the redesign put the edit feedback ("Working…", done, **errors**, "Recalculated N cables", "Regenerate with the
  engine") inside tool dropdowns that only open on click, so failed edits showed nothing. That feedback now sits in an always-visible card,
  shown only when there is something to say; the tool options stay in the dropdowns.

Also mine: `PricedBoq` queried data with no design open, which broke the `BoqDrawer` Vitest. It now renders only with an open design.

- **Backend CI:** **1340 passed**, 3 skipped, 2 xfailed, 0 failed. Lint: passed.
- **Frontend:** typecheck 0 errors; lint 0 errors (543 warnings, pre-existing); **Vitest 323/323**, the first fully green Vitest of this programme.
- **Browser, 9 journeys:** final batch on an awake machine: **7/9 (1 failed, 1 skipped), 9/9, 9/9**.
  - The one failure: in the asset-change journey, the popup form's **Propose retirement** submit click registered (the button was focused and
    enabled), yet **no request was sent** within 180 s. The network log has no operations call at all, and API polling kept succeeding.
  - Ruled out: popup rebuilds (a probe saw 0 rebuilds over 13 clicks inside the popup), a mutation queue or offline pause (none configured),
    and token refresh (requests kept succeeding).
  - **Open intermittent defect**, carried to the next chunk that touches the popup. Not hidden with a retry.
- Earlier batches: one run hung while the backend was down, and one ran while the PC slept. Neither is counted.

## Notes

- *Changes vs parent* compares quantities with the **previous revision** of the same design's BOQ (the existing diff). The master/child chain
  and its numbering are 2.6. The Changes tab will then compare a child with its parent, including priced lines.
- The BOQ list shows `BOQ-R{n}` numbers until 2.6 introduces `PROJ-n-MBOQ-0001` / `PROJ-n-BOQ-000k`.
- Someone else is changing other design files in this working tree (`design/inputs.py`, `DesignPanel.tsx`, `AutoDesignDrawer.tsx`,
  `EquipmentTools.tsx`, `toolColors.ts`, and tests). This chunk left those files alone.
