# Capability matrix — current state vs review plan (chunk 0.2)

Snapshot: commit `14dfd23` with an uncommitted working tree (chunk 0.1 tooling only), Alembic head `0109`, assessed on
2026-11-04. The method was read-only code tracing plus read-only catalogue/`SELECT` queries against the dev database (`opsyn`, superuser
connection, `default_transaction_read_only=on`). **No tests were run in this chunk.** Test names are cited
as existing coverage only; chunk 0.3 executes them.

Classification:
- **verified**: confirmed by an executed query in this chunk.
- **unverified (impl.)**: code exists and a test exists, but it hasn't been executed yet.
- **partial**: exists but falls short of the review plan.
- **missing**: no implementation found.

Dev database content: 3 tenants, 5 users, 10 `fttx_design_runs`, and **0** designs, projects, `net_*` rows,
products or BOQ rows. No end-to-end journey can be shown on dev data, so the fixture comes in chunk 0.4.

## A. Key architectural facts

1. **One inventory model, design rows in-place.** `net_assets/net_cables/net_connections/net_ports/net_fibers`
   (migration 0087+) is the unified network layer. A design's working set consists of `net_*` rows with
   `design_id = <design>`. Live inventory is `design_id IS NULL`. Partial unique indexes keep codes unique per design
   (`uq_net_*_design_code`) and per live network (`uq_net_*_live_code`). *Verified (catalogue).*
2. **Promotion mutates the same rows.** `deployment.promote` sets `lifecycle_status='ACTIVE'`,
   `lineage_id = design_id`, `design_id = NULL` on the design's rows (`deployment/service.py:284-291`). The row
   id is the de facto feature identity. The per-row `lineage_id` is overwritten with the *design* id at promotion.
3. **Legacy uploads are mirrored, not authoritative.** `olts`, `cabinets` and `splitter_boxes` are mirrored idempotently into
   `net_assets` (`network/backfill.py`, keyed by `(tenant, source_table, source_id)`, dual-write on upload).
   `infrastructure_sites/nodes/routes/ports` (older module, `infrastructure/router.py`, Celery
   `capacity_monitor`, `infrastructure_sync`, dashboard) are **not** mirrored. In the frontend they're used only by
   `pages/infrastructure/*`.
4. **Design, approval and deployment are revision-aware but package-free.** Approval binds to a `design_versions.id`.
   Deployment is the whole design. There are no package, variation, evidence, inspection, material or handover-batch records.
5. **Commercial tables from 0099 are unused.** `project_boq`, `boq_items` and `products` exist, have RLS and
   have 0 rows. No backend or frontend code references them. The working BOQ is quantities only
   (`boq_service.py`, "Unit rates / prices are not modelled"). The approved BOQ is frozen as JSON in
   `approval_requests.payload`.
6. **Lifecycle DB tests are opt-in.** `tests/integration/test_{design,auto_design,manual_design,versions,
   approval,deployment,network_*,recalc}_db.py` skip unless `NETWORK_GIS_DB_URL` is set (README §Testing).
   `docker-compose.test.yml` and CI don't set it, so CI is green without exercising the lifecycle.

## B. Matrix

