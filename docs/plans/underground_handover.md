# Underground Auto-Design — Handover Notes

One section per phase, newest last. Each section is written so another agent (Codex, a new Claude session) can
continue from the repository alone.

**Read first, in this order:**
1. `docs/plans/underground_implementation_plan.md` (the plan)
2. `docs/plans/underground_aerial_integration_analysis.md` (how underground plugs into the aerial engine, and Phase 0.5)
3. `docs/plans/underground_e2e_test_plan.md` (the tests and security cases for each phase)

## Standing rules for whoever continues

**Where to work**
- Branch `feat/underground-switch-seam`, in its own git worktree at
  `C:\Users\David\Desktop\Devop\new\OpSyn-V1.1-underground`.
- Never work in the main checkout `C:\Users\David\Desktop\Devop\new\OpSyn-V1.1-main`. Its dev stack (compose
  project `opsyn-v11-main`) runs `uvicorn --reload` on it, and other sessions run browser and API tests there. A
  write in that checkout reloads the dev stack under their runs.

**Tests**
- Run backend tests on this worktree's own test stack, compose project `opsyn-ug-ci`. It bind-mounts this
  worktree's `backend/`. Never run them in the dev backend container: `tests/conftest.py` commits a seed into
  whatever `DATABASE_URL` points at.

  ```
  docker compose -p opsyn-ug-ci -f docker-compose.test.yml run --rm tests sh -c "pytest tests/unit -q -p no:cacheprovider -rfEx"
  docker compose -p opsyn-ug-ci -f docker-compose.test.yml down    # when finished with the stack
  ```

- DB integration tests also need `alembic upgrade head` (and `python -m scripts.prepare_network_gis_test_db` for
  the `*_db.py` network suites) inside that same command.
- The migration head on `main`/`integration/merge-all` is **0144** (`0144_field_asbuilt_capture`, after
  `0143_fdt_ports`). Allocate new revisions from `alembic heads`, never from the plan. Migration 0087 now freezes
  `PORT_TYPES` locally.

**The aerial reference is the contract**
- `tests/unit/test_aerial_golden_baseline.py` must stay green in every phase.
- Regenerating the references (`FTTX_UPDATE_AERIAL_BASELINE=1`) is a decision. Record it and the reason here.

