# Chunk 2.3: Product catalogue and templates

**Status: implemented and verified; complete.** Migration **0117**. Decisions DC-20, DC-21, DC-23 (`plan-reconciliation.md` §4a).

## What changed

| Area | Change |
|---|---|
| `0117_catalogue_templates_mappings.py` | The 0099 `products` table is reused (DC-5) and gains `rate_updated_at` (the rate's date, for the BOQ in 2.4) and a non-negative rate check. New: **`product_templates`** (a folder of related products; optional link to a design feature type: kind asset/cable + type), **`product_template_items`** (product and default quantity), **`product_mappings`** (design feature → product; optional fibre count and attribute values; priority), **`cable_length_classes`** (DC-23 hook: classes per cable type and fibre count, `max_length_m` NULL = bulk per metre, optional min spare; **empty until configured**). Composite tenant FKs, the 0107 RLS policy, unique names and rules. Products are referenced with RESTRICT, so a product in use is retired (`is_active`), never deleted. New permission **`catalogue.manage`** |
| `app/modules/catalogue/rules.py` (new, pure) | `resolve_mapping`: the most specific rule wins (fibre count and each attribute add specificity), then priority, then age. `classify_length`: the smallest class ≥ engineering length + min spare; never splits; beyond the largest class → bulk, or none; classes for an exact fibre count first. `expand_template`: items × feature count for a linked template, × 1 otherwise |
| `app/modules/catalogue/service.py`, `router.py` (new) | CRUD for products, templates (items replaced as a whole), mappings and length classes. Exact Decimal validation (rates to 2 places, quantities to 3); a rate change moves `rate_updated_at`, other edits don't. Every write is audited in `infrastructure_audit_log` (`product`, `product_template`, `product_mapping`, `length_class`). Reads need `network.view`; writes need `catalogue.manage` (admins always pass; others need a grant from the admin). `GET /catalogue/access` gives `{can_manage}` for the UI |
| Frontend | New **Product catalogue** page (`/catalogue`, Engineer section of the navigation) with four tabs: Products (search, show retired, create and edit dialog), Templates (folder editor: name, linked design feature, products with quantities and notes, retire), Design mappings (list, add, delete), Cable length classes (list, add, delete; "empty = bulk"). Edit controls appear only for users with `catalogue.manage`, and the server checks again. Types in `shared-types`, `api/catalogue.api.ts` |
| **Accessibility fix (shared component)** | `GlassSelect` inside any dialog had **every option hidden from assistive technology**. Its portal node was created at mount, and the dialog's modal focus manager marked it `aria-hidden` when the dialog opened (proven in the browser: 28 options, 0 visible to the accessibility tree). The portal is now created only while the menu shows; afterwards, 28 visible with names. This affected every select in every dialog in the app, not only the catalogue |

## Evidence

- `tests/unit/test_catalogue_rules.py` (7):
  - The most specific mapping wins, with a fallback and ties broken by age.
  - The smallest length class fits (exactly-fits and just-over cases), and the min spare counts.
  - A run is never split: beyond the largest class it goes to bulk, or is reported "no bulk product".
  - Exact-fibre classes take precedence; nothing configured gives nothing.
  - Templates expand × count, or × 1 when not linked.
- `tests/integration/test_catalogue_db.py` (22, real PostGIS):
  - **Products:** exact `numeric` rates with their date; seven bad inputs refused (duplicate 409, negative, 3 decimals, bad category, unknown field, missing unit, boolean). Only a rate change moves the rate date. The audit holds create, update, update, with old and new rate.
  - **Templates:** a Pole-linked template with three items; listed with its count; items replaced; can be unlinked. Seven bad templates refused: same name with different case, inactive product, a product twice, zero quantity, unknown type, kind without type, another tenant's product.
  - **Deletion:** a product in a template can't be deleted (FK); it is retired, hidden from the default list, and shown as retired inside the folder.
  - **Mappings:** created, duplicates refused, wrong kind refused; they resolve through the rules; delete works.
  - **Length classes:** empty by default; created; duplicate and zero length refused; they classify.
  - **Permission:** `catalogue.manage` is registered. Admins pass; an engineer is **denied with 403** until a role override grants it.
    The test sets the tenant context, so the denial is the real one and not "no tenant context". A first version passed for that wrong reason;
    the test caught it.
  - **RLS:** all four new tables are invisible to the other tenant as `opsyn_app`.
- **Browser** `frontend/e2e/catalogue.e2e.ts`:
  1. As admin, create a product with rate 1250.50.
  2. Create a template linked to *Device: Pole* containing it × 2.
  3. After a fresh load: product rate 1,250.50, template quantity 2, link "Device: Pole".
  4. The API confirms `standard_cost = 1250.50`, feature `asset/POLE`, item `2.000`.
  5. Each run uses its own codes and retires what it made.
- **Not run red at HEAD:** the page didn't exist there.
- Dev DB migrated to **0117**.
- See *Full runs* below.

## Full runs

- **Backend CI:** **1313 passed**, 3 skipped, 2 xfailed, 0 failed. Lint (`ruff check app/`): passed.
- **Frontend:** typecheck OK. Lint: 0 errors (542 warnings, pre-existing). Vitest: 316 passed, 1 failed (the known FTTx settings test from
  the user's tabs → accordion work in progress). The glass suite (20) passed after the `GlassSelect` fix.
- **Browser:**
  - **First three runs:** 6/8, 6/8 and 7/8. The asset-change journey failed in **all three**, at one step: clicking "Withdraw change" and then
    expecting the popup within 5 s.
    - The withdrawal itself returned 200, but every request in those runs took 3–7 s (about 30 ms when idle).
    - Alone, the spec passed 2/2 twice.
    - Cause: the only step in the spec that didn't wait for its operation's response before checking the popup. The three withdraw clicks now
      wait, like every other step.
  - **Rerun:** 7/8, **8/8, 8/8**. Asset-change passed in all three. Run 1's one failure was the review journey. Its artifacts were overwritten
    by the passing runs, so it is not diagnosed.
  - The review journey has failed before only under load (2.2), and the load log for this rerun shows host CPU at a **median 90%, peak 99%**.
    Two constant loads:
    - A Windows `dllhost.exe` (PID 21932, COM surrogate `{DFB65C4C-B34F-435D-AFE9-A86218684AA8}`, running since 2026-11-05 08:29) using about 1.4
      cores and over 19 CPU-hours.
    - The dev Vite container polling the project every 300 ms (`CHOKIDAR_USEPOLLING`), about 42% idle.

    Both were reported to the user; neither was touched.

## Notes and carried gaps

- Not used by the BOQ yet. Pricing lines through mappings, loading linked templates with removal of unneeded items, and copying rates at
  approval are 2.4. Length classes are applied there too, once configured.
- No currency field yet: one base currency per tenant (DC-11). It is shown on BOQs in 2.4 and 2.7.
- Mappings match `attribute_match` against a feature's `attributes` (for example `splitter_ratio = 1:8` on a FAT). Which attributes the engine and editor
  actually write per feature type is checked when 2.4 applies the mappings.
