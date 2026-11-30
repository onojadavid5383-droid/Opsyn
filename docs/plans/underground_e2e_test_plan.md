# Underground Auto-Design — Behavioural End-to-End Test Plan

**Companion to:** `docs/plans/underground_implementation_plan.md` (the "plan"; section numbers below are its own)
**Written:** 2026-11-27, against commit `1982088` of OpSyn-V1.1-main
**Scope:** one behavioural E2E test suite per implementation phase (0–9), the skill each phase should be built and
reviewed with, and the security tests that must pass for each phase

Every phase gate in this document is a **hard gate**. The plan already says (§26) that a phase is not complete just
because it runs without errors. In this document that means: each test named under a phase passes on the test stack,
and the evidence (command, output, test counts) goes into that phase's report.

---

## 1. What exists today (observed, re-verify before relying on it)

| Area | Observed at `1982088` | Consequence for testing |
|---|---|---|
| Engine | `backend/app/modules/fttx_designer/engine/` is a port of the QGIS script. `strategies/underground.py` ports only `place_ug_structures`, `route_duct_segments(_with_ledger)` and `_build_underground_boq`. `_load_existing_ug_structures` and the `UndergroundStrategy` class are **not** ported. | Phases 1–5 build the real underground path. The aerial path is the regression baseline. |
| Pipeline | `pipeline.py:147` raises for `underground`, `drainage` and `hybrid` ("not yet ported"). | Until a phase registers the strategy, an underground run must still fail with that clear message, not half-run. |
| Wizard | `FttxDesignerWizardPage.tsx:148` passes `unavailableDeployments={['underground','drainage','hybrid']}`. | Browser E2E for underground is only possible from Phase 9. Phases 1–8 are tested end to end through the REST API. |
| API | `/fttx-designer/runs` create → `/layers/{key}` upload (JSON body; keys `road, homepass, pole, building, pickup`) → `/execute` (Celery) → `/status` → `/results` → `/ded-report`. Gates are `fttx_designer.view` / `fttx_designer.edit`. Another tenant's run returns 404. | This is the black-box path that every phase's E2E drives. |
| Tenancy | `fttx_design_runs`, `_layers` and `_outputs` are RLS FORCEd with the 0107-shape `tenant_isolation` policy (migration 0085). | Every new table (survey records, catalogues, alternatives, approvals) must match this, and tests must prove it with the restricted `opsyn_app` role. |
| KML/KMZ | Only **export** exists (`app/modules/design/kmz.py`). There is **no** KML/KMZ parser. | Phase 1 opens a new untrusted-XML, untrusted-ZIP attack surface. It is the highest-risk new code in the plan. |
| Archive safety | `app/modules/infrastructure/xlsx_safety.py` has `read_upload_capped`, a zip-bomb ratio check, an entry cap and a DTD/ENTITY ban. | Reuse it, or extract a shared `archive_safety` module, for KMZ. Don't write a second weaker one. |
| OSM | The backend makes no outbound OSM/Overpass call. Roads are uploaded GeoJSON. | If Phase 2 adds an OSM fetch, it adds an SSRF and egress surface (see SEC-NET). |
| Size caps | nginx `client_max_body_size 25m`. `FTTX_MAX_RUN_HOMEPASSES` (15,000) is enforced in `design/auto_design.py:247`. I did not see it in the standalone `fttx_designer` router's upload or execute path. | Phase 0 must confirm this. If it is really missing, it is a pre-existing DoS gap (SEC-RES-03). |
| Approval | Only `view` and `edit` permissions exist. Nothing can approve a "final" design. | Phases 7–9 need an `approve` permission and separation of duties (SEC-AUTHZ-04). |
| Test harness | Backend: `backend/tests/{unit,integration,e2e}`, with PostGIS DB tests run on the separate `opsyn-mr-ci` stack (see §3). Browser: `frontend/playwright.config.ts`, `frontend/e2e/*.e2e.ts`, `workers: 1`, against a `vite build` preview. `fttx-consistency.e2e.ts` already drives the FTTx wizard. | All new suites reuse these harnesses. No new test framework. |

---

## 2. Test layers and evidence rules

| Layer | Tool and location | What it proves | Runs on |
|---|---|---|---|
| **L1 Engine behaviour** | pytest, `backend/tests/unit/fttx_underground/` | Each engine module's behaviour on hand-built fixtures, with expected values computed independently in the test (geodesic formula or hand arithmetic), never by calling the code under test | Any machine |
| **L2 API journey (the phase E2E)** | pytest + httpx `AsyncClient`, `backend/tests/integration/test_ug_phase<N>_journey_db.py` | Create run → upload → execute (Celery eager or real worker) → poll → results, asserting **persisted DB state and API output** | `opsyn-mr-ci` test stack, real PostGIS |
| **L3 Browser journey** | Playwright, `frontend/e2e/ug-*.e2e.ts` | A user clicks through and the result **survives a reload** | Dev stack (Phase 9; earlier only where a phase adds UI) |
| **L4 Aerial regression** | pytest golden test, `backend/tests/integration/test_aerial_golden_db.py` | Aerial outputs are unchanged from the Phase 0 baseline | `opsyn-mr-ci` |
| **L5 Security** | pytest (`test_ug_security_*`) + Playwright negative specs + `security-review` skill pass | The SEC-* cases in §5 and in each phase | `opsyn-mr-ci` and dev stack |

**Evidence rules** (from `.claude/skills/opsyn-gis-lifecycle/SKILL.md` §7, applied here):

1. Assert DB rows or API JSON. A toast or a log line is never evidence.
2. Geometry, constraints, RLS and migrations are tested on real PostGIS, never mocks.
3. Tenancy tests connect as `opsyn_app` (`OPSYN_TEST_APP_DATABASE_URL`). A superuser bypasses RLS, so a superuser pass proves nothing.
4. Expected lengths use `::geography`, or a stated projected CRS such as EPSG:32631 for the Lagos fixtures. Never raw 4326 degrees.
5. Determinism: every L2 journey runs twice on the same inputs and asserts identical output hashes (plan §24, "deterministic processing").
6. Every negative test asserts what did **not** happen as well as the error (no row written, no chamber fabricated, run not approved).

---

## 3. How to run

**Backend tests.** Run on the separate test stack, never in the dev backend container: `conftest.py` commits a seed into whatever `DATABASE_URL` points at.

```powershell
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests sh -c "alembic upgrade head && python -m scripts.prepare_network_gis_test_db && pytest tests/unit/fttx_underground tests/integration/test_ug_phase1_journey_db.py -q -p no:cacheprovider -rfEs"
```

```powershell
docker compose -p opsyn-mr-ci -f docker-compose.test.yml stop
```