**Each phase ends with:** a section below (the plan's §26 fields), a commit on this branch, and the test counts.

---

### Test protocol (user, 2026-11-28)
- **Don't wait for long test runs.** After a slice or phase, run the quick targeted tests, commit, send the
  test request to the testing session, and move on.
- The testing session runs the full suites, **fixes any error it finds itself**, and notifies the implementing
  session of every correction (hash, what, files), which is then cherry-picked.

## Phase 0 — Existing system audit (2026-11-27, Claude)

**State:** done except the items listed under "Not done". The branch starts from `integration/merge-all` @
`1982088`. The other session (`opsyn-v1-1-main-a5`) is fast-forwarding `main` to that integration branch, so
`1982088` will be an ancestor of `main`.

### Commits on this branch
- `8b06915`: S1 security fix + the three plan documents.
- Phase 0 commit: the baseline tests, aerial references, this note and the test-plan path fix (see `git log`).

### Requirements implemented (test plan §6, Phase 0)

| Item | Status | Where |
|---|---|---|
| P0-E01 aerial reference | **Done**, 3 variants (road PCC single PON, road PCC dual PON, pole-to-pole) | `backend/tests/unit/test_aerial_golden_baseline.py`, `backend/tests/fixtures/fttx_baseline/aerial_*.json` |
| Determinism | **Done**, identical output on two runs | same file |
| P0-E02 underground isolated | **Done**: underground, drainage and hybrid are refused with "not yet ported" before roads are processed or the ledger is touched | `backend/tests/unit/test_ug_phase0_baseline.py` |
| P0-E03 current `place_ug_structures` | **Done**: hand-counted 32 spacing points on the grid, sequential `HH-0001…` IDs, manhole type and spacing from config | same file |
| P0-E05 parameter inventory | **Partial**: underground defaults and the two plan constants are pinned. No full sweep of hard-coded literals across the engine yet | same file |
| P0-S01 homepass cap | **Confirmed gap**, strict xfail test | same file |
| P0-S02 worker time limits | **Confirmed gap** (see findings) | no test yet |
| S1 run-config file path (from the integration analysis) | **Fixed** | `backend/app/modules/fttx_designer/config_io.py`, `backend/tests/unit/test_fttx_config_server_only_fields.py` |

### Findings (existing behaviour, none fixed in Phase 0 except S1)

| ID | Finding | Evidence | Fix in |
|---|---|---|---|
| S1 | Run config could name a server file for the SQLite occupancy ledger | before/after check of `config_io` | **Fixed** (`8b06915`) |
| P0-S01 | `POST /fttx-designer/runs/{id}/execute` doesn't apply `FTTX_MAX_RUN_HOMEPASSES`. Only design auto-design does (`design/auto_design.py:247`) | strict xfail `test_standalone_execute_refuses_more_homepasses_than_the_cap` | Phase 0.5 (SEC-RES-03) |
| P0-S02 | `fttx_designer.run_design` has no `time_limit` or `soft_time_limit`, and the `celery-design` worker command sets none. Prod uses `--max-tasks-per-child=1`, but a hung run holds a worker forever | `app/core/celery_app.py`, `docker-compose*.yml` | Phase 0.5 (SEC-RES-01) |
| P0-F02 | Ported `place_ug_structures` calls `topo._node_degree()`. The web `RoadTopologyEngine` has no such method, so passing topology raises `AttributeError` | strict xfail `test_with_topology_junction_and_bend_points_are_added_not_lost` | Phase 0.5 |
| P0-F03 | Topology edges carry no `bearing`, so the >45° bend trigger always reads 0° and can't fire | `engine/topology.py` `build_from_layer` | Phase 0.5 / Phase 5 |
| P0-F04 | Legacy cascading refuses the dense grid (`FIX-PON-3` wing membership) | `test_legacy_cascade_refuses_this_grid_today` (pinned) | Out of scope (aerial legacy) |
| P0-F05 | Already known: T-junction splitting isn't in the web topology engine | existing strict xfail `tests/unit/test_topology_t_junction.py` | Needed by Phase 2 corridors |
| Integration (see analysis §2, §4) | The strategy seam is at 85 %, after allocation. `strategy.build_boq()` is never called. `layers['pole']` is read unconditionally. The desktop `UndergroundStrategy.route_cable` lacks the `profile` argument the pipeline passes. Defaults C1–C3 contradict the plan | analysis doc | Phase 0.5 |

### Files modified
- `backend/app/modules/fttx_designer/config_io.py` (S1)
- New: `backend/tests/unit/test_fttx_config_server_only_fields.py`, `backend/tests/unit/test_ug_phase0_baseline.py`,
  `backend/tests/unit/test_aerial_golden_baseline.py`, `backend/tests/fixtures/fttx_baseline/aerial_{road_pcc_single,road_pcc_dual,pole_to_pole}.json`
- Docs: `docs/plans/underground_{implementation_plan,e2e_test_plan,aerial_integration_analysis,handover}.md`

### Existing logic preserved
The engine is unchanged. The only code change is the S1 config check. The aerial references were generated from
this unchanged engine.

### Tests performed (on `opsyn-ug-ci`, 2026-11-27)
- `pytest tests/unit`: **1054 passed, 4 skipped, 3 xfailed, 0 failed**. The 3 xfailed are P0-S01, P0-F02 and the
  pre-existing T-junction test.
- `ruff check` on the changed and new files: clean.
- No DB integration tests were needed (no schema change).

### Not done in Phase 0 (carry forward)
- **P0-E04 performance budget.** It needs the F18 scale fixture (15,000 homepasses). The grid takes about 2 s per run.
  The last measured large figure is in the `celery_app.py` comment: 10,000 homepasses ≈ 6 min.
- **P0-E05 full literal sweep** of hard-coded underground parameters across the engine.
- **P0-S03:** a `security-review` pass over `fttx_designer/` and `tasks/fttx_design_run.py`.
- **F17:** a reference built from a real saved aerial run. Only the synthetic grid is covered.

### Decisions
- Taken: the aerial references use the dense-grid fixture, with floats rounded (coordinates 7 dp, others 6 dp).
- Open, needed before Phase 1:
  - **D1:** after a missing chamber number, is the next pair (e.g. `002→004`) still connected?
  - **D2:** survey keyword precedence (suggested: `CONNECT`/`CROSS` > `NEXT_WAYS` > `WAYS` > config).
  - **D3:** survey upload route (suggested: multipart layer key `survey`).
- Open, needed for Phase 0.5: C1–C3 default changes, and the `FTTX_UNDERGROUND_ENABLED` flag name. Both are listed
  in the integration analysis §4 and §5.

### Next concrete steps (Phase 0.5, integration analysis §7)
1. Before moving any code, write hook-level characterisation tests for the aerial calls that will move behind the
   new hooks (INT-07).
2. Fix P0-F02/F03 in `place_ug_structures` and turn its xfail into a passing test with hand-checked junction points.
3. Add the hooks (`prepare_network`, `service_unit_for`, `build_routing_graph`, `validate_drops`, `build_boq`) with
   aerial implementations that are today's code. The aerial references must stay identical.
4. Make the required layers depend on the deployment type. Add the server flag and a capability endpoint. Add the
   homepass cap (P0-S01) and task time limits (P0-S02).
5. Write the INT-01 … INT-08 and SEC-PATH-01 tests, then this file's Phase 0.5 section.

---

## Phase 0.5 — Switch and seam (2026-11-27, Claude)

**State:** done. A run chooses **Aerial or Underground** with the existing `deployment_type` setting. Aerial output is
byte-identical to the Phase 0 references. Underground ships **dark**: `FTTX_UNDERGROUND_ENABLED=false` by default.
Set it to `true` in the backend and worker environment to offer it.

### What changed

| Area | Change | Files |
|---|---|---|
| Engine | `_get_strategy` returns a new web `UndergroundStrategy`. Drainage and hybrid still raise | `engine/pipeline.py`, `engine/strategies/underground.py` |
| Engine | `UndergroundStrategy`: proposed chambers from `place_ug_structures(roads, topo)` (spacing, junctions, bends), plus chambers at FDT and closure sites. B2B routing as aerial. Duct routes between consecutive chambers. Layers `ug_handholes`, `ug_manholes`, `ug_duct_routes`. Civil BOQ rows | `engine/strategies/underground.py` |
| Engine | Pipeline passes `topo` to the strategy if it has `_topo`, and calls `strategy.extend_boq()` if it exists. Aerial has neither attribute, so its path is unchanged | `engine/pipeline.py` |
| Engine | No unconditional `layers['pole']`. Underground runs ignore an uploaded pole layer (closures don't snap to it, the BOQ doesn't count it). Underground BOQ moves "poles" (structures hosting devices) to `total_structures` and sets `total_poles` to 0 | `engine/pipeline.py`, `engine/strategies/underground.py` |
| Engine | `place_ug_structures` works with the web topology (P0-F02/F03, commit `8dccf18`) | same |
| Defaults | **C1** `ug_installation_method` `direct_buried` → `duct` (conventional pulling). **C2** `ug_spare_capacity_pct` 20 → 25, and `DuctRoute.spare_ways` rounds **up** (plan §10.3) | `engine/config.py`, `engine/domain.py`, `frontend/src/components/fttx/fttxSettings.ts`, `FttxConfigFields.tsx` |
| API | `GET /fttx-designer/capabilities` → `available_deployments`, `required_layers` by type, `max_run_homepasses` (`fttx_designer.view`) | `fttx_designer/router.py` |
| API | Required uploads by type: aerial `road+homepass+pole`, underground `road+homepass`. Used on upload, execute and rerun. A config change that switches the type recomputes `ready`/`layers_pending` (S2). A run with no uploads stays `draft` | `router.py` |
| API | Execute and rerun refuse underground while the flag is off, and always refuse drainage and hybrid (409), instead of queueing a run that would fail (S3) | `router.py` |
| API | **P0-S01 fixed:** execute applies `FTTX_MAX_RUN_HOMEPASSES` (422), counted as design auto design counts | `router.py`, `homepass_field.py` (`run_homepass_total`) |
| Worker | **P0-S02 fixed:** `soft_time_limit = FTTX_RUN_SOFT_TIME_LIMIT_S` (default 3600) and `time_limit = soft + 120`. On soft timeout the run is marked failed with a "split the area" message. The worker fails an underground run if the flag is off | `tasks/fttx_design_run.py`, `core/config.py` |
| UI | The wizard reads capabilities (aerial only while loading or on error). Poles are "Optional" for underground, and the "N of M required" count follows the type | `api/fttx-designer.api.ts`, `pages/fttx-designer/FttxDesignerWizardPage.tsx` |

### Decisions taken in this phase (revisit here if wrong)
- **Hooks are added in the phase that first uses them.** `prepare_network`, `service_unit_for`,
  `build_routing_graph` and `validate_drops` were planned for 0.5. They come in Phases 2 and 4 instead, because
  hooks with no consumer would be untested dead code. The aerial reference guards each one when it lands.
- **`extend_boq` instead of calling `strategy.build_boq()`.** It's additive and leaves aerial's BOQ path untouched.
- **The flag gates execution (API execute/rerun + worker), not saving.** A draft may be saved as underground with the
  flag off. Saving runs nothing.
- **The design module's Auto design stays aerial-only** (its `run_config` still refuses other types, and the
  drawer's `UNAVAILABLE` list is unchanged). Mapping chambers and ducts into a design (INT-06) needs
  `apply_output` work against `net_ducts`/HANDHOLE assets, so it moves to plan Phase 3.
- **C3 (design modes existing/expansion/greenfield + profile) is deferred to plan Phase 5**, where the modes are
  implemented. `ug_routing_mode` strict/assisted is kept until then.
- The soft time limit of 60 min is 3× the estimated run time at the homepass cap. Dev (`--pool=solo`) doesn't
  enforce Celery limits; prod (prefork) does.

### Known limitations of the skeleton (to be replaced, so don't polish them)
- **Duct routes are a naive chain.** `route_duct_segments` sorts chambers by (nearest road, chainage) and connects
  consecutive pairs, across roads too. On the dense grid that's about 11.5 km of duct for about 2.6 km of road.
  Underground BOQ quantities are therefore **not meaningful yet**. They're replaced by survey connectivity
  (Phase 1) and corridors (Phase 2).
- Chambers sit on road centrelines. Corridor offsets come in Phase 2.
- Drops, FAT clustering and B2B routing are aerial's. The no-road-crossing rules come in Phases 2 and 4.
- Placement triggers 7 (long pulls) and 8 (crossings) were never implemented. Phase 5.
- T-junctions aren't topology nodes (P0-F05), so interior crossings get no junction chamber.
- The duct occupancy ledger is still the SQLite file path, now refused from the API (S1). Phase 3 replaces it
  with `net_ducts`/`net_cable_ducts` (C6).

### Tests (2026-11-27)
- Backend, `opsyn-ug-ci`: `pytest tests/unit` → **1077 passed, 4 skipped, 1 xfailed, 0 failed** (the xfail is the
  existing T-junction test). New: `tests/unit/test_ug_phase05_switch.py` (21 tests). Updated with reasons:
  `test_ug_phase0_baseline.py` (underground now registered, C1/C2 pins, P0-S01 no longer xfail) and
  `test_fttx_geojson_crs.py` (its stub run now has `config`, as the model does).
- Aerial references: `test_aerial_golden_baseline.py` green and **unchanged** (no regeneration).
- Lint: `ruff check app` clean.
- Frontend (`npm ci` in this worktree): `npx tsc --noEmit` clean. `npx vitest run` → 551 passed, **2 failed in
  `src/__tests__/shell.test.tsx`**. Those 2 fail identically on the untouched base `1982088`
  (`scrollIntoView`/`deptArr.filter` in jsdom). The other session's `SectionMenu.tsx` change on main is the likely
  fix, so recheck after rebasing on main. New: `src/__tests__/fttx-underground-switch.test.tsx` (5 tests).
- DB suites using the engine (`test_auto_design_db`, `test_reference_scenario_db`, `test_recalc_db`,
  `test_project_abbreviation_db`, `test_reference_journey_db`, with migrations applied): **41 passed, 1 skipped** (an
  unrelated planned chunk-4.2 skip).
- **Not run:** Playwright (INT-08 browser journey). It needs the dev stack, which runs the main checkout, not this
  worktree.

### Coverage of the integration-analysis test list
INT-01 ✔, INT-02 ✔ (upload + config switch), INT-03 ✔, INT-04 ✔ partly (rerun of an underground run needs no
poles; rerun cannot change the type: only `allow_documented_b2b_exceptions` may be overridden), INT-05 ✔ (API).
The worker guard is in code, untested without a DB. INT-06 deferred to Phase 3. INT-07 is covered by the
end-to-end aerial references, with no per-hook tests since no aerial code moved. INT-08 ✔ in jsdom, browser spec
pending. SEC-PATH-01 ✔ (S1 tests).

### Next concrete steps — plan Phase 1 (survey import and connectivity)
Decisions D1–D3 are taken with the documented recommendation (revisit here):
- **D1:** after a missing number (e.g. 003), `002→004` **is** proposed as an *inferred* segment with a
  `MISSING_SEQUENCE` warning. No chamber 003 is ever created.
- **D2:** precedence: segment `CONNECT`/`CROSS` > chamber `NEXT_WAYS` (inherited downstream until changed) > route
  `WAYS` > config `ug_duct_ways`.
- **D3:** the survey arrives as a separate upload, layer key `survey`, **multipart** `.kml`/`.kmz` with size, type
  and archive checks before parsing (reuse `infrastructure/xlsx_safety.py`).

Work:
1. Add `engine/survey/` with a KML/KMZ reader (`defusedxml`, in-memory ZIP, entry/size/ratio caps, external
   references ignored), a name and keyword parser, and a validator. Build fixtures F01–F05, F11 and M01–M14 (test
   plan §4).
2. Connectivity reconstruction into `DuctRoute`s classified confirmed/inferred.
   `UndergroundStrategy.load_structures` uses surveyed chambers (coordinates untouched) instead of only proposed ones.
3. Add the upload route and wizard upload card. Run tests P1-E01…E11 and P1-S01…S17.

---

## Phase 1 — Survey import and connectivity (2026-11-27, Claude)

**State:** done for the engine, the API and the wizard (commits `b7c95c7`, `d967ccb` and the Phase 1 UI commit).
An underground run can take a Google Earth survey. Its chambers become existing structures, its links existing
ducts, and its issues are reported.

### What was built

| Piece | Where | Notes |
|---|---|---|
| Safe reader | `engine/survey/kml_reader.py` | `defusedxml` (no DTDs, entities or external refs). KMZ in memory only: ≤200 entries, ≤50 MB expanded, ratio ≤100 for entries ≥1 MB. `..`, absolute, drive and symlink entries refused. Root `.kml` only (`doc.kml` preferred), nested archives ignored. `NetworkLink`/overlays reported, never fetched. Points only. Finite lon/lat. Name ≤256 and description ≤4096 chars. ≤50,000 placemarks |
| Names and keywords | `engine/survey/naming.py` | NFKC + upper + `_`/space→`-` + 3-digit padding = INFO. Non-ASCII after NFKC (look-alikes, U+2010, zero-width) → `INVALID_NAMING` critical. Keywords are exact upper-case tokens, so prose is never read as an instruction. Integers 0–64. `CONNECT`/`CROSS=<code>:<ways>`. Targeted `OCCUPIED`/`BLOCKED=<code>:<n>` |
| Connectivity | `engine/survey/connectivity.py` | Sequences by (route, side). **D1** gap links inferred + `MISSING_SEQUENCE`, never a fabricated chamber. **D2** ways precedence. `BREAK`, and `END` (nothing past it is linked). `CONFIRMED` makes a link confirmed. `UNKNOWN` capacity. Explicit links merge with sequential ones (never duplicated). Explicit links resolve inside this survey only (M13). Geodesic lengths. Separation >150 m → warning. Occupied + blocked > ways → `INVALID_OCCUPANCY` critical, availability `None`, never negative |
| Storage | `engine/survey/serialize.py` | Parsed at upload. Stored as the run's `survey` layer (GeoJSON points with lon/lat, name, description, folders, placemark index) in `fttx_design_run_layers`. No migration. Reader issues are kept in the foreign member `opsyn_survey_read_issues`. Raw XML is never stored |
| Upload API | `POST /fttx-designer/runs/{id}/survey` (multipart) in `router.py` | `fttx_designer.edit`. Tenant-scoped run lookup (another tenant's run is 404). Editable status only. **Underground runs only (409)**. `read_upload_capped` at 20 MB **before** parsing (413). Parsed in a threadpool. 400 on a refused file, with nothing stored. Filename reduced to its basename, printable, ≤200 chars. Response previews `chambers`, `segments` and `issues`. `GET …/layers/survey/geojson` is readable. The JSON route `POST …/layers/survey` stays refused (400) |
| Engine use | `engine/strategies/underground.py` | Surveyed chambers are `status="existing"` with IDs = survey codes, at their surveyed position (reprojected). Survey links are `DuctRoute(status="existing")` with connectivity, capacity status, blocked, available and geometry confidence. Proposed chambers skip surveyed positions (<4.5 m). **Strict mode + survey = no proposed civil infrastructure** (`load_structures` and `augment_structures`). Issues go to the `ug_survey_issues` layer and Validation Results. The BOQ buys **proposed items only**, plus `Existing Chambers Reused` and `Existing Duct Reused` rows |
| Wizard | `FttxDesignerWizardPage.tsx` (`SurveyUploadCard`), `api/fttx-designer.api.ts` (`uploadSurvey`) | Underground runs only. `.kml,.kmz`. Shows chambers/links read and every critical/warning issue as plain text |

### Decisions taken (revisit here)
- D1, D2 and D3 as recorded at the end of Phase 0.5.
- `WAYS` is per sequence (route + side). If chambers disagree, the lowest-numbered chamber's value is used and
  `CONTRADICTORY_WAYS` is raised.
- `INVALID_KEYWORD` is **critical** on chamber placemarks. The bad keyword is ignored, the chamber is kept.
- Duplicate chamber code: the first is kept and later ones are ignored (`DUPLICATE_CHAMBER_ID` critical).
- Whitespace around XML text is trimmed by the reader itself (not reported).
- A survey may be uploaded only once the run is set to Underground, so aerial runs never carry one.

### Tests
- `tests/unit/test_ug_phase1_survey.py` (47): P1-E01…E10, M01…M14, prose and caps.
- `tests/unit/test_ug_phase1_run.py` (17): engine end to end with a survey on the grid (existing chambers stay
  within about 1 cm of the surveyed position, links, strict mode, BOQ reuse, issues reaching validation), the
  survey round trip, and the upload route (gates, size cap before parsing, hostile files store nothing, filename
  sanitised, JSON route refused).
- Backend `pytest tests/unit` on `opsyn-ug-ci`: **1141 passed, 4 skipped, 1 xfailed (the T-junction test), 0
  failed**. Aerial references unchanged. `ruff check app` clean.
- Frontend: `src/__tests__/fttx-underground-switch.test.tsx` now 9 tests (survey card offered only for
  underground, counts shown, critical issue rendered as text, no injected element). `npx vitest run` → 553
  passed, 2 failed: the same pre-existing `shell.test.tsx` pair (see Phase 0.5). `tsc` clean.

### Not done / gaps carried forward
- **Survey geometry is straight lines.** Following corridors is Phase 2, and so is the road-side check
  (`ROAD_SIDE_MISMATCH`, P2-E08) and the chamber-to-road association (`AMBIGUOUS_ROAD_ASSOCIATION`, P2-E07).
- Proposed ducts aren't joined to surveyed chambers (Phase 5 expansion).
- Non-chamber survey points (homepasses, `NO_DIG`/`NO_CROSS` obstructions, `ENTRY`) are parsed and kept on the
  model, but nothing uses them yet: obstructions in Phase 2/5, entries in Phase 4.
- `SIZE` is recorded in the chamber remarks only. The chamber catalogue is Phase 3.
- **No audit row for survey uploads.** The FTTx designer router writes no audit rows for any upload today
  (pre-existing). SEC-AUDIT-01 is listed for the Phase 9 security pass.
- **Not run:** a Playwright journey (needs the dev stack on the main checkout), and DB integration tests for the
  upload route (no new table; endpoint logic covered with stubs).

### Next concrete steps — plan Phase 2 (road intelligence and corridors)
1. Road width per segment from OSM-style attributes on the uploaded road layer: `width`, `width:carriageway`,
   `est_width`, `lanes` × lane width, class default, manual override. Record `width_source` and `confidence`.
   Parse hostile values (P2-S01).
2. Corridors at ±(width/2 + setback) per side, with corridor IDs that never join across a road. Fix T-junction
   noding (P0-F05) or work around it.
3. Survey links follow corridors (replacing `straight_line`). Add `ROAD_SIDE_MISMATCH` and
   `AMBIGUOUS_ROAD_ASSOCIATION`.
4. Fixtures F06–F10. Keep aerial byte-identical: corridors are only built for underground runs.

---

## Phase 2 — Road intelligence and corridors (2026-11-27, Claude)

**State:** done. Step 1 (widths) is described just below. Steps 2–4 are in "Steps 2–4 done" at the end of this
section. The "Next concrete steps" list in between is kept as the plan that was followed.

### Step 1 done — road width per segment (plan §6.1)
- `engine/roads/width.py`: `road_width(attribute, lane_width_m, override_field)` → `RoadWidth(width_m, source,
  confidence, highway, issues)`. Precedence: **manual override** (`ug_width_override_field`, default
  `opsyn_width_m`), then `width`, `width:carriageway`, `est_width`, `lanes × ug_lane_width_m`, the `highway` class
  default, and finally the unknown default (residential, 6 m). Confidence is high, high, high, medium, medium, low,
  very_low.
- Class defaults are the plan's table (motorway 14 per carriageway, primary 12, secondary 10, tertiary 8,
  residential 6, service and living_street 4, track 3). Also: trunk 12, unclassified 6, `*_link` as its parent.
- Values read: "7.5", "7.5 m", "7,5", "24 ft", "20'". Anything else, or outside 1–100 m, is reported
  (`INVALID_WIDTH`/`INVALID_LANES`) and the next source is used. NaN, infinity and 1e308 can't reach geometry
  (P2-S01).
- New settings with bounds in `config_io` (SEC-INPUT-03): `ug_lane_width_m` 2–6 (default 3.5),
  `ug_road_edge_setback_m` 0–10 (default 1.0), `ug_width_override_field` 1–64 printable characters.
- Underground runs emit `ug_road_widths` (road geometry + `Road_ID`, `Highway`, `Width_m`, `Width_Source`,
  `Confidence`, `Issues`). Invalid values are logged as `WARNING [ROAD-WIDTH]` and reach Validation Results.
  Aerial runs never compute widths.
- **Decision:** the manual override is applied first. The plan lists it 6th, but an override exists to correct the
  other values.
- Tests: `tests/unit/test_ug_phase2_roads.py` (46). Backend `pytest tests/unit` → **1187 passed, 4 skipped,
  1 xfailed, 0 failed**. Aerial references unchanged.

### Next concrete steps (steps 2–4)
2. **Corridors** (plan §6.2, P2-E02…E06, E09):
   - For each road, offset its geometry by ±(`Width_m`/2 + `ug_road_edge_setback_m`) on each side, in the run's
     metric CRS. Shapely is available through `geometry_compat`: check `QgsGeometry` for buffer/offset support,
     or use shapely directly on the vertices.
   - Build the road-surface exclusion polygon (each road buffered by width/2) and verify that no corridor edge
     intersects it.
   - Curved roads must follow the curve. Divided carriageways (F09) get no median corridor.
   - At junctions, join corridors round the corner on the same side. Never across the road surface.
   - Roundabouts (F08): the outer ring per side, nothing through the island.
   - **P0-F05 first:** the web topology has no T-junction splitting (strict xfail
     `tests/unit/test_topology_t_junction.py`). Corridors need roads noded at T-junctions and crossings. Either
     restore splitting in `topology.py` (the xfail then XPASSes: remove its marker) or node a copy of the road
     layer for underground only, so aerial stays identical.
3. **Corridor IDs** (§6.4, P2-E03/E04): connected components of the corridor graph. A component never contains
   both sides of one road. Intersections create no connectivity (§6.3).
4. **Survey on corridors** (P2-E07, E08, E10): snap each surveyed chamber's association to the nearest corridor
   (coordinates unchanged), and raise `ROAD_SIDE_MISMATCH` when an `L`/`R` label disagrees with the geometric
   side. Use `fat_generation._road_side` for the side test. Raise `AMBIGUOUS_ROAD_ASSOCIATION` beyond a distance
   threshold (e.g. 20 m from any corridor). Survey links follow the corridor (`geometry_confidence="corridor"`).
   Lengths stay geodesic between the surveyed points along the corridor.
5. Build fixtures F06 (T-junction), F07 (crossroads), F08 (roundabout), F09 (divided) and F11 in
   `tests/unit/test_ug_phase2_corridors.py`, with hand-computed expected offsets and lengths.

### Steps 2–4 done — corridors, corridor IDs, survey on corridors
- `engine/roads/corridors.py`, `build_corridors(roads, setback_m, min_strip_m=5, min_area_m2=400)` (pure shapely,
  metres). The corridor lines are the boundary of the union of every road buffered by `width/2 + setback`. By
  construction they never enter a road surface (`network.surface`, the exclusion area), and a corner wraps on its
  own side. **No noding is needed**, so P0-F05 (no T-junction splitting) doesn't block corridors.
- Decisions (revisit here):
  - **Closing** by 5 m removes medians and slivers (F09 divided carriageway: outer sides only).
  - **Islands** are excluded: an enclosed area whose bordering roads join into one closed loop, circularity ≥ 0.9,
    under 5,000 m². That covers a roundabout whether it's one way or split into parts. A square block (0.785) keeps
    its corridor.
  - Enclosed areas under 400 m² are excluded.
  - **Dead ends cut the corridor** (disk of 1.05 × offset at any road end not within 0.5 m of another road). So the
    two sides of a road are never joined round its tip, including roads that just stop at the data edge. That's
    conservative.
  - Corridor pieces under 10 m are dropped.
  - Corridor IDs are numbered by centroid, so they're stable.
  - `road_ids` = roads the corridor runs along for more than 5 m.
- Hand-checked: straight road → 2 corridors at exactly ±4 m. T-junction → 3. Crossroads → 4. Roundabout → 4
  quadrants with the island excluded (also when split into 4 segments). Divided 14 m carriageways 20 m apart →
  outer sides only at ±18 m. Curved road follows the arc. Grid → 9 blocks + 1 outer. Block perimeter
  408 − 4 × (2 − π/2) × 2.5 m (corners rounded by the closing).
- Performance: STRtree for the dead-end and "beside" checks. A 900-block grid (62 long roads) takes about 1 s.
- `UndergroundStrategy` builds corridors after the widths and emits `ug_corridors` (`Corridor_ID`, `Kind`
  block/open, `Length_m`, `Road_IDs`). For each surveyed chamber:
  - nearest corridor, coordinates never changed
  - over 10 m from any corridor → `AMBIGUOUS_ROAD_ASSOCIATION` warning, and its links stay straight (F11)
  - L/R label checked against the geometric side, where left is left when walking the sequence from its first to
    its last chamber → `ROAD_SIDE_MISMATCH` warning, and the geometry wins
- Survey links:
  - Both ends on the same corridor → the link follows it (`geometry_confidence="corridor"`, length = path length in
    metres).
  - Ends on **different corridors without CROSS** → that link would cross a road (plan §7.1). An inferred
    (sequence) link is **not created** (`UNAUTHORISED_CROSSING`). An explicit `CONNECT` is kept but flagged
    (`CONNECT_CROSSES_ROAD`).
  - `CROSS` links stay straight and `crossing=True`.
- Changed test, deliberately: `test_ug_phase1_run.py`'s survey now sits inside one block (20 m spacing). Its old
  survey ran across an avenue, which Phase 2 now correctly treats as an unauthorised crossing.
- Tests: `tests/unit/test_ug_phase2_corridors.py` (13) and `tests/unit/test_ug_phase2_run.py` (5). Backend
  `pytest tests/unit` → **1205 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial references unchanged.

### Phase 2 gaps carried forward
- **The routing graph isn't used yet.** B2B cables, drops and proposed ducts still route on the road centreline
  graph. Phase 4 (drops/FAT clustering by corridor ID) and Phase 5 (ducts, crossings) consume the corridors.
- **P2-S02 geometry complexity caps** are not added: a very large road layer is bounded only by the run time limit
  (P0-S02).
- The setback isn't varied by road class, and building or obstruction footprints aren't subtracted from corridors
  yet (plan §6.2 "buildings and mapped obstructions"). The survey's `NO_DIG`/`WALL` points are parsed but unused.
- Grade-separated intersections (§6.3) aren't detected. Bridges and tunnels union like ground-level roads.

### Next — plan Phase 3 (existing civil infrastructure management)
1. Persist and track duct capacity against the network inventory: `net_ducts` (`subduct_count` = ways),
   `net_cable_ducts`, HANDHOLE/MANHOLE assets. Add blocked and reserved ways there (migration from `alembic heads`,
   0144 or later, with FORCE RLS following 0107).
2. Chamber catalogue (SMALL/MEDIUM/LARGE dimensions, usable space, 25 % reserve) and duct catalogue (diameter,
   ways, fill). Reuse the product catalogue module if it fits.
3. Shared chamber and shared duct capacity validation (P3-E05/E06). `FULL`, `DAMAGED` and `TRANSIT` flags (P3-E07).
4. Replace the SQLite occupancy ledger (C6).
5. Tenant sweep for new tables (P3-S01).

---

## Phase 3 — Existing civil infrastructure management (2026-11-28, Claude)

**State:** done. Testing is with session `opsyn-v1-1-main-41`: test request sent with this commit.

### What was built

| Piece | Where | Notes |
|---|---|---|
| Migration **0145** | `alembic/versions/0145_ug_civil_catalogue.py` | `ug_chamber_types` (kind, size_class, internal L/W/D mm, device_slots, duct_entries, reserve_pct 25, product_id) and `ug_duct_types` (material, internal/external diameter, ways, permissible_fill_pct 40, product_id). Typed columns with **CHECK limits** (P3-S03). Unique `(tenant_id, code)`. `product_id` composite FK to `products(tenant_id, id)`, so it can't cross tenants. **RLS enabled + FORCED with the 0107 policy**. Round-trip 0144→0145→0144→0145 checked |
| Engine catalogue and rules | `engine/civil/catalogue.py` | `CivilCatalogue` (tenant rows, or planning defaults DEF-HH-S/M/L, DEF-MH-M/L, DEF-HDPE-*; `source` tenant/default). `chamber_for(kind, SIZE)`: no `SIZE` or `SIZE=UNKNOWN` resolves to nothing, never assumed. `hostable = floor(slots × (1 − reserve))`. `duct_capacity`: available = total − occupied − blocked, reserved = ⌈25 %⌉, usable_new = max(0, available − reserved), impossible counts → None. `duct_fill`: Σd²/D² ≤ permissible; an unknown diameter is preliminary (`allowed=None`), never a pass |
| Engine use | `engine/strategies/underground.py`, `engine/pipeline.py` | `run_fttx_design(..., underground_catalogue=)` and a new `strategy.record_devices(fdts, fats, closures)` hook. Aerial has neither, so it's unchanged. Surveyed chambers get their type and hostable count. Proposed chambers get the MEDIUM of their kind. Issues: `CHAMBER_SIZE_UNVERIFIED`, `CAPACITY_ASSUMED` (aggregated), `DAMAGED_INFRASTRUCTURE`, `CHAMBER_CANNOT_HOST` (FULL/TRANSIT hosting), `CHAMBER_CAPACITY_UNKNOWN`, `CHAMBER_CAPACITY_EXCEEDED` (critical for an existing chamber, warning for a proposed one). Chamber layers gain `Chamber_Type`, `Size_Class`, `Hostable`, `Hosted`, `Catalogue_Source`. The duct layer gains `Reserved` and `Usable_New` |
| Worker | `tasks/fttx_design_run.py` `load_underground_catalogue(db, tenant_id)` | Underground runs only. The worker connects as the system role (bypasses RLS), so the **explicit `tenant_id` filter is the isolation** (SEC-TENANT-02). Active rows only |
| API | `fttx_designer/civil_catalogue.py`, routes in `router.py` | `GET /fttx-designer/catalogue` (`fttx_designer.view`). `POST`/`PATCH`/`DELETE /fttx-designer/catalogue/{chambers,ducts}[/{id}]` (`catalogue.manage`). `extra="forbid"` bodies (P3-S05) with the DB limits. Physical fields (`ways`, `kind`, `size_class`, diameters) aren't patchable. A linked product must be the caller tenant's (400; P3-S02). Duplicate code → 409, inside a savepoint. DELETE deactivates. Every write audited in `infrastructure_audit_log` (`ug_chamber_type`/`ug_duct_type`; P3-S04) |

### Decisions (revisit here)
- **New typed tables instead of `products.specifications` (jsonb).** CHECK constraints can enforce the limits, and
  the shared product API stays untouched. Products still carry the price, through `product_id`.
- Catalogue writes reuse `catalogue.manage` (no new permission). Reads use `fttx_designer.view`.
- One device = one slot until device dimensions exist (Phase 7 optical catalogue). The 25 % reserve is applied on
  top. A real physical-layout check is still future work.
- **`net_ducts` gets no blocked or reserved columns yet.** Nothing writes engine ducts into the inventory until a
  design is applied (INT-06), so those columns arrive with that writer. The engine carries the counts on its duct
  layer meanwhile.
- **C6 (SQLite ledger):** resolved by policy. Web runs can't name a file (S1) and no server path is configured, so
  the ledger never opens. Occupancy comes from the survey (and later `net_cable_ducts`). The ledger code stays for
  the desktop port only.
- Proposed chambers use the MEDIUM type of their kind. Sizing them by need is Phase 5.

### Tests (2026-11-28, on `opsyn-ug-ci`)
- `tests/unit/test_ug_phase3_civil.py` (29): P3-E01, E03, E04, E05, E06 and E07 plus the body-validation tests.
- `tests/integration/test_ug_phase3_catalogue_db.py` (DB): P3-E08 persistence and deactivation, audit, duplicate
  409, cross-tenant product refused by the API **and** the FK, CHECK refusals, worker loader isolation and
  active-only. Run with `test_tenant_sweep_db.py` and `tests/test_migrations.py`: **37 passed**.
- Updated on purpose: `test_ug_phase1_run.py` and `test_ug_phase2_run.py` fixtures now give chambers
  `SIZE=MEDIUM` (and `WAYS=4` in Phase 2), so each test still asserts only its own issue. Without them the new
  Phase 3 verification warnings appear, correctly.
- Backend `pytest tests/unit` → **1236 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial references unchanged.
  `ruff` clean.

### Gaps carried forward
- **Duct fill isn't applied to real cables yet.** B2B and closure cables don't run in ducts until Phase 5, and
  there's no cable diameter catalogue until Phase 7. The rule is built and tested.
- **Device hosting is counted by snapped position (≤0.5 m).** FATs offset to a frontage may not count, so Phase 4
  should make hosting explicit.
- No catalogue UI yet (Phase 9). No reserved or blocked ways in `net_ducts` yet (INT-06).
- INT-06 (design auto-design path for underground) still pending.

### Next — plan Phase 4 (customer allocation and splitter integration)
1. Corridor-based customer clustering: homepasses → corridor (frontage-aware, `fat_generation._road_side`) before
   FAT generation. This is the `service_unit_for` hook (integration analysis §2 row 3). Aerial keeps the road key.
2. No-road-crossing drops: route drops inside the corridor, and add a `validate_drops` hook counting crossings
   (must be 0).
3. Controlled under-utilisation per isolated corridor, with a reason.
4. Single/dual PON, cascading and wings preserved.
5. The aerial references must stay identical. This phase touches shared `homepass_assignment.py` and
   `fat_generation.py`, the highest regression risk.

### Between phases (2026-11-28)
- `5056514`: the testing session's L2 journey and security suite (`tests/integration/test_ug_journey_db.py`), 16
  tests over HTTP on PostGIS. Cherry-picked; 16/16 pass on top of Phase 3.
- `be9cb52`: **U48 fixed.** `upload_layer` checks run ownership and status before reprojecting the body.
- Testing session verdicts: Phase 2 (`219ac55`) **PASS** (1250 passed, 0 failed on its stack). Phase 3
  (`eef1e8b`) is being tested.

---

## Phase 4 — Customer allocation and splitter integration (2026-11-28, Claude)

**State:** done for the core of plan §8 and §9.2. Testing is with session `opsyn-v1-1-main-41`; the test
request was sent with this commit. No migration.

### Measured on the dense grid (underground, before → after)
| | Phase 3 | Phase 4 |
|---|---|---|
| Drops crossing a road (drop line over the road polygons) | ~70 of 120 | **0 of 120** |
| FATs serving both sides of a street | 14 of 16 | 0 |
| FATs / FDTs | 16 / 2 | 18 / 3 (single PON: 7, 7, 4 FATs) |
| Longest drop | 107 m straight | 95 m along the corridor |
| Customers served / unserved | 120 / not counted | 120 / 0 (counted) |
| B2B hops over limit (documented exceptions) | 0 | **1** (FDT-01 wing B, 445.8 m vs 250 m) |

### What was built
| Piece | Where | Notes |
|---|---|---|
| Service unit hook | `fat_generation.generate_fats(..., unit_of=None)` and `_rebalance_fats_for_capacity(..., unit_of=None)` | `unit_of(homepass)` names the corridor a customer's drop reaches without crossing a road. With it, a road's homepasses are grouped per unit before the gap split, tail-borrow only merges clusters of the same unit, and rebalancing pools only same-unit FATs. **`None` (aerial) and any constant unit reproduce today's design exactly** (INT-07 test). |
| Controlled under-utilisation (§8.3) | same rebalancer; `FAT.underutilised_reason` (`domain.py`); the two FAT-MIN gates in `validation.py` | With `unit_of`, a FAT still below 7 afterwards keeps its customers with a reason, instead of the single global final-FAT exception. The reason names the corridor, its customer total and why: either the total can't be split into FATs of 7–8, or pooling was blocked by drop reach. The gates accept a FAT with a reason. Aerial never sets it. |
| Corridors before FAT generation | `UndergroundStrategy.service_unit_for` (pipeline calls it before `generate_fats`, `hasattr` pattern) | Builds widths and corridors once (`load_structures` reuses them). Unit = nearest corridor (shapely STRtree), cached per position. A corner building takes its nearer frontage (P4-E05). |
| Device hosting (§9.2) | `UndergroundStrategy.host_devices`, called right after `snap_to_structures` | Each FDT and FAT moves off the centreline onto a corridor: a FAT onto its customers' corridor (vote by customer count), at the position that minimises its longest drop along the corridor (`_minimax_position`); an FDT onto the nearest corridor. Then a chamber is picked in plan order: an existing surveyed chamber on that corridor within `HOST_REUSE_M` = 15 m with room (type known; not FULL/TRANSIT/DAMAGED; hosted < hostable), else one this run already proposed there, else a new proposed one. **Strict mode with a survey proposes none: `DEVICE_UNHOSTED`.** The endpoint reconciliation, the post-snap wing settle and routing all run after it, on the hosted positions. `augment_structures` no longer adds chambers at FDT centreline sites. |
| Explicit hosting | `record_devices` | Counts from the hosting list (device → chamber code). Closures still use the ≤0.5 m position match. |
| Drops along the corridor + checks | `UndergroundStrategy.route_drops`, called after `route_fat_to_homepasses` | A drop whose FAT and customer share a corridor is re-drawn along it (`path_along`) and straight in. Then it is measured: over the road surface for more than 0.5 m → **critical `DROP_ROAD_CROSSING`**; routed length > 151 m → **critical `DROP_TOO_LONG`**. A homepass point that itself lies inside the road polygon gets `HOMEPASS_ON_ROAD_SURFACE` (warning, data quality), and its last leg in isn't counted. Accounting (P4-E08): served + unserved = total, with `CUSTOMERS_UNSERVED` listing any gap. |
| Output layers | `ug_device_hosting` (Device, Device_Type, Chamber, Chamber_Status, Reused, Corridor_ID, Customers, Spare_Ports, Underutilised_Reason) and `ug_drop_checks` (FAT, Customer, Length, FAT_Corridor, Customer_Corridor, Crosses_Road, Crossed_m) | Allocation issues join `ug_survey_issues` with a location, with or without a survey. `ALLOCATION_ISSUE_CODES` lists them. |

### Decisions (revisit here)
- **Service unit = nearest corridor.** A block corridor wraps every road round its block, so a FAT may serve
  a block's corner from two streets without crossing either. Plan §8.2's "side of road" is the special case.
- **Under-utilisation applies to every FAT left below minimum** once units are on, not only isolated
  corridors. On the grid, every 12-customer block corridor gets 6 + 6, since 12 can't be split into 7–8s.
  The reason text says which case applies. If an approver wants 8 + 4 instead, change it in
  `_balanced_partition_sizes`; that's shared, so it would need its own aerial-safe hook.
- Drops are drawn along the corridor for underground only. The straight-line check in
  `route_fat_to_homepasses` still runs first, unchanged, so it can't get looser.
- `HOMEPASS_ON_ROAD_SURFACE` is a warning, not a crossing: the input data is wrong, not the design.
- A FAT's position minimises its longest drop and ignores B2B. Hop limits are left to the post-snap settle and
  the existing gates.

### Tests (2026-11-28, on `opsyn-ug-ci`)
- New `tests/unit/test_ug_phase4_allocation.py` (15):
  - INT-07: a constant unit equals the aerial stored design; aerial runs have no `ug_*` layers
  - P4-E01: 0 crossings, every FAT on one corridor, and the drops re-measured against road polygons rebuilt
    independently from `ug_road_widths`
  - P4-E02: FAT 7–8 or a reason; drops ≤ 151 m routed
  - P4-E03 / E04: lone-street fixture with 8 + 3 customers gives FATs [3, 8]; the 3 has 5 spare ports, a
    reason, and no crossing
  - P4-E06: dual PON designs without crossings, with no more FDTs than single PON
  - P4-E08: all customers accounted for
  - hosting: every device in a chamber on its corridor; `Hosted` = hosting rows; a surveyed LARGE chamber at
    a FAT's spot is reused; strict mode adds no chambers and reports `DEVICE_UNHOSTED`
  - `_minimax_position`: line, ring, no customers
- Updated on purpose:
  - `test_ug_phase05_switch.py`: the grid now has 18 FATs and 3 FDTs (it said "same as aerial today"), and
    the chamber count includes hosting chambers.
  - `test_ug_phase1_run.py`: the proposed-chamber count includes hosting chambers; a closure may share one.
  - The `codes()` helpers in `test_ug_phase1_run.py`, `test_ug_phase2_run.py` and `test_ug_phase3_civil.py`
    leave out `ALLOCATION_ISSUE_CODES`, so each file still asserts only its own findings.
- Backend `pytest tests/unit` → **1251 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden references
  unchanged. `ruff` clean on the changed files.
- `tests/integration/test_ug_journey_db.py`, `test_ug_phase3_journey_db.py`, `test_ug_phase3_catalogue_db.py`
  and `test_tenant_sweep_db.py` → **38 passed** (after `alembic upgrade head` and
  `python -m scripts.prepare_network_gis_test_db`, since the test DB is tmpfs).

### Gaps carried forward
- **B2B hop over limit on the grid (1 cable, documented exception).** 18 FATs need 3 single-PON FDTs, and the
  FDT/wing partition (shared code) leaves FDT-01 with 4 scattered FATs. It is reported and needs sign-off,
  as for aerial. The fix is FDT partitioning aware of corridor units (Phase 5 network design, or a hook in
  `_rebalance_fdts_for_capacity`).
- Repair passes after hosting (`repair_routed_violations`) could move a FAT's membership. Positions aren't
  moved there today, and the drop check runs on final positions anyway.
- Drops follow the corridor line, not real ducts: duct fill on drops and drop ducts in the BOQ are Phase 5.
- Coverage-trimmed homepasses aren't in P4-E08 accounting (they're out of scope by configuration).
- P4-S01–S03 (results-route isolation, homepass field injection, caps on underground) aren't re-tested
  here. S01 and S03 are in the journey suite; S02 is the existing `homepass_field_problem`.