| ID | Capability | Source references | Current behaviour | Existing test evidence (not yet run) | Class | Gap vs review plan | Intended change (proposal, decided in 0.5) | Depends | Migration impact |
|---|---|---|---|---|---|---|---|---|---|
| D1 | Design container in a project | `design/models.py`, `design/service.py`, router `/projects/{id}/designs` | Design belongs to a project; boundary MULTIPOLYGON 4326 with `ST_IsValid` check; soft delete | `test_design_db::create_design_with_version_one` | unverified (impl.) | Project meaning is overloaded (see P1) | Keep | P1 | None |
| D2 | Shared representation for auto, manual and import | `auto_design.apply_output`, `operations.py`, `adapters.py` | All three write the same `net_*` working set; versions record `creation_method` AUTO, MANUAL, IMPORTED or RESTORED | `test_auto_design_db::*`, `test_manual_design_db::*`, `import_a_standalone_run` | unverified (impl.) | No import path for GeoPackage/KML/GeoJSON *designs*. Only FTTx runs and input layers can be imported | Keep; add file import of design features later (Group 1) | — | None |
| D3 | Shared validation rules | `validation_service.validate` (called by submit and operations deltas) | One validator over the working set, whatever the creation method | `test_design_db::boq_and_validation_on_a_working_set`, `approval::errors_block_submission` | unverified (impl.) | No test feeds the same defect through the auto, manual and import paths | Add a same-defect, three-path behavioural test | 0.4 | None |
| D4 | Immutable approved revision | `versions.freeze`, `approval.submit_design`, `service.ensure_editable` (`LOCKED_STATUSES`) | Submit freezes the current version snapshot (bytea) and locks the design (409 on edits). Reject or withdraw starts a new version | `approval::submit_freezes_and_locks`, `design::a_design_in_review_or_later_is_frozen`, `versions::saved_versions_stay_readable` | unverified (impl.) | Immutability rests on a status lock, not on a DB guard on the frozen snapshot | Consider a DB guard (trigger) against updating a frozen `design_versions.snapshot` | — | Small additive trigger |
| D5 | Stale approval rejection and concurrency | `approval.decide` | `decide` reads the request without a row lock. It doesn't re-check that `subject_id` is still `designs.current_version_id`. Stale edits are prevented indirectly by the lock | `approval::only_permitted_others_decide` | partial | Two concurrent decisions on one step can race. There's no explicit revision or concurrency token on the decision | `SELECT … FOR UPDATE` on the request and step; assert the current version matches; concurrency test | 0.4 | None |
| D6 | Existing-asset reuse without duplication | `auto_design.py:130-156`, `adapters.py:236-246`, `deployment.promote` clash check, index `uq_net_assets_live_code` | A live pole is offered to the engine as an existing structure. The output becomes a **new** design POLE row with `attributes.existing=true` and a text `live_asset_code`. On promotion that row turns ACTIVE: either a duplicate (different code) or a 409 code clash (same code) | None for reuse | **missing** (structural evidence; behaviour unproven) | No reference to the live asset id; reuse is not distinguishable as "reuse" | Add an explicit `reuses_asset_id` / change-kind (add, modify, reuse, remove) model; promotion must not insert reused assets | 0.4 (prove the failure first) | Additive columns or table |
| D7 | Proposed modify or remove of live assets | `operations._asset(live_ok=True)` | Design ops may *connect to* live assets (cable ends, CONNECT) but cannot propose modifying or retiring them | `manual_design::refusals` | missing | Review plan §7 needs explicit modify, reuse and remove | Change-set model (with D6) | D6 | Additive |
| D8 | Revision compare and history | `versions.compare`, `/designs/{id}/compare`, `CompareLayer.tsx`, `HistoryList.tsx` | Feature-level compare between versions; audit history per design and entity | `versions::compare_two_versions`, `every_change_is_audited_with_its_actor` | unverified (impl.) | Compare isn't classified into add, modify, reuse and remove | Extend after D6 | D6 | None |
| D9 | Undo, redo and operation log | `operations.py` Tracker, `design_operations` | Exact before and after images, survives reload | `manual_design::move_undo_redo_exact` and others | unverified (impl.) | — | Keep | — | None |
| G1 | Metre measurement | `net_cables_length` trigger (`ST_Length(geom::geography)`, numeric 2dp); snap and auto use `::geography` | Cable length is computed by the database, geodesic | `network_gis::cable_length_comes_from_geometry` | verified (trigger present) / unverified (behaviour) | Route length, engineering requirement and installed length aren't distinguished; no slack or allowance model | Lengths and allowances model (Group 2) | — | Additive |
| G2 | Spatial indexes and bounded queries | GiST on `net_assets.geom`, `net_cables.geom`, `design_inputs.geom`; MVT tiles `gis/router.py` | Indexed; tiles show only live states | `network_gis::tile_*`, `zoom_bands` | verified (indexes) / unverified (behaviour) | No GiST on `design_geom`/`asbuilt_geom` (queried per design only); no agreed scale targets | Set targets in Group 6 | — | Possibly indexes |
| G3 | Explicit connectivity and trace | `network/topology.py`, `topology_service.py`, `/network/assets/{id}/trace` | Connections come only from explicit data (cable endpoints, parent codes, manual), never proximity. Recursive trace up or down with cycle guard | `network_topology::trace_*`, `manual_connections_and_their_rules` | unverified (impl.) | Port and fibre-level path tracing is limited (fibres are per cable; there are no splice records between fibres) | Fibre and port path model (Group 5) | — | Additive |
| G4 | Containment | `net_assets.parent_id` (FAT→SPLITTER child) | Containment is used for splitters in FATs. No cable-in-duct, box-on-pole or equipment-at-site | — | partial | Review plan §6.1 | Support and containment relations (Group 5) | — | Additive |
| G5 | Capacity measures | `net_assets.capacity/used_capacity`, `net_ports.status` (FREE, USED, RESERVED), `net_fibers.status`, utilisation with `basis` | One utilisation definition with a named basis | `network_topology::utilisation_from_every_basis`, `fibres` | partial | No reservation owner or expiry; design, installed, reserved, allocated and observed aren't distinct; no double-allocation guard test | Group 5 | — | Additive |
| B1 | Working BOQ quantities | `boq_service.quantities`, `compute_boq` (engine street BOQ) | Device counts (poles split new/existing) and cable metres by category and fibre count; floats rounded to 0.1 m | `design::boq_and_validation_on_a_working_set` | unverified (impl.) | No lineage to features or rules; float, not Decimal; existing poles still appear as a quantity line; no allowances or units catalogue | Lineage-bearing BOQ lines (Group 2) | D6 | Additive |
| B2 | BOQ approval bound to the design version | `approval.submit_boq`, `gate()`, `boq_diff` | BOQ only for an approved version; the payload (quantities and streets) is frozen as JSON in `approval_requests`; revisions numbered; diff to the previous revision | `approval::boq_frozen_revised_and_approved` | unverified (impl.) | Frozen as opaque JSON; no prices or currency; no overrides with reasons | Persist baselines in relational lines (likely reusing `project_boq`/`boq_items`, decided in 0.5) | B1 | Additive and backfill from payloads |
| B3 | Catalogue, rates and costs | `products`, `project_boq`, `boq_items` (0099) | Tables only: unused by code, 0 rows | — | **missing** (schema-only) | Catalogue mapping, rate snapshot, currency, approved cost baseline | Group 2 (reuse or reshape 0099 tables; no parallel tables) | B2 | Alter 0099 tables |
| B4 | Quantity stages (estimated, approved, issued, returned, installed, accepted) | `deployment.progress` (`cable_m` planned vs installed) | Only planned vs installed metres and counts | `deployment::asbuilt_and_variance` | partial | Material issue and return missing; no reconciliation | Groups 3 and 4 | B2 | Additive |
| C1 | Release gate | `approval.gate`, `deployment.deploy` | Deploy needs the current version's design approval AND a BOQ approved for that same version | `deployment::not_deployable_until_design_and_boq_approved` | unverified (impl.) | Whole design only; no package, permits or material readiness | Packages (Group 3) | — | Additive |
| C2 | Field progress | `deployment.advance` | install, test, verify and fail move rows along `network/lifecycle.TRANSITIONS`; audited per step | `deployment::field_steps_follow_the_lifecycle` | unverified (impl.) | Status-only: no evidence, attachments, measured test results, or reported vs verified distinction | Evidence and tests (Groups 3 and 4) | — | Additive |
| C3 | As-built capture and variance | `deployment.capture_asbuilt`, `progress().variance` | As-built geometry is stored in `asbuilt_geom` and **also overwrites `geom`** immediately; `design_geom` kept. Variance covers cable length and device displacement only | `deployment::asbuilt_and_variance` | partial | No variation approval; no equipment substitution; no connectivity change; raw field data is applied straight to the working rows | Field submission → review → as-built revision (Group 3) | C2 | Additive |
| C4 | Design A preserved and as-built B | `versions.freeze` at submit; `promote` creates and freezes an "As built" version | Approved snapshot kept; as-built version frozen at promotion | `deployment::promote_makes_the_same_rows_live`, `versions::saved_versions_stay_readable` | unverified (impl.) | As-built isn't *accepted* as a separate gate; it's frozen at promotion | Acceptance gate (Group 3) | C3 | Additive |
| H1 | Publication to operations | `deployment.promote` | Requires everything VERIFIED and no live code clash; flips rows to ACTIVE in the request transaction; re-derives connections | `deployment::promotion_needs_everything_verified`, `live_code_clash_refuses_promotion`, `promote_makes_the_same_rows_live` | partial | A repeat call returns 409 ("not being deployed") rather than the prior result; no handover batch or id map; no concurrent-asset check beyond codes; atomicity under injected failure untested; no outbox; overwrites `lineage_id` | Handover batch with idempotent result and failure-injection test (Group 3) | D6 | Additive |
| H2 | Post-handover corrections | network asset PATCH (`network/service.py`) with audit | Live assets can be edited directly (audited by trigger) | `network_catalogue::cable_service_line_edit_and_lifecycle` | partial | No controlled maintenance change set or compensating-change model | Group 5 | H1 | Additive |
| L1 | Lifecycle state machine | `network/lifecycle.py` (`TRANSITIONS`, `can_transition`) | A single definition, mirrored in `shared-types` | Indirect | partial | `approval.set_lifecycle` bulk-sets `UNDER_REVIEW → DESIGNED` on reject and withdraw, which `TRANSITIONS` doesn't allow (bypasses `can_transition`) | Align the graph or the code (Group 1) | — | None |
| P1 | Projects vs work | `projects/models.py` (`project_type` free text, default `internal`; pipeline stages per department), `tasks/*` | Projects double as departmental pipelines (tickets, form submissions, auto-generated). No link from design, approval or deployment to tasks or work orders | — | partial | Review plan §4: separate genuine projects from requests and tasks; task completion ≠ domain transition (currently true by absence) | Classification decision (0.5, §16) | — | Possibly additive |
| P2 | Approval notifications and roles | `approval.holders`, `check_permission(feature_key)`; steps `design.review`, `design.approve`, `boq.review`, `boq.approve`, `deployment.update` | Feature-key permissions per department and level; the submitter can't decide unless admin (level ≥ 5). Deployment routes: release, install, test and verify use `deployment.update`; as-built uses `asbuilt.capture`; promote uses `network.promote` (seeded by 0093/0094) *(corrected in 0.5; 0.2 said publish had no distinct key)* | `approval::only_permitted_others_decide` | unverified (impl.) | Admin bypass of separation of duties; **install and verify share `deployment.update`**, so an installer can verify their own work; no distinct acceptance permission | Transition-specific permissions (Group 3) | — | Seed data |
| T1 | Tenant isolation (DB) | Migration 0107 (FORCEd RLS, one 0107-shape policy), 0108 restricted `opsyn_app` role | All 18 lifecycle tables checked: exactly 1 policy, 0107 shape, RLS enabled and forced (`pg_policies`, `pg_class`: 18/18) | `test_app_role_isolation::*`, which only touches `users`, `roles`, `tenants` and `auth_token_redemptions` | **verified** (catalogue) / unverified (behaviour) | No app-role test on `net_*`/design tables; FKs (`net_connections → net_assets`, etc.) aren't tenant-composite, so FK checks bypass RLS | App-role cross-tenant reference tests on lifecycle tables (0.4 fixture, Group 6) | 0.4 | Maybe composite FKs |
| T2 | Tenant isolation (service) | `load_design`, `operations._asset` (`tenant_id = :tid`), `topology_service` "tenant checks on every id" | Service-level tenant filters | `design::designs_are_tenant_isolated`, `network_topology::trace_is_tenant_isolated`, `network_gis::tile_is_tenant_isolated` | unverified (impl.) | Celery design runs and exports not traced in this chunk | Group 6 | — | None |
| F1 | Offline and field sync, attachments | — | None in the design, deployment and network modules (no op-id, idempotency or attachment references) | — | missing | Review plan §9 | Group 4 | C2 | Additive |
| F2 | Frontend lifecycle UI | `features/network-map/design/*` (`DesignWorkspace`, `ReviewDrawer`, `DeploymentDrawer`, `VersionsDrawer`, `CompareLayer`), `NetworkMapPage`, `TracePanel` | UI for design, auto design, manual editing, review, BOQ, deployment, as-built, compare and trace exists | Vitest (not inspected per component); no Playwright | unverified | No browser behavioural tests; proposed, installed and operational distinction to be assessed in the browser | Playwright journeys per chunk | 0.4 | None |
| X1 | Standalone FTTx designer runs | `fttx_designer/*`, `fttx_design_runs.design_id` | Runs can be standalone or design-bound; importable into a design | `auto_design::import_a_standalone_run` | unverified (impl.) | — | Keep as an engine and import source | — | None |

