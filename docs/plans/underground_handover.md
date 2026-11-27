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