- Phase 3 gaps still open: duct fill on real cables, catalogue UI, INT-06.

### Next — plan Phase 5 (underground network design)
Corridor routing graph for B2B and closure cables (ducts follow corridors, crossings only where planned),
duct fill applied to real cables, drop ducts, and corridor-aware FDT partitioning for the hop gap above.

---

## Phase 5 — Intelligent civil infrastructure expansion (DONE: slices 1, 2a, 2b and 3, 2026-11-28, Claude)

**State:** slice 1 (pulling limits, duct sizing, config bounds) is committed. Testing is with session
`opsyn-v1-1-main-41`; the test request was sent with this commit. No migration.

### Slice 1: what was built
| Piece | Where | Notes |
|---|---|---|
| Pulling planner | `engine/civil/pulling.py`: `plan_sections`, `bends`, `split_path`, `point_at`, `PullingLimits` | Pure functions on (x, y). Bends: deflections within `BEND_WINDOW_M` = 10 m add up to one bend, so a rounded corner is one 90 deg bend. Walking a path, a bend that would take a section over `max_cumulative_bend_deg` gets a chamber at the bend (`EXCESSIVE_CUMULATIVE_BEND`). Then every section over `max_section_m` gets the fewest evenly spaced chambers (`SECTION_TOO_LONG`). |
| Duct sizing | `size_duct(cables, ducts, reserve_pct)` | The fewest ways whose usable ways (total minus ⌈reserve⌉) carry the cables; None means no catalogue duct does. New planning defaults `DEF-HDPE-2W/6W/8W/12W` (plan §10.2). **Not yet applied in runs:** cables aren't assigned to ducts until slice 2. |
| In the run | `UndergroundStrategy._apply_pulling_limits` (from `create_extra_output_layers`) | Each proposed duct route is split at the planned points, with new proposed chambers (`Remarks` = "pulling chamber", counted in the BOQ). Surveyed ducts are never changed; they get `EXISTING_SECTION_TOO_LONG` / `EXISTING_EXCESSIVE_CUMULATIVE_BEND` for verification. |
| Settings | `config.py` `ug_max_section_m` 150, `ug_significant_bend_deg` 45, `ug_max_cumulative_bend_deg` 180; bounds in `config_io.py` | Floats: `ug_spacing_m` 10–500, `ug_max_section_m` 20–1000, `ug_significant_bend_deg` 10–90, `ug_max_cumulative_bend_deg` 90–720. Whole numbers (a new `_BOUNDED_INTEGERS`): `ug_spare_capacity_pct` 0–90, `ug_duct_ways` 1–48. NaN, inf, bool and strings are refused (P5-S02). |
| Issue codes | `DESIGN_ISSUE_CODES` = the allocation codes plus the pulling ones | The earlier-phase tests filter by it. |