## C. Current-schema relationship sketch (from the live catalogue)

```text
tenants ─┬─< projects ─< designs ──(current_version_id)──> design_versions ─(parent_version_id)─┐
         │                 │  │                              ^  (uq design_id,version_no) <──────┘
         │                 │  ├─< design_inputs (geom 4326, GiST)
         │                 │  ├─< design_operations (seq, payload, inverse)
         │                 │  ├─< design_validation_issues (version_id)
         │                 │  ├─< approval_requests (subject_type DESIGN_VERSION|BOQ, subject_id → design_versions.id [no FK],
         │                 │  │        revision, payload JSON incl. frozen BOQ) ─< approval_steps ─< approval_comments
         │                 │  ├─< deployments (version_id → design_versions, IN_PROGRESS|PROMOTED, summary JSON)
         │                 │  └─< fttx_design_runs ─< fttx_design_run_layers / _outputs
         │                 │
         │                 └─< net_assets (design_id NULL = live | set = working set; lineage_id; geom/design_geom/asbuilt_geom;
         │                        parent_id → net_assets [containment]; source_table/source_id ← olts|cabinets|splitter_boxes)
         │                        ├─< net_ports (uq asset_id,port_label; status FREE|USED|RESERVED|FAULTY)
         │                        └─< net_connections (source/dest asset, source/dest port, via_cable, fiber; derived by source_table)
         │                   net_cables (source/dest asset; length_m by trigger; same design_id/lineage pattern) ─< net_fibers
         │
         ├─< project_boq (design_id) ─< boq_items (product_id → products)        [schema-only, unused, 0 rows]
         └─< infrastructure_sites / infrastructure_nodes / infrastructure_routes / infra_ports [older module, not mirrored]
```

