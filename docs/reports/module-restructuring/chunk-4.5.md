# Chunk 4.5: Offline and queued field capture -- package routing for field collection

Status: complete and verified. Date: 2026-11-14. Migration: none.
Decision DC-8 (the user, 2026-11-14): offline capture is covered by the infrastructure field-collection workstream
(ODK Central). This chunk makes its submissions land in the right construction package; no offline queue is built in
the web app.

## What the plan asked, and where it is met

The ledger's acceptance for 4.5 is: retries with the same operation id create no duplicates; stale-base edits create
visible conflicts; attachment upload is part of sync.
- **Retries:** the lifecycle's field submissions de-duplicate on `(tenant, client_op_id)` (chunk 3.2); the field
  collection keeps its own receipt/dispatch identity (`fc_inbox.dispatches` by receipt) and returns the first result on
  a repeat.
- **Stale base:** a submission carries the target's `base_updated_at`; accepting it on a changed target is refused
  (3.2). The field-collection work item records the same base and refuses delivery or forwarding when it moved.
- **Attachments:** evidence is declared then uploaded, complete only when size and SHA-256 match (3.4); the field
  collection's media handling is its workstream's.
These are proven by those chunks' suites and by the workstream's own harness, not re-proven here.

## What changed (U24)

Since 0130 a design can have several packages in construction. The field-collection bridge asked for "the design's
open package", which is ambiguous then (409 "say which one"). Now:
- `deployment_bridge.create…`: the work item takes the package **the assigned asset was released in**, which must be
  in construction (design row locked first, then the asset, as every field mutation does);
- `deployment_bridge.forward_position`, `delivery.deliver_assignment`, `delivery._package`, `discovery`, `intake`: they
  resolve **the work item's own package** (`package_id=item["deployment_id"]`) and still refuse when it is no longer in
  construction.
A design with one package behaves exactly as before.

**These files belong to the field-collection workstream, which keeps its own master copy: carry these changes to its
worktree** (listed in `merge-check-field-collection.md`).

## Evidence (`evidence/chunk-4.5/`)

- New `test_field_collection_packages_db.py` (4): with two packages in construction the old question ("the design's
  open package") is refused as ambiguous; the work item's own package is found for either package (`delivery._package`
  and `_require_open(package_id=…)`); a package no longer in construction is refused. Red (`red-green.txt`):
  `delivery._package` asking for the design's open package again → the second-package case fails.
- Field-collection unit tests: 88 passed, 4 skipped (ODK tooling); Ruff passes on the module.
- Full backend CI: **1631 passed, 8 skipped, 1 xfailed**, 0 failed (`backend-full.txt`).
- Not run: the workstream's contract suites (`backend/contract_tests/field_collection/`). Started here with the import
  path they expect, they produced no output within 15 minutes (they need that workstream's own harness: ODK Central,
  restricted database roles). Not counted either way (U23).
- No frontend change, so no browser run for this chunk.
