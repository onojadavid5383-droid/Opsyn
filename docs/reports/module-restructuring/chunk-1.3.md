# Chunk 1.3 — Promotion keeps per-feature lineage (migration 0111)

**Status: implemented and verified; complete under the continuous-execution authorisation.**

## What changed

| File | Change |
|---|---|
| `backend/alembic/versions/0111_origin_design.py` (new) | `origin_design_id` on `net_assets` and `net_cables`, tenant-composite like 0110 (`ON DELETE SET NULL (origin_design_id)`), validated, partial index. **Backfill:** rows already promoted by the old code (`lineage_id` = a design id) get that design as their origin; their `lineage_id` is **left as it is** (the overwritten per-row lineage is not invented). Downgrade drops the column |
| `backend/app/modules/deployment/service.py` | Promotion writes `origin_design_id = design_id` and **no longer overwrites `lineage_id`** |
| `backend/app/modules/network/models.py` | `origin_design_id` on `NetAsset` and `NetCable` |
| `backend/tests/integration/test_reference_journey_db.py` | A.2 strict xfail removed; asserts distinct lineage per promoted feature **and** `origin_design_id` = the design |
| `backend/tests/integration/test_deployment_db.py` | `test_promote_makes_the_same_rows_live` asserted the old contract (`lineage_id == design id`). It now asserts each row's lineage is unchanged by promotion and its origin is the design |

Migration allocated from the real graph: 93 revisions, head `0110`, `0111` free. No code read `lineage_id` as "origin design" (only displayed via the API).

## Evidence

- **Green at 0111:** reference journey 7 passed, 3 xfailed (D6 ×2, H1).
- **Red, old promotion code:** both promoted rows share one `lineage_id` and have no origin.
- **Backfill rehearsal:** planted a "historic" row (`lineage_id` = a design id) and a control row at 0110, then upgraded: historic row origin = design,
  lineage unchanged; control origin empty. Downgrade → upgrade cycle clean, ending at `0111 (head)`.
- **Full CI:** run 1 caught the deployment test still asserting the old contract (1 failed, 1170 passed). After updating it:
  **1171 passed, 3 skipped, 4 xfailed, exit 0**.

## Limitation

Rows promoted **before** this migration keep the design id as their `lineage_id` (now also recorded as their origin). Their original
per-row lineage was destroyed by the old code and cannot be recovered.

## Skills used

`supabase-postgres-best-practices` (tenant-composite FK, `NOT VALID` then `VALIDATE`, partial index), `opsyn-gis-lifecycle` (lineage
from proposal to live asset; no invented history), `verification-before-completion` (red/green, backfill rehearsal, full CI).