Notes: `approval_requests.subject_id` has no FK to `design_versions`. Every `net_*` and design FK is single-column,
not tenant-composite. All listed tenant tables carry the 0107 FORCEd policy.

## D. Highest-value gaps for the reference scenario (input to 0.5)

1. D6/D7: existing-asset reuse and the modify, remove change set, which blocks "pole retains its identity".
2. H1: publication idempotency (prior result on repeat), handover batch, failure-injection atomicity, and preserving per-row lineage.
3. C3: as-built goes straight onto working rows; no variation approval or substitution.
4. B2/B3: the approved BOQ is opaque JSON with no costs; the 0099 commercial tables are unused.
5. Test infrastructure: the lifecycle `*_db.py` suites never run in CI (`NETWORK_GIS_DB_URL`).

## E. Chunk 0.3 execution results (applied to section B)

Source: [chunk-0.3.md](chunk-0.3.md). Lifecycle suites were run on an isolated database built from migrations and seed data, plus one added
project row (diagnostic run 3: 72 passed, 6 failed).

- **Now verified (tests passed on isolated PostGIS):** D1, D4, D8, D9 (`design`, `versions`, `manual_design`);
  D3 (on the manual path only); G1, G2, G3, G5 (`network_gis`, `network_topology`); B1, B2, C1, C2, C3, C4, H1 as currently
  implemented (`design`, `approval`, `deployment`); P2 separation of duties (`approval::only_permitted_others_decide`);
  T2 service-level isolation for designs, trace and tiles. The rows' *gaps* against the review plan are unchanged:
  passing tests confirm current behaviour, not plan compliance.