### Decisions (revisit here)
- Splitting is evenly spaced, not at the preferred 80 m spacing: it gives the fewest chambers within the limit.
- `ug_significant_bend_deg` is stored and bounded, but only cumulative bend creates chambers so far. A chamber
  at every significant bend is the greenfield rule (P5-E03), and that comes with slice 2's corridor network.
- The existing `ug_spacing_m` was not bounded before: it is now (10–500 m).

### Tests (on `opsyn-ug-ci`)
- New `tests/unit/test_ug_phase5_pulling.py` (33):
  - P5-E04: 400 m → 3 sections of 133.3 m
  - P5-E05: 50 + 60 + 80 deg → a chamber at the 80 deg bend
  - one rounded corner counts as one bend
  - P5-E06: 5 cables need the 8-way, 3 cables the 4-way, 20 fit none; blocked ways are never spare
  - P5-S02: 18 bad values refused, good ones kept with the right types
  - in a run with a 60 m maximum: every proposed section ≤ 60 m and ≤ 180 deg; pulling chambers are
    proposed, joined to their sections and counted in the BOQ
- Updated: the chamber-count bounds in `test_ug_phase05_switch.py` and `test_ug_phase1_run.py` include
  pulling chambers.
- `pytest tests/unit` → **1284 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. Journey,
  catalogue and tenant-sweep DB suites → **38 passed**. `ruff` clean on `app/modules/fttx_designer` and the
  changed tests.

### Next: slices 2 and 3
- **Slice 2: corridor duct network and modes (P5-E01/E02/E03/E10/E11).**
  - Build proposed ducts along corridors instead of today's chaining of consecutive chambers along road
    centrelines (`route_duct_segments`).
  - Link them into the surveyed network.
  - Assign B2B and closure cables to ducts, then apply `size_duct` and `duct_fill`.
  - Add an existing / expansion / greenfield mode setting (`ug_routing_mode` today is strict / assisted:
    map strict → existing and assisted → expansion, then add greenfield).
  - In existing mode, report customers without infrastructure as `NO_EXISTING_INFRASTRUCTURE` (unserved,
    with a reason) and capacity as `CAPACITY_CONSTRAINT`.
  - Corridor-aware FDT partitioning for the Phase 4 hop gap.
- **Slice 3: crossings and installation (P5-E07/E08/E09, P5-S01, P5-S03).**
  - Crossing selection per cable type (§11.1).
  - `NO_CROSS` and road-class restrictions.
  - New crossings always proposed.
  - Direct burial only when configured.
  - Expansion candidate pruning with a cap, and the CONFIRMED-on-proposed check.

### After slice 1 (2026-11-28): testing verdicts, cherry-picks, U50
- Testing session verdicts: **Phase 4 (`bb41b9c`) PASS** and **Phase 5 slice 1 (`8b3f8a8`) PASS**. Its counts
  matched mine (1251 and 1284 unit tests).
- Cherry-picked from `test/underground`:
  - `59db398` (U51, not underground): 0087 freezes its 7 port types. It had imported the live list, so 0136's
    downgrade on a fresh DB no longer restored the 0109 schema. **This also needs to reach main.**
  - `4646af6`: new `tests/integration/test_ug_phase4_journey_db.py`, the Phase 4 layers, hosting and drops
    over HTTP.
  - `3427fbf`: config bounds compare the raw value. `float()` of a huge JSON integer raised `OverflowError`,
    which gave a 500. Adds `tests/integration/test_ug_phase5_config_journey_db.py` (43 cases).
- **U50 fixed here.** `design/auto_design.importable_runs` offers aerial runs only, and `import_run` refuses
  any other deployment with 409. Designs are aerial-only: `apply_output` knows no chambers or ducts, and
  findings come from `validation_results` only. Underground import into designs is INT-06 / future work.
  The U50 test no longer has its xfail mark; `unfixed-issues.md` is updated.
- Tests on `opsyn-ug-ci`:
  - unit: 1284 passed
  - UG DB suites + tenant sweep + migration rehearsal: **91 passed**
  - aerial design import (`test_auto_design_db.py`, `test_design_methods_runs_db.py`,
    `test_validation_paths_db.py`): **21 passed**
- Accepted risk: a run stored before the bounds with an out-of-range value (e.g. `ug_spacing_m` < 10) now
  gets a 400 at execute or rerun. The UI default is 80, so this is unlikely.
- UX gaps for Phase 9:
  - The wizard's number inputs have no min, max or step.
  - A cleared field sends 0, which the server refuses, instead of falling back to the default.
  - The pulling settings aren't in the UI yet.

### Slice 2a: corridor duct network (2026-11-28, Claude)

**State:** committed. Test request sent to `opsyn-v1-1-main-41`. No migration.

| Piece | Where | Notes |
|---|---|---|
| Corridor graph | `engine/roads/corridor_graph.py`: `CorridorGraph`, `Route`, `crossing_reach` | Nodes are corridor vertices plus anchors (chamber points, projected onto their corridor). `corridor` edges follow a corridor between consecutive nodes. A `crossing` edge is a straight link from a node to the nearest point of another corridor within `reach`, when the link: is at least half over the road surface; doesn't touch a third corridor; and doesn't touch a NO_CROSS line. Reach = widest road + 2 × setback + 2 m. Dijkstra (`heapq`). A crossing costs +`CROSSING_PENALTY_M` = 60 m until a route uses it; after that it's free, so later cables share it (§11.2). |
| Closures on corridors | `UndergroundStrategy.record_cables` (new pipeline hook, before `record_devices`) | Closures are hosted like FDTs: nearest corridor, then a chamber in §9.2 order. `closure.snapped_geometry` moves there, so the closure layer shows the chamber. `augment_structures` now adds nothing when corridors exist. |
| No chambers in the road | `load_structures` | With corridors, `place_ug_structures` (centreline spacing and bend chambers) isn't used. Proposed chambers are now hosting, junction and pulling chambers only, all on corridors. |
| Duct network | `UndergroundStrategy._duct_network`, `_sections`, `_chamber_for` | Each B2B and closure cable is routed on the graph between its two ends' chambers. Corridor pieces carrying the same cable set join into one duct section. A section ends: at a chamber; where the cable set changes; at a junction of 3+ used edges; and on both sides of a crossing (a crossing is its own section, `Crossing` = true). A section end that isn't a hosting chamber gets a proposed **junction chamber**. Sections are sized with `size_duct(cables, catalogue.ducts, reserve)`, so `Occupied` = cable count. With no duct big enough, the largest is used and `CAPACITY_CONSTRAINT` is reported. A cable with no path gives `NO_DUCT_PATH`. Strict mode with a survey builds none. Then the slice 1 pulling limits split long or bendy sections. Replaces `route_duct_segments` whenever corridors exist; it stays for runs without a road width layer. |
| Duct layer and BOQ | `UG_DUCT_FIELDS` + `Cables`; `DuctRoute.cables`; `_build_underground_boq` | New BOQ rows: `Proposed Road Crossings: n no.` and `Duct {ways}-way: m`. |

