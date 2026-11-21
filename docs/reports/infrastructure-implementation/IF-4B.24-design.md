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

This is collection compatibility with the supplied migration, not acceptance of
the restructuring workstream's complete containment product/browser milestone.
Android remains [separate and nonblocking](ANDROID_PILOT_BASELINE_2026-11-14.md).