- **Failing (pre-existing):** D2 auto and import paths and X1 import (`auto_design::*` ×5, `recalc::…engine_fat…`). The
  FTTx engine raises `B2B_ROUTING_FAILED` on the suites' synthetic geometry. Status: **partial / regressed**.
- **Not covered by the run:** T1 behaviour on lifecycle tables (no app-role test), F1, F2.

## F. Chunk 0.4 behavioural probes on the reference fixture

Source: [chunk-0.4.md](chunk-0.4.md), `backend/tests/integration/test_reference_{fixture,journey}_db.py`.

- **T1 confirmed behaviourally.** As `opsyn_app` with `app.tenant_id` = tenant A, an INSERT into `net_connections` referencing tenant
  B's pole is **accepted** (strict xfail). Status: partial, with a confirmed cross-tenant reference gap.
- **H1 confirmed.** A repeat `promote` returns `409 This design is not being deployed` (strict xfail).
- **A.2 confirmed.** After promotion the FDT and FAT carry the same `lineage_id` (the design id) (strict xfail).
- **D6 not yet observable.** The auto path is blocked by PF-2 on the fixture's own grid as well (identical 36.43 m offset;
  the reported road index varied 7 or 8 between runs). Its reuse, BOQ and identity probes are written and SKIPPED as blocked.
