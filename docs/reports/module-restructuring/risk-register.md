# Unresolved risks: GIS lifecycle restructuring (chunk 6.6)

The open risks at the end of the programme, ranked by impact × likelihood. Each has its evidence and the action
that would close it.

The detailed defect log is `unfixed-issues.md` (U1–U43). This list draws its open items together with the
measured gaps from 6.5 and the working risks of a checkout shared by several sessions.

## High

| # | Risk | Evidence | Action to close |
|---|---|---|---|
| R1 | **An auto-design run can't reach 100,000 homepasses (DC-12 target 1).** Engine time grows about with n³: 10k takes about 6 min, and 100k would take days. Large runs exhausted an 8 GB host. Today runs over 15,000 are refused ("split the area"). | 6.5 F5, `engine-profile-5k.txt` | Rework the engine's wing-repair loop (`repair/wing_repair.py`: `_cluster_relay_repair`, `_place_fats_in_pon`; `DistanceOracle` calls) in the FTTx engine's own plan, then re-measure and raise `FTTX_MAX_RUN_HOMEPASSES` |
| R2 | **Concurrent capacity for the map and panel isn't proven (DC-12 target 3 under load).** Met for one user. At 4–16 clients on the dev box (8 CPUs shared by API, database and clients), cold tiles reached p95 0.5–3.9 s and the panel 0.96–1.5 s. | 6.5 F4, `latency-5M-*.txt` | Measure on the production hardware with `scripts/perf/measure_latency.py` at the expected concurrency (runbook 1.4), and size the API workers and the database host from that |
| R3 | **10 maximum-size runs within 15 minutes (DC-12 target 4)** isn't reachable at 100k (R1). At the feasible size (10k) it needs about 10 cores for `celery-design`. | 6.5 F7 | Provision the cores; it follows R1 for 100k |
| R4 | **The 0142 DBA step.** Without a superuser migration, `&&` stays non-LEAKPROOF, and every spatial filter under RLS scans whole tenants (8 s tiles at 5M). | 6.5 F1 | The runbook checks `proleakproof` after migrating; monitor tile latency |
| R5 | **Several sessions and tools edit one checkout**, including the Codex session, which can't be reached by the hold protocol. Unannounced backend edits reloaded the dev backend mid-run, migrations landed mid-gate, and code got ahead of the dev database (500s). | U27, U36–U40, U43 | Separate worktrees per workstream with scripted copies into main (the field-collection practice), and one owner for migration numbering |

## Medium

| # | Risk | Evidence | Action to close |
|---|---|---|---|
| R6 | **Cold wide-zoom tiles (12–14) take 0.3–0.75 s,** even after the zoom limits. The cache serves repeat views, but any network change moves the revision. | 6.5 F3 | Pre-generalised overview layers (clusters) for zoom ≤ 13, if production measurements show wide-zoom misses |
| R7 | **About 40 ms of fixed overhead per request** (authentication and permission lookups), even for a cached tile. It dominates under load. | 6.5 F4 | Profile `get_current_user` / `check_permission`; cache the permission set per token |
| R8 | **The asset list page totals 600,000 rows** for its page count: 0.36–2.9 s at 5M. | 6.5 F4 | An estimated count, or keyset pagination without a total, for large tenants |
| R9 | **The field-collection contract suites (`backend/contract_tests/`) aren't in the gate's paths,** so CI never runs them. | U23, 6.4 | Add them to the CI command, or a CI job with their tooling |
| R10 | **Tests outside the gate are stale** (some legacy module tests); nothing runs them. | U26 | Bring them into the gate or delete them |
| R11 | **The engine bridge and anchors:** inputs ordered implicitly (U3); live closures and OLT ports aren't offered to the engine as anchors (U2); a geometry shim's missing `clone()` (U1). | U1–U3 | Engine plan items |
| R12 | **The browser suite's environment:** Playwright worker crashes (`0xC0000409`), a Node fatal error, and the dev server freezing. Runs were replaced, never weakened. | U18, U19, U22, U34 | Run the suite on a dedicated machine or CI runner |
| R13 | **Test infrastructure resets with Docker.** The test server has no persistent volume, so a Docker restart empties it. A run against an unmigrated database is now refused (U42), not poisoned. | U42, 6.5 | Document `alembic upgrade head` before single-file runs (the guard says so); optionally give the test DB a volume |

## Low

| # | Risk | Evidence | Action to close |
|---|---|---|---|
| R14 | Activity timeline gaps: actor names, `is_system`, missing routes. | U4, U5 | Small fixes |
| R15 | Missing tests: concurrent material returns (U13); 0127's downgrade refusal with seeded data (U9). | U9, U13 | Add the two tests |
| R16 | UI gaps: tenant tolerance settings page (U15), defect item picker (U16), "attach evidence" to an existing inspection (U21), package dependency direction (U25), a refused-download e2e (U17). | U15–U17, U21, U25 | Product backlog |
| R17 | Code quality: typing and lint sweep (U7); test lambdas (U6); ORM composite FKs (U8, which makes `create_all` schemas differ from migrations). | U6–U8 | Group-6 style sweep |
| R18 | Wide-zoom map content changed (6.5 F3): poles and civil structures from zoom 15, FAT-tier boxes and B2B/distribution cables from 14. Users who looked at those at zoom 12–13 will see less. | 6.5 F3 | The user confirms, or picks other limits (then re-measure) |

## Decisions taken in this programme that the user should confirm

| Decision | Where |
|---|---|
| `FTTX_MAX_RUN_HOMEPASSES` = 15,000 (refuse larger runs) | 6.5 F5 |
| Wide-zoom map limits | 6.5 F3, R18 |
| JIT off for tile queries; `geometry_overlaps` LEAKPROOF | 6.5 F1–F2 |
| A dedicated design-run queue and worker | 6.5 F7 |
| Bus events wait for commit; the duplicate pipeline notification removed; pipeline start notifies the first stage | 6.4 |
| Abbreviation rules: optional, 2–10, unique while held, freed when all designs are handed over; manual codes `FAT-KKO-0001`; site id via a DEVICE_ID submission | C.9 |
| The seed skips the retired legacy registers | 6.3 (U41) |