After engine edits on the dev stack, restart the workers (they don't hot-reload):

```powershell
docker compose restart celery celery-beat
```

**Browser tests.** Run from `frontend/`:

```powershell
npx playwright test e2e/ug-
```

---

## 4. Shared fixtures

### 4.1 UG-REF behavioural fixture pack

The fixtures live in `backend/tests/fixtures/underground/`. Each one is a road GeoJSON, a homepass GeoJSON, an optional building GeoJSON and a survey `.kml`/`.kmz`, plus an `expected.json` written by hand.

- **Location:** Lagos (lng ≈ 3.430, lat ≈ 6.450), where the existing E2E fixtures already live.
- **Measurements:** in EPSG:32631, so lengths can be checked by hand.
- **Corridor setback:** 1 m unless the fixture says otherwise.
- **Tenants:** tenant **T1** owns every fixture. A second tenant, **T2**, exists only for negative tests.

| ID | Shape | Key facts the test checks |
|---|---|---|
| F01 Straight sequence | One residential road R1, 400 m east–west, no `width` tag. Chambers `HH-R01-L-001…005` every 80 m on the north side. `001` has `WAYS=4`, `003` has `NEXT_WAYS=2`. | Width 6 m (class default, source=`class_default`). Corridor offset 6/2+1 = **4 m**. 4 inferred segments of 80 m ±0.5 m. Ways: 4, 4, 2, 2. |
| F02 Missing number | As F01 without `003`. | One `MISSING_SEQUENCE` warning naming `R01-L-003`. **No chamber 003 in any output.** (D1 decides whether `002→004` is inferred.) |
| F03 BREAK | F01 with `BREAK` on `003`. | No `003→004` segment. `001→003` and `004→005` exist. |
| F04 Explicit branch | F01 plus road R2 north from x=160, chambers `HH-R02-L-001…002`. `003` has `CONNECT=HH-R02-L-001:4`. | Segment `R01-L-003 → R02-L-001`, 4 ways, `confirmed`. No implied link between R01 and R02 anywhere else. |
| F05 Crossing | F01 plus `HH-R01-R-001…005` on the south side. `R-003` has `CROSS=HH-R01-L-003:2`. A `NO_CROSS` placemark sits at x=240. | Exactly one crossing (at x=160, 2 ways). No route crosses at x=240. |
| F06 T-junction | R1 + R3 meeting at a T. Demand on all three corners. | Corridors go round the corner with no crossing. Corridor IDs: 3 distinct. |
| F07 Crossroads | Two crossing residential roads. | 4 corridor IDs. The intersection alone creates no connectivity (§6.3). |
| F08 Roundabout | A 4-arm roundabout, OSM `junction=roundabout`. | The outer-ring corridor is continuous. No corridor runs through the central island. |
| F09 Divided carriageway | Motorway, 2 one-way ways 20 m apart. | Width 14 m per carriageway. The median is not a corridor. Each carriageway gets its own corridor IDs. |
| F10 Width hierarchy | 6 road segments: `width=7.5`, `width="7.5 m"`, `est_width=9`, `lanes=3`, none (tertiary), plus a manual override. | Width and `width_source` per segment: 7.5/osm_width, 7.5/osm_width (unit parsed), 9/est_width, 3×lane_width/lanes, 8/class_default, override/manual. A confidence value is recorded for each. |
| F11 Odd chamber | F01 with `004` placed 25 m from the road. | The coordinates are preserved **byte-for-byte**. An `AMBIGUOUS_ROAD_ASSOCIATION` warning is raised. |
| F12 Isolated corridor | A cul-de-sac corridor with 3 homepasses that can't reach other corridors without crossing a road, plus 30 homepasses elsewhere. | One FAT with 3 customers, flagged `CONTROLLED_UNDERUTILIZATION` with a reason. Zero drop crossings. |
| F13 Partial coverage | Chambers only on the north side. 8 homepasses on the south side. | One consolidated crossing. New infrastructure only where there is demand, not along the whole south side (§14). |
| F14 Sparse demand | 2 homepasses 600 m from the nearest infrastructure. | Served, and flagged `HIGH COST PER HOMEPASS`. Never silently excluded. |
| F15 Optical over-budget | A feeder long enough to exceed the configured OLT/ONU budget by 1 dB. | Preliminary validation passes with a warning. **Final validation is rejected.** |
| F16 Shared trench | Two cables share 120 m of trench and one chamber. | BOQ trench 120 m counted once. Duct-way length = 120 × ways used. Chamber counted once. |
| F17 Aerial golden | An existing aerial run's inputs (same shape as `FTTX_E2E_INPUTS`) frozen at Phase 0. | Outputs hash-identical to the Phase 0 baseline (see the L4 note in Phase 0). |
| F18 Scale | 15,000 homepasses, 600 chambers (generated deterministically by seed). | Finishes within the time budget set in Phase 0. Memory stays under the worker limit. |

### 4.2 Hostile-input pack (M-series)

The hostile inputs live in `backend/tests/fixtures/underground/hostile/`. Each file is the smallest one that triggers its case. Generate the zip bombs at test time; don't commit them.

| ID | File | Must result in |
|---|---|---|
| M01 | KML with `<!DOCTYPE … <!ENTITY xxe SYSTEM "file:///etc/passwd">` | 400 `DTD/entity not allowed`. No file is read. |
| M02 | "Billion laughs" nested entities | 400 before expansion. Worker memory stays flat. |
| M03 | KMZ, 10 KB compressed → 2 GB (zip bomb) | 400 `unsafe compression ratio` / `expands to more than`. |
| M04 | KMZ entry named `../../app/x.py` or `/etc/x`, or a symlink entry | 400. **Nothing is written to disk.** |
| M05 | KML `<NetworkLink><href>http://169.254.169.254/…</href>` and `<Icon><href>file:///…` | The links are ignored and listed as `IGNORED_EXTERNAL_REFERENCE`. **No outbound request** (assert with a request-recording stub or a network-namespace check). |
| M06 | A KMZ inside a KMZ, nested 5 deep | Only the top-level `doc.kml` is read. Nested archives are rejected or ignored. |
| M07 | 2,000,001 placemarks, or a 26 MB body | 413 at nginx or the app cap. No partial import. |
| M08 | Coordinates `NaN`, `inf`, lat 91, lng 181, or an empty `<coordinates>` | A per-placemark critical issue naming the placemark. Nothing is stored for it. |
| M09 | Placemark name `<img src=x onerror=alert(1)>` and a description with a `<script>` | Stored as text. Rendered escaped in the map popup, wizard tables, DED .docx and BOQ (asserted in Phase 9 L3). |
| M10 | Name or keyword value `=HYPERLINK("http://x","y")`, `+cmd`, `@SUM` | The exported CSV/XLSX cell is neutralised (prefixed `'`) (Phase 8). |
| M11 | Homoglyph or zero-width names: `HH-R01-L-00l`, `HH‐R01` (U+2010), `HH-R01​-L-001` | Either normalised under a documented NFKC + whitelist rule and reported as INFO, or rejected as `INVALID_NAMING`. **Never** silently treated as a different, valid sequence. |
| M12 | `.kmz` that is actually a PE/PDF, or `.kml` in UTF-16 or Latin-1 | Magic-byte check → 400. Declared encodings are honoured or rejected, never mis-decoded into names. |
| M13 | `CONNECT=` pointing at a chamber in **another tenant's** survey or run, or at a nonexistent ID | `MISSING_CONNECTION_TARGET`. Never resolved across tenants. |
| M14 | Keyword values out of range: `WAYS=-1`, `WAYS=10000`, `OCCUPIED=5` on `WAYS=4`, `BLOCKED=abc` | `INVALID_KEYWORD` / `INVALID_OCCUPANCY` critical. No negative available ways ever stored. |

---

## 5. Security baseline (every phase repeats these against whatever it adds)

Each phase's security list (§6) names which baseline items it must re-run against its **new** endpoints, tables, files and outputs.

| ID | Control | Test |
|---|---|---|
| **SEC-AUTHN-01** | Every new endpoint requires a valid token | Call it with no token, an expired token and a tampered token → 401 in the standard error envelope. No body leaks. |
| **SEC-AUTHZ-01** | Read endpoints need `fttx_designer.view`, writes need `.edit` | A user lacking the permission → 403. A view-only user can't upload, execute, edit catalogues or approve. |
| **SEC-AUTHZ-02** | No IDOR | T2 uses T1's run, survey, catalogue, alternative or BOQ ID on **every** route → 404, identical to "missing" (matches `_get_run_or_404`). |
| **SEC-AUTHZ-03** | Status machine is server-enforced | Uploading to a `running`/`completed` run → 409. Executing a non-`ready` run → 409. Editing an approved design → 409. |
| **SEC-AUTHZ-04** | Separation of duties for **final** approval (new `fttx_designer.approve`) | The designer who executed the run can't approve it. Approval requires the permission, the run's current version token (a stale one → 409) and zero unresolved criticals. |
| **SEC-TENANT-01** | New tables get `tenant_id` + FORCE RLS + the 0107-shape policy | Migration test, plus `opsyn_app`-role read/write across tenants returns 0 rows / is refused. Use the `test_tenant_sweep_db.py` pattern and add the new tables to the sweep. |
| **SEC-TENANT-02** | The worker sets tenant context | The Celery task writes outputs under the run's `tenant_id`, through the tenant-scoped session (not a superuser one). Test: run the T1 task with the GUC unset → it fails closed. |
| **SEC-INPUT-01** | Every upload is size-capped *before* parsing | Cap + 1 byte → 413. The capped-read helper is used (no unbounded `await file.read()`). |
| **SEC-INPUT-02** | Geometry is validated at entry | Invalid, empty or wrong-type geometry → a per-feature issue. `ST_IsValid` is enforced on stored geometry. |
| **SEC-INPUT-03** | Config is whitelisted | Unknown config keys and wrong types → 400 (the `config_from_dict` path). Enum values validated. Numeric ranges bounded (spacing > 0, reserve 0–100 %, ways 1–64). |
| **SEC-RES-01** | Run time and memory limits | Celery `soft_time_limit`/`time_limit` are set for the task. An F18×3 run stops cleanly as `failed` with a clear message and leaves no stuck `running` row. |
| **SEC-RES-02** | Cancellation is honoured mid-phase | Cancel during each new long stage → `cancelled` within N s (N set in Phase 0). |
| **SEC-RES-03** | Homepass/chamber/road caps | More than `FTTX_MAX_RUN_HOMEPASSES` → refused at execute. Equivalent caps are added for chambers and road segments. |
| **SEC-RES-04** | Concurrency per tenant | One tenant can't queue more than K simultaneous runs (K from config). Extra runs → 429 or queued, never a worker pile-up. |
| **SEC-OUT-01** | Output encoding | User-supplied strings (names, descriptions, keywords, catalogue labels) are escaped in React, map popups (MapLibre `setHTML` is **forbidden** for user data), `.docx`, `.kmz` export (`_xml_value`) and PDF. |
| **SEC-OUT-02** | Spreadsheet formula injection | Cells starting with `= + - @ \t \r` are neutralised in every CSV/XLSX export. |
| **SEC-OUT-03** | Error hygiene | 4xx/5xx bodies use the standard error envelope, with no stack traces, SQL, file paths or other tenants' identifiers. The run `log` endpoint redacts filesystem paths and secrets. |
| **SEC-AUDIT-01** | Audit trail | Survey upload, catalogue change, execute, approve, reject and BOQ export each write an audit row (who, tenant, run, before→after hash), using the existing `app/modules/audit` service. |
| **SEC-INTEG-01** | No fabricated confirmed data (plan §2.6, §23) | A property test: across all fixtures, every `confirmed` segment or chamber traces back to a surveyed placemark with `CONFIRMED`/`CONNECT`/`CROSS`. Count of untraceable confirmed records = **0**. |
| **SEC-INTEG-02** | Survey immutability (§17.2) | Surveyed coordinates, confirmed connectivity, physical capacity, condition and occupancy are byte-identical between the stored survey and every output. |
| **SEC-NET-01** | Egress (only if any phase adds outbound calls) | Allow-list of hosts (e.g. the configured Overpass endpoint). No user-controlled URL. Timeouts and response-size caps. Private and link-local IPs blocked after DNS resolution. Test with a DNS-rebinding stub. |
| **SEC-SUPPLY-01** | New dependencies | Any new parser library (e.g. `defusedxml`, `fastkml`, `lxml`) is added to the hash-locked `requirements*.txt` and pip-audit clean. `lxml` is used only with `resolve_entities=False, no_network=True`, or through `defusedxml`. |
| **SEC-SECRETS-01** | No secrets in fixtures or logs | No API keys in fixtures. Overpass and tile endpoints come from settings. Secret-scan the diff. |

---

## 6. Phase-by-phase plans

Each phase lists:

- **Skill assignment:** primary skill(s), supporting skills, and why.
- **Behavioural E2E:** scenarios written as Given / When / Then, at layer L2 unless marked.
- **Security tests:** phase-specific cases plus the baseline items to re-run.
- **Exit gate:** what must be true before the next phase starts.

> **Skill availability note.** `opsyn-gis-lifecycle`, `supabase-postgres-best-practices`, `systematic-debugging`,
> `verification-before-completion`, `webapp-testing` and `frontend-design` are installed in `.claude/skills/`.
> `opsyn-implementation-orchestrator` and `fullstack-contract-integrator` are only stored under
> `docs/plans/opsyn-implementation-orchestrator/`. Copy them to `.claude/skills/` before a session can load them.
> `security-review`, `code-review`, `simplify`, `run`, `xlsx`, `docx`, `pdf` and `dataviz` are session-level skills.

### Phase 0 — Existing system audit

**Skills**
- **Primary:** `opsyn-implementation-orchestrator` (phase boundaries, deliverable discipline).
- **Supporting:**
  - `opsyn-gis-lifecycle`: record the current invariants.
  - `security-review`: baseline threat surface of the FTTx router and task.
  - `verification-before-completion`: the baseline must actually be captured, not described.
- **Why:** this phase produces no features. It produces the facts every later gate is measured against.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P0-E01 | **Given** F17 (aerial golden inputs) **when** the run is executed twice through the API **then** both `results` payloads hash-identical, and the hash is saved as the L4 baseline. **Built:** `backend/tests/unit/test_aerial_golden_baseline.py`, with references in `backend/tests/fixtures/fttx_baseline/aerial_<variant>.json`. Each reference holds the hash plus layer counts, BOQ rows and the optical summary. The input is the dense-grid fixture, not F17, which needs a saved export that isn't in the repo. |
| P0-E02 | **Given** a run with `deployment_type=underground` **when** executed **then** it fails with the existing "not yet ported" message, status `failed`, and writes no output row. This becomes the "underground isolated" baseline that later phases replace deliberately. |
| P0-E03 | **Given** the existing `place_ug_structures` and `route_duct_segments` **when** called on F01 roads **then** record the current behaviour (counts, IDs `HH-0001…`, spacing), so later phases can show what they changed and why (plan §26 "existing logic preserved"). |
| P0-E04 | **Given** F18 aerial-equivalent inputs **when** executed **then** record wall time, peak RSS and stage timings (`perf_logger`). These set the performance and SEC-RES budgets. |
| P0-E05 | Inventory test: list every hardcoded underground parameter (`ug_spacing_m=80`, `ug_spare_capacity_pct=20` vs the plan's 25 %, `CORRIDOR_ANGLE_THRESHOLD`, `TOPOLOGY_SNAP_TOLERANCE`). A unit test asserts that each one is read from config, failing where it is still a literal. That gives Phase 3/5 a list to burn down. |

**Security**
- P0-S01: Confirm or refute that `FTTX_MAX_RUN_HOMEPASSES` is not enforced on the standalone `/fttx-designer/runs/{id}/execute` path. If it isn't, file it as a pre-existing finding with a failing test.
- P0-S02: Confirm the Celery task's time limits and memory bounds. Record the values.
- P0-S03: Run the `security-review` skill over `fttx_designer/` and `tasks/fttx_design_run.py`. The findings list becomes the Phase 0 security baseline.
- Re-run: SEC-AUTHZ-02 and SEC-TENANT-01 on the three existing FTTx tables, as a regression anchor.

**Exit gate.** The golden hash is committed. The audit document lists the dependencies between the aerial and underground paths. The parameter inventory test exists and fails only on the known literals. Every P0-S finding is triaged.

---

### Phase 0.5 — Switch and seam (added; see `underground_aerial_integration_analysis.md`)

This phase makes `deployment_type` a working Aerial/Underground choice. Aerial stays byte-identical. The new engine hooks are added, the pole layer stops being required for underground, and a minimal underground strategy is registered behind the `FTTX_UNDERGROUND_ENABLED` server flag.

**Skills.** Primary: `opsyn-implementation-orchestrator`, because this is a refactor of shared code with regression protection. Supporting: `systematic-debugging`, `security-review` (for S1), `code-review` at `high` effort before merge, and `webapp-testing` for INT-08.

**Tests.** INT-01 … INT-08 and SEC-PATH-01 from that document's §8. The L4 aerial golden must stay identical.

**Exit gate.** The same as §7 of the integration analysis.

---

### Phase 1 — Survey import and connectivity foundation

**Skills**
- **Primary:** `security-review` (the KML/KMZ parser is the largest new attack surface) **together with** `opsyn-gis-lifecycle` (geometry validated at entry, connectivity explicit, never implied).
- **Supporting:**
  - `supabase-postgres-best-practices`: if survey records are persisted as tables.
  - `systematic-debugging`: parser-precedence failures.
  - `verification-before-completion`: the gate.
- **Why:** correctness and safety of untrusted input dominate this phase.

**Decisions to fix before writing tests**
- **D1:** after a missing sequence number, is `002→004` an inferred segment or not? The plan only says "warning without fabricated chamber".
- **D2:** keyword precedence. Suggested order: segment-explicit `CONNECT`/`CROSS` > chamber `NEXT_WAYS` > route `WAYS` > config default.
- **D3:** where the survey file is uploaded. Recommended: a new layer key `survey` using multipart upload, not the JSON-body route, so it can be capped and magic-byte checked.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P1-E01 | **Given** F01 as `.kml` **when** uploaded and executed **then** results hold 5 chambers (coordinates identical to the survey) and 4 `inferred` segments of 80 m ±0.5, with ways 4/4/2/2. Each segment records `connectivity_class` and `geometry_confidence` separately (§7.2). |
| P1-E02 | The same as P1-E01, from a `.kmz` (zipped) and from a KML whose placemarks sit in nested folders named `R01`. The results are identical. |
| P1-E03 | F02 → `MISSING_SEQUENCE` warning. Count of chambers = 4. **No ID `HH-R01-L-003` appears anywhere in the output.** (Mandatory acceptance: zero fabricated records.) |
| P1-E04 | F03 → no segment across the BREAK. A segment that contradicts an `END` is never generated. |
| P1-E05 | F04 → the explicit branch is `confirmed` with 4 ways. Remove `CONNECT` and re-run → no R01↔R02 segment. |
| P1-E06 | F05 → one crossing segment `R-003→L-003`, 2 ways, flagged `crossing`. |
| P1-E07 | Survey validation table (§17.1). For each case — duplicate ID, invalid name, invalid keyword, contradictory connections (`CONNECT` + `BREAK` on the same pair), `OCCUPIED+BLOCKED > WAYS`, missing crossing target, excessive separation (> 150 m) — exactly one issue with the right code and severity, naming the placemark. |
| P1-E08 | Normalisation (§17.2): `hh-r01-l-1`, `HH_R01_L_001` and trailing spaces normalise to `HH-R01-L-001` with an INFO issue. Coordinates, ways, `CONFIRMED` and condition are never changed (SEC-INTEG-02 assertion). |
| P1-E09 | Re-uploading the survey replaces it (no duplicate chambers). Re-execute → identical output hash (determinism). |
| P1-E10 | Route isolation: `HH-R01-L-005` and `HH-R02-L-001` placed 5 m apart → no segment between them (§5.2, "route identifier shall prevent accidental connections"). |
| P1-E11 | L4 regression: F17 aerial hash is still identical. |

**Security**
- P1-S01 … P1-S14: the **whole M01–M14 hostile pack** goes through the real upload endpoint. Each test asserts the HTTP status, that **no** survey rows were written, that the run status is unchanged, and that worker RSS stays under budget.
- P1-S15: parser unit tests prove that XML parsing goes through `defusedxml`, or through `lxml` with `resolve_entities=False, no_network=True, huge_tree=False`. A test that monkeypatches the socket layer to raise proves no network access is attempted during a parse.
- P1-S16: KMZ extraction is in memory only (no `extractall`). The archive limits match or tighten `xlsx_safety` (entries, total size, ratio).
- P1-S17: placemark name, description and folder strings are capped in length (e.g. 256 / 4 KB) and stored as text. Free-text descriptions are never interpreted as keywords unless they match the keyword grammar exactly.
- Re-run: SEC-AUTHN-01, SEC-AUTHZ-01/02/03, SEC-INPUT-01/02/03, SEC-TENANT-01 (survey tables), SEC-AUDIT-01 (survey upload), SEC-INTEG-01, SEC-SUPPLY-01.

**Exit gate.** P1-E01…E11 and every M-case pass. Zero fabricated chambers across all fixtures. The `security-review` pass on the parser diff has no open high findings.

---

### Phase 2 — Road intelligence and corridor generation

**Skills**
- **Primary:** `opsyn-gis-lifecycle` (CRS and metre rules, "touching never implies connection" = plan §6.3 "intersections shall not imply connectivity").
- **Supporting:**
  - `systematic-debugging`: topology edge cases.
  - `run`: look at the corridor layers on the map while developing.
  - `security-review`: only if an OSM fetch is added.
- **Why:** this phase is pure geometry and topology. Mistakes here look plausible and quietly mislead every later phase.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P2-E01 | F10 → each road segment carries `width_m`, `width_source` and `confidence` exactly as in the F10 table. Change `lane_width` in config → only the lanes-derived segment changes. |
| P2-E02 | F01 → two corridors at ±4 m, parallel to R1 (Hausdorff distance to an independent offset line < 0.2 m). The corridors don't intersect the road-surface exclusion polygon. |
| P2-E03 | F06 T-junction → the corridor wraps the corner on each side. The number of corridor-graph edges that cross the road polygon = 0. 3 corridor IDs. |
| P2-E04 | F07 crossroads → 4 corridor IDs. With no survey, the graph has **no** edge between corridors except at approved crossings (none here) → 4 disconnected components. |
| P2-E05 | F08 roundabout → the outer corridor is one continuous ring per side of each arm. Nothing goes through the island polygon. |
| P2-E06 | F09 divided carriageway → no corridor in the median. Each carriageway is 14 m wide. |
| P2-E07 | F11 → the chamber refines the corridor locally (corridor passes within 1 m of it). The chamber's own coordinates are unchanged. `AMBIGUOUS_ROAD_ASSOCIATION` raised. |
| P2-E08 | Road-side check (§5.2): an `L`-labelled chamber surveyed on the geometric right → `ROAD_SIDE_MISMATCH` warning. The corridor assignment follows the geometry, not the label. |
| P2-E09 | Curved road (a 90° arc, R = 50 m) → the corridor follows the curve (no chord shortcuts across the road). |
| P2-E10 | Phase-1 connectivity is re-run on corridors: F01 segments now follow the corridor geometry. Lengths still 80 m ±0.5. |
| P2-E11 | L4 aerial golden still identical. Corridor generation is never run for aerial. |

**Security**
- P2-S01: OSM tag parsing is robust to hostile values: `width="1e308"`, `"-5"`, `"NaN"`, `"7;8"`, a 10 KB string → clamped or rejected with `INVALID_WIDTH` and the fallback recorded. Never inf/NaN geometry. (The existing `to_wgs84` already rejects infinite positions. Extend that for widths.)
- P2-S02: geometry-complexity caps: a road with 1,000,000 vertices, or 100,000 segments → refused or simplified with a reported cap, within the time budget (SEC-RES-01).
- P2-S03 (**only if Overpass/OSM fetch is added**): the full SEC-NET-01 suite — fixed host allow-list from settings, bounding box capped in km², timeouts, response-size cap, no redirects to other hosts, no user-supplied URL. If fetching is added, run the `security-review` skill on that diff.
- Re-run: SEC-INPUT-02/03 (new config fields: setback, lane width, class defaults), SEC-RES-01, SEC-OUT-03.

**Exit gate.** Every §23 corridor scenario passes: T-junction, crossroads, roundabout, missing width. Zero corridor edges cross road polygons on every fixture.

---

### Phase 3 — Existing civil infrastructure management

**Skills**
- **Primary:** `supabase-postgres-best-practices` (new tenant tables for catalogues, maybe chambers, ducts and duct-ways; constraints, RLS, migrations) **together with** `opsyn-gis-lifecycle` §6 (design, installed, reserved and allocated capacity are distinct fields).
- **Supporting:**
  - `security-review`: catalogue CRUD is a new write surface.
  - `systematic-debugging`
- **Why:** this is the first phase that is mostly persistent data. Data-integrity and tenancy mistakes are the main risk.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P3-E01 | F01 + `OCCUPIED=1, BLOCKED=1` on segment `002→003` → that segment reports total 4, occupied 1, blocked 1, available **2**. Reserved = ceil(4×0.25) = **1**. Usable for new cable = 1. |
| P3-E02 | Inheritance: capacity flows downstream from `NEXT_WAYS` until the next override, with explicit per-segment values winning (D2 precedence). Assert every segment of F01 + F04. |
| P3-E03 | Unknown capacity (`SIZE=UNKNOWN`, or no `WAYS` anywhere) → `capacity_status=assumed`, a verification issue raised, and **never** reported as confirmed available (§7.3). |
| P3-E04 | Chamber catalogue: create the catalogue (SMALL/MEDIUM/LARGE with dimensions and usable space). Survey `SIZE=MEDIUM` resolves to it. 25 % space reserve is applied. The reserve doesn't replace the clearance check (§9.4). |
| P3-E05 | Shared chamber: put 2 closures + 1 splitter in a MEDIUM chamber whose usable space fits 2 → `CHAMBER_CAPACITY_EXCEEDED`. With a LARGE chamber → allowed, with remaining capacity reported. |
| P3-E06 | Shared duct: 2 cables in one way, fill 38 % against a 40 % limit → allowed. A third cable → refused with the fill % shown. Unknown cable diameter → a preliminary-only warning. |
| P3-E07 | `FULL`, `DAMAGED` and `TRANSIT` flags: a `FULL` chamber hosts nothing new. A `DAMAGED` duct can't be reused in a final design (a warning in preliminary). `TRANSIT` never gets a splitter. |
| P3-E08 | Catalogue persistence: create, edit and delete through the API, then re-read after a new session → persisted. A catalogue in use by a completed run can't be hard-deleted (409), or is versioned. |
| P3-E09 | Migration: upgrade → downgrade → upgrade on the disposable test DB, using the `test_migrations.py` pattern. |
| P3-E10 | L4 aerial golden still identical. |

**Security**
- P3-S01: SEC-TENANT-01 on every new table (catalogues and any persisted chamber, duct or duct-way tables). Add them to `test_tenant_sweep_db.py`. Test through `opsyn_app`.
- P3-S02: composite or service-checked foreign keys: a T1 run can't reference a T2 catalogue ID, whether the ID comes from config or a survey keyword → 404 or 400.
- P3-S03: DB `CHECK` constraints enforce `occupied ≥ 0, blocked ≥ 0, occupied + blocked ≤ total, 1 ≤ total ≤ 64`. A direct SQL insert that violates them fails, proving the database enforces the rule, not just the API.
- P3-S04: catalogue writes require `.edit` (or a dedicated `fttx_catalogue.manage`, to be decided). A view-only user → 403. Every catalogue change writes an audit row with before and after values.
- P3-S05: mass assignment: unknown fields in the catalogue POST body are rejected (Pydantic `extra="forbid"`), and so are `tenant_id` and `id` supplied in the body.
- Re-run: SEC-AUTHN-01, SEC-AUTHZ-01/02, SEC-INPUT-03, SEC-OUT-01 (catalogue labels shown in the UI later).

**Exit gate.** A capacity-aware graph passes P3-E01…E07 on hand-computed numbers. Tenancy sweep is green for the new tables. The migration round-trip passes.

---

### Phase 4 — Customer allocation and splitter integration

**Skills**
- **Primary:** `opsyn-gis-lifecycle`.
- **Supporting:**
  - `systematic-debugging`: interaction with the existing `wing_assignment`, `fat_generation`, `fdt_generation` and `repair/*`, which are large and fragile.
  - `verification-before-completion`: the zero-crossing claim must be measured.
- **Why:** this phase changes existing allocation logic. Regression risk is the highest of any phase.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P4-E01 | F05 with 8 homepasses north and 8 south → drops for north customers go only to FATs in north corridor IDs, and south to south. **Drop road crossings = 0**, measured geometrically (drop lines ∩ road polygons = ∅). |
| P4-E02 | FAT size limits: every FAT has 7–8 customers, except recorded exceptions. Drop ≤ 150 m, FAT→FAT ≤ 150 m, FDT→FAT ≤ 250 m, all measured **along routes** (not straight lines), ≤ 4 FATs per wing. |
| P4-E03 | F12 isolated corridor → a 3-customer FAT with `CONTROLLED_UNDERUTILIZATION`, reason text present, spare ports = 5. The exception applies at corridor level, not only to the last FAT (§8.3). |
| P4-E04 | Priority order: build a case where meeting minimum FAT utilisation would need a drop to cross a road → the crossing is **not** made, and the exception is raised instead (§8.3 last line). |
| P4-E05 | A corner building facing two corridors → the building is assigned to the corridor that gives the feasible shorter drop. Choosing a frontage never routes a drop through another building's polygon. |
| P4-E06 | Single PON vs dual PON on the same 64- and 128-customer fixtures: L1 splitter counts 1/2, wings 2/4, FATs per FDT within 7–8 / 14–16, maximum customers 64/128 (§13.2 table). |
| P4-E07 | Cascading, wing assignment and fibre and buffer colours follow the existing aerial algorithm. Compare against the same customer set run aerially: identical splitter hierarchy shape. |
| P4-E08 | **Zero unreported unserved customers:** for every fixture, served + listed-as-unserved (with a reason) = total homepasses. |
| P4-E09 | L4 aerial golden still identical (the critical regression check of this phase). |

**Security**
- P4-S01: no information leaks through the customer layers. The results API returns only the run's own homepasses (SEC-AUTHZ-02 on `results` and on the layer GeoJSON route).
- P4-S02: homepass attribute fields chosen in config (`homepass_field_name`) can't be used to inject: a field name containing `__proto__`, `../` or a 10 KB string → 400 (extend `homepass_field_problem`).
- P4-S03: the caps from SEC-RES-03 are applied to underground runs too (a homepass count above the cap is refused at execute).
- Re-run: SEC-RES-01/02 (allocation is the most expensive stage, so test cancel mid-allocation), SEC-INTEG-01.

**Exit gate.** Zero drop crossings and zero unreported unserved customers across F01–F16. Aerial golden is unchanged.

---

### Phase 5 — Intelligent civil infrastructure expansion

**Skills**
- **Primary:** `opsyn-gis-lifecycle`.
- **Supporting:**
  - `systematic-debugging`
  - `code-review` at `high` effort before merge (lots of interacting rules: chamber triggers, sizing, crossings, bends, partial coverage).
  - `simplify` after the code works.
- **Why:** this is the most algorithmic phase. Review effort pays off most here.

**Behavioural E2E (per design mode, §3)**

| ID | Given / When / Then |
|---|---|
| P5-E01 | **Existing mode**, F13 → no proposed chamber, duct or crossing in the output. The 8 south customers are reported unserved, with reason `NO_EXISTING_INFRASTRUCTURE` (§3.1). |
| P5-E02 | **Expansion mode**, F13 → existing north infrastructure is reused. One consolidated crossing. New chambers and ducts only near the south demand. New duct length is within the hand-computed bound (not the full road length) (§14). |
| P5-E03 | **Greenfield mode**, F01 roads with no survey → chambers at intersections, at > 45° bends and at FDT/closure sites, spaced ≤ 150 m straight. All marked `proposed`. |
| P5-E04 | Pulling limits: a 400 m straight duct with no intermediate chamber → an intermediate chamber is proposed, so every section is ≤ 150 m (§12.1). |
| P5-E05 | Bends: a path with bends of 50° + 60° + 80° (cumulative 190°) between pulling chambers → `EXCESSIVE_CUMULATIVE_BEND`, and a chamber is inserted so each section is ≤ 180°. |
| P5-E06 | Dynamic duct sizing: demand of 5 cables with 25 % reserve → the smallest catalogue duct that fits (e.g. 8-way), never 4-way. Blocked ways never count as spare (§10.3). |
| P5-E07 | Crossing policy (§11.1): every crossing's cable type is in {pickup→closure, closure→FDT, FDT→FAT, FAT→FAT}. A FAT→customer crossing count of 0 is asserted. |
| P5-E08 | Crossing restrictions: `NO_CROSS` is honoured (F05). A motorway crossing is refused unless config allows it. A new crossing is always `proposed` and never `approved` (§11.4). |
| P5-E09 | Installation methods: direct burial is chosen **only** when configured. It is never auto-selected for cost alone, even when it is cheapest (§12.3). |
| P5-E10 | Insufficient duct capacity → expansion in Expansion mode, or a `CAPACITY_CONSTRAINT` report in Existing mode (the §23 row). |
| P5-E11 | Mode and profile independence: all 3 modes × 3 profiles run on F13 without error. Mandatory constraints hold in all 9 combinations (drops 0, unauthorised crossings 0, fabricated 0). |
| P5-E12 | L4 aerial golden still identical. |

**Security**
- P5-S01: resource exhaustion through expansion: a pathological fixture (a grid of 50×50 roads with demand everywhere) finishes within budget or fails cleanly with a cap message (SEC-RES-01). Candidate pruning is used (§24).
- P5-S02: config bounds for the new parameters (spacing, maximum section, bend thresholds, reserve %) reject 0, negative, NaN and absurd values (SEC-INPUT-03).
- P5-S03: "proposed" can never be upgraded to "existing" or "confirmed" by config or survey text. A test tries `CONFIRMED` on a placemark that matches a proposed chamber's generated ID → it stays proposed, and a warning is raised.
- Re-run: SEC-INTEG-01/02, SEC-RES-02.

**Exit gate.** All 9 mode×profile combinations meet the mandatory constraints. The §23 rows "excessive pulling", "insufficient duct capacity" and "partial infrastructure" pass.

---

### Phase 6 — Cost and material optimisation

**Skills**
- **Primary:** `opsyn-gis-lifecycle` §4 (`Decimal`/`NUMERIC` money, currency, rate source and date, lineage).
- **Supporting:**
  - `supabase-postgres-best-practices`: cost-catalogue and alternatives tables.
  - `security-review`: price tampering, catalogue tenancy.
  - `code-review` (high).
- **Why:** money correctness and "counted once" are what can go wrong here.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P6-E01 | Cost catalogue with known unit rates. F16 → total = a hand-computed sum (exact `Decimal` match, no float drift). Shared trench and chamber are counted once (§16.3). |
| P6-E02 | Minimum Cost vs Maximum Reuse on F13: Max Reuse reuses at least as much existing duct length. Min Cost total ≤ Max Reuse total. Both satisfy the mandatory constraints. Balanced sits between them on both measures, or the reason is recorded. |
| P6-E03 | Alternatives: ≥ 2 alternatives are stored, each with its cost breakdown. The selected one is the best under the chosen profile. The report never uses the words "globally optimal" unless the method proves it (§16.2). |
| P6-E04 | The hierarchy (§16.1) holds: a cheaper alternative that breaks a mandatory constraint (e.g. a drop crossing) is never selected. Test by making it the cheapest on purpose. |
| P6-E05 | Cost per homepass = total ÷ served homepasses (hand-checked). F14 gets the `HIGH COST PER HOMEPASS` flag at the configured threshold. |
| P6-E06 | Rate change after a run: edit the catalogue → the completed run's stored costs are **unchanged** (snapshot). A re-run uses the new rates. |
| P6-E07 | Deterministic: same inputs + same catalogue → identical alternatives, in the same order, with the same costs. |

**Security**
- P6-S01: cost catalogue under SEC-TENANT-01/AUTHZ-02. T2 can't read T1's rates, which may be commercially sensitive. Results expose only the caller tenant's catalogue.
- P6-S02: rate and currency validation: negative rates, NaN, more than 4 decimals beyond the stated rounding rule, and unknown currency codes are rejected. `NUMERIC` columns, never `float`.
- P6-S03: the client can't inject costs. Cost values posted inside run config or survey text are ignored. Costs come only from the catalogue.
- P6-S04: audit row on every rate change (who, old, new).
- Re-run: SEC-RES-01 (alternatives multiply the work, so cap the alternative count).

**Exit gate.** Exact-Decimal cost tests are green. Constraint-over-cost precedence is proven. The snapshot is immutable.

---

### Phase 7 — Optical validation

**Skills**
- **Primary:** `opsyn-gis-lifecycle`.
- **Supporting:**
  - `verification-before-completion`: rejection must be demonstrated on a real over-budget fixture, not asserted.
  - `systematic-debugging`
  - `security-review`: the new approval gate.
- **Why:** the optical calculation decides whether a final design can be approved. That makes it both an engineering gate and a security gate.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P7-E01 | Hand-computed budget for one customer on F01: fibre km × dB/km + splitter insertion + through/tap losses + splices + connectors + margin = expected loss. The engine matches within 0.01 dB. |
| P7-E02 | F15 → preliminary validation: a warning, design kept. Final validation: `OPTICAL_BUDGET_EXCEEDED` is critical, and the design **can't be approved** (§13.5). |
| P7-E03 | Missing equipment specs → every optical result is labelled `preliminary`. Final validation is blocked. |
| P7-E04 | Hierarchy, cores and buffers: every FAT has an upstream FDT and PON. Core numbers are unique per cable. Colour codes follow the existing scheme. Spare cores are present. Transit chambers create no splice (§13.4). |
| P7-E05 | Optical limits feed back into alternative selection (§16.2): an alternative over budget is never selected even if it is cheapest. |
| P7-E06 | Optical validation also runs for **aerial** (§13.5 last line). The aerial results gain an optical section. Every other field in the golden hash stays the same: update the hash **only** for the added optical section, and justify that in the phase report. |
| P7-E07 | Final approval journey: the designer executes a run, the approver (a different user with `fttx_designer.approve`) approves → 200, and the run is immutable. Editing config or re-uploading afterwards → 409. |

**Security**
- P7-S01: SEC-AUTHZ-04 in full — self-approval → 403. Missing permission → 403. Stale version token → 409. Approval with unresolved criticals → 409, naming the criticals. The approval flag can't be set through `PUT …/config` or any other route (mass-assignment test).
- P7-S02: preliminary or final is decided **server-side**. A client sending `validation_mode=final` without the approve permission can't skip checks. A client sending `preliminary` on an approval call is refused.
- P7-S03: an audit row is written for approve and reject, with the validation summary hash.
- Re-run: SEC-AUTHZ-02, SEC-INTEG-01.

**Exit gate.** Over-budget final designs are provably unapprovable. Self-approval is impossible. The aerial golden change is limited to the optical section and documented.

---

### Phase 8 — BOQ and reporting

**Skills**
- **Primary:** `opsyn-gis-lifecycle` §4 (lineage, idempotent regeneration, existing vs proposed).
- **Supporting:**
  - `xlsx`: the BOQ workbook.
  - `docx` / `pdf`: the extended DED report.
  - `dataviz`: coverage and cost charts inside reports.
  - `security-review`: export injection and leakage.
- **Why:** this phase produces the documents people act on. Their numbers have to be right and their files safe to open.

**Behavioural E2E**

| ID | Given / When / Then |
|---|---|
| P8-E01 | F16 BOQ: trench 120 m once, duct-way length = 120 × ways used, chamber once, route length ≠ total cable length (both shown) (§18.3). |
| P8-E02 | Existing vs proposed: reused chambers and ducts appear in "reused" with quantity and **zero purchase cost**. Proposed items appear separately. Nothing is counted in both. |
| P8-E03 | Estimated vs verified: quantities that depend on inferred or assumed data are flagged `estimated`. Confirmed data → `verified`. |
| P8-E04 | Idempotent: regenerating the BOQ for the same run → identical lines (deterministic keys). A second export doesn't double anything. |
| P8-E05 | Reports: validation, coverage (served + unserved = total), survey verification (every assumption listed with its placemark), cost, and alternatives comparison. Each is generated, downloadable, and its numbers match `results`. |
| P8-E06 | The extended DED `.docx` opens. Its tables match the BOQ rows (parse it with `python-docx` in the test). |
| P8-E07 | Survey verification report lists every `UNKNOWN`, `SIZE=UNKNOWN`, `DAMAGED` and inferred segment that affects feasibility, and nothing else. |

**Security**
- P8-S01: SEC-OUT-02 on every export, using M10 values in names, keywords and catalogue labels.
- P8-S02: SEC-OUT-01 for `.docx`/`.pdf`/`.kmz`, using M09 values. Check that no active content is embedded and no external template or image URL comes from user data. Map tiles in the DED report come only from configured tile hosts.
- P8-S03: export endpoints are tenant-scoped and permission-gated. Export size and concurrency are capped, reusing the `export_security` pattern (`EXPORT_MAX_ROWS`, `EXPORT_MAX_CONCURRENT`).
- P8-S04: download names are sanitised (no path separators or control characters from the run name in `Content-Disposition`).
- P8-S05: audit row per export.

**Exit gate.** No duplicate shared civil quantities (mandatory acceptance). Exports are injection-safe. Every report reconciles with `results`.

---

### Phase 9 — GUI integration and testing

**Skills**
- **Primary:** `webapp-testing` (Playwright browser journeys).
- **Supporting:**
  - `fullstack-contract-integrator` (copy it into `.claude/skills/` first): API ↔ TanStack Query ↔ types wiring.
  - `frontend-design`: the simplified main form (§22).
  - `run`: launch and look at the app.
  - `security-review`: a final pass over the whole underground diff.
  - `code-review` (high) before merge.
  - `verification-before-completion`: the production gate.
- **Why:** this is the first phase the user can click through. It is also the final acceptance gate.

**Behavioural E2E (L3, `frontend/e2e/ug-*.e2e.ts`)**

| ID | Given / When / Then |
|---|---|
| P9-E01 | `ug-wizard.e2e.ts`: sign in → new run → choose **Underground** (now enabled) → choose mode, profile, PON and installation method → upload roads, homepasses, buildings and an F05 `.kmz` → **reload** → every choice and upload has persisted → run → the progress bar advances → the results map shows the chamber, duct, crossing and drop layers. |
| P9-E02 | The validation summary lists F02's `MISSING_SEQUENCE` warning. Clicking it zooms to the placemark. |
| P9-E03 | Final mode on F15 → the Approve button is disabled with the optical critical shown. The approver user (second login, using the `credentials('inspector')` pattern) also can't approve. |
| P9-E04 | Happy approval on F01: the designer submits → the approver approves → after a reload the run shows Approved and the edit controls are gone. |
| P9-E05 | Catalogue screens: edit a chamber size and a unit rate → reload → persisted. The completed run's costs are unchanged (P6-E06 through the UI). |
| P9-E06 | BOQ download from the UI → the file opens. Row count matches the API. |
| P9-E07 | Aerial regression in the browser: the existing `fttx-consistency.e2e.ts` and `design-runs.e2e.ts` stay green **unchanged**. |
| P9-E08 | Mobile width 375 px: no horizontal scroll on the wizard (the existing pattern in `fttx-consistency.e2e.ts`). |
| P9-E09 | Underground pilot: one real anonymised survey (e.g. a copy of `Downloads/Underground.kmz` in the E2E tenant) runs end to end. Record the §24 metrics: processing time, reuse %, new chambers, excavation length, crossings, cost per homepass, unresolved issues. |
| P9-E10 | Performance: F18 completes within the Phase 0 budget plus an agreed allowance. The progress bar never sits still longer than the agreed interval. |

**Security (L3 + final)**
- P9-S01: XSS. Upload M09 → open the map popup, attribute table, validation list and alternatives table → no script runs (`page.on('dialog')` must never fire). The DOM holds the escaped text.
- P9-S02: the UI enforces nothing on its own. For each disabled control (Approve, Upload after run, Edit catalogue as viewer), call the matching API directly with that user's token → refused server-side.
- P9-S03: session. A token expiring mid-run → re-auth prompt, no data shown from cache to another user after logout. Matches `SECURITY_SESSION_HARDENING.md`.
- P9-S04: file input accepts `.kml,.kmz` only in the picker. Server checks are still authoritative (rename M12 to `.kmz` and upload through the UI → error shown, nothing stored).
- P9-S05: run `security-review` over the full underground branch diff. Any high or medium finding blocks production.
- P9-S06: dependency and secret scan of the final diff (SEC-SUPPLY-01, SEC-SECRETS-01). No new frontend package without a pinned version.

**Exit gate (= production approval, plan §23).** Every row of §7 below is green. P9-S05 has no open high or medium findings. The pilot metrics are recorded.

---

## 7. Traceability — plan §23 scenarios and mandatory acceptance

| Plan §23 scenario | Covered by |
|---|---|
| Sequential chamber points | P1-E01, P1-E02 |
| Missing sequence number | P1-E03 |
| Duct capacity change | P1-E01, P3-E02 |
| BREAK instruction | P1-E04 |
| Explicit branch connection | P1-E05 |
| Existing road crossing | P1-E06, P5-E07 |
| Prohibited crossing | P5-E08 |
| Customers on opposite sides | P4-E01 |
| T-junction and crossroads | P2-E03, P2-E04 |
| Roundabout | P2-E05 |
| Missing OSM width | P2-E01 |
| Existing chamber at unexpected location | P2-E07 |
| Insufficient FAT utilisation | P4-E03, P4-E04 |
| Shared chamber | P3-E05 |
| Shared duct | P3-E06 |
| Excessive pulling distance | P5-E04, P5-E05 |
| Insufficient duct capacity | P5-E10 |
| Partial infrastructure | P5-E01, P5-E02 |
| Sparse customer demand | P6-E05 |
| Excessive optical loss | P7-E02 |
| Shared excavation | P8-E01 |
| Existing aerial design | P0-E01 + the L4 golden in every phase, P9-E07 |

| Mandatory acceptance requirement | Proven by |
|---|---|
| Zero customer drop road crossings | P4-E01, P5-E07, P5-E11 |
| Zero unauthorised network road crossings | P2-E03/E04, P5-E07/E08 |
| Zero fabricated confirmed records | P1-E03, SEC-INTEG-01, P5-S03 |
| Zero unreported unserved customers | P4-E08, P5-E01 |
| Zero duplicate shared civil quantities | P6-E01, P8-E01 |
| Zero unresolved criticals in approved finals | P7-E02, P7-S01, P9-E03 |
| Full traceability of assumptions | P3-E03, P8-E03, P8-E07 |
| Splitter and fibre capacity compliance | P4-E06, P7-E04 |
| Optical budget compliance | P7-E01/E02/E05 |
| Aerial functionality preserved | L4 golden every phase, P9-E07 |

---

## 8. Threat model summary (new attack surfaces the plan introduces)

| Surface | Phase | Threats | Main controls |
|---|---|---|---|
| KML/KMZ upload and parser | 1 | XXE, billion laughs, zip bomb, zip slip, SSRF through `NetworkLink`/`href`, polyglot files, encoding confusion, homoglyph IDs | Capped read, magic bytes, in-memory extraction with ratio and entry caps, `defusedxml`, external refs ignored, NFKC + whitelist naming (M01–M14) |
| Keyword grammar | 1, 3 | Out-of-range numbers, cross-tenant `CONNECT` targets, keywords smuggled in free-text descriptions | Strict grammar, bounded integers, run-scoped resolution, DB `CHECK`s |
| OSM data / optional fetch | 2 | Hostile tag values, SSRF and DNS rebinding if fetched, oversized responses | Numeric clamping, egress allow-list, timeouts, size caps |
| Catalogues (equipment and cost) | 3, 6 | Cross-tenant reads of commercial rates, mass assignment, rate tampering, history rewrite | FORCE RLS, `extra="forbid"`, `NUMERIC`, run snapshots, audit |
| Optimiser and allocation workload | 4–6 | CPU and memory exhaustion, queue flooding | Task time limits, entity caps, per-tenant concurrency, cancellation |
| Final approval | 7 | Self-approval, approval of a stale or invalid design, a client-chosen validation mode | `approve` permission, SoD, version token, server-side mode, audit |
| Exports (BOQ, DED, KMZ, reports) | 8 | Formula injection, XSS or active content, header injection through file names, oversized exports | Cell neutralisation, escaping, name sanitising, `export_security` caps |
| GUI | 9 | Stored XSS in popups and tables, UI-only enforcement, session leakage | No `setHTML` with user data, server checks for every control, session hardening |

---

## 9. Phase report template (plan §26) — attach to every phase gate

```
Phase N — <title>
Requirements implemented:            <plan § refs>
Files / modules modified:            <list>
Existing logic preserved:            <what, and how it was proven — L4 hash>
Tests performed:                     <command lines exactly as run>
Tests passed / failed:               <counts per layer L1–L5; list failures>
Security cases run:                  <SEC-* and P<N>-S* IDs, pass/fail>
security-review findings:            <open / fixed / accepted-with-reason>
Outstanding limitations:             <list>
Requirements not yet implemented:    <list>
Decisions taken (D-numbers):         <list>
```

A phase is complete only when this report shows every test named for that phase passing, with the output attached.
