# IF-4B.26 - Collector form-access provisioning (A: backend, B: UI)

Date: 18 November 2026 (Africa/Lagos). Design and user decisions: [IF-4B.26](IF-4B.26-design.md).
Evidence: `evidence/IF-4B.26A/` (backend/migration) and `evidence/IF-4B.26B/` (UI/browser).
Status: **verified in disposable scope; copied into main 18 November (user-approved).**

## Delivered behavior

The issuing coordinator (current project owner with `deployment.update`, or a settings admin)
explicitly grants or revokes the assigned App User's access to the exact published form on ODK
Central, from the issued assignment page.
- Each change is first recorded as a durable intent, with no remote call. A separate apply then
  reads Central first and writes at most once.
- The outcome is decided by readback:
  - **CONFIRMED**: the change was made and read back;
  - **ALREADY**: Central was already in the requested state, so nothing was written;
  - **REFUSED**: Central refused the write, so nothing changed (shown with its reason);
  - **UNCERTAIN**: the outcome couldn't be confirmed. It is recorded, and applying the same
    intent again reconciles it by reading back first, never by a blind second write.
- A grant requires the exact published version and an active assignment.
- A revoke is refused (409) while another active assignment still needs the same App User on
  the same form.
- Authority is checked before provider I/O and again, locked, after it. If it was lost
  mid-call, the response is 403 and the intent stays PENDING until an authorized apply
  reconciles it.
- The same key with the same request replays; a different request conflicts.
- History shows each action and outcome. It has no tokens, digests or keys.
- No App User creation, tokens, QR codes or credential delivery (26C).

## Changes (worktree only)

**Backend (7 owned files):**
- `central.py`: adds `set_form_access`, `AccessUncertain` and `AccessRefused`.
- `form_access.py` (new): the intent, apply and history service.
- `api_contracts.py`: adds `FormAccessRequest`.
- `router.py`: three routes under `/issued-assignments/{id}/form-access`.
- `installation_v0003.py` (new).
- `migrations/versions/if_collection_0003.py` (new): `down_revision='0134'`, a slot agreed with
  the restructuring session.
- `readiness.py`: verifies `fc_inbox.collector_grants` whenever present and refuses the 0003
  stamp without it, so later revisions need only a `SUPPORTED_REVISIONS` entry.

**Tests:**
- `test_field_collection_form_access.py` (9 contracts) and `test_field_collection_form_access_db.py`
  (8 journeys).
- The schema-compatibility test now takes its reviewed head from the harness
  (`IF_REVIEWED_HEAD`, default 0134).

**Frontend:** the three assignment files (API client, page, test) gain the "Collector form access"
panel.

## Verification

Backend source: main's current backend, captured read-only, plus the 7 files (458 files).
`prepare_access.py` refuses if any other field-collection file differs from main or if main has
moved past 0134. Each DB stage got a fresh clone of the 0130 template.

1. **Unit (pass):** 23/23 (9 new form-access contracts, plus the central and collector-directory
   contracts).
2. **Migration (pass, `migration.json`):**
   - a single head, `if_collection_0003`, chained after 0134;
   - forced RLS, with one `tenant_isolation` policy whose USING and WITH CHECK both read
     `app.tenant_id`;
   - the app role can SELECT/INSERT and UPDATE only `outcome`/`resolved_at`, with no DELETE;
     the raw role has no access;
   - an empty downgrade drops the table;
   - readiness refuses the 0003 stamp without the table (`schema_shape`) and accepts the real head;
   - a **nonempty downgrade is refused**, and both the table and the head are kept.
3. **Real JWT/restricted-role/PostGIS regressions (pass): 23/23** at `if_collection_0003`.
   These are the 8 form-access journeys plus delivery, collector-directory and schema-compatibility.
   - Run 1 never started: the harness imported `main` before setting `DATABASE_URL`. It was
     fixed and retained as `run1-import-order-*`.
4. **Negative control (pass as intended):** with the post-I/O authority check removed in memory,
   the owner-loss journey got **200 instead of 403**.
5. **UI gates (pass):**
   - typecheck, ESLint and build;
   - **52/52** field-collection tests (5 new);
   - 26/26 navigation;
   - main's full parallel Vitest **462/462** with no timeouts;
   - two UI negative controls caught and restored: retrying with a new key, and showing the
     panel despite a denied history.
   - The first unit run's three failures were test timing and labels (dialog close animation,
     and a "Close" label that duplicated the modal's own). They are retained as `run1-test-timing/`.
6. **Real browser journey at `if_collection_0003` (5/5 pass).** Controlled Central with real
   grant state.
   - The coordinator issues with the App User picker. The collector is **refused** instructions
     without the grant (403).
   - The coordinator confirms **Grant form access** (CONFIRMED). The same collector then gets
     instructions (201).
   - **Revoke is refused (409)** while 2 other active fixture assignments share App User 123 on
     this form, with no provider write. Those two were then retired on this disposable clone
     only, and **Retry same request** with the frozen key confirmed the revoke. Delivery is
     refused again (403).
   - History survives reload.
   - The database has exactly `GRANT/CONFIRMED` and `REVOKE/CONFIRMED`, and the provider saw
     exactly one POST and one DELETE.
   - No external hosts were contacted.
   - Run 1 (`run1-shared-revoke/`) found the shared-grant refusal first. The journey's
     assumption was wrong, not the product.
   - Screenshots were inspected.

