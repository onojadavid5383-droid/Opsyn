# Chunk 1.4 — Reuse existing assets instead of duplicating them (migration 0112)

**Status: implemented and verified; complete.** Scope agreed in review: poles first; reused and surveyed existing poles information-only
in the BOQ (never purchased); re-checked at release and handover; matches recorded; modify and retire in 1.5.

## What changed

| File | Change |
|---|---|
| `backend/alembic/versions/0112_design_asset_refs.py` (new) | `design_asset_refs` (design, live asset, `change_kind` = REUSE, `match_method`, `match_distance_m`, attributes). Tenant-composite keys (design `CASCADE`, asset `RESTRICT`), RLS in the 0107 shape; the app role is granted via 0108's default privileges (proven by test) |
| `backend/app/modules/design/adapters.py` | An engine pole on a **live** pole → `ReuseRow` (no `AssetRow`); FDT/FAT `structure_name` naming it → the live code, `structure_ref: LIVE`; `counts()` reports `REUSE`. Surveyed existing poles (no inventory record) stay design rows |
| `backend/app/modules/design/auto_design.py` | Resolves each reuse to the live pole by code and writes the reference. A live pole that's gone → kept as a surveyed existing pole with a warning. Regeneration clears old references |
| `backend/app/modules/design/versions.py` | References are snapshot (`reuses` count) and restored; references to assets deleted since are dropped and recorded in the restore audit (`dropped_reuses`) |
| `backend/app/modules/design/boq_service.py` | Every quantity line has `purchase`. "Existing, not purchased" group: `Pole (reused from the network)` and `Pole (surveyed, already standing)`, `purchase: false` |
| `backend/app/modules/design/validation_service.py` | `REUSED_ASSET_GONE` ERROR (reused asset deleted, retired, or no longer live) |
| `backend/app/modules/deployment/service.py` | Release and handover re-check reused assets (409). Promotion creates nothing for a reuse; summary gains `reused` |
| Tests | New `test_asset_reuse_db.py`. Journey D6 strict xfails **removed**; they pass. Three tests that encoded the copy behaviour were updated to the reuse contract: `test_auto_design.py` (pole and FAT structure, counts) and `test_auto_design_db.py` (live pole reused) |

## Evidence

- **Before (chunk 0.8):** promotion produced a duplicate live pole; the BOQ listed `Pole (existing)`.
- **After, reference journey:** no design pole copies REF-POLE-EX1; one `REUSE` reference to it (`ENGINE_EXISTING_STRUCTURE`, distance ≤ 1 m).
  The approved BOQ has `Pole (reused from the network)` ×1 with `purchase: false`, and every purchasable line is new material. After handover the only live
  pole at that spot is the original id.
- **Reuse suite:**
  - the reference survives save and restore;
  - a retired reused pole → `REUSED_ASSET_GONE` and release refused ("REF-POLE-EX1 is retired");
  - retiring it after release → handover refused; restored → handover with `reused: 1` and still one live pole;
  - a tenant B pole reference is refused (`fk_design_asset_refs_asset`);
  - a hard delete of the referenced pole is refused;
  - as `opsyn_app` tenant B sees 0 references and tenant A sees 1.
- **Migration:** 0112 down → up, ending at `0112 (head)`.
- **Full CI:** **1177 passed, 3 skipped, 2 xfailed, exit 0** (remaining xfails: the T-junction limitation and H1).

## Carried to chunk 1.5 (UI, Playwright-verified)

- The BOQ drawer renders only the `Devices` and `Cable` groups, so the "Existing, not purchased" lines aren't shown there yet (the review drawer
  lists them). Shared type `group` needs the new value.
- Review UI sends `step_no` (from 1.2).
- Manual reuse (an engineer picks a live pole), modify and retire, and compare classification.

## Skills used

`opsyn-gis-lifecycle` (reuse ≠ duplicate; existing infrastructure is not purchased; re-validate at release and publication),
`supabase-postgres-best-practices` (composite tenant keys, RLS, `RESTRICT` on the referenced asset), `verification-before-completion`.
