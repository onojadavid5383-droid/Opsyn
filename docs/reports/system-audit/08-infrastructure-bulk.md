# 8. Infrastructure Management Enhancement (bulk import and deletion)

**Plan:** `docs/plans/plan_extracted.txt` (May 2026): bulk import, management and deletion of splitter boxes,
cabinets, OLTs and cable routes. It has 8 phases plus Excel template specifications. It predates the network GIS
work. Since then:
- its asset tables are **mirrored into the live network** (0087; DC-3 kept them as mirrored sources);
- the legacy registers beside them (sites, nodes, routes, ports, monitoring) were **retired in 6.2**.

| Phase | Plan | Status | Evidence |
|---|---|---|---|
| 1 Schema | Asset tables, upload staging, audit log | **Done** | olts / cabinets / splitter_boxes, upload staging (0070–0073), `infrastructure_audit_log` |
| 2 Validation engine and upload service | Coordinate, enum and duplicate validation; result structure | **Done** | `upload_service.py`; `test_infra_phase2.py` |
| 3 Upload API | upload, status, preview, error export, **approve / reject**, history, session | **Done, changed** | `POST /infrastructure/upload/{type}`, `GET …/{session}`, `…/commit`, `…/error-report`, `upload-types` and templates. A **single commit** replaces approve / reject, and there's no separate `upload/history` (the audit log covers it). `test_infra_phase3.py` |
| 4 Deletion API | Deletion with preview and confirmation | **Done** | `deletion/{type}` → `deletion/{session}` → `…/execute`; `deletion_service.py`; `test_infra_phase4.py`, `test_infra_cascade_delete.py` |
| 5–6 Frontend upload, deletion, management | Pages with preview workflow | **Done** | The infrastructure upload and deletion pages; the legacy tabs are now read-only history (6.2) |
| 7 Audit, logging, history | Audit log, upload history | **Done** | `GET /infrastructure/audit…`; `test_infra_phase7.py` |
| 8 Security, testing, deployment | Hardening, tests | **Done** | `test_infra_phase8.py`; the 6.1 tenant sweep covers its routes |
| Excel templates | Per-type templates | **Done** | `upload-types/{type}/template` |

## Findings

1. **IB-1 (low): the two-person approval of a bulk upload isn't built.** The plan's approve / reject became a single
   commit by the uploader. A wrong file can be committed without review. It's mitigated by preview, the error report
   and deletion sessions, but it's a control gap if the plan's review was meant as one.
2. **IB-2 (info): this module now feeds the live network through the mirror** (0087). Its uploads are the way
   existing olts, cabinets and splitter boxes enter the network, while new plant comes through designs and handover.