## Copy into main (18 November, user-approved)

Pre-copy checks:
- main had a single `alembic heads` of `['0134']` (read-only check);
- main's backend still equalled the verified 458-file capture (owned files aside);
- main's frontend files were still the 25B copy;
- the worktree equalled the verified bytes.

The restructuring session was messaged before and after; its 0135 will chain after
`if_collection_0003`. Ten files were copied: 7 backend and 3 frontend. Main's originals are backed
up in `evidence/IF-4B.26-copy-into-main/main-before/`, and the hashes are in `copy.json`.

Post-copy checks, run on main:
- single head `['if_collection_0003']`;
- the app imports with collection configured and registers 41 field-collection routes,
  including the 3 form-access routes;
- Ruff passes on field_collection;
- `tsc --noEmit` and ESLint pass;
- **52/52** field-collection Vitest.

The restructuring session runs its full backend gate (including the tenant sweeps over the new
routes) and main's full Vitest.

## Tenant sweep at if_collection_0003 (after the copy)

The restructuring session's gate on main passed:
- ruff clean;
- 0134 -> if_collection_0003 on a fresh DB;
- 1683 passed, 8 skipped, 1 xfailed, 0 failed;
- its DB tenant sweep covered `collector_grants`;
- main's Vitest 462/462.

Its HTTP sweeps run without field collection configured, so they don't reach our routes. Our
check covers them on a fresh capture of main as it is now (625 files, field_collection identical
to the worktree), with fresh clones at `if_collection_0003` (`evidence/IF-4B.26-sweep/`).
`sweep_fc_world.py` adds one tenant-A intent as `access_id`.
- The restructuring sweep, unmodified: **4/4**. All 41 field-collection routes were registered,
  so the no-token check covered the 3 form-access routes. Tenant B made no provider calls.
- Our check: **2/2**. **26** parameterized field-collection routes were probed as tenant B's
  admin, with **0 leaks and 0 crashes**. The form-access routes answered GET 404, apply 404, and
  POST 422 (the empty-body limit, U33).

### Under the U33 rule (valid bodies; a record route must answer 403/404)

The restructuring session's sweep now sends minimal valid bodies and query parameters
(`_body`, `_params`) and treats anything other than 403/404, including 422, as a finding. Our
check imports the same helpers by name and applies the same rule, re-run on a fresh capture
of main and fresh clones at `if_collection_0003`.
- Their sweep, unmodified, with field collection registered: **4/4**.
- Our check, first run (`sweep-fc-run1-capture-422-*`): 25/26 answered 404. `POST
  /work-items/{id}/capture` answered 422, because `CaptureRequest.instance_id` must be
  `uuid:<canonical uuid>`. That is enforced by a Python validator (`receipts.source_id`) that
  is invisible to OpenAPI, so `_body` cannot build it. Nothing leaked.
- Our check now has a commented `BODY_OVERRIDES` entry for that one route, with no product
  change. Rerun: **2/2, all 26 parameterized field-collection routes answer 404**. That
  includes capture with a valid body and all three form-access routes.

## Not established / follow-ups

- Revoking on a paused connection is refused, like every adapter use. Not on a live Central; no
  device.