- **Verified working (manual path):** a hand-built FDT and FAT fed from a **live** closure validates with 0 errors, references the
  closure without copying it, passes design and BOQ approval, release, install and verify (contained splitters included),
  and promotion. The new FAT traces through the existing closure and feeder to the existing OLT. Design A stays frozen
  beside the as-built version (G3, C1–C4, D4 on fixture data).
- **G1:** the feeder `length_m` equals an independent WGS84 geodesic (geographiclib) within 0.006 m.

## G. Chunk 0.7 correction: PF-2 is a design-rule conflict, not a regression

[chunk-0.7.md](chunk-0.7.md): PF-2 fails at **every** engine commit in this repository (0feb3db → 14dfd23), so the hypothesis in
chunks 0.3–0.5 that the November engine commits introduced it is **wrong**. Root cause: on a block grid with premises fronting
both streets, FAT capacity rebalancing pools customers from two parallel streets. Under the current rules (25 m road anchor,
150 m straight drop, minimum fill 7 with one final exception) no valid FAT position exists. Before the fix attempts this surfaced as
an off-road centroid FAT; with each attempted fix it surfaced as the next rule. D2/X1 status: **partial, blocked on a design-rule
decision (DC-1a)**.
**Update (0.7 resumed, DC-1a = A):** rebalanced FATs may anchor to the road that serves their customers. `B2B_ROUTING_FAILED` is
gone. The remaining PF-2 cause is rebalancer chunking (chunks span >150 m), giving `FAT-MIN-CAPACITY`. Decision DC-1b is open.
**Update (0.7 complete, DC-1b = compact chunks):** PF-2 fixed. Auto design and import now complete on dense grids (D2/X1: unverified
(impl.) → **verified** by `test_auto_design_db` passing). New finding **PF-3**: the auto-designed reference network fails OpSyn
validation `B2B_TOO_LONG` (290–387 m > 250 m), which blocks the D6 identity probes. The existing-pole reuse *marking* itself passed.

## H. Chunk 0.8: PF-3 resolved; D6 proven

DC-15 = 1: documented engine B2B exceptions are carried onto cables and reported as a `B2B_LENGTH_EXCEPTION` WARNING for review sign-off
(undocumented or lengthened → ERROR). The reference auto journey runs end to end.
**D6 confirmed behaviourally:** the approved BOQ includes `Pole (existing)`, and promotion leaves the original live pole intact **plus** a
duplicate live copy at the same position. B1/D6 status: **missing (behaviourally confirmed)**; fix is chunk 1.4.

## I. Chunk 1.0: T1 fixed at the database level

Migration 0110: 38 domain references are tenant-composite and validated; cross-tenant references are refused for both the app role and the owner.
T1 status: **verified** (excluding actor->users references and the polymorphic approval_requests.subject_id, both recorded).
New pre-existing finding **PF-4**: inputs are ordered by random UUID within a transaction, so road ids and engine tie-breaks vary per run
(intermittent test_design_db failure).

## J. Chunks 1.1 and 1.1a

L1 fixed: bulk lifecycle moves are enforced against TRANSITIONS; reopen kept (user decision); promote walks connections legally.
PF-4 fixed: road id 0 was treated as 'no road' (hydrator; the same defect in the engine rebalancer, inherited from the original script).

## K. Chunks 1.2–1.4

D5 fixed (locks, step token, stale check). A.2 fixed (origin_design_id, migration 0111).
D6/B1 fixed for poles (design_asset_refs, migration 0112): reuse is referenced, not copied; existing infrastructure is never purchased.
