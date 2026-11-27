# Underground ↔ Aerial Integration Analysis

**Companion to:** `underground_implementation_plan.md` (the "plan") and `underground_e2e_test_plan.md`
**Written:** 2026-11-27, against commit `1982088` of OpSyn-V1.1-main
**Question answered:** how the underground plan fits into the existing aerial engine so that a user can choose
Aerial or Underground for a run, without changing what aerial does today.

---

## 1. Short answer

1. **The switch already exists.** It is `FTTXConfig.deployment_type` (`aerial | underground | drainage | hybrid`),
   in four places:
   - the run's JSON config, validated by `config_io.py`
   - the shared form (`FttxConfigFields.tsx`), used by both the wizard and the design Auto-design drawer
   - the factory `_get_strategy()` in `engine/pipeline.py`
   - the results and review screens

   "Choose between the two" therefore needs no new mechanism. It needs underground to work behind the existing switch.

2. **Underground can't be just a new strategy class.** The current strategy seam (`strategies/base.py`) has 4
   hooks, and they all sit **late** in the pipeline (85 %+). That is after customers, FATs, FDTs and wings have
   already been decided on road centrelines. The plan's two defining rules live **earlier**, in the shared core
   that aerial also uses:
   - drops never cross roads (§2.1, §8.4)
   - corridor-based customer clustering (§8.2)

   So underground needs **3–4 new, earlier hooks**. Aerial implements them as "do exactly what happens today".

3. **Some wiring assumes aerial and must become deployment-aware first:**
   - the pole layer is required by the API and read unconditionally in two pipeline calls
   - `strategy.build_boq()` is never called
   - the design module refuses non-aerial runs and skips uploaded handholes and manholes

4. **Turning underground on as it stands would open a security hole.** It would make the occupancy ledger
   reachable, and the ledger opens a **SQLite file at a path taken from the run config** (§6, item S1). That must be
   closed before the switch is enabled.

5. **Recommendation: insert a "Phase 0.5 — Switch and seam" step** before the plan's Phase 1. It:
   - makes the pipeline deployment-aware, with aerial byte-identical (proven by the golden test)
   - registers a minimal `UndergroundStrategy` behind a server feature flag

   After that, each plan phase fills in one hook, and each phase's E2E can run through the real switch.

---

## 2. How the pipeline runs today, and where underground has to plug in

`run_fttx_design()` (`engine/pipeline.py`), in order. **Shared** means aerial and underground would both run it.

