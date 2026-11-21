# IF-1 implementation note

Date: 11 November 2026 (Africa/Lagos). Status: verified in isolated library scope; not integrated.

## Scope and requirements

IF-R1/R2/R3, main-plan §§5.1, 8.1, 8.7. Criteria: compile a reviewed published installation snapshot, preserve identity and source input, correctly map basic types/required rules, reject unsupported semantics and cross-tenant/unresolved export policy before producing XML.

## Implemented

New isolated `backend/app/modules/field_collection/{__init__,compiler}.py` and `SUPPORTED_FIELDS.md`; compiler accepts immutable publication identity, producer-shaped field snapshot and an explicit export allowlist/policy reference. Returns deterministic UTF-8 XForm bytes; no application/DB imports or writes. Supports thirteen basic field types; documents unsupported types/rules rather than dropping them. Structured diagnostics aggregate field errors. Producer-shaped synthetic fixture is `backend/tests/fixtures/field_collection/published_installation.json`.

Tests: `backend/tests/unit/test_field_collection_compiler.py`. Initial run failed because module did not exist (IF-1-red.txt). Implemented compiler; first functional run exposed a fixture-helper duplicate label keyword, corrected in the helper; final focused suite passed nine tests with multiple negative/type subcases (IF-1-tests.txt). Further external-parser/artifact checks belong to IF-2.

## Fixed

Test helper now allows custom labels without duplicate keyword arguments. No unrelated application fixes.

## Verification and integration

Command from this worktree: `$env:PYTHONPATH = (Join-Path (Get-Location) 'backend'); python -m unittest discover -s backend/tests/unit -p test_field_collection_compiler.py -v`.

Uses Python 3.14.4 and stdlib unittest to avoid the repository-wide pytest conftest, which boots database/application fixtures for otherwise pure tests. Does not establish full backend CI or production Python 3.12 compatibility. Original red import failure proves missing implementation only; a semantic mutation check is also required before final verification. No actual provider/client test, frontend, route or permission endpoint is claimed. Compiler policy reference is not authorization: future caller must perform real access checks. No shared source/migrations edited.

Next: IF-2 publication manifest and pinned external validator. Provider choice and ownership acknowledgement remain pending for shared integration.

## Subsequent verification/correction

The final [combined evidence](evidence/IF-2/summary.json) and [test log](evidence/IF-2/tests.txt) supersede the initial nine-test result. In-memory wrong-integer mapping fails the actual snapshot journey, then the restored mapping passes. During the real Central pilot, the 71-character tenant/schema ID exceeded its 64-character database limit despite parser acceptance. [A dedicated regression failed before correction](IF-3-central-id-red.txt); `publication_form_id` now emits a stable 58-character Base32 encoding of the complete tenant/schema SHA-256. Different tenants produce different IDs. IF-3's actual publication/readback verifies the correction. ODK Central has since been selected; ownership acknowledgement remains unconfirmed.
