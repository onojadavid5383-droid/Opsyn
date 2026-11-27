# 9. Enterprise Workflow Engine (Phase 5)

**Plans:** `docs/plans/phase5_plan.txt` (May 2026, 16 phases: tasks as the only way to create a project, department
routing, pipelines, dual approval, archive references, comments, forward and backward control, soft delete,
governance, integration triggers), the Phase 5 corrective plan and the Phase 4 plan (`.docx`, no text extract).

The restructuring's classification addendum (C.0–C.8) later reorganised its UI (Tasks: Internal / External;
Engineering projects) without changing the engine.

| Phase | Status | Evidence |
|---|---|---|
| 1 Schema (0043–0050) | **Done** | Migrations 0043–0050 in the chain; the 6.3 rehearsal covers the chain from 0109 |
| 2 Task engine refactor | **Done, tested** | `tasks/service.py`; `test_task_service.py`, `test_task_router.py` |
| 3 Internal workflow (department scoping) | **Done, tested** | `task-scope.e2e.ts` (C.2); the 6.1 tenant guard on tasks |
| 4 External task → project automation | **Done** | `projects/auto_generator.py`; C.3 collections (`test_project_classification_db.py`) |
| 5 Department assignment | **Done, little tested** | Assignment routes in `tasks/router.py` |
| 6 Notifications | **Done** | `notification_service`; 6.4 fixed the bus ordering |
| 7 Pipeline (stages) | **Done, little tested** | `pipeline_service.py`. Its only test is 6.4's (start and advance notify once). Push-back, gates and parallel stages are untested |
| 8 Dual approval of completion | **Partial** | `approve_done` / `can_approve_task_completion`. One authorised approver, not a literal two-party approval as the plan's title suggests |
| 9 Archive references | **Done, untested** | `archive_ref` code in 4 files |
| 10 Comments | **Done** | Task and stage comments |
| 11 Forward and backward control | **Done, untested** | `advance_stage`, `push_back_stage` |
| 12 Soft delete and recovery | **Done** | The Tasks › Deleted view (C.1) |
| 13 Audit and governance | **Done** | `audit_service` (16 files); the 6.1 tenant filter on the audit list |
| 14 Frontend refactor | **Done, revised** | Later reorganised by C.1–C.4 |
| 15 Integration triggers (external sources) | **Done** | `source_app`; external routes |
| 16 QA and deployment | **Partial** | See the gaps below |

## Findings

1. **WF-1 (medium): the pipeline engine is nearly untested.** It has stage gates, parallel stages, push-back and
   approvals, but its only test is 6.4's notification check. Two real defects lived in it until 6.4: a duplicate
   notification on every advance, and silence on a start.
2. **WF-2 (low): "dual approval"** is a single permitted approver in code. Confirm whether two-party completion was
   intended.