| # | Stage (progress %) | Code | Aerial today | Underground needs (plan §) | Hook needed |
|---|---|---|---|---|---|
| 0 | Upload | `router.py` `_REQUIRED_LAYER_KEYS = {road, homepass, pole}` | Pole is required | No poles. Needs a survey (KML/KMZ) plus optional existing handholes and manholes and obstructions (§5, §22) | **Required layers by deployment type** |
| 1 | Strategy pick (5) | `_get_strategy()` | `AerialStrategy` | Raises "not yet ported" | Register `UndergroundStrategy` (flagged) |
| 2 | Road processing (10) | `process_roads`, auto-noding | Centreline topology | Same topology, **plus** width, carriageway, side corridors and corridor IDs (§6) | **`prepare_network(roads, topo, layers)`**. Aerial: no-op |
| 3 | Homepass assignment (25) | `assign_homepasses_to_roads` | Homepass → nearest **road** (both sides of a road together) | Homepass → **corridor** (road + side + connected-corridor ID), frontage-aware (§8.1–8.2) | **`service_unit_for(homepass)`**. Aerial: the road ID (today's key) |
| 4 | FAT generation and balancing (40–45) | `generate_fats`, `_rebalance_fats_for_capacity` | FATs grouped **per road**. Side is only used to offset the FAT (`_offset_point_by_side`) | FATs grouped **per corridor**. Controlled under-utilisation per isolated corridor (§8.3) | Same functions, keyed on the **service unit** from row 3. Aerial key unchanged |
| 5 | Routing graph (48) | `CableRouter(layers['road'], …)` | Road-centreline graph | Corridor/duct graph. Crossing edges only at allowed or surveyed crossings (§6.2, §11) | **`build_routing_graph(...)`**. Aerial: today's `CableRouter` |
| 6 | Cascade, FDT, wings, repair (50–80) | `create_fat_cascade`, `generate_fdts`, `assign_wings_per_fdt`, `repair/*` | Distances via router and oracle | **No logic change.** Measuring on the row 5 graph makes the 150/250 m limits "along feasible routes" (§8.2) automatically | none |
| 7 | Structure snapping (85) | `strategy.load_structures`, `augment_structures`, `snap_to_structures` | Poles (+ proposed poles, gated on `AERIAL`) | Survey chambers + existing chambers + proposed (§7, §9). `augment_structures` is **already** called when present | Existing hook |
| 8 | B2B routing (95) | `strategy.route_cable(fdts, router, logger, profile=…)` | PCC/legacy road routing | Same algorithms on the row 5 graph, then ducts and capacity (§10) | Existing hook. **Signature must accept `profile`** (the desktop version doesn't) |
| 9 | Closures | `generate_closures(..., pole_layer=layers['pole'])` | Uses poles | Chambers instead of poles | **Pass the strategy's structures, not `layers['pole']`** |
| 10 | Pole hardware and tags | gated `AERIAL/HYBRID` | Runs | Skipped (already gated) | none |
| 11 | Drops | `route_fat_to_homepasses`, `validate_drop_cable_constraints` (length only) | Drops may cross a road (overhead) | Drops **must not** cross roads. Drop routes stay inside the corridor (§8.4) | **`validate_drops(...)`**. Aerial: today's length check only |
| 12 | Optical trace | `build_optical_paths` | Runs if `optical_enabled` | Same. The plan wants it for both (§13.5) | none (shared) |
| 13 | Output layers | `_build_output_layers` + `strategy.create_extra_output_layers` | No extras | Chambers, ducts, duct-ways, crossings, corridors, road widths (§25) | Existing hook |
| 14 | BOQ | `populate_output_layers(..., layers['pole'], ...)` called **directly**. Aerial accessories gated | Pole BOQ + accessories | Civil BOQ (§18). `_build_underground_boq` exists but **`strategy.build_boq()` is never called** | **Call `strategy.build_boq()`**, or add `extend_boq()`. Stop reading `layers['pole']` unconditionally |
| 15 | Validation layer, summary | shared | Runs | Runs, plus survey and civil issues (§17) | none |

**What this means.** Rows 2–5 and 11 are the new seam. Every one of them has an aerial implementation that is
literally today's code. Rows 6, 10, 12 and 15 need no change. The plan's "existing logic preserved" (§26) becomes a
precise, testable claim: *with `deployment_type=aerial`, rows 2–5 and 11 return exactly what they return today*,
proven by the aerial golden hash.

---

## 3. Where the plan's sections land in the code

| Plan phase | Lands in | Touches shared aerial code? | Note |
|---|---|---|---|
| 1 Survey import and connectivity | New `engine/survey/` (parser, validator) + `UndergroundStrategy.load_structures` (row 7) + upload route (row 0) | No | Replaces the desktop `_load_existing_ug_structures` (a `QgsProject` lookup) with uploaded survey and existing-chamber layers |
| 2 Road intelligence and corridors | `prepare_network` + `build_routing_graph` (rows 2, 5). `RoadSegment` gains `width_m`, `width_source`, `confidence` | **Yes (domain only)**: the new `RoadSegment` fields are optional and unused by aerial | Width parsing reads attributes on the road layer that aerial ignores |
| 3 Existing civil infrastructure | `UndergroundStrategy` + capacity model. Persisted inventory = **`net_ducts` (`subduct_count`) / `net_cable_ducts` / HANDHOLE and MANHOLE assets** in `app/modules/network` | No | Don't build a third inventory model (`opsyn-gis-lifecycle` §1). "Blocked ways" and "reserved ways" are new fields there |
| 4 Customer allocation | `service_unit_for` (row 3) feeding `generate_fats` (row 4) + `validate_drops` (row 11) | **Yes (most risky)**: `homepass_assignment.py` and `fat_generation.py` are shared | Change only the grouping **key**. Aerial passes the road ID, as today. The road-facing building logic (`_road_side`, `_line_intersects_buildings`) is reused, not forked (§8.1) |
| 5 Civil expansion | `UndergroundStrategy.route_cable` / ducts / crossings (row 8) + `place_ug_structures` (already ported) | No | The ported `place_ug_structures` is called with `topo=None` in the desktop flow, so triggers 2–3 never fire. Pass `topo` |
| 6 Cost | New cost step after row 8, before row 14 | No | Reuse the existing product catalogue and price lines (`/catalogue`, design BOQ pricing) rather than a parallel catalogue |
| 7 Optical | Row 12 (shared, already exists) | **Yes (shared)** | Already applies to both. Underground only feeds it cable lengths from the duct routes |
| 8 BOQ | Row 14 via `strategy.build_boq` | **Yes (wiring)** | Aerial `build_boq` must produce exactly today's rows (golden) |
| 9 GUI | `FttxConfigFields.tsx` (shared by wizard + Auto-design drawer), wizard upload step, results map styles | Shared form | Replace the hard-coded `unavailableDeployments` lists with a server "capabilities" response |

---

## 4. Conflicts between the plan and current code (decide before building)

| # | Current code | Plan | Recommendation |
|---|---|---|---|
| C1 | `ug_installation_method` default **`direct_buried`** | Conventional pulling is the default. Direct burial is never auto-selected (§12.3) | Change the default to `pulling`. Existing configs keep what they saved |
| C2 | `ug_spare_capacity_pct = 20` | 25 %, rounded up (§10.3) | Default 25. Use `ceil` |
| C3 | `ug_routing_mode = strict / assisted` | Design modes Existing / Expansion / Greenfield (§3) + a separate optimisation profile (§4) | Add `ug_design_mode` (`existing`, `expansion`, `greenfield`). Map legacy `strict` → `existing` and `assisted` → `expansion` in `config_io`. Add `ug_optimisation_profile` |
| C4 | `ug_existing_handholes_layer` / `_manholes_layer` are **layer-name strings** (a desktop `QgsProject` lookup) | Survey file + existing infrastructure layers (§22) | Replace with upload layer keys (`survey`, `handhole`, `manhole`), as the design module already has (`design/models.py` `INPUT_LAYERS`) |
| C5 | Design module import keywords (`design-import-keywords`) classify an imported structure as **new or existing** | Survey keywords encode **topology and capacity** (§5.3) | Keep both, with distinct jobs: import keywords decide existing/new, survey keywords decide connectivity and capacity. The parser must not reinterpret import-keyword fields. Write a test for a file that carries both |
| C6 | Duct occupancy = SQLite GeoPackage ledger (`DuctOccupancyLedger`, path from config) | Duct capacity per segment (§10), tenant data | Replace it with the tenant-scoped Postgres inventory (`net_ducts` / `net_cable_ducts`). Remove the file ledger from the web path (see S1) |
| C7 | Desktop `UndergroundStrategy.load_structures` docstring says it runs **before** FAT generation. The web pipeline calls it at 85 % | Chambers can host splitters (§9.2 "adjust splitter placement to use existing chambers") | Existing chambers must be known **before** FAT placement. Load them in `prepare_network` (row 2) and keep the row 7 call for snapping and proposed chambers |
| C8 | `UNDERGROUND = ("handhole", "manhole")` in `design/auto_design.py`: uploaded chambers are skipped with a note, and non-aerial runs are refused (422) | Reuse existing chambers (§3.1) | When the deployment type is underground, pass chambers to the engine. Existing **live** HANDHOLE/MANHOLE assets are *referenced*, never copied, the same way live poles already are |

---

## 5. How "choose Aerial or Underground" should work end to end

1. **One switch.** `deployment_type` on the run config. Omitted means `aerial`, so every existing run and
   saved config behaves as today.
2. **Server capability flag.** A new setting, `FTTX_UNDERGROUND_ENABLED` (default `false`), and a small read
   endpoint (or a field on an existing one) returning `available_deployments`. Both the wizard and the Auto-design
   drawer read it instead of the hard-coded `unavailableDeployments` / `UNAVAILABLE` lists. Underground can then
   ship dark and be switched on per environment.
3. **Required layers follow the switch.**
   - `aerial` requires `{road, homepass, pole}`.
   - `underground` requires `{road, homepass}`. `survey`, `handhole`, `manhole`, `building` and `obstruction` are
     optional, and a survey is required in `existing` mode.

   The run's `ready` state is recomputed whenever the deployment type or the uploads change. Today it is only
   recomputed on upload.
4. **Changing the type on a draft run** keeps the uploads but re-evaluates readiness. Changing it after
   execution is refused (status 409, the existing rule). To try the other type, use `rerun` with
   `config_overrides.deployment_type`, which the existing rerun endpoint supports.
5. **Execution rejects** an underground run when the flag is off. The check runs in the API (409) and again in
   the worker, so a queued run can't slip through after the flag is turned off.
6. **Results.** The same `results` contract applies. Underground adds layer keys (`ug_chambers`, `ug_ducts`,
   `ug_crossings`, `ug_corridors`, `road_widths`), plus civil BOQ rows in the existing `boq_rows`. The aerial result
   shape is unchanged.
7. **Design module path.** `run_config()` accepts underground when the flag is on. `build_run_inputs()` passes
   chambers through. `apply_output()` maps chambers and ducts into the design working set as HANDHOLE/MANHOLE and
   duct features, with reuse references to live assets.

---

## 6. Security items the integration itself creates

| # | Finding (observed) | Why it matters once underground is enabled | Required fix and test |
|---|---|---|---|
| **S1 (critical)** | `config_from_dict` accepts **any** `FTTXConfig` field from the API, including `occupancy_gpkg_path`. For underground, drainage and hybrid, `run_fttx_design` calls `DuctOccupancyLedger(path).open()` → `sqlite3.connect(path)`, then `save_routes()` writes rows. Today this is unreachable only because `_get_strategy()` raises first. The UI disables the field, but the API doesn't. | Any `fttx_designer.edit` user could make the worker **create or write a SQLite file at any path it can write**. A shared path would also mix tenants' duct data. **Denylist done 2026-11-27.** `config_io.SERVER_ONLY_FIELDS` now refuses any non-empty `occupancy_gpkg_path` in `config_from_dict`. Every config path goes through it: create and update → 400, rerun and design → 422, and the worker fails the run. Tests: `tests/unit/test_fttx_config_server_only_fields.py`. **Still open:** replace the file ledger with Postgres (C6). |
| S2 | The `deployment_type` change on `PUT …/config` doesn't recompute readiness | A run could become `ready` for underground with only aerial-shaped uploads, or the reverse | Recompute in the same transaction. Test both directions |
| S3 | Hard-coded UI availability lists | The UI is not a control. An underground run can be POSTed directly | Enforce the flag server-side at create, config update, execute and inside the worker (§5.5). Test each with the flag off |
| S4 | New hooks run inside the shared pipeline | An underground stage that hangs or explodes is now inside the same worker as aerial | Every new hook calls `_update_progress` (which checks cancellation) at its boundaries, and runs under the existing Celery time limits. Cover with SEC-RES-01/02 |
| S5 | `apply_output` writing underground features into a design | Cross-tenant reuse references to live chambers | Reuse lookup is tenant-scoped with `opsyn_app`-role tests, as for live poles |

---

## 7. Recommended Phase 0.5 — "Switch and seam" (before plan Phase 1)

**Scope**
1. Add the new hooks from §2 (rows 2, 3, 5, 11, 14). `AerialStrategy` implements each with today's code, moved
   unchanged.
2. Make every unconditional `layers['pole']` read deployment-aware (rows 9 and 14). Aerial still passes the pole
   layer.
3. Call `strategy.build_boq()` (row 14). The aerial version calls exactly what the pipeline calls today.
4. Add the `UndergroundStrategy` skeleton behind `FTTX_UNDERGROUND_ENABLED`:
   - it accepts `profile`
   - it routes B2B like aerial on the road graph
   - it places proposed chambers with `place_ug_structures(topo=topo)`
   - it emits `ug_chambers` and `ug_ducts`
5. Make the required layers depend on the deployment type, add the capability endpoint, and have the UI read it.
6. Fix S1 (denylist), S2 and S3.
7. Resolve defaults C1–C3 in config.

**Exit gate**
- The aerial golden hash is identical.
- `fttx-consistency.e2e.ts` and `design-runs.e2e.ts` are green and unchanged.
- An underground run on F01 with the flag on completes, with proposed chambers and ducts.
- With the flag off, it is refused at every entry point.
- The S1 test passes.

After this step, plan Phases 1–9 each replace one skeleton piece, and each phase's E2E runs through the real user
switch.

---

## 8. Additions to the test plan (`underground_e2e_test_plan.md`)

| ID | Layer | Given / When / Then |
|---|---|---|
| INT-01 | L4 | Aerial run with `deployment_type` **omitted** = aerial with it **explicit**. Both match the golden hash |
| INT-02 | L2 | Draft run: road + homepass uploaded, no pole. `aerial` → `layers_pending`. Switch to `underground` → `ready`. Switch back → `layers_pending` |
| INT-03 | L2 | Underground run that also has a pole layer uploaded → poles are ignored. No pole hardware or tags in the BOQ. Pole BOQ count is 0 |
| INT-04 | L2 | `rerun` of a completed aerial run with `config_overrides.deployment_type=underground` → a new run, the source run untouched, both results stored independently |
| INT-05 | L2 | Flag off: create, config update, execute, and a queued task picked up after the flag flips → each refused, the run ends `failed` with a clear message, no output row |
| INT-06 | L2 | Design module: an underground auto-design with uploaded handholes passes them to the engine. A live HANDHOLE asset is referenced, not copied (inventory row count unchanged) |
| INT-07 | L1 | Each new hook on `AerialStrategy` returns output identical to the pre-refactor call (hook-level characterisation tests, written in Phase 0 before the code moves) |
| INT-08 | L3 | Wizard: choose Underground → the pole upload is no longer required, the underground fields appear, and the choice persists after a reload. Choose Aerial again → poles required again |
| SEC-PATH-01 | L5 | `occupancy_gpkg_path` (and any other server-only field) in a create, config or rerun payload → 400. No file is created anywhere the worker can write |
