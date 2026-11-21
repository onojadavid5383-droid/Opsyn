# IF-4B.21 — Field collection tied to deployment packages

Date: 14 November 2026. Status: **implemented and verified; [implementation note](IF-4B.21-implementation-note.md)**.
Authority: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary plan](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).
Preserve the restructuring workstream's completed 4.4/4.5 package engine and
current 5.1 edits. Its main-checkout CODEX_HANDOVER.md and
merge-check-field-collection.md identify the U24 compatibility patch.

## Scope

Adopt the reviewed main changes in deployment_bridge.py, delivery.py, discovery.py
and intake.py into the canonical module. Issuance must bind the actual released
asset's package using item_package, with design-before-asset lock order.
Delivery, discovery, intake and forwarding must recheck the work item's pinned
deployment_id, never choose another open package. Existing readiness already
accepts 0130; no new package engine, schema, migration or permission model.
Capture fresh combined backend inputs and run in a separate disposable clone;
preserve every historical tested source/DB/browser fixture.

## Behavioral acceptance before completion

1. One approved design releases several packages. Assigned box work binds its
   actual package even while a different package is open. Assert persisted IDs.
2. Real JWT/RBAC delivery/reference binding, capture/discovery and forwarding
   retain that package; separate existing review promotes evidence only there.
3. Closing the assigned package refuses new side effects despite another open
   package. Existing retained replays preserve their original identity.
4. Reassignment of an asset to another package after issuance cannot silently
   redirect work; reproduce any gap before a narrow owned-adapter correction.
5. Wrong-tenant/collector/reviewer authority remains refused. Existing
   single-package contracts remain valid. Controlled provider is declared.
6. Demonstrate a meaningful package guard negative/restored check, inspect
   persisted state and retain any fixture failures. Run affected lint/checks.

Record exact results, source hashes, changes, limitations and next step in
IF-4B.21-implementation-note.md, then update ledger/matrix/handoff/current main
plan. Continue directly to collector/assignment administration once verified.
The user's customer/service, survey and owning-street decisions in
[decision record](DECISIONS_2026-11-14.md) constrain later mappings/IF-5.