- Each launcher run left its vite preview `node` process listening (5179, 5180). These were
  found and stopped. **Fixed (harness only):** `with_server.py` (main's helper, not edited) starts
  the preview with `shell=True` and `terminate()`s only the `cmd.exe` wrapper. Both launchers now
  wrap the run in `pilot/stop_preview.py`'s `owned_port`: it refuses to start if the port is
  already in use, and afterwards ends the listener's process tree (`taskkill /T /F`) only if its
  command line is a vite preview on that port. Proof run on 5180 with the 26B snapshot and a
  stand-in journey: after the helper exited, node PID 43596 was still listening; after
  `owned_port`, nothing was.

## 0135 lands after if_collection_0003 (18 November, restructuring session)

The restructuring session wrote `0135_import_keywords.py` (`down_revision='if_collection_0003'`)
in main and made the agreed one-entry change to our `readiness.py`: `'0135'` in
`SUPPORTED_REVISIONS`.
- Checked read-only:
  - ignoring line endings, the only difference is that entry. Their edit also switched the file
    from CRLF to LF;
  - parsing both migration directories, main has 121 revisions and a single head, `['0135']`.
- Main's `readiness.py` was copied byte-for-byte into the worktree, so the field-collection trees
  are identical again. The previous worktree copy is in the session scratchpad.
- Compatibility review by inspection:
  - 0135 widens `layer_key` on `design_inputs`/`design_input_uploads` and adds
    `design_import_keywords` in `public` with forced tenant RLS;
  - it doesn't touch `fc_inbox`, the review guard, or any grant;
  - 0108's default privileges grant new public tables to `opsyn_app` only, so the raw inbox
    role's "no public access" check is unaffected.
- **Run on a disposable database (user-approved; `evidence/IF-4B.26-0135/`).**
  - Setup:
    - `prepare_readiness_0135.py` captured main read-only (627 files; head 0135; field_collection
      identical to the worktree);
    - one fresh clone of the 0130 template, `if_bridge_4f46adbbb4b947f1`;
    - `verify_readiness_0135.py` in compose project `opsyn-if-readiness-0135`;
    - the clone was upgraded 0130 -> ... -> 0134 -> if_collection_0003 -> 0135.
  - **7/7 pass:**
    - single head 0135, whose parent is if_collection_0003;
    - stamped 0135;
    - **readiness (real `opsyn_app` + `if_inbox_raw` sessions) accepts 0135**;
    - `design_import_keywords` has forced RLS and exactly one policy, `tenant_isolation`, with
      USING and WITH CHECK on `app.tenant_id`;
    - the app role has DML on it; the raw inbox role has none.
  - **Gap found (probe):**
    - With 0135 stamped and `fc_inbox.collector_grants` dropped (on the clone), readiness still
      answered **ok**. It refuses a missing table only at exactly `if_collection_0003`, so any
      later revision passes without it, and the form-access routes would then fail at runtime
      instead of at startup.
    - It takes manual drift to hit, but readiness is meant to catch exactly that.

### Readiness fix (19 November, user-approved; copied into main 19 November)

**Change:** `readiness.py` replaces `GRANTS_REVISION` with a closed set,
`PRE_GRANTS_REVISIONS` (if_collection_0001, if_collection_0002, 0130 to 0134).
- A missing `collector_grants` is refused (`schema_shape`) at every supported revision outside
  that set.
- New revisions go into `SUPPORTED_REVISIONS` only, so they require the table by default.
- The restructuring session agreed, and was told never to add to the closed set.

**Verification** (`evidence/IF-4B.26-0135/fix/`; stage `IF_R135_STAGE=fix`; main's current
backend plus the worktree's `readiness.py`; every other field_collection file must equal main):
- **Fix probe, `fix-run1` (9/9):**
  - the 7 checks above;
  - **refuses 0135 without `collector_grants` (`schema_shape`)**;
  - still **accepts the same database stamped 0134** (before the table existed).
  - `run1` (the unmodified readiness) is the negative control: it answered `ok` to the same probe.
- **Schema compatibility, `schema-run2` (2/2):**
  - `SchemaCompatibilityJourney` with `IF_REVIEWED_HEAD=0135`: the host starts at the reviewed
    head without provider I/O, and an unknown future stamp is refused.
  - The upgrade ran as its own process, as in `verify_access.py`.
- **Ruff:** clean on field_collection (ruff 0.17.3 from the pinned image, no network).
- **Discarded runs, retained:**
  - `suite-run1`: the upgrade ran in the same process as the tests, so the app's settings were
    bound to the superuser URL.
  - Mid-run, at 16:02:47 UTC, a Postgres server process exited (code 2), and the shared test
    server went into crash recovery until 16:06. It recovered cleanly, and the next clone's
    template fingerprint still matched.
  - Of its 5 DB errors and failures, 3 were the outage. 2 were `StartupJourney` cases written
    for `verify_bridge.py`'s harness (application role `if_inbox_app`, its own test order),
    which neither reach the changed branch nor hold under `opsyn_app`.
  - `schema-run1`: `runtime_role`, from the same in-process upgrade.
- **Not run:** `StartupJourney` under its own harness (`verify_bridge.py`). The fix only adds a
  refusal when the table is absent, and every startup case has the table present.
- **Environment note:** the test server holds 76 disposable `if_bridge_*` databases (about
  2.4 GB), and checkpoints take about 270 s. Dropping old clones would need the user's go-ahead.

**Copy into main (19 November, user-approved).**

Pre-copy checks:
- main's `readiness.py` still equalled the captured bytes;
- every other field_collection file equalled the worktree;
- main's head was `['0135']`;
- the worktree file equalled the verified bytes.

The restructuring session was messaged before the copy. One file was written, at
2026-11-19 07:29:36 UTC. Main's original is in `evidence/IF-4B.26-0135/copy-into-main/main-before/`,
and the hashes are in `copy.json`.

Post-copy checks, read-only, in the pinned image with no network:
- Ruff is clean on field_collection;
- `readiness` and `install_roles` import, with 9 supported revisions, 7 of them pre-grants;
- nothing in main references `GRANTS_REVISION`;
- the head is still `['0135']`.

**Timing conflict (U27):** the restructuring session's request to hold the copy arrived after
the write. Its C.7 browser runs were using the dev stack (`uvicorn --reload` on main's checkout),
so this write reloaded that backend. The session was given the landing time, so it can repeat
any run that straddled it; it was not reverted, because a revert would trigger a second reload.
From now on, check with that session for running dev-stack tests before any write into main's
backend.
