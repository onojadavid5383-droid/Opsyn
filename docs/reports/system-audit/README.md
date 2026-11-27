# OpSyn whole-system audit, against every implementation plan

**Done on:** 2026-11-26, by the GIS-restructuring session, on the user's order of 2026-11-21. **Base:** the main
checkout, uncommitted work included, at migration head **0143**. The last commit is `2dc5a14` (2026-11-23).

**Method.** For each plan:
1. List what it commits to: phases, deliverables and acceptance criteria.
2. Check each against the code, the tests and the running dev stack.
3. Give each a status:
   - **Done:** in the code, with a test.
   - **Done, untested:** in the code, with no test proving it.
   - **Partial.**
   - **Missing.**
   - **Superseded:** replaced by a later plan or decision, which is named.
   - **Not assessable:** the evidence isn't in this checkout, for example work in another worktree.

Every claim names a file, test or log. Several of this session's own earlier notes were corrected while auditing:
test locations, which migrations are committed, the test counts outside the gate.

Existing reports are left as they are; this audit cites them. Defects fixed on the spot are U45 (with a guard test)
and the U43 test. Everything else is a finding, scheduled for the build phase the user chose: "audit first, then
build".

## Plans and their status

| # | Plan (`docs/plans/`) | Section | Overall |
|---|---|---|---|
| 1 | Network GIS Unification | [01-network-gis.md](01-network-gis.md) | Phases 1–10 **done**; phase 11 (operations, clean-up) **mostly missing** |
| 2 | FTTx Designer web integration and gates | [02-fttx.md](02-fttx.md) | QGIS-free engine, persistence, UI, DED **done**; **document provenance missing** (gate 4); scale target not met (R1) |
| 3 | Module restructuring (the GIS lifecycle programme) | [03-module-restructuring.md](03-module-restructuring.md) | **Complete:** 62 chunks; risks and decisions in `risk-register.md` |
| 4 | Infrastructure field collection (IF) | [04-field-collection.md](04-field-collection.md) | IF-0 … IF-4B and onboarding **done**; IF-5 and the Android pilot **open**; contract suites outside CI |
| 5 | Virtual cabinet | [05-virtual-cabinet.md](05-virtual-cabinet.md) | Integration **done**; **all 7 remaining sections open** (only §3 partly) |
| 6 | Network connection and core allocation | [06-network-connection.md](06-network-connection.md) | Feature **done**; **most behavioural tests missing**, release gate never run |
| 7 | Field collection and as-built | [07-field-asbuilt.md](07-field-asbuilt.md) | **Not assessable:** in progress in its own worktree |
| 8 | Infrastructure bulk import and deletion | [08-infrastructure-bulk.md](08-infrastructure-bulk.md) | **Done** (single commit in place of approve / reject) |
| 9 | Phase 5 workflow engine | [09-workflow.md](09-workflow.md) | **Done**; pipeline **nearly untested** |
| 10 | Customer module and project pipeline | [10-customer-pipeline.md](10-customer-pipeline.md) | **Done; no tests at all**, including external payment confirmation |
| 11 | Dynamic form builder | [11-form-builder.md](11-form-builder.md) | **Done**; 3 test files **outside CI**, 9 tests broken |

## Findings, ranked

| # | Severity | Finding | Section | Proposed action |
|---|---|---|---|---|
| 1 | **High** | **Customer module untested**, including the external `/payment-confirm` write path | 10 (CU-1, CU-2) | Tests, plus a security review of payment confirmation (authentication, idempotency, replay) |
| 2 | **High** | **Network connection shipped without most of its acceptance tests:** concurrency, idempotent replay, reuse, far-end substitution, the release gate | 6 (NC-1) | **First build item** (the user's order) |
| 3 | **High** | **Virtual cabinet half built.** Nothing warns when a cabinet fills, since the legacy alerts were retired in 6.2 | 5 (VC-1) | Build sections 5 → 2 → 3 → 4 → 6 → 1 → 7, each with its end-to-end test |
| 4 | **High** | **Engine scale:** 100k homepasses isn't feasible | 2, risk R1 | Engine algorithm work (wing repair) |
| 5 | Medium | **Tests outside CI:** form builder (9 broken), field-collection contract suites (21 files), top-level test files | 4, 11, U46, U23 | Bring them under the gate and repair |
| 6 | Medium | **Workflow pipeline nearly untested** (two defects lived there until 6.4) | 9 (WF-1) | Tests for gates, parallel stages, push-back and approvals |
| 7 | Medium | **No operational link from outages and alarms to the network** (GIS phase 11) | 1 (GIS-1) | Outage → asset, alarm → FAULTY, impact trace, operations layers |
| 8 | Medium | **No document provenance** on generated documents (FTTx gate 4) | 2 (FTTX-2) | Schedule DC-13 |
| 9 | Medium | **Uncommitted work:** 134 paths since `2dc5a14`, including another session's untracked migration 0143 | 3 (MR-2) | The user decides when to commit |
| 10 | Medium | **Field-collection ledger in main stale since 15 Nov** | 4 (FC-2) | The workstream copies its ledger with each merge |
| 11 | Low | Two map stacks (Leaflet still used) | 1 (GIS-2) | Move the mini-map and legacy map to MapLibre |
| 12 | Low | Bulk upload committed by its uploader without review | 8 (IB-1) | Confirm whether the plan's approve / reject was meant |
| 13 | Low | "Dual approval" is a single approver | 9 (WF-2) | Confirm the intent |
| 14 | Low | No FTTx gate review records; no single architecture or ERD document | 1, 2 | Documentation |

**Fixed during the audit:**
- **U45:** splice edits always answered 500 (a missing import). Fixed, with a guard test over every router, red and
  green.
- **U43:** confirmed as an intended pole-routing change; its integration test was brought up to date.

**The build phase**, in the user's chosen order:
1. Network-connection tests (finding 2).
2. Virtual cabinet sections (finding 3).

Findings 1, 5 and 6 are test gaps of the same kind and are proposed to follow. The decision is the user's.
