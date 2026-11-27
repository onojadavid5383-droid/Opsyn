# Field Collection & As-Built Capture — Implementation Plan

Nov 25, 2026 · source: `docs/Opsyn Field Collection & As-Built Capture — Specification.md` (Nov 24, 2026)

This plan turns the specification into build phases for OpSyn-V1.1-main. It was written after reading the code the spec's "Build gaps" table points at, and it corrects that table where the code says otherwise (section 1). Each phase names the skills it needs: the engineering skills for whoever builds it, and the Claude Code skills/agents to use while building it.

## 0. Implementation status (Nov 25, 2026 — branch `feat/field-asbuilt`)

| Phase | Built in | Verified |
| --- | --- | --- |
| 0 Data model | `alembic/versions/0144_field_asbuilt_capture.py` (one migration for every phase; built as 0143, re-chained after 0143 FDT ports when merged into main), `network/models.py`, readiness list | Upgrade → downgrade → upgrade on PostGIS |
| 1 Streets | `design/streets.py`, hooked into `deployment.deploy` | `tests/integration/test_design_streets_db.py` |
| 2 Capture form | `field_collection/capture_form.py`, `capture_publication.py`, Central draft/attachment/entity calls in `central.py`, `CaptureFormPage.tsx` | Unit tests; both variants pass ODK Validate v1.21.0 |
| 3 Assignment | `deployment/assignments.py`, Central access sync, `PackageAssignmentsPanel.tsx`, `MyPackagesPage.tsx` | `test_package_assignments_db.py` |
| 4 Intake | `deployment/captures.py` (ASBUILT_CAPTURE bundle), `field_collection/capture_intake.py` | `test_asbuilt_captures_db.py`, `test_field_collection_capture_intake.py` |
| 5 Review | `deployment/capture_review.py`, `CaptureReviewPage.tsx`, `CaptureReviewMap.tsx` | `test_capture_review_db.py` |
| 6 Chain | `design/asbuilt_chain.py` | `test_asbuilt_chain_db.py` (the spec's "extending a wing") |
| 7 Approval | `deployment/asbuilt_approval.py`, hooks in `approval/service.py` and `deployment.accept_asbuilt`, `AsBuiltApprovalPanel.tsx` | `test_asbuilt_approval_db.py` |
| 8 As-built BOQ | `design/asbuilt_boq.py`, `AsBuiltBoqPanel.tsx` | `test_asbuilt_approval_db.py` |
| 9 Grace period | `assignments.end/expire/tell`, `tasks/fieldwork_grace.py` (beat, 10 min), `notifications.send_plain_email` | `test_package_assignments_db.py` |
| 10 Progress | `deployment/field_progress.py`, `FieldProgressPage.tsx` | `test_asbuilt_captures_db.py` |
| 11 End to end | Live run on Nov 26 against ODK Central v2026.3.1 (Collect simulated over OpenRosa) | 70 of 72 checks passed; the 2 failures were resolved (one re-scored, one bug fixed). 4 bugs found and fixed. Report: `docs/plans/Field_Collection_AsBuilt_E2E_Report.md` |

Decisions taken while building (beyond section 2): C.9 kept (the field id replaces `asset_code`, `proposed_code` keeps the design code; no `field_id` column); built items still need tests and inspections at design approval, added boxes and their cables are verified by their capture; design codes are counters and are not renumbered when a chain changes (wing and sequence are); Central access after a grace window is removed by the API on the package's next sync or `POST /field-collection/grace/close`, while captures are refused from the window's end.

---

## 1. What the code says (corrections to the spec's gap table)

| Spec assumption | What the code does today | Consequence for the plan |
| --- | --- | --- |
| Gap 1: "`accept()` should call `reroute()`" | `deployment/submissions.py` `accept()` writes the capture straight into **both** `asbuilt_geom` and `geom` of the working row. `reroute()` (`design/recalc.py`) is only called by the design editor. | The spec's own workflow reroutes on **as-built design approval**, not on acceptance of one submission. Calling `reroute()` from `accept()` would move cables before approval. Plan: acceptance stages the capture (`asbuilt_geom` only); approval materialises geometry and reroutes (Phase 7). |
| Gap 7: "single acceptance per submission" | An as-built approval path already exists: `deployment/service.py` `accept_asbuilt()` freezes the as-built as **revision B** (approved revision A untouched), marks the package ACCEPTED, and `approval/service.py` `submit_asbuilt_boq()` raises an as-built child BOQ through `BOQ_STEPS`. | Build the two-step approval on top of `accept_asbuilt()` and the approval engine instead of a new mechanism. Revocation is new: the approval service has `withdraw()` (pending only) and `reopen()` (designs), no revoke. |
| Status "Not installed" | `accept_asbuilt()` refuses unless **every** asset/cable/duct in the package is `VERIFIED`. | A Not-installed item would block acceptance forever. Needs an explicit exclusion state (e.g. `NOT_INSTALLED` lifecycle or a package-exclusion flag) honoured by the acceptance blockers, roll-ups and BOQ. |
| Gap 6: "2 m variation rule" | `TOLERANCES["position_m"] = 2.0`, overridable per tenant in `tenants.settings.field_tolerances`. Beyond tolerance ⇒ `needs_variation` ⇒ a VARIATION approval request is required before acceptance. | Spec's 7 m makes "beyond 7 m" an **Adjusted** status, not a variation. Decision needed: does Adjusted still need a variation approval? (D2) |
| Field ID vs design code | `forward_position()` (`field_collection/deployment_bridge.py`) **requires** the form's code field to equal the design `asset_code`. The `DEVICE_ID` kind then overwrites `asset_code` with the field ID and keeps the design code in `proposed_code`. | Spec rule 6 keeps both, and the design code is regenerated when the chain changes. Needs a dedicated `field_id` column; `asset_code` stays the design code (D3). Item selection in the form uses the design code; field ID is a separate field. |
| Gap 3: compiler | `field_collection/compiler.py` rejects `conditional_logic`, `validation_rules`, defaults, read-only, hidden; static choices only. | The form flow ("Installed? No → done", recapture reason, "Add new item") needs `relevant`, `calculate`/hidden fields and file/dataset choices — larger than "add `select_one_from_file`". |
| Gap 4: work items | `register_position_work_item()` takes one `target_id`, one assigned user, one reviewer (must differ from the capturer); issuance requires the **project owner or an admin**. | Spec: per-package work, team assignment, data-department staff assign. New package assignment model and a new permission. |
| Streets | Engine-made assets carry `attributes.road_name` (`design/adapters.py`; engine stamps `"UNASSIGNED"` when no name). Hand-drawn items may have none. No geocoding code exists yet. | A street-attribution step is a prerequisite of the street → item list (Phase 1). |
| Teams | `organisation/models.py` has `Team(department_id, lead_user_id)`. No team ↔ package link. | Reuse `teams`; add package assignment table. |
| Notifications | In-app via `approval._notify`. No SMS code in `notifications/`. | SMS needs a provider; plan ships in-app + email first (D6). |
| ODK Entities | No Entities code in `field_collection/central.py`. | New adapter calls (dataset create/update, entity upsert) — Phase 2b. |

Topology numbers match the spec: `MAX_FAT_PER_WING = 4` (three 1:9 + one 1:8), `cascade_rules.check_feed()` / `restamp_fdt()` already enforce feed direction and restamp wing/sequence.

---

## 2. Decisions to settle before Phase 3

The spec's three open items are ticked but the answers are not written down. These, plus what the code review raised, need an owner's answer.

| # | Decision | Recommendation |
| --- | --- | --- |
| D1 | Reviewer and approver on the same package: allowed? | Enforce separation (the code already enforces capturer ≠ reviewer; extend to reviewer ≠ approver). Record the answer in the spec. |
| D2 | Adjusted (>7 m) items: still need a VARIATION approval, or does the as-built design approval cover them? | Design approval covers them; keep VARIATION for substitutions and connection changes only. |
| D3 | Where does the field ID live? | New `net_assets.field_id` column; stop overwriting `asset_code`; migrate existing `proposed_code` rows. |
| D4 | Does acceptance of a submission still write `geom`? | No — stage in `asbuilt_geom`; materialise on design approval. |
| D5 | Form source: generic form builder or a system template? | A locked "As-built capture" template in the form builder, with the list source (CSV / Entities) as its one creator choice. Free-form editing of capture logic is not supported. |
| D6 | Collector notification channel | In-app + email now; SMS once a provider is chosen. |
| D7 | Entities: confirm Central and Collect versions | Spec says supported; record the exact Central and Collect versions in use, check them against the ODK docs for form-driven entity updates, and add a readiness check. |

---

## 3. Phases

Order differs from the spec's gap list: data model and street attribution come first because the form list, assignment, review and BOQ all read them; reroute moves to approval.

Legend for skills — **Eng**: engineering skills for the builder. **Claude Code**: skills/agents to invoke while building.

### Phase 0 — Data model and decisions
**Goal:** one migration set that every later phase builds on.
- Record D1–D7 in the spec.
- Alembic migration (next after `0142_*`): `net_assets.field_id`; capture status enum (`INSTALLED`, `ADJUSTED`, `ADDED`, `NOT_INSTALLED`); `asbuilt_point_adjustments` (original point, moved point, who, when, reason); `package_assignments` (package ↔ team/collector, assigned_by, assigned_at, revoked_at, grace_until); borrowed tagging (`street`, `source_street`) on assets.
- `field_collection` migration (`if_collection_0005`) for the package-level work item and capture bundle tables.
- Permissions: `asbuilt.review`, `asbuilt.approve_design`, `asbuilt.approve_boq`, `asbuilt.revoke`, `fieldwork.assign` (data department).

**Done when:** migrations apply and roll back on `opsyn-mr-ci`; permission keys seeded; spec updated.
**Eng:** PostgreSQL/PostGIS schema design, Alembic, RLS/tenant scoping.
**Claude Code:** `Plan` agent for the schema; `/code-review` on the migration; `/security-review` (new permissions, RLS).

### Phase 1 — Street attribution and borrowed items
**Goal:** every proposed item has the street it sits on; borrowed items reference their source street.
- Backfill `street` from `attributes.road_name`; for items without one (hand-drawn, `UNASSIGNED`) snap to the nearest named road (`design/snap.py`, road inputs); leave a hook for the planned geocoding.
- Derive `source_street` from the item's FDT/wing street; tag borrowed when they differ.
- Re-run on design release and when an added/relocated box is staged.

**Done when:** a released design lists 0 items without a street (or flags them), borrowed items carry their source street.
**Eng:** PostGIS spatial queries, FTTx topology (FDT/wing ownership).
**Claude Code:** `Explore` agent to trace road/street data through `fttx_designer/engine/street_utils.py`; `/code-review`.

### Phase 2 — Capture form: compiler and list sources
**2a. Compiler and template.** Extend `field_collection/compiler.py` (mapping v2, keeping v1 output byte-identical): `relevant`, `calculate`, hidden fields, `select_one_from_file` + `choice_filter`, CSV media declaration. Add the locked "As-built capture" template: street → item (filtered, captured items marked) → Installed? → field ID + GPS → recapture reason → "Add new item" (type, field ID, GPS, linked box).
**2b. List sources.** CSV: generate `street, code, type, status, borrowed_from` from the released design, upload as form attachment through `central.py`, republish on design change. Entities: dataset create/upsert, form `entities:` block so captures mark items captured; readiness check for Central/Collect versions (D7). Form builder: source picker with the "teams will not see each other's captures" warning for CSV.

**Done when:** both variants compile, pass ODK Validate (existing `validator_runtime.py`), publish to the self-hosted Central and run in Collect offline.
**Eng:** XForms/ODK spec, ODK Central REST API (attachments, Entities), React/TypeScript (form builder UI).
**Claude Code:** `web-fetch` agent for the XForms and Central Entities docs; `/run` + `anthropic-skills:built-in-browser` to check the form builder UI; `/code-review`; `/simplify` on the compiler.

### Phase 3 — Package assignment and issuance
**Goal:** work assigned per package to teams/collectors; each assigned package is one form on the phone.
- Replace single-target `register_position_work_item()` with a package work item; keep the old path for existing data.
- Assignment by `fieldwork.assign` holders (data department), not project owner.
- Central form access per collector (`set_form_access`) driven by assignments; one form per package.
- On intake: refuse a submission whose item is not in a package assigned to that collector.

**Done when:** a collector sees only their packages, across projects; reassignment changes Central access.
**Eng:** FastAPI services, authorisation design, ODK Central app users/access.
**Claude Code:** `/security-review` (authorisation, collector identity); `/code-review`.

### Phase 4 — Intake: one submission, one review bundle, status calculation
**Goal:** a capture arrives as one reviewable unit with its status worked out.
- New submission kind (e.g. `ASBUILT_CAPTURE`) bundling status, field ID, point, linked box; accept/reject together (replaces separate `DEVICE_ID` + `ASSET_POSITION` for this flow).
- Rework `forward_position()`: match the item by design code, take field ID from its own field; Not installed needs no GPS.
- Status: ≤ 7 m Installed, > 7 m Adjusted (tenant setting via `field_tolerances`), Added for new items, Not installed.
- Flags computed at intake: outside topology, conflicting captures, recapture without reason, submitted after reassignment.
- Acceptance stages only (`asbuilt_geom`, field ID, status) — no `geom` write (D4).

**Done when:** contract tests in `backend/contract_tests/field_collection` cover all four statuses and each flag.
**Eng:** Python/FastAPI, PostGIS distance, ODK submission parsing.
**Claude Code:** `/code-review` at high effort (concurrency, locks in `forward_position`); `/security-review` (submission intake is external input).

### Phase 5 — Review workspace
**Goal:** the reviewing department works through captures on the map.
- Review queue per package with flags; accept/reject a whole bundle.
- Conflict view: two captures of one item side by side on the map; pick one.
- Point adjustment by reviewer: drag on the map, reason required, original kept, status recalculated.
- Reviewer approval of a reroute within 7 m (stored as a reroute flag on the staged capture).

**Done when:** a reviewer can clear a package's queue end to end in the browser.
**Eng:** React/TypeScript, map UI (existing `features/network-map/design` — `ReviewDrawer.tsx`, `DeploymentLayer.tsx`), UX for review.
**Claude Code:** `/run` + `anthropic-skills:built-in-browser` to drive the review flow; `/code-review`.

### Phase 6 — Cascade placement and cable rebuild
**Goal:** added boxes take their place in the chain; cables follow the box-to-box rules.
- Place an added box by position along the route; ratio from position; reuse `cascade_rules.check_feed()` and `restamp_fdt()`.
- Insertion: retire the cable between neighbours, create two, named by the existing auto-design naming (`device_codes.next_code`).
- Over-limit wings (> 3×1:9 + 1:8) and reverse feeds flagged, not applied.
- Design codes regenerate on chain change; field IDs never change. Worked case from the spec as a test.

**Done when:** the "extending a wing" case and an over-limit case pass as DB tests.
**Eng:** FTTx network design (PON cascades, splitter ratios), graph/topology logic, PostGIS.
**Claude Code:** `Plan` agent for the placement algorithm; `/code-review` at high effort.

### Phase 7 — Two-step approval, reroute, lock, revoke
**Goal:** as-built design approval then BOQ approval, with revocation.
- Extend `accept_asbuilt()`: replace the all-`VERIFIED` blocker with "all items have a final status; Not installed excluded" (or keep testing evidence for installed items — confirm with the field ops lead).
- On design approval: materialise staged points into `geom`, apply Phase 6 chain changes, call `recalc.reroute()` for Adjusted/Added/approved-reroute items, freeze revision B.
- Then BOQ approval through `submit_asbuilt_boq()`.
- Lock points after approval; revoke with reason (`asbuilt.revoke`): design revoke also revokes BOQ; revoked version kept; package returns to review.

**Done when:** approve → revoke → adjust → re-approve works and history shows both versions.
**Eng:** workflow/approval engine, transactional design in Postgres.
**Claude Code:** `/code-review` at high effort; `/security-review` (approval rights, separation of duties).

### Phase 8 — As-built BOQ
**Goal:** proposed / as-built / difference per line and per street.
- Extend `boq_service.compute_boq(installed=True)` and `boq_lines` with the three columns; difference lists Not installed and Added.
- Per-street counts by the street where the item sits (borrowed included).
- Rerouted cable lengths from the road route, checked against the slack logic; existing export unchanged.

**Done when:** BOQ for the worked case shows correct differences and export still matches its current format.
**Eng:** BOQ/costing domain, Python.
**Claude Code:** `anthropic-skills:xlsx` to check the exported BOQ; `/code-review`.

### Phase 9 — Reassignment grace period and notifications
- 48 h grace on reassignment, then revoke Central form access (`set_form_access`).
- Compare capture time with reassignment time; every late arrival flagged "submitted after reassignment".
- Notify the collector in-app + email (D6).
- Scheduled job (Celery) for grace expiry.

**Done when:** time-travel tests cover before / inside / after the window.
**Eng:** Celery scheduling, ODK Central access control.
**Claude Code:** `/security-review` (access removal); `/code-review`.

### Phase 10 — Team lead progress view
- Captured vs proposed per street, package and project, from `field_submissions` and the item list.
- Page for field team leads, reviewers and approvers.

**Done when:** a team lead sees all projects under them with per-street progress.
**Eng:** React/TypeScript, SQL aggregation.
**Claude Code:** `dataviz` skill for the progress charts; `/run` + `anthropic-skills:built-in-browser` to check it.

### Phase 11 — End-to-end and rollout
- Full run against the self-hosted Central with Collect: capture → review → two approvals → revoke → re-approve, for both CSV and Entities.
- Regression of existing deployment/as-built paths; docs and change log.

**Eng:** QA, ODK field testing.
**Claude Code:** `/run`; `/code-review` on the full branch; `/security-review`.

---

## 4. Dependencies

```
P0 ─┬─ P1 ── P2 ── P3 ── P4 ─┬─ P5 ─┐
    │                        └─ P6 ─┴─ P7 ── P8
    └──────────────────────────────── P9 (after P3)
P10 after P4 · P11 last
```

P5 and P6 can run in parallel once P4 lands. P9 can start after P3.

## 5. Working rules

- DB tests run on `opsyn-mr-ci`, never in the dev container (conftest commits a seed).
- Each phase ships behind its own migration and contract tests; mapping v1 forms stay byte-identical.
- File references here were checked on Nov 25, 2026 against commit `2dc5a14`.
