# 11. Dynamic form schema builder

**Plan:** `docs/plans/formbuilder_plan.txt` (May 2026, 9 phases) and `Opsyn_FormBuilder_Implementation_Plan.docx`:
admins design, version and publish forms; forms are associated with modules; submissions are validated, stored in
dynamic tables, reviewed and exported.

A session named "Form builder location capture for infrastructure" was briefly active (2026-11-25). No record of
its work was found in main.

| Phase | Status | Evidence |
|---|---|---|
| 1 Schema | **Done, tested** | `test_form_builder_schema_sql.py` (unit), `test_dynamic_table_rls.py` (integration) |
| 2 Validation engine | **Done, tested outside the gate** | `tests/form_builder/test_validation_engine.py` (passes; **not in CI**) |
| 3 Schema and field APIs | **Done, tested outside the gate** | `tests/form_builder/test_router.py` (passes; **not in CI**) |
| 4 Association and submission APIs | **Done; tests stale** | `tests/form_builder/test_submission_router.py`: **9 failing** (draft, submit, approve, reject, export). `export_submission()` now needs `request`; the mocks are out of date (`out-of-gate-tests.txt`) |
| 5–8 Builder UI, publishing, renderer, association manager | **Done** | `form_builder` frontend; `test_form_builder_migration_api.py` / `_execution.py` (integration, in the gate) |
| 9 Testing and security | **Partial** | See below |

**Size:** 4,802 lines and 38 routes (`form_builder/`); `forms/` 727 lines.

## Findings

1. **FB-1 (medium): 3 form-builder test files are outside the gate, and one is broken.** In
   `test_submission_router.py`, 9 of its tests fail because the code moved on (the submission and export
   signatures) and nobody ran them. They cover submission, approval and export, the paths that write user data.
   Fix: move `tests/form_builder/` under the gate and repair the 9 tests against the current signatures (U46).
2. **FB-2 (info): the location-capture work for infrastructure forms** ("Form builder location capture for
   infrastructure" session) isn't visible in main. Its status can't be assessed from here.
