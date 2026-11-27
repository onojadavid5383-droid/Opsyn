# 3. Module restructuring (the GIS lifecycle programme)

**Plans:** `Module_Restructuring_Review_Plan.md` is the authority. The earlier `Module_Restructuring_Plan.md`,
`_Implementation_Phases.md` (42 phases) and `_Implementation_Prompt.md` were reconciled against it in
`docs/reports/module-restructuring/plan-reconciliation.md`, where each earlier item is marked Keep / Superseded /
Defer / Drop with a reason. The classification addendum (C.x) was added on 2026-11-07.

**Status: complete.** All **62 chunks** in `implementation-ledger.md` are approved/complete, each with:
- a chunk report;
- red checks;
- the full backend gate;
- three clean browser runs (where a UI was involved).

The programme was run by this session, so this section is a cross-check, not an independent review. The
independent findings are in the other sections.

| Area | Chunks | What it delivered |
|---|---|---|
| Foundation and tenancy | 0.1–0.8, 1.0 | Inventory, decisions, tenant-safe references (composite keys / checks), RLS everywhere |
| Design and revisions | 1.1–1.7 | One design representation, stable identity, immutable approved revisions, reuse of live assets |
| BOQ | 2.1–2.8 | Lineage, baselines, numbering (master / child chain), pricing, release gate |
| Construction and as-built | 3.1–3.7, 4.1–4.5 | Packages, field submissions, variations, tests and evidence, acceptance, handover (atomic, idempotent), materials, defects and inspections, multi-package |
| Live network | 5.1–5.5 | History, containment, fibre paths, capacity claims, maintenance change sets |
| Production readiness | 6.1–6.6 | Tenant sweep, legacy retirement, migration rehearsal, integration contracts, scale (DC-12), runbook and risks |
| Classification | C.0–C.9 | Tasks / Engineering split, project collections, workspace tabs, FTTx folded into projects, hybrid recalculation, import keywords, project abbreviation and device ids |

## What remains, carried in the programme's own registers

- **`risk-register.md`:** 18 risks.
  - **High:** R1 engine scale (100k homepasses); R2 concurrent map capacity; R3 10 runs in 15 minutes; R4 the 0142
    DBA step; R5 several sessions in one checkout.
- **`unfixed-issues.md`:** U1–U44. Most are closed; the open ones are listed and ranked in the risk register.
- **Decisions for the user to confirm:** listed at the end of `risk-register.md`.

## Cross-check findings

1. **MR-1 (medium):** the browser suite has one test from another workstream, `field-collection-unconfigured`
   (U44), that can't pass on the configured dev stack. Until it's fixed, every "clean run" needs that footnote.
2. **MR-2 (medium):** everything since the last commit is still uncommitted in the main checkout: 134 changed
   paths, 35 of them new files. The last commit is `2dc5a14` ("manual and auto repair", 2026-11-23). It includes
   migrations up to **0142**. The uncommitted work is:
   - the 6.4 bus and contract changes, and 6.5's code changes and tools;
   - other sessions' work since that commit, including the **untracked migration 0143** (`0143_fdt_ports.py`, FDT
     termination port types). Dev is migrated to 0143, and field-collection readiness lists it.

   Per the user's rule, nothing is committed until asked. Until then, a checkout mistake or disk failure loses it.
   It isn't on the risk register yet.
