# IF-4B.25A - Collector directory (read-only choices), with U31 paging fix

Date: 18 November 2026 (Africa/Lagos). Design: [IF-4B.25](IF-4B.25-design.md), part A.
Evidence: `evidence/IF-4B.25A/head-0134/`. The 15 November staging in
`evidence/IF-4B.25A/` (0131 base, unit/lint only) is retained as history.

## Scope

A coordinator with current `deployment.update` and project-owner or settings-admin scope
can list the App Users of the approved connection's exact Central project:
`GET /field-collection/issuance-options/collectors` returns numeric id, bounded display
name and `active`, with local cursor paging (`limit` 1-50). Tokens, QR URLs, source
properties and staff credentials are never returned. The read writes nothing locally or
remotely. After source I/O it rechecks staff, capability, owner, tenant and the
unchanged active connection in design -> project -> connection lock order, and returns no
partial choices on failure. There is no UI, and this is not collector provisioning.

Also includes **U31** (logged by the restructuring session): `connection_choices`,
`staff_choices` and `publication_choices` filtered rows after `LIMIT`, so a page could be
empty or short while `has_more` was true. `_filled()` now reads on until the page is
full or the source is exhausted, with the cursor at the last row consumed. Only after
1000 scanned rows may a page be short, and its cursor still advances. `has_more` means
rows follow, not that acceptable rows follow, so a full page may be followed by an
empty final page. That is the normal keyset contract.

## Source (worktree only; main not written)

Capture: the verified IF-4B.24 snapshot of main at **0134** (449 files) plus an owned
delta of exactly four files. `prepare_collectors_0134.py` refuses any other
field_collection drift.

| File | SHA-256 |
|---|---|
| `app/modules/field_collection/assignment_options.py` (U31) | `611e8e15...16a8b` |
| `app/modules/field_collection/central.py` | `68a9382e...4625a` |
| `app/modules/field_collection/collector_choices.py` (new) | `81aa6ebc...35fcf` |
| `app/modules/field_collection/router.py` | `1308d7eb...dc14fb` |

The full hashes and the five pinned test files are in `head-0134/backend-source.json`
and `test-source.json`. The harness asserts that the owned code is imported from the
staged source, and it re-hashes the source and tests after every run. Image:
`opsyn-if-tests:pinned`, compose project `opsyn-if-collectors-0134`. Each DB stage got
a fresh clone of `if_discovery_c4a163563de847ce`, upgraded 0130 -> 0134, and the
template fingerprint was unchanged.

## Results

1. **Unit (pass).** 9/9: four collector-directory contracts (bounds before I/O,
   sanitized failures, byte/row bounds on the unpaged source, malformed/duplicate/
   wrong-project rows, revoked accounts and credential discard) and five U31 paging
   cases (rejected rows ahead of accepted ones, full page with and without a
   following row, walking every page for limits 1/2/3/50, scan cap progress, empty
   source).
2. **U31 before/after on real PostGIS.** On main's unchanged code at 0134 (IF-4B.24
   harness, `IF-4B.24/head-0134/u31-*`), page 1 of connections with `limit=1` returned
   `([], has_more=True)` against 41+ unusable tenant connections. With the fix it
   returns the one usable connection.
3. **Regressions (pass).** 11/11 on clone `if_bridge_9ede310af3804751`: collector
   journey 5, assignment options 4, issuance workspace 2.
   Run 1 (`run1-*`, 7/11) exposed three test defects, not product defects:
   - the U31 assertion also required `has_more=False`, which keyset paging does not
     promise (rows after the usable one exist), so that assertion was dropped;
   - the drift case tried `UPDATE fc_inbox.connections SET project_id` as the app role
     and was **denied** (registered metadata is immutable to it, which is correct);
     drift now comes from a restarted trusted runtime whose approved profile names
     another project, refused 409 with no provider call;
   - the issuance case expected `POST /work-items` to refuse a collector without the
     form grant (got 201). The product enforces the per-form App User grant at
     **delivery** (`collector_form_access`), not issuance. The test now proves
     selection grants nothing there: issued work is refused at delivery (403) without
     the grant and delivered (201) with it. The design sentence is corrected to match.
4. **Post-I/O negative control (pass as intended).** With `_recheck` removed in
   memory, owner loss during the held source call returned **200 with choices**
   instead of 403 (clone `if_bridge_bbe2c50896244034`, under the current test pins;
   run 1 gave the same result). The restored suite in 3 passes.
