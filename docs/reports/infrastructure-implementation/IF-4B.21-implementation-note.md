# IF-4B.21 — Deployment-package compatibility: implementation note

Date: 14 November 2026, Africa/Lagos. Status: **integrated in the uncommitted
main application and verified in disposable API/PostGIS scope**.
Requirements: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md),
[behavioral design](IF-4B.21-design.md). Branch/worktree/base: [handoff](HANDOFF.md).

## What changed and why

Adopted the restructuring workstream's reviewed U24 patch from main into the
canonical module: deployment_bridge.py, delivery.py, discovery.py and intake.py.
Work creation resolves the assigned asset's actual released package using the
existing item_package service. Delivery, discovery, intake and forwarding name
the immutable work deployment_id rather than choosing another open package.
Readiness already supported 0130 and was preserved. Design-before-asset locking
and the existing domain acceptance/variation engine remain authoritative.

Real behavioral tests reproduced two further failures: delivery still succeeded
after the asset's package changed without its timestamp changing, both before
and during provider I/O. The narrow correction checks deployment_id alongside
the existing timestamp in delivery/discovery and forwarding. Intake checks
current asset/package membership under a share lock before receipt association.
No provider I/O was moved under mutation locks. The original patch and failed
snapshot/clone are retained; the corrected capture is separate.

## Verification

- **Seven new actual JWT/restricted-PostGIS journeys pass**, zero failures,
  errors or skips: multi-package delivery/discovery/capture/forward/separate
  review; assigned-package closure despite another open package; original
  forward replay after closure; HTTP issuance and replay after closure;
  cross-tenant/actor refusal; moved-asset refusal across four operations; and
  package movement during provider I/O.
  [Counts](evidence/IF-4B.21/restored-counts.json),
  [log](evidence/IF-4B.21/restored-tests.txt).
- **Six affected single-package journeys pass**, zero failures/errors/skips:
  bridge acceptance, concurrent dispatch deduplication, manual delivery, intake,
  HTTP issuance and discovery through separate review.
  [Counts](evidence/IF-4B.21/regressions-counts.json),
  [log](evidence/IF-4B.21/regressions-tests.txt).
- Negative control replaces explicit package lookup only in memory. The complete
  delivery journey fails exactly with the implicit-other-package 409; all seven
  pass after restoration. No source file is disabled or weakened.
  [Negative log](evidence/IF-4B.21/negative-tests.txt).
- Repository-config Ruff passes for the owned module, new native test and pilots.
  [Stage](evidence/IF-4B.21/lint-stage.json).
- Finalizer verifies both **437-file** snapshots, the five integrated copies,
  all owned Python code in both checkouts, **15 immutable migration assets** and
  absence of credentials/JWTs from exported evidence.
  [Summary](evidence/IF-4B.21/static-checks.json).

Initial six-case run: four passed and two failed at the missing membership guard;
no fixture error or skip. [Initial proof](evidence/IF-4B.21/initial-counts.json).
The test was then expanded with HTTP issuance/replay and all four moved-target
operations; the original test source is retained. Initial clone
if_bridge_172a86e72a1b4d71 and source remain intact. Successful corrected clone:
**if_bridge_e2d6561b851d4a19**. Input schema is 0130; no migrations were applied.
The fresh capture preserves main's deployment service and new network timeline
inputs rather than replacing them with the old worktree's baseline.

## Limits and next work

These are real authenticated ASGI/API/domain/DB journeys with controlled Central
transport; this increment adds no browser or physical-client pilot. Accepted
package state in refusal fixtures is an explicit setup, not evidence that all
handover requirements were fulfilled. Whole-programme/production acceptance is
still open. No dependency/schema change, development/production migration,
commit, merge, push or rollout. Disposable DBs/Redis remain; no new HTTP service.

Lifecycle/PostgreSQL and verification/debugging guidance was applied; no unrelated
skills, dependency installation or subagents. Next: [IF-4B.22](IF-4B.22-design.md),
the assigned collector's manual instructions panel using the existing audited
delivery API. Its current frontend draft is separate from this verified backend.
Collector provisioning, broader issuance administration, form lifecycle,
unattended authority, remaining mappings, IF-5 and operational gates remain open.
