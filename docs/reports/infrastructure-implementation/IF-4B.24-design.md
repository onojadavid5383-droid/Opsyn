# IF-4B.24 - Explicit containment-schema compatibility

Date: 15 November 2026. Status: **in progress after verified 23B**.
Requirements: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary plan](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md),
[shared-work review](SHARED_INTEGRATION_REVIEW.md).

The restructuring workstream supplied migration 0131 after 0130 and added its
explicit field-collection readiness entry. Preserve its migration, services and
handoff. Review and capture the migration/readiness change over the verified
439-file source; do not adopt unrelated unfinished source or touch the running
development server. All code/test integration waits until the following gates.

0131 creates explicit ducts, cable-in-duct and mounting records, forced tenant
RLS/composite references, spatial/reference indexes and a duct audit trigger. It
extends field-test/evidence/defect and audit target checks. It neither rewrites
fc_inbox nor grants the raw role domain write access. A registered position
mapping remains asset-only; adding a duct schema does not enable duct intake.
Downgrade must refuse nonempty containment or duct audit records. Geometry never
implies support, containment or connection.

Behavioral acceptance:

1. Fresh generated disposable clone only: actual default Alembic graph has one
   0131 head. Upgrade 0130 -> 0131, downgrade -> 0130, upgrade -> 0131. Re-read
   schema, original row hashes, field-collection policies/guards/privileges and
   all historical migration assets. Preserve source database unchanged.
2. Actual shared application startup with distinct restricted app/raw identities
   succeeds at 0131 without provider I/O, DDL or grant repair. Unknown future
   revision is refused without changing its stamp. Omit the 0131 entry only in
   memory: the positive journey must fail; restore and pass.
3. Re-run affected actual JWT/PostGIS journeys: package-pinned assignment,
   delivery/discovery, source evidence capture/forward, separate position review,
   owner/tenant boundaries and retained coordinator metadata. Whole-project
   completion remains separate. Existing raw evidence survives the schema cycle.
4. Lint changed owned files and retain source, counts, failure/negative evidence
   and a linked implementation note. No physical-device claim, production or
   development migration, broad grants, dependency change or peer-file rewrite.

### 16 November 2026: takeover status and retarget to 0134

A new session took over this workstream; the restructuring session was notified
and replied (no collision; it plans no field_collection edits). Retained 0131
evidence in `evidence/IF-4B.24/` (database `if_bridge_6e7bd49cc1184f5a`, 440 files):
upgrade 0130->0131, downgrade, re-upgrade pass with original rows exact; the only
catalog delta after downgrade is `field_defects_target_kind_check` array order
(semantically equal). Lint passes. The in-memory negative (0131 omitted from
readiness) fails as intended with `Collection startup refused (schema_version)`.
**Regressions: 28 run, 0 failures, 1 error, unresolved**:
`test_review_and_different_forward_serialize_on_existing_design_lock` timed out
(5 s) waiting for review to reach `deployment._require_open` while forward held
the design lock. Host timing versus a lock-order change is not yet determined.
Do not claim 0131 compatibility from this run.

Main has since moved to **0134**: 0132 fibre terminations/splices, 0133 capacity
claims/observations, 0134 maintenance change sets plus UNIQUE (tenant_id, id)
on tasks. 0131 also widens field_tests/field_evidence/field_defects target_kind
to include `duct`. Per the restructuring session, none touch fc_inbox objects,
grants or policies. Main's readiness lists 0130-0134; the worktree's
`readiness.py` is now byte-identical to main's (adoption only, IF verification
pending). U24 package pinning was already present (IF-4B.21). DC-45 (chunk 5.5)
refuses direct live-plant edits in `network/service.py`/`cable_service.py`;
field collection calls neither, but the review path must be proven at 0134.

Retarget: the 0131 harness stages only an owned delta over the 0130 23B capture,
which is invalid for 0134 (0132-0134 ship with main code). The next run needs a
fresh full capture of main's backend at 0134 plus the owned delta, a disposable
clone, 0130->0134 upgrade/downgrade/upgrade, the readiness negative, and a rerun
of the review-guard case (isolated first, then the full affected set). Keep runs
off the `opsyn-mr-ci` and `opsyn-v11-main-*` compose projects; the test image
`opsyn-mr-ci-tests:latest` belongs to the restructuring workstream and is used
read-only. Any new fc_inbox table needs tenant_id, forced RLS and the tenant
policy (main's 6.1 catalog test). Message the restructuring session before any
copy into main.

This is collection compatibility with the supplied migration, not acceptance of
the restructuring workstream's complete containment product/browser milestone.
Android remains [separate and nonblocking](ANDROID_PILOT_BASELINE_2026-11-14.md).
