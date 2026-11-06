# Chunk 2.4: Priced BOQ (mapping, templates, removals, frozen rates)

**Status: implemented and verified; complete.** Migration **0118**. Decisions DC-11, DC-21, DC-22, DC-24.

## What changed

**The priced BOQ** (`app/modules/design/boq_pricing.py`, pure `price()` plus loaders) sits on top of the engineering lines (2.1/2.2) and gives
three kinds of product line:

| Origin | How | Notes |
|---|---|---|
| **derived** | each design device and cable → the product it is, through the catalogue mappings (2.3, most specific rule wins) | A cable whose type has length classes is priced **per run**: the smallest class that fits its **engineering** length (route + its allowances), or bulk per metre beyond the largest. Without classes, a mapped cable product is counted in engineering metres. Live assets the design reuses, changes or retires, and surveyed existing poles, are **never priced** |
| **template** | each template loaded into the design: linked → every item × that feature's count; unlinked → × 1 | Items **removed** with a reason (exclusions) stay out; the template follows the design (a new FAT adds a set) |
| **manual** | an added item: product, quantity, **reason** | The reason is the line's note |

Each line has its exact quantity, the catalogue's unit rate and its date, and an exact total (half-up to 0.01). The **amount** is the sum of priced
totals, with **no tax** (DC-24). **Named warnings:** `UNMAPPED` (n features of a type with no mapping), `NO_RATE`, `RETIRED_PRODUCT`,
`RETIRED_TEMPLATE`, `BEYOND_LENGTH_CLASSES`. Currency: the tenant's `settings.currency`, else `NGN` (the payment records' default; DC-11).

**The choices are design data** (migration 0118): `design_boq_templates` (loaded templates) and `design_boq_adjustments` (`add`: product,
quantity, reason; `exclude`: template, product, reason; checked in the DB). They survive regeneration because they are data, not edits of lines.
**Version snapshots carry them** and restore brings them back, so a baseline counts with its own version's choices. API:
`GET /designs/{id}/boq-priced`, `GET /designs/{id}/boq-choices`, `POST`/`DELETE /designs/{id}/boq-templates[/{tid}]`,
`POST`/`DELETE /designs/{id}/boq-adjustments[/{aid}]` (`design.edit`, editable designs only, audited). `compute_boq` adds `priced`.

**Submission and approval:**
- The review payload now carries the priced lines, the amount, the currency and the warnings.
- The **baseline** (`boq_baseline.write`) adds priced lines (`item_source = product`): product, quantity, `unit_cost` (the rate), `total_cost`,
  `rate_date`, `rate_source = catalogue`, template, note, and the features each line counts. It also stores the amount (`total_cost`), currency and
  warnings on `project_boq`.
- The rates are copied **at submission**, which is what the reviewers approve. Once decided, the baseline never changes: regenerating it after a
  catalogue rate change is refused (409), so **a later rate change can't alter an approved BOQ**.
- The content hash covers the priced lines too, and stays identical when nothing is priced, so baselines from 2.1–2.3 keep their hashes.

## Evidence

- `tests/unit/test_boq_pricing.py` (9, every number by hand):
  - Mappings: FAT 1:8 × 2 → 59,094.00; surveyed pole not bought.
  - Mapped cable: route 88.40 + 10 FAT slack = **98.40 m × 350.25 = 34,464.60**.
  - Drops by length class: 41 + 5 → 50 m class, 46 + 5 → 100 m class (never split). Beyond all classes without bulk gives a warning, not a guess.
  - Unmapped features are named.
  - Linked template with 3 FATs: brackets 3 = 3,750.00, clamps 12 = 906.00, removed tape absent.
  - Unlinked template: 3.333 × 12.345 = **41.15**. Manual item with its reason.
  - Amount **283,416.10** exact; `NO_RATE` and `RETIRED_PRODUCT` named.
  - No catalogue: nothing priced, everything named.
- `tests/integration/test_priced_boq_db.py` (11, real PostGIS):
  - **Pricing:** FDT and FATs priced. Box-to-box metres = both routes + 30 m FAT slack, exact total.
  - **Templates:** a loaded FAT template gives 2/8/3. A removal (with reason) and a manual permit (with reason) are applied. Adding a FAT makes the
    template follow (3 brackets) while the removal and the permit stay.
  - **Refusals:** six bad changes refused (no reason, zero, 4 decimals, product not in the template, removed twice, unknown kind).
  - **Versions:** choices survive save → unload → restore. Unloading a template also drops its removals.
  - **Submission:** the payload amount equals the working set's; every baseline rate equals the catalogue rate; the line totals sum to the stored
    amount; the permit's reason, the template link, the rate source and the 3 FAT sources are kept; NGN; no warnings.
  - **After approval:** the FAT rate goes to 31,000; regenerating the approved baseline gives **409**; the baseline still shows 29,547.00 and the same
    amount, while the working set shows today's 31,000.
  - **Locked:** choices are refused once the design is approved.
- Earlier BOQ, approval, versions, catalogue and frozen-version suites: **74 passed** with the new writer (unchanged hashes when nothing is priced).
- **Display fix found by the tests:** template quantities came out as "2.000" next to derived "2". Quantities are now shown exact without
  trailing zeros (values unchanged).
- See *Full runs* below.

## Full runs

- **Backend CI:** **1333 passed**, 3 skipped, 2 xfailed, 0 failed. Lint (`ruff check app/`): passed.
- **Browser:** **3/3 runs, 8/8 journeys**. The review journey submits a BOQ through the new payload and baseline writer; the BOQ drawer reads
  `compute_boq`. Host CPU during the runs: median 90%, peak 99% (the `dllhost.exe` load from 2.3 is still there).
- **Frontend:** no files changed in this chunk.

## Notes and carried gaps

- **No UI yet** for loading templates, removing items or adding manual lines, nor for showing the priced BOQ. That is the BOQ Manager (2.5), whose
  Playwright journey covers it.
- No quantity override of a derived line. Corrections go through removal and manual lines (both reasoned). If a direct override is needed,
  it would be a third adjustment kind.
- Linked templates count the design's own features of the type. Reused live poles don't bring a set: they are already standing.
- The open price-basis question for design-adjustment child BOQs belongs to 2.6.