**Dense grid:**
- **Ducts:** 49 sections, 1,629 m in all, with 18 proposed crossings.
- **Sizing:** 2-way where a section carries 1 cable, 4-way where it carries 2–3.
- **Chambers:** 49 proposed: 22 hosting (18 FAT + 3 FDT + 1 closure, the closure sharing FDT-02's chamber), 27 junction, 1 pulling.
- **Cables:** every routed cable is in ducts. The closure → FDT-02 cable shares one chamber and so needs no duct.

**Decisions (revisit here):**
- **Cable geometry isn't redrawn yet.** B2B and closure cables keep their road-centreline geometry and lengths, so the
  hop-limit gates are unchanged. The duct network is derived from them. Redrawing cables along their duct route
  (shorter here: e.g. 445.8 m becomes 421.9 m) would change B2B validation, and is for slice 2b, together with
  corridor-aware FDT partitioning.
- 18 crossings for 21 cables is high. Wing chains alternate street sides, because the shared wing assignment
  doesn't know corridors. That's the same root cause as the Phase 4 hop gap.
- Each crossing has a chamber on both sides (junction chambers). That is normal practice for a crossing duct.
- `crossing_penalty_m` = 60 m is a planning constant, not a setting yet; it goes to config in slice 3, with road
  classes.

**Tests:**
- New `tests/unit/test_ug_phase5_network.py` (14):
  - graph: a route on one side stays off the road; across, it uses one perpendicular crossing; crossings are
    shared; NO_CROSS is honoured; the reach rule
  - run: every network cable is in ducts; non-crossing ducts are never over the road; crossings carry B2B and
    closure cables only and are proposed (P5-E07); each section has the smallest duct that fits (P5-E06)
  - run: ducts end at chambers; BOQ crossings and per-way metres; no chamber in the road; strict mode adds
    nothing; no duct cuts through a block
- Updated on purpose:
  - `test_ug_phase05_switch.py` and `test_ug_phase1_run.py`: proposed chambers are hosting, junction or
    pulling only; Phase 1 also checks that none sits on a surveyed chamber.
  - `test_ug_phase4_allocation.py`: the hosting types include CLOSURE.
  - `tests/integration/test_ug_phase4_journey_db.py` (the testing session's): closures are checked like FDTs
    and FATs.
- `pytest tests/unit` → **1298 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. UG DB suites +
  tenant sweep → **83 passed**. `ruff` clean.

**Next (slice 2b):**
- Reuse surveyed ducts in expansion mode: map the graph's edges onto surveyed links; prefer them at zero
  build cost, within their usable ways.
- Modes: existing / expansion / greenfield, with `NO_EXISTING_INFRASTRUCTURE` and `CAPACITY_CONSTRAINT`
  reporting (P5-E01/E02/E10/E11).
- Redraw cables along their ducts.
- Corridor-aware wings and FDTs, to cut crossings and the hop gap.

### Slice 2b: design modes, survey duct reuse, cables along ducts (2026-11-28, Claude)

**State:** committed. Test request sent to `opsyn-v1-1-main-41`. No migration.

| Piece | Where | Notes |
|---|---|---|
| Design mode | `FTTXConfig.ug_design_mode` ("" / existing / expansion / greenfield), validated in `config_io`; `UndergroundStrategy._design_mode()` | "" keeps old configs working: strict + a survey = existing, anything else = expansion. Every former "strict with a survey" check now asks `_design_mode() == "existing"`. |
| Greenfield | `_load_survey` | The survey isn't used; `SURVEY_IGNORED_GREENFIELD` says so. Everything is proposed. |
| Surveyed ducts in the graph | `CorridorGraph.add_existing`, `Edge.capacity` / `.ref`, `route(existing_only=)` | Each surveyed link becomes an `existing` edge between its chambers' graph nodes. Its capacity is the `usable_new` ways (after blocked, occupied and the reserve). It costs 0.2 × its length while it has a free way; each cable using it takes one. A surveyed CROSS link is reused the same way. `existing_only` routes on surveyed edges alone. |
| Reuse in the network | `_duct_network` | Cables on a surveyed edge are recorded on that survey duct (`Cables`, `Design_Cables`); **its surveyed `Occupied` stays as surveyed**. Only new edges become proposed sections. |
| Existing mode (P5-E01) | `_duct_network` → `_existing_mode_service` | Routes on surveyed ducts only and proposes nothing. A cable with no surveyed path gives `NO_EXISTING_DUCT_PATH`. A FAT without a chamber, or fed through such a cable (propagated down the chain), is cut off: its customers are unserved with **`NO_EXISTING_INFRASTRUCTURE`**, and `_allocation` is adjusted (served − n, unserved + n). |
| Cables redrawn | `_redraw` | Every routed B2B and closure cable is drawn and measured along its duct path, plus the short legs to a chamber off its corridor. A B2B cable that comes out over 250 m this way, and wasn't already a documented exception, gives critical `DUCT_ROUTE_OVER_LIMIT`. |
| Fixes | `corridor_graph._build` | A corridor's first node was added once per piece, giving duplicate crossing candidates. |

**Decisions (revisit here):**
- Existing mode still generates FATs and FDTs. Only the civil infrastructure is limited to the survey, so the
  report shows what the survey can serve. Some FATs are then unhosted and listed.
- The design's cables don't change a surveyed duct's Occupied/Available. They appear in `Cables` /
  `Design_Cables`, and must fit within `Usable_New`.
- Redrawing happens after the hop-limit gates. The optical budget (computed earlier) still uses road lengths, a
  small mismatch that Phase 7 (optical) should close by using duct lengths.
- The FDT/wing partition is still corridor-unaware (the Phase 4 gap). Corridor-aware wings stay open: they're
  shared code and need an INT-07-style hook.

**Tests:**
- New `tests/unit/test_ug_phase5_modes.py` (19), on an F13-like street (survey along the north side; 12 north
  and 8 south customers):
  - P5-E01 existing: nothing proposed; the south FATs are unhosted; one `NO_EXISTING_INFRASTRUCTURE`.
  - P5-E02 expansion: surveyed chambers host; surveyed ducts carry cables within `Usable_New`; no new duct
    beside a surveyed one; ≤ 2 crossings.
  - P5-E03 greenfield: all proposed, survey ignored.
  - P5-E11: in all 3 modes no drop crosses, no fabricated existing record, nothing proposed is confirmed.
  - graph: a surveyed duct is preferred and runs out of ways; existing-only routing.
  - config values.
- `test_ug_phase5_network.py` +1: B2B cables are drawn along their ducts (length = geometry; over the road only
  at crossings).
- `pytest tests/unit` → **1318 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. UG DB suites +
  tenant sweep → **83 passed** (before the `Design_Cables` field was added; that change adds a field only).
  `ruff` clean.

**Phase 5 still open (slice 3):**
- Crossing policy per road class, and `NO_CROSS` from the survey/config into `CorridorGraph(no_cross=)` (the
  graph takes it; nothing supplies it yet).
- Motorway refusal, and a configurable crossing penalty.
- Crossing methods (HDD / open cut / reuse; always proposed).
- Direct burial only when configured (P5-E09).
- `CAPACITY_CONSTRAINT` in existing mode for full surveyed ducts (P5-E10). It is effectively
  `NO_EXISTING_DUCT_PATH` today; give it its own code.
- P5-S01 (complexity caps on graph size) and P5-S03 (CONFIRMED on a generated ID).
- Greenfield chambers at significant bends.

### After slice 2b (2026-11-28): testing verdicts, cherry-picks, U52–U54
- Testing session verdicts: **slice 2a (`cf4f376`) and slice 2b (`1d1ce61`) PASS**, with no product fixes. Cherry-
  picked its HTTP journeys:
  - `fc53706`: `test_ug_phase5_network_journey_db.py`
  - `d89e40a`: `test_ug_phase5_modes_journey_db.py`
  - `103597f`: register rows U52–U54
- **U52 fixed:** an existing-mode BOQ bought 1 marker tape with 0 m of new duct.
- **U53 fixed:** the optical trace now runs after the strategy layers (`pipeline.py`), so underground traces the
  cables as redrawn along their ducts. Aerial is unchanged (its strategy doesn't touch cables; golden identical).
- **U54, the duct network's part fixed** (`corridor_graph.py`):
  - The graph is now built in two passes: stops, then crossings whose far ends become stops, then each
    corridor cut once. No `_split_at`.
  - A crossing qualifies by its midpoint on the prepared road surface.
  - Crossing sources: every chamber, and other corridor points every `CROSSING_SAMPLE_M` = 5 m.
  - 10 × 10 grid: duct network 16.7 s → **2.4 s** (6 × 6: 0.5 s). The whole 10 × 10 run (dual PON) is 128 s,
    nearly all in the shared wing-chain repair; that part stays open (corridor-aware wings, P5-S01 caps).
  - With sampled sources, a route could run a few metres of new duct beside a surveyed one to reach a crossing.
    Corridor edges beside a surveyed duct now cost 3× (`BESIDE_EXISTING_FACTOR`) **while that duct has free
    ways**, and their plain length once it's full.
- Open question from the testing session, recorded for Phase 8/9: underground BOQ items arrive as `level_type`
  UNDERGROUND with the item in `street_name` (the Phase 3 shared-BOQ schema decision). The BOQ display should
  show them as items, not street names.
- Tests on `opsyn-ug-ci`:
  - unit: **1319 passed** (+1: U53)
  - UG DB journeys (all 7) + tenant sweep + aerial design import: **116 passed** (U52's test passes without its
    xfail)
  - `ruff` clean

### Slice 3: crossings and installation; Phase 5 closed (2026-11-28, Claude)

**State:** committed. **Phase 5 is done**, with the gaps below carried forward. Test request sent to
`opsyn-v1-1-main-41`. No migration.

| Piece | Where | Notes |
|---|---|---|
| Road class on crossings (§11.3) | `corridor_graph`: `REFUSED_CROSSING_CLASSES` = motorway (and `_link`), `CROSSING_CLASS_FACTOR` (trunk 3×, primary 2×, secondary 1.5×), `CorridorGraph(roads=, refused_classes=)`, `Edge.factor` / `.road_classes` | Each crossing knows the classes of the centrelines it crosses. A refused class is never crossed by a new duct. The others multiply the new-crossing penalty; once built, a crossing is shared at its plain length. `ug_allow_motorway_crossing` (bool, default False) clears the refusal. |
| NO_CROSS (§11.2) | `_duct_network` passes a 10 m disc (`NO_CROSS_RADIUS_M`) round every surveyed chamber flagged `NO_CROSS` as `no_cross` | No crossing starts, ends or passes within 10 m of it. |
| Crossing method (§11.4) | `ug_crossing_method` "hdd" (default) / "open_cut" | Crossing sections take it as their installation method. They stay `proposed`, never approved. |
| Installation method (§12.3, P5-E09) | `config_io` now validates `ug_installation_method` ∈ duct / blown / direct_buried | The past defaults were `direct_buried` and `duct`, so stored configs keep working. The engine never picks a method itself: proposed non-crossing ducts take the configured one. |
| CAPACITY_CONSTRAINT in existing mode (P5-E10) | `_duct_network`; `route(ignore_capacity=)` | If a cable has no existing-only path, the router retries with full surveyed ducts allowed. A path then means `CAPACITY_CONSTRAINT`, otherwise `NO_EXISTING_DUCT_PATH`. Either way the FATs downstream are unserved. |
| Size cap (P5-S01) | `corridor_graph.MAX_GRAPH_NODES` = 250,000, checked before and after the crossing scan | Over the cap: `ValidationError [UG_NETWORK_TOO_LARGE]`, a clean run failure. |
| Offset survey (testing session's note) | `add_existing` | The "beside a surveyed duct" zone now also covers the corridor stretch between the two chambers' projections. A survey a few metres off its corridor still prevents a parallel new duct. |

**Decisions (revisit here):**
- Only motorways are refused by default. Trunk and primary roads are crossed, at a higher cost. Plan §11.3 says
  "configurable": a per-class refusal list could become a setting if engineers want one.
- P5-S03 needed no code. Survey names must match `HH|MH-Rnn-L|R-nnn`, so a placemark named like a generated
  chamber (`HH-0008 CONFIRMED`) is `INVALID_NAMING` and never becomes a chamber; the generated chamber stays
  proposed.

**Tests:**
- New `tests/unit/test_ug_phase5_crossings.py` (20):
  - P5-E08: motorway refused; allowed by config; class factors and penalty; NO_CROSS chambers keep crossings
    ≥ 10 m away, with the south side still served
  - P5-E09: default duct + hdd; direct_buried + open_cut only when configured
  - P5-E10: a WAYS=1 survey in existing mode gives `CAPACITY_CONSTRAINT` + `NO_EXISTING_INFRASTRUCTURE`
  - P5-S01: the cap fails cleanly
  - P5-S03: a generated ID with CONFIRMED stays proposed; `INVALID_NAMING`
  - an offset survey is reused, with no parallel new duct
  - config refusals
- `pytest tests/unit` → **1339 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. All 7 UG DB
  journeys + catalogue + tenant sweep → **102 passed**. `ruff` clean.

**Phase 5 gaps carried forward:**
- **Corridor-aware wings / FDTs (shared code).** These cause the extra crossings, the Phase 4 hop exception and
  most of the large-grid run time (U54). This needs an INT-07-style hook in `assign_wings_per_fdt` /
  `_rebalance_fdts_for_capacity` / `_repair_wing_chain_continuity`. It is the next big item; Phase 6's cost
  work benefits from it.
- P5-E03 detail: no chamber at every significant bend in greenfield (only cumulative-bend pulling chambers).
- P5-E11 was run for 3 modes on one profile, not 3 × 3 profiles.
- The crossing penalty and road-class factors are constants, not settings.
- The cable diameter catalogue (duct fill on real cables) is Phase 7.
- BOQ display of underground items (Phase 8/9). No catalogue UI or pulling settings in the UI (Phase 9).

### Next: plan Phase 6 (cost and material optimisation)
Read §16 and Phase 6 of the implementation plan, and the P6 rows of the test plan. Start with the
corridor-aware wing hook if Phase 6 needs crossings and hop lengths to be realistic; record that decision here.

### After slice 3 (2026-11-28)
- Testing session verdict: **slice 3 (`83f55ab`) PASS**, with no product fixes and no new register rows; Phase 5 is closed
  on both sides. Cherry-picked `1b06647` (`tests/integration/test_ug_phase5_crossings_journey_db.py`, 22 passed
  over HTTP):
  - config refusals
  - blown + open_cut
  - motorway refused / allowed, with the uploaded `highway` property surviving the upload
  - NO_CROSS from KMZ
  - WAYS=1 → CAPACITY_CONSTRAINT
  - UG_NETWORK_TOO_LARGE through the worker: the run fails cleanly with no outputs stored

---

## Phase 6 — Cost and material optimisation (slices 1a, 1b, 2 done, 2026-11-28, Claude)

### Slice 1a: costing in the engine
**State:** committed. The test request goes with slice 1b (the catalogue that supplies the rates).

| Piece | Where | Notes |
|---|---|---|
| Costing | `engine/civil/costing.py`: `RateCard`, `cost_design`, `CostResult`, `COST_ITEMS`, `to_decimal` | Pure `Decimal`. Line total = quantity × rate, rounded half-up to 0.01. Total = sum of line totals. Equal item codes are added up first, so shared trench and chambers count once (P6-E01). A missing rate leaves its line unpriced and the total incomplete; a rate is never guessed. |
| Items | `CHAMBER:<type>` and `DUCT:<type>` (material), `TRENCH_<METHOD>`, `CROSSING_<METHOD>`, `CHAMBER_INSTALL`, `REUSE_CHAMBER`, `REUSE_DUCT` | Quantities come from `UndergroundStrategy.cost_quantities`: each proposed chamber (type + install); each proposed duct section (type metres, plus trench by installation method, or crossing by crossing method); each existing chamber hosting a device; each surveyed duct carrying design cables. |
| Rates in | `run_fttx_design(..., underground_rates=RateCard)` → `strategy._rates` | **Rates never come from the run config or the survey** (P6-S03; `config_from_dict` refuses unknown keys). Without a card: quantities only, plus `COSTS_NOT_CONFIGURED`. |
| Output | Layer `ug_costs` (Item, Description, Quantity, Unit, Rate, Total, Currency, Source; amounts are exact decimal strings), then `TOTAL` and `PER_HOMEPASS` rows | Per served homepass = total ÷ homepasses fully served (existing mode leaves out the cut FATs' homepasses). Issues: `COST_RATE_MISSING`, `HIGH_COST_PER_HOMEPASS` (config `ug_cost_alert_per_homepass`, 0 = off, bounded 0–1e7). `DuctRoute.type_code` carries the sized duct type. |

**Tests:**
- New `tests/unit/test_ug_phase6_costing.py` (20):
  - exact sums and half-up rounding; missing rates; per homepass
  - quantities agree with the duct and chamber layers
  - the run total is the sum of its lines
  - the alert fires above the threshold and not below it
  - partial card; determinism (P6-E07); config can't carry costs; threshold bounds
- `pytest tests/unit` → **1359 passed**. Aerial golden unchanged. All 8 UG DB journeys + catalogue + tenant sweep →
  **124 passed**. `ruff` clean.

**Next, slice 1b:**
- Migration 0146 `ug_cost_items`: tenant, item code from `COST_ITEMS`, `product_id` composite FK, RLS.
- Rates are the linked products' `standard_cost` (`numeric(15,2)`), in the tenant's base currency, the platform's
  priced-BOQ convention (DC-11). Chamber and duct material comes from the product linked to each type.
- CRUD under `catalogue.manage`, audited (P6-S04); read under `fttx_designer.view`, tenant-scoped (P6-S01).
- A worker loader builds the `RateCard`. The run's stored `ug_costs` is the snapshot (P6-E06).
- **Then slice 2:** alternatives and profiles (P6-E02/E03/E04).

### Slice 1b: the rate catalogue (migration 0146)
**State:** committed. Test request (slices 1a + 1b) sent to `opsyn-v1-1-main-41`.

| Piece | Where | Notes |
|---|---|---|
| Migration **0146** | `alembic/versions/0146_ug_cost_items.py` | `ug_cost_items` (tenant, `item_code` CHECK in the frozen 8 codes, `product_id` NOT NULL with composite FK to `products(tenant_id, id)`, unique `(tenant_id, item_code)`, `is_active`). RLS enabled + FORCED (0107 policy). Round trip 0145→0146→0145→0146 checked. |
| Where rates live | the linked product's `standard_cost` (`numeric(15,2)`), in the tenant's base currency (`boq_pricing.currency`: `tenants.settings.currency`, else NGN) | The platform's priced-BOQ convention (DC-11). The product API already validates rates (≥ 0, bounded) and **audits every rate change** (`catalogue.service.update_product`), so P6-S02 and P6-S04 hold where rates live. A mapping change is audited here (`ug_cost_item`). Chamber and duct material is priced through `ug_chamber_types` / `ug_duct_types` `product_id` (0145). |
| API | `civil_catalogue.py` (generic CRUD now takes the code column per table); `POST`/`PATCH`/`DELETE /fttx-designer/catalogue/cost-items[/{id}]` (`catalogue.manage`); `GET /fttx-designer/catalogue` adds `cost_items` (with product code/name/unit/`standard_cost` as a string) and `currency` | `CostItemIn` = `item_code` (8-value Literal) + `product_id`, `extra="forbid"`: **a body can't carry a rate** (P6-S03). A cost item always has a product (PATCH `product_id: null` → 400). Another tenant's product → 400; the FK refuses it too. Duplicate → 409. DELETE deactivates. |
| Worker | `tasks/fttx_design_run.load_underground_rates(db, tenant_id)` → `RateCard` | Underground runs only. Three queries: cost items, and chamber/duct types joined to their products. **Each filters by tenant** (the system role bypasses RLS: SEC-TENANT-02 / P6-S01). Active items, types and products only; no `standard_cost` = no rate (never 0). It is read once per run, and the run's stored `ug_costs` is the snapshot (P6-E06: a re-run reads the new rate; a finished run's outputs don't change). |

**Tests:**
- New `tests/integration/test_ug_phase6_rates_db.py` (12): persist / list-with-rate / 409 / deactivate / audit;
  another tenant's product refused by the API and the FK; the CHECK refuses an unknown code; 5 body refusals
  (rate, standard_cost, unknown code, missing product, tenant_id); a product is always required; the loader reads
  tenant A's active priced rows as Decimals and skips unpriced, inactive and tenant B's; a re-run reads the
  updated rate.
- With `test_tenant_sweep_db.py` + `tests/test_migrations.py`: 39 passed. Unit: 1359 passed. `ruff` clean.

**Next: slice 2 (alternatives and profiles, P6-E02/E03/E04).**
- Generate a few feasible alternatives per run: e.g. crossing penalty low/high, reuse factor (max reuse:
  existing-cost factor → 0), single vs dual PON where permitted.
- Score each by the profile: Minimum Cost = total; Maximum Reuse = reused metres, then total; Balanced = a
  weighted mix.
- Mandatory constraints first (§16.1): an alternative with a critical finding is never selected (P6-E04).
- Store them in the run's outputs; never say "globally optimal".

### Slice 2: duct-network alternatives and profiles (2026-11-28, Claude)

**State:** committed. Test request sent to `opsyn-v1-1-main-41`. No migration.

| Piece | Where | Notes |
|---|---|---|
| Alternatives | `strategies/underground.py` `NETWORK_ALTERNATIVES` (fixed order) | `shared_crossings` (penalty 60 m, surveyed duct ×0.2, beside ×3; the Phase 5 behaviour), `fewer_crossings` (200 m), `maximum_reuse` (×0.02, beside ×6), `shortest_new` (20 m, ×1, ×1). `CorridorGraph` takes `crossing_penalty_m`, `existing_factor` and `beside_factor` per instance. |
| Evaluation | `_choose_network` → `_duct_network` + `_apply_pulling_limits` per alternative → `_measure`, then `_restore(_snapshot())` | Each alternative is planned in full (routes, sections, junction and pulling chambers, redraws), measured and costed, then everything is put back. That covers issues, chambers, chamber info, cable geometry and length, survey duct cable lists, existing-mode accounting and routes. The selected one is then built for real; the build is deterministic, so it equals its trial. A test checks that building with all four alternatives gives the same layers as building the selected one alone. |
| Figures | `_measure` | Total (`priced` from the rate card, else a `length proxy`: new trench m + 5 × crossing m + 10 m per new chamber), new duct m, crossings, crossing m, reused surveyed duct m, new chambers, violations. |
| Mandatory first (§16.1, P6-E04) | `_rank_alternatives` | A violation is `NO_DUCT_PATH`, `DUCT_ROUTE_OVER_LIMIT`, or a section `CAPACITY_CONSTRAINT`. A feasible alternative always ranks before any infeasible one, however cheap the infeasible one is. On the dense grid `fewer_crossings` pushes a B2B cable over 250 m along its ducts, so it ranks last and is never selected. |
| Profiles | `ug_optimisation_profile`: `minimum_cost` / `maximum_reuse` / `balanced` (default) | minimum_cost: total, then reuse. maximum_reuse: reuse, then total. balanced: smallest sum of how far an alternative is from the best total and from the most reuse, each scaled 0–1 over the alternatives evaluated. Ties go by total, then the fixed order. |
| Output | Layer `ug_alternatives` (Rank, Alternative, Selected, Profile, Feasible, Violations, Total, Currency, Cost_Basis, New_Duct_m, Crossings, Crossing_m, Reused_Duct_m, New_Chambers, Description) | Never says "optimal". The log says "the best of those evaluated, not a proven optimum" (§16.2). |
| Fix found on the way | `_duct_network` | Every surveyed chamber now maps to its graph node, so a new section meeting the survey at a non-hosting surveyed chamber ends in it. Before, it got a new junction chamber beside it; this surfaced when the default profile picked a different alternative. |

**Decisions (revisit here):**
- Alternatives vary the duct network only. Re-running the whole engine per alternative (single vs dual PON,
  splitter positions) would multiply run time. Choosing single vs dual PON stays the user's choice, and a later
  phase can add whole-run alternatives behind a budget.
- **Run time:** each underground run evaluates 4 networks, so the duct-network share is ×5 (4 trials plus the
  build). Grid: about 0.4 s → 2 s. 10 × 10: about 2.4 s → 12 s, still small beside the shared wing repair (U54).
  The full unit suite now takes about 5 min (was 2).
- The unpriced proxy weights are planning constants.

**Tests:**
- New `tests/unit/test_ug_phase6_alternatives.py` (22):
  - P6-E03: all alternatives stored with their figures, one selected and ranked first, no "optimal"
  - the built network equals the selected figures
  - P6-E04: synthetic (cheapest infeasible never first, in every profile), and on the grid
  - profiles order by their own measure
  - P6-E02 on F13: min-cost total ≤ max-reuse total; max-reuse reuse ≥ min-cost reuse; balanced between
    on both; every profile feasible with no drop crossings; every profile sees the same alternatives
  - P6-E07: determinism
  - 7 layers identical with all four alternatives vs only the selected one
  - profile refusals
- `pytest tests/unit` → **1381 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. All 8 UG
  journeys + rates + catalogue + tenant sweep → **136 passed**. `ruff` clean.

**Phase 6 remaining:**
- the cost in `result_summary` and in the BOQ / outputs (Phase 8)
- whole-run alternatives (PON choice) behind a budget
- cost per homepass flag test on an F14-like sparse fixture over HTTP (testing session)
- the corridor-aware wing/FDT hook (Phase 5 carry-over), which would change every alternative's figures

---

## Phase 7 — Optical validation (DONE: slices 1-3, 2026-11-29, Claude)

### Slice 1: optical verdict for underground designs, and optics in alternative selection
**State:** committed. Test request sent to `opsyn-v1-1-main-41`. No migration.

| Piece | Where | Notes |
|---|---|---|
| Equipment specs | `engine/optical_specs.py`: `OpticalSpecs(values, source)`, `apply_specs`, `OPTICAL_SPEC_FIELDS` (launch power, budget class, splitter library, fibre attenuation, splice / connector loss, engineering margin) | `run_fttx_design(..., optical_specs=)` replaces the config's optical defaults for the run. **Their presence is what makes results final-ready**, decided server-side (P7-S02); without them every result is preliminary (P7-E03). Unknown fields are refused. Where tenant specs are stored is slice 2. |
| Verdict | `UndergroundStrategy.record_optical` (pipeline calls it right after the optical trace) | Preliminary: a customer over budget gives `OPTICAL_BUDGET_EXCEEDED` (warning; the design is kept), plus `OPTICAL_VALIDATION_PRELIMINARY`. Confirmed specs: over budget is **critical**, and the design is not final-ready (P7-E02). An untraceable path is always critical (`OPTICAL_PATH_INVALID`). It rebuilds `ug_survey_issues` with these findings and adds a one-row `ug_optical_validation` layer: Mode, Specs_Source, Customers, Passed, Marginal, Failed, Invalid, Worst_Margin_dB, Final_Ready, Reason. |
| Optics in alternatives (§16.2, P7-E05) | the pipeline sets `strategy._optical_trace` (a closure over the run's devices, cables and homepasses, with a quiet logger); `_measure` traces each alternative as it stands | Any failed or invalid customer makes `OPTICAL_BUDGET_EXCEEDED` a violation, so that alternative is infeasible and never selected while a feasible one exists. `ug_alternatives` gains `Optical_Failed`. The trace only reads its inputs, so trials stay side-effect free. |

**Findings and decisions:**
- **Pass/fail is the loss against the budget class** (budget − (physical loss + margin)). The launch power only
  moves the expected power. Expected power excludes the engineering margin; available margin includes it.
- On the dense grid the four alternatives trace the same: the worst loss is splitter loss, which no duct route
  changes. P7-E05 is tested by making the usual alternative fail the way `_measure` records a real failure (the
  choice moves); a separate test shows a real trace failure becomes that violation.
- Aerial is not touched yet. P7-E06 (an optical section for aerial, with a deliberate golden update) is its own
  slice.

**Tests:**
- New `tests/unit/test_ug_phase7_optical.py` (9):
  - P7-E01 by hand on the longest path: fibre = km × dB/km, splices, connectors; expected power = launch −
    physical; margin = budget − physical − margin
  - the fibre is measured along the ducts
  - P7-E03 preliminary
  - confirmed specs within budget are final-ready
  - P7-E02: critical with confirmed specs, a warning with planning defaults
  - P7-E05: alternatives carry their optical result, and a failing one is never chosen
  - unknown spec fields are refused
- `pytest tests/unit` → **1390 passed, 4 skipped, 1 xfailed, 0 failed**. Aerial golden unchanged. All 8 UG
  journeys + rates + catalogue + tenant sweep → **136 passed**. `ruff` clean.

**Next:**
- **Slice 2:** a tenant optical spec store plus a worker loader (P7-E03 through the worker), and the approval
  journey: `fttx_designer.approve`, approve/reject endpoints, the run made immutable, self-approval 403,
  unresolved criticals 409, a version token, an audit row with the validation summary hash (P7-E07,
  P7-S01..S03).
- **Slice 3:** P7-E04 hierarchy / cores / buffers checks (transit chambers add no splice) and P7-E06 aerial.

### Phase 6 verdict (2026-11-28)
- Testing session: **slices 1 (`7dc7d37` + `e8ffbe3`, migration 0146) and 2 (`f05e846`) PASS**, with no product
  fixes and no new register rows. Cherry-picked:
  - `e37cef6`: `test_ug_phase6_costs_journey_db.py` (12): cost-item CRUD through the real product API, priced
    and unpriced runs, rate snapshot, alert bounds
  - `683f121`: `test_ug_phase6_alternatives_journey_db.py` (11): every profile, exact proxy, priced
    minimum_cost = ug_costs TOTAL
  - Both pass on top of Phase 7 slice 1 on my stack (23 passed).
- Run time (their 10 × 10 probe): `_choose_network` 23 s (×6.5 of one network); whole run 432 s, of which the
  wing repair is 357 s (noisy). U54's open part is still the wing repair.
- **Test-harness note:** the integration conftest `client` hands the app the test's own `db_session`. One
  request that leaves that session failed makes every later request in the test fail, clean-up included. That
  once left priced types active and poisoned later runs. Their journeys now clean up with direct SQL after a
  rollback. A per-request session (or a savepoint per request) in the conftest would remove the trap; it's
  shared test infrastructure, so it's not changed here.
- P6-E05 nuance: per-homepass cost isn't automatically higher for sparse demand (the dense grid's junction
  chambers and crossings outweighed a short street). The alert test is direction-neutral.

### Slice 2: tenant optical specs and the final-approval journey (migration 0147)
**State:** committed. Under the new protocol only targeted tests were run here; the full suites are with the
testing session, which fixes what it finds and reports the corrections.

| Piece | Where | Notes |
|---|---|---|
| Migration **0147** | `alembic/versions/0147_fttx_optical_specs_and_approval.py` | `fttx_optical_specs`: launch power, budget class (B+/C+/D), 1310/1490 attenuation, splice / connector loss, margin, and the 1x2, 1x8, 1x9 cascade / local losses. Typed, with CHECK limits; unique `(tenant, code)`; **at most one active per tenant** (partial unique index); RLS forced. `fttx_design_runs` gains `approval_status` (none/approved/rejected), `approved_by`, `approved_at`, `approval_note`, `approval_hash`, `approval_version`. Permission `fttx_designer.approve`. Round trip checked. |
| Spec store | `fttx_designer/optical_store.py`; `GET /fttx-designer/optical-specs` (view; `mode` final/preliminary), `POST` (catalogue.manage: makes it active and retires the previous one, both kept and audited), `DELETE …/optical-specs/active` | `load_optical_specs` → engine `OpticalSpecs` (with the splitter library built from the columns), tenant-filtered for the worker. |
| Worker | `tasks/fttx_design_run.py` | Loads the specs for **every** run (aerial too) and passes `optical_specs=`. Writes `result_summary.optical_mode` (final/preliminary) and `optical_specs` (the spec code), decided server-side (P7-S02). |
| Approval | `fttx_designer/approval.py`; `GET /runs/{id}/validation` (summary, hash, version, `approvable`), `POST /runs/{id}/approve` and `/reject` (`fttx_designer.approve`) | `DecisionIn` = `approval_version` + `note`, `extra="forbid"`. Checks, in order: completed (else 409); **not the creator** (403, admins included, because the check is in `decide`, not the permission); version matches (else 409 stale); not already approved (409). Then the validation summary from the stored results: unresolved criticals = `ug_survey_issues` Severity critical, `validation_results` ERROR/CRITICAL, and optical failed/invalid customers. **Approve needs optical_mode final and no criticals**, else 409 with `criticals` named; reject is always possible. The decision stores who, when, the note, the sha256 of the canonical summary, and bumps the version. Audited as `fttx_run`, approve/reject, with the hash (P7-S03). `delete_run` refuses an approved run (409). Config and uploads were already closed after execute. |

**Decisions (revisit here):**
- Aerial runs can be approved through the same path. Their criticals are `validation_results` ERRORs plus optical
  failures, and they need a tenant spec to be final. If aerial ERROR findings turn out to be routine, that rule
  needs revisiting.
- Applying a tenant's specs changes aerial optical results for that tenant; that is plan §13.5. The golden test
  passes no specs, so it is unchanged.

**Tests:**
- New `tests/integration/test_ug_phase7_approval_db.py`:
  - specs: save / retire-previous / load / tenant scope / retire; bad bodies refused
  - P7-E07: approve by another user, hash and audit; an approved run can't be deleted
  - P7-S01: self 403; stale 409; criticals named, 409, reject still allowed; optical failures count; already
    approved 409; not completed 409
  - P7-S02: preliminary refused; the body forbids validation_mode and other extras
  - the hash is deterministic
- With the tenant sweep: **25 passed**. Targeted unit tests (Phase 7 optical, Phase 0.5, aerial golden): 35 passed.
  `ruff` clean.

**Next, slice 3:** P7-E04 (hierarchy / cores / buffers; transit chambers add no splice) and P7-E06 (an optical
verdict for aerial, with a deliberate golden update justified here).

### Between slices 2 and 3
- Testing session: **slice 1 (`a40b1f2`) PASS**, with one correction, **U55** (`7c82674`). `config_io` accepted any
  optical value: a string margin crashed the trace, NaN, inf or negative losses gave meaningless verdicts,
  `optical_enabled: "no"` counted as on. Now type checks. Journey test `307a0ce` (`test_ug_phase7_optical_journey_db.py`).
- My follow-up `ad50941`: run-config **ranges** equal to the 0147 spec CHECKs (launch −10..15 dBm, splice ≤ 1,
  connector ≤ 2, margin ≤ 10 dB). The journey's extreme margin moves from 20 to 10 dB.
- Notes kept as decided: `ug_optical_validation.Customers` counts traced **homepasses** (what
  `evaluate_optical_design` reports). Optical off with specs active isn't refused: approval needs final mode anyway.

### Slice 3: hierarchy and core checks, and the aerial verdict
**State:** committed. Phase 7 is done. Test request sent.

| Piece | Where | Notes |
|---|---|---|
| Structure checks (P7-E04) | `engine/optical_validation.check_optical_structure(fdts, closures, closure_cables, profile)` | `FAT_WITHOUT_FDT` and `FAT_WITHOUT_PON` (critical; relay FATs skipped). Per closure feed: `CORE_DUPLICATE`, `CORE_COLOUR_MISMATCH` against `generate_core_list`, `CORE_OVER_CAPACITY` (critical), and `NO_SPARE_CORES` (warning). Transit chambers adding no splice is true by construction, since the trace counts splices at devices only. A test proves it: 20 m pulling sections add more than 10 chambers and no customer's splice count changes. |
| Verdict for every deployment (P7-E06) | `build_optical_validation`; the pipeline puts it at `optical_loss_summary["validation"]` (mode, specs, failed / invalid customers, structure findings, final_ready, reason) | Underground also gets the structure findings in `ug_survey_issues`; core-plan criticals make `Final_Ready` false. Approval reads the stored verdict's critical structure findings too, so aerial runs are covered. |
| **Aerial golden update (deliberate, P7-E06)** | `tests/fixtures/fttx_baseline/aerial_*.json` regenerated | The only change is the added `optical_loss_summary.validation` key. Checked when regenerating: (1) in every variant the summary differs only in `optical_loss_summary`, and inside it only `validation`; (2) with `validation` removed, each variant's stored output hashes **exactly** to the old reference. The verdict says preliminary with no tenant specs; road_pcc_single and pole_to_pole have 6 failed customers, dual 0. |

**Tests:**
- New `tests/unit/test_ug_phase7_structure.py` (11): clean plan; FATs without FDT or PON; relay skipped; core
  faults; no spare; the engine's own plans are clean; transit chambers add no splice; aerial verdict preliminary,
  and final with specs.
- `test_ug_phase7_approval_db.py` +1: core-plan criticals in the stored verdict block approval.
- Targeted: Phase 7 structure + optical + aerial golden 24 passed; approval DB 23 passed. `ruff` clean.

### Next: plan Phase 8 (BOQ and reporting)

---

## Phase 8 — BOQ and reporting (DONE: slices 1-2, 2026-11-29, Claude)

### Slice 1: the structured underground BOQ (`ug_boq`)
**State:** committed. Test request sent; targeted tests only, per the protocol.

`UndergroundStrategy._boq_lines` produces layer `ug_boq` (Line_Key, Section, Item, Status, Quantity, Unit, Basis,
Note), deterministic and sorted civil → optical, proposed → reused:

- **Civil, proposed:**
  - new chambers by kind and type, plus "of which" pulling and junction chambers
  - excavation (trench) = proposed non-crossing sections, each once
  - surface reinstatement = trench, **estimated** (surfaces not surveyed)
  - new duct by type (m) and **duct-way length** (m × ways)
  - road crossings by method (count and m), proposed until approved
- **Civil, reused:**
  - existing chambers hosting devices: estimated when a size is unverified
  - existing duct carrying design cables: estimated when a link's capacity is assumed or its connectivity
    inferred (only CONFIRMED placemarks confirm)
  - reused lines are never bought; `ug_costs` prices proposed items only
- **Optical:**
  - level-1 1x2 splitters = FDTs × PONs; level-2 splitters by FAT ratio; closures
  - fibre cable total length by kind (B2B cable type, or "N-core feed" for closure cables) with a
    `SLACK_ALLOWANCE` = 5 % line (estimated)
  - **cable route length** (each duct carrying network cables, once) shown apart from total cable length
  - drop cable length and terminations
- The old street_name-style rows in the shared `boq` layer are unchanged (the testing session's Phase 3 note).
  `ug_boq` is the structured one for the reports and the Phase 9 UI.

**Not covered:** splices and connectors as BOQ items (the optical trace counts losses per path, not physical
joints; a physical splice plan is future work). Installation materials beyond the existing aerial accessories.

**Tests:** new `tests/unit/test_ug_phase8_boq.py` (9):
- P8-E01: trench, duct ways, chambers once, route vs cable length
- P8-E02: reused apart from proposed
- P8-E03: estimated vs verified, including unsized chambers
- P8-E04: deterministic lines
- optical lines; dual PON doubles L1

Targeted with Phase 0.5 and Phase 4: passed. `ruff` clean.

**Next, slice 2:** reports (validation, coverage, survey verification, cost, alternatives: P8-E05/E07), the
extended DED .docx (P8-E06), and export security (P8-S01..S05: sanitised names, tenant- and permission-gated,
capped, audited).

### Slice 2: reports, DED section, export security
**State:** committed. Phase 8 is done. Test request sent; targeted tests only.

| Piece | Where | Notes |
|---|---|---|
| Coverage layer | `UndergroundStrategy._coverage_row` → `ug_coverage` (Total_Customers, Served, Unserved, Unserved_Homepasses, Reasons) | Existing mode adds the cut FATs' homepasses (`no_infrastructure_homepasses`) with reason `NO_EXISTING_INFRASTRUCTURE`. |
| Reports | `fttx_designer/underground_reports.py`: `build_report(kind, output_layers, optical_summary)` for `validation`, `coverage`, `survey_verification`, `costs`, `alternatives`, `boq` | Read from stored results only. Validation = underground issues + engine findings + the optical verdict and structure findings, critical first. **Survey verification (P8-E07)** = chambers the design uses (hosting) with an unverified or UNKNOWN size, DAMAGED or UNKNOWN; and surveyed segments carrying design cables with inferred connectivity or assumed/unknown capacity. Nothing else. Aerial runs: validation only; the others raise `ReportUnavailable` (404). |
| Export endpoint | `GET /fttx-designer/runs/{id}/reports/{kind}?format=json|csv` (`fttx_designer.view`) | `export_guard` (per-user / IP rate and global concurrency caps); unknown query params 422; > `EXPORT_MAX_ROWS` rows → 413; CSV through `csv_bytes` (formula-safe, quoted); file name from `_safe_filename_stem` (alphanumerics, `_`, `-`); an audit row per export (`record_export_event`, resource `fttx_run_report:<kind>`). |
| DED .docx | `ded_report._add_underground_section` (called before save) | Underground runs only (a `ug_boq` layer is present): the optical verdict line, then BOQ, cost, alternatives and coverage tables as plain text cells (no fields, links or images from data). Aerial reports are unchanged. |

**Tests:** new `tests/unit/test_ug_phase8_reports.py` (15):
- coverage adds up, including existing mode with the cut homepasses
- validation is ordered and includes the optical verdict
- each table matches its layer; aerial gets validation only
- P8-E07: exactly what the design relies on
- P8-E06: python-docx parse, the BOQ table equals `ug_boq`
- formula-safe CSV; sanitised names

With the BOQ tests: 24 passed. `ruff` clean.

**Left for the testing session (L2):**
- the export endpoint over HTTP: permission, tenant scope, 404 / 409 / 413 / 422, Content-Disposition, audit
  rows, rate and concurrency caps
- DED over HTTP for an underground run
- SEC-OUT-02 with M10 payloads in placemark names and catalogue labels

### Next: plan Phase 9 (GUI integration and testing)

---

## Phase 9 — GUI integration and testing (IN PROGRESS, 2026-11-29, Claude)

### Slice 1: the design form
**State:** committed. Test request sent; targeted tests only.

- **Underground network group** (the main form, §22): design mode (automatic / existing / expansion /
  greenfield), optimisation profile, installation method (duct pulled / blown / direct buried), crossing method
  (HDD / open cut). PON stays in Architecture.
- **Advanced underground settings** (kept apart, §22): chamber kind, survey use (legacy `ug_routing_mode`),
  spare capacity, pulling limits (max section, significant bend, cumulative bend), lane width, corridor setback,
  motorway crossing, cost alert, plus the planning fallbacks (spacing, duct type, diameter, ways). A note says
  sizes and types come from the tenant catalogue.
- **UX gaps found by the testing session, fixed:**
  - Number inputs carry the server's min / max / step (`NUMBER_LIMITS`, the config_io bounds); `Input` gains
    a `step` prop.
  - A cleared number field falls back to the saved or default value instead of sending 0.
  - Whole-number settings are rounded to integers.
- New defaults: `ug_design_mode` "" (automatic), profile balanced, hdd, motorway off, pulling 150 / 45 / 180,
  lane 3.5, setback 1, alert 0.

**Tests:** `fttxSettings.test.ts` +4 (cleared field, integers, round trip, limits vs server bounds and
defaults within them); with `fttx-underground-switch.test.tsx`: 20 passed. `tsc --noEmit` clean.

**Next:**
- **Slice 2, results view:** the optical verdict, the validation summary (click to zoom), the alternatives
  table, the approval panel (Approve / Reject with approval_version; disabled with the reasons; never the
  creator), and report downloads (CSV) and DED.
- **Slice 3, catalogue screens:** chamber / duct types, cost items, optical specs.
- **Slice 4:** the security review (P9-S05) and dependency / secret scan (P9-S06).

### Slice 2: results, validation and approval in the UI
**State:** committed. Test request sent.

- `frontend/src/components/fttx/RunAssurancePanel.tsx`, shown under a completed run's results
  (`FttxDesignerWizardPage` StepResults):
  - **Validation:** the optical mode and approval status badges, the verdict's reason, and every critical /
    error / warning from the validation report (as text, up to 200).
  - **Underground only:** the alternatives table (selected marked; "not a proven optimum"), the total and per
    served homepass cost (incomplete flagged), and CSV downloads of the BOQ, costs, alternatives, coverage,
    survey verification and validation reports.
  - **Approval:** a note field and Approve / Reject. Approve is disabled unless the server's `/validation` says
    approvable, the user isn't the creator, and the run isn't approved; the reasons are listed, criticals
    expandable. Reject is disabled only for the creator. Approved runs show read-only.
  - Decisions post only `{approval_version, note}`; the server decides everything (P9-S02).
- `api/fttx-designer.api.ts`: approval fields on `FttxDesignRun`, `FttxRunValidation`, `getValidation`,
  `decideRun`, `getReport`, `downloadReportCsv`.
- **Not done:** clicking a finding to zoom the map to its placemark (P9-E02). The map page has no focus
  parameter yet; it's a follow-up in the network-map feature.

**Tests:** new `src/__tests__/fttx-run-assurance.test.tsx` (8):
- another user approves, posting only version and note
- the creator can't approve or reject, with the reason shown
- preliminary or criticals block approval, while reject stays possible
- an approved run is read-only
- XSS payloads render as text (no element, no script)
- the selected alternative and the cost are shown
- CSV download
- aerial gets approval without the underground tables

With the underground switch and customer-count tests: 24 passed. `tsc` clean.

### Slice 3: the underground catalogue screen
**State:** committed. Test request sent.

- New page `frontend/src/pages/fttx-designer/FttxCataloguePage.tsx` at `/fttx-designer/catalogue` ("Underground
  catalogue" under Projects in the navigation):
  - **Optical equipment spec:** the active one, or a "preliminary" badge; a manager form with the 0147 limits
    as min/max/step; "Save as the active spec"; "Retire the active spec".
  - **Construction cost items:** the 8 items, each mapped to a product, showing its rate (the product's
    standard cost, tenant currency). Choosing a product creates or updates the mapping; "No product"
    deactivates it. The body is never a rate (P6-S03).
  - **Chamber and duct types:** tables with status; add forms with the server's limits; Deactivate (never
    delete) on active rows.
  - Viewers see everything with no editing control ("View only"). `catalogueApi.access().can_manage` decides
    what is shown; the server checks every write (catalogue.manage).
- `api/fttx-designer.api.ts`: `getCivilCatalogue`, `create`/`update`/`deactivateCatalogueItem`,
  `get`/`save`/`retireOpticalSpec`, the `FttxCivilCatalogue` / `FttxOpticalSpecs` types, `FTTX_COST_ITEMS`.

**Tests:** new `src/__tests__/fttx-catalogue-page.test.tsx` (4):
- viewers get no controls
- a cost item maps to a product with no rate
- the optical spec posts typed numbers
- only active types can be deactivated

With the run assurance and settings tests: 25 passed. `tsc` clean.

**Next, slice 4:** the security review over the branch diff (P9-S05), and the dependency / secret scan (P9-S06).

### Slice 4: security pass (P9-S05 / P9-S06)
**State:** committed. Test request sent.

**P9-S06, dependency and secret scan** of the whole branch diff (merge base `1982088` → HEAD: 93 files,
+17.5k lines):
- **No dependency file changed** (no package.json / lock / requirements / pyproject).
- No secrets added. The secret-like matches are a generated test user's password in the journey suite
  (`ug-journey-Passw0rd!`, a test value) and the hostile-file fixtures (XXE `file:///etc/passwd`, zip-slip
  links), which are there on purpose to prove they are refused.

**P9-S05, security review.** The `security-review` skill reviews the session's working directory, which is
another repository here (`Opsyn-main`), so it wasn't run. This is a targeted manual review of every endpoint and
loader this work added. **Before production, run `/security-review` from inside this worktree.**

| Area | Checked | Result |
|---|---|---|
| Tenant isolation | survey upload, civil catalogue, cost items, optical specs, reports, validation, approval; worker loaders | Every route goes through `_get_run_or_404(…, caller.tenant_id)` or filters `tenant_id`; every worker loader filters by tenant explicitly (it bypasses RLS); new tables RLS-forced and picked up by the tenant sweep. OK. |
| Authorisation | view / edit / catalogue.manage / fttx_designer.approve | Writes under catalogue.manage; approval under the new permission; self-approval refused in `decide` (admins included). OK. |
| Mass assignment | run / config / decision / catalogue / spec bodies | All Pydantic bodies are `extra="forbid"`; approval columns are set only by `decide`; config keys go through `config_from_dict` (unknown keys refused, ranges checked). OK. |
| **Concurrency** | approval | **Found and fixed:** `decide` checked `approval_version` on a row loaded without a lock, so two simultaneous approvals could both pass. Now `SELECT … FOR UPDATE` (populate_existing) for the whole decision; the second waits and gets the stale 409. Test added. |
| Untrusted files | KML / KMZ | Phase 1 protections (defusedxml, size and entry caps, zip-slip, no external links) unchanged. OK. |
| Output safety | CSV, DED .docx, UI | CSV via `csv_bytes` (formula-safe); docx text cells only; file names via `_safe_filename_stem`; React renders run data as text (test with an XSS payload). OK. |
| Resource use | runs, exports | Homepass cap at execute; corridor-graph node cap (UG_NETWORK_TOO_LARGE); export guard rate and concurrency caps, EXPORT_MAX_ROWS. **Open:** U54's shared wing-repair run time. |

**Tests:** `test_ug_phase7_approval_db.py` +1 (a stale copy can't win). Approval DB: 24 passed. `ruff` clean.

### Phase 9 status and what is left (for whoever continues)
Done: slices 1–4 (form, results / approval UI, catalogue screen, security pass).

Open:
- **P9-E02:** click a validation finding to zoom the map to its placemark. The network map has no focus
  parameter yet.
- **P9-E09 underground pilot:** one real anonymised survey end to end, with the §24 metrics. It needs the real
  KMZ (e.g. a copy of `Downloads/Underground.kmz`) in the E2E tenant: the testing session's, with the user's file.
- **P9-E10 performance, and U54's open part:** the shared wing-chain repair dominates large runs. The fix is
  the **corridor-aware wing/FDT hook** carried since Phase 4, which would also cut crossings and the Phase 4
  hop exception. It is the biggest remaining engine item; it touches shared aerial code, so it needs INT-07
  characterisation tests first.
- The `/security-review` skill run from this worktree, before production.
- Playwright journeys P9-E01…E08 and P9-S01…S04: the testing session.

---

## After Phase 9: corridor-aware grouping (2026-11-29, Claude)

**Cherry-picked from the testing session first:**
- `7c874eb` (**U56**): a run with the optical trace off was "final" whenever a spec was loaded, and so
  approvable. Now final needs a spec *and* a trace. It brings `test_ug_phase7_approval_journey_db.py`.
- `5fb9acb`: the attenuation map must cover every traced wavelength.
- `0acf6f6`: the tenant probe sends valid bodies to approve / reject / reports. The note for export tests: the
  per-IP export quota is shared by every test in a run.

**What was measured** (dense grid, underground, single PON):
- 15 corridor changes along the wing chains make up most of the 18 crossings. Every wing spans 3–4 different
  block corridors, because each block side holds about one FAT per street.
- The one long hop (FDT-01 wing B, 425 m) is a **capacity partition** effect, not a corridor effect. Per-corridor
  FAT generation gives 18 FATs, so 3 single-PON FDTs (7, 7, 4). The 4-FAT FDT takes three FATs on the south-edge
  street and one on the north-edge street.

**What was tried:**
1. **A crossing penalty in wing ordering** (`wing_chain._wing_chain_objective`): each change of corridor between
   consecutive FATs adds `WING_UNIT_CHANGE_PENALTY_M` = 60 m to the order's length term. Not to the
   worst-excess term, so hop limits are still judged on real lengths. FATs get `service_unit` (their customers'
   corridor) from the pipeline for underground runs only. **Kept** as a tie-breaker: among compliant orders of
   similar length it picks fewer crossings, but it never takes a long detour to save a crossing. Aerial FATs
   have no unit, so aerial objectives are exactly as before (golden unchanged).
2. **A side-of-street wing split** (one wing per side, per PON half), kept only when the wing objective is
   better. **Tried and removed:** on the grid it was much worse every time (FDT-03 weighted length 685 → 1183;
   FDT-01 worst excess 190 → 297 m). Walking each side means doubling back along the street, which costs far
   more cable than the crossings it saves. With about one FAT per block side the zig-zag is the cheaper layout,
   so the 18 crossings on this grid are the cost-effective answer under these weights, not a defect.

**Conclusion and what would move the remaining items:**
- **Crossings:** no grouping change helps on this geometry. Real streets with several FATs per side would
  benefit from the tie-breaker. If engineers say a crossing costs much more than 60 m of trench, raise
  `WING_UNIT_CHANGE_PENALTY_M` and `corridor_graph.CROSSING_PENALTY_M` together (or make them settings, a
  Phase 5 gap).
- **The 425 m hop:** it comes from FDT capacity partitioning when FATs don't divide into 7–8 per FDT. Options:
  dual PON for dense areas (16 per FDT), or an FDT partition that weighs hop reach when it splits a remainder.
  That is in `fdt_generation.generate_fdts` (about 1,500 lines of shared code) and needs its own INT-07
  characterisation work. It stays a documented exception, as for aerial.
- **U54 run time:** unchanged by this. It is the shared wing-chain repair; the partition item above is the
  most likely lever.

**Tests:** new `tests/unit/test_ug_corridor_wings.py` (4):
- no units → the shortest order, exactly as before
- units → one crossing instead of three
- the penalty is in the length term only
- a 400 m detour isn't worth two crossings

With aerial golden, Phase 0.5, Phase 4 and Phase 6 alternatives: 67 passed. `ruff` clean.

### The FDT partition fix (the long hop)
**State:** committed. Test request sent.

**Traced:**
- `generate_fdts` gives a sensible 8 + 8 + 2 on the grid; the 2 are neighbours on the south-edge street.
- `repair/capacity_repair._rebalance_fdts_for_capacity` Phase 2 then pools FDTs and re-splits them in
  `_materialize_pool`. It sorts every pooled FAT by distance from the victim FDT and slices that list into
  chunks. **Contiguous slices of a radial order are rings**, so a chunk takes FATs from opposite sides of the
  pool. That made a 2-FAT FDT of one south-edge FAT and one north-edge FAT, 334 m apart, and a middle FDT over
  all four streets. That was the 425 m hop.

**Fixed (underground single PON only):**
- `compact_partition(fats, sizes, distance)` grows each chunk from an outlying seed by single linkage (nearest
  remaining FAT to the chunk). It tries the 3 most outlying seeds × both size orders and keeps the partition with
  the smallest widest chunk. One distance matrix, O(n²) per build, deterministic.
- `_materialize_pool` keeps the ring split unless the compact one has a smaller `_partition_reach` (centre to
  farthest member) by more than 5 m.
- **Gated** on FATs carrying `service_unit` (underground) **and** `profile.pon_count == 1`.

**Measured** (dense grid):

| | before | after |
|---|---|---|
| single PON: box-to-box hops over 250 m | 1 (425 m, documented exception) | **0** |
| single PON: crossings | 18 | **13** |
| dual PON | 2 long hops, 13 crossings | unchanged (gated off) |

With the compact split dual PON measured worse (3 long hops, 16 crossings), and neither width nor reach predicted
it, so dual PON keeps the ring split. **The gate rests on these two measurements**; revisit with more fixtures.
Aerial keeps the ring split (golden unchanged); whether aerial should use it too is a separate, deliberate
decision, since it would move the aerial references.

**Also seen:** Phase 2 re-pools the same unresolvable remainder up to `max_iterations` times (about 50–100 log
lines). This was already the case; it costs time on big pools and is worth a guard (stop when a re-pool gives the
same membership) as part of U54.

**Tests:** new `tests/unit/test_ug_fdt_partition.py` (8):
- far clusters are never mixed; sizes are respected; a 2-FAT remainder is one tight pair; deterministic
- the reach measure
- the grid has no hop over 250 m with 3 FDTs; dual PON still 2 FDTs

With aerial golden and the Phase 0.5, 4, 5 network, 6 alternatives and corridor-wing suites: 90 passed. `ruff`
clean.

### Follow-up implementation (2026-11-29)

- P9-E02: the validation report includes WGS84 coordinates where stored survey
  findings have a point geometry. The results panel links these findings to the
  same run's map, which centres on and marks the finding. Findings without
  geometry remain readable in the summary.
- U54: an inexact underground FDT re-pool that leaves the ordered FAT membership
  and anchors unchanged now blocks that victim until the population changes.
  The large-grid shared wing-repair runtime still needs measurement.
- Approval and deletion acquire the same tenant-scoped row lock. A decision
  that reaches the lock after deletion returns 404.
- Run names are limited to the database column length and exclude control
  characters that cannot be stored or safely emitted by the report pipeline.
- P9-E01 map: the preview renders surveyed and proposed chambers, highlights
  crossing duct sections, and shows drops by default for underground runs.

### U54 relay profiling (2026-11-30)

The 6 x 6 synthetic underground grid (468 customers) completed in 30.0 s
with the committed repair code. Cluster relay took 4.36 s across 10 calls,
including 4.31 s in 1,440 PON placement calls. A cache of ordered wing scores
reduced scoring calls in isolated comparisons, but increased measured PON
placement time to 4.65 s on this grid. The cache was removed. Both runs
completed and the 13 targeted underground and aerial regression checks passed
with the experimental code. The 15,000-homepass acceptance run remains open.

### Phase 9 chamber catalogue editor (2026-11-30)

Managers can edit dimensions and other patchable fields on active chamber
types. The form loads the stored values, submits the existing tenant-scoped
PATCH, and reloads the catalogue. Product unit rates use the product catalogue
editor and completed runs keep the stored pricing snapshot. The component
suite exercises editing, the PATCH body, and the refreshed dimensions.