5. **Lint.** Ruff passes on the owned code, tests and harness.

## Tenant-sweep gate (restructuring session's chunk 6.1 check)

The restructuring session's `tests/integration/test_tenant_sweep_api.py`, unmodified,
passes **4/4 with no crashes** against main's *current* backend (622 files, head 0134,
including the chunk 6.1 routers) plus the four owned files. Run `sweep-4` used a fresh
clone; evidence is in `evidence/IF-4B.25A/tenant-sweep/` (`summary.json`).

- **How it was run.** Field collection was registered through a trusted host config
  (a tenant-A profile, one synthetic export policy, and the pinned validator), so all
  **38** field-collection routes were live. The pytest plugin `pilot/tenant_sweep_host.py`
  runs the real collection startup around each test, because the gate's client skips
  the app lifespan, and records provider transport. Tenant B made **zero** provider calls.
- **Coverage.**
  - The token test covered all 38 routes.
  - The tenant-B list test covered 12 field-collection list routes: 7 answered 200 with
    no sweep-world markers, and 5 answered 422 for a missing `design_id`.
  - The record-level probe covered **none** of our routes. Its id map has no
    field-collection path parameters, so cross-tenant access to field-collection
    records is proven by this suite's own tenant tests, not by this gate.
  - The list probe's leak markers are the sweep's core records, not field-collection
    records.
- **Harness history** (all retained):
  - `sweep-1`: collection startup refused with `runtime_role`. The gate runs requests as
    superuser, and startup rejects a superuser app role, which is correct. Only startup
    verification now uses `opsyn_app`.
  - `sweep-2`: 4/4, but `/publication-policies` gave the deliberate 503 because no
    validator was configured.
  - `sweep-3`: the config was rejected because a validator requires export policies.
  - `sweep-4`: a fully configured host, with no 5xx anywhere.

## Copy into main (18 November, user-approved)

The restructuring session was messaged before and after. The four owned files were
copied into main's `backend/app/modules/field_collection/`. Pre-copy, main's three existing
files still equalled the verified 0134 capture and the worktree equalled the swept
delta. Main's originals are backed up in `evidence/IF-4B.25A/copy-into-main/main-before/`.
After the copy, main's hashes equal the swept delta (`after.json`). Ruff passes under
main's config, and main's app imports with collection configured and registers 38 routes,
including `/issuance-options/collectors`. No migration, readiness, dependency or other
file changed; nothing was committed. U31 can close; U32 (field-collection records for the
sweep's record probe) is next on the restructuring side, with ids proposed from here.

## U32 proposal (record probe over field-collection routes), validated

`pilot/sweep_fc_world.py` creates one tenant-A record per field-collection path parameter
with plain SQL on the sweep's rolled-back superuser session:
- a connection and a publication job;
- a work item, with its intake binding and a discovery checkpoint, page and job;
- a linked receipt, observation and media.
It returns ids keyed `work_item_id`, `connection_id`, `publication_id`, `job_id`,
`receipt_id`, `page_id`, `observation_id` and `name`, plus markers.

`pilot/test_tenant_sweep_fc.py` reuses the restructuring session's sweep module unchanged
(`world`, `_routes`, `_fill`). Run `u32-3`, on a fresh clone with the same 0134 capture
and live host, passed **2/2**:
- **Detector:** tenant A's admin reads its work item (200).
- **Tenant B's admin:** probed **all 23** parameterized field-collection routes, with
  **0 leaks and 0 crashes** (15 answered 404, 8 answered 422).

Caveat: the 8 write routes answer 422 for the sweep's empty body before any record lookup,
so this style of probe does not prove their tenant scoping. Our own journeys cover them.

Earlier runs, all retained:
- `u32-1-no-asyncio`: a `--rootdir` override dropped main's `pytest.ini`.
- `u32-2-wrong-threshold`: the same 23/0/0 result, but it failed my "≥ 25" coverage
  assertion, which was wrong. It now requires every parameterized route.

The proposal was sent to the restructuring session, which owns the sweep file.

## Not established

There is no UI (B), and there is no provisioning, per-form grant management, credential
delivery or revocation. Central is a controlled transport, not a live server; no physical
device was used; there was no production or development migration. The restructuring
session's tenant sweep now passes (above), but it covers field-collection *records* only
through this suite's own tests. The copy into main is done (below).
