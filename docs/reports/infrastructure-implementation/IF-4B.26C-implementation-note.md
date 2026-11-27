# IF-4B.26C - Collector onboarding (A: backend and migration, B: UI)

Date: 19 November 2026 (Africa/Lagos). Design and decisions: [IF-4B.26C](IF-4B.26C-design.md).
Evidence: `evidence/IF-4B.26C-A/`.
Status: **26C-A and 26C-B verified in disposable scope against a controlled Central; copied into main 20 November (user-approved), with 0004 chained after 0139.** 26C-L (real Central + device) is still open.
26C-B (UI) and 26C-L (real Central and ODK Collect device) are open. **26C is not complete until
26C-L passes.**

## Delivered behavior (backend)

- **One shared identity service** (`collector_identity.py`) serves both onboarding modes.
  - An identity maps one Opsyn user to one Central App User on one connection.
  - **No token is stored:** neither table has a token column. Central returns the token on
    demand, and Opsyn reads it only to render a QR.
- **Provision:**
  - `POST /collector-identities` records a durable PROVISIONING intent, with no Central call.
  - `POST /collector-identities/{id}/apply` reads Central first and creates at most once. It
    confirms **by reading back the identity's unique display tag**, so the create response,
    which carries the token, is never parsed.
  - A lost or unclear result is recorded as UNCERTAIN and reconciled by readback. A refused
    create marks the identity FAILED and frees the collector's slot.
- **No duplicates:**
  - one current (PROVISIONING/ACTIVE) identity per tenant, connection and user (partial unique
    index plus an advisory lock), and one identity per Central actor;
  - two concurrent requests give one 201 and one 409;
  - an idempotency key replays the same request and conflicts with a different one.
- **Coordinator setup code:** `GET /collector-identities/{id}/setup-qr`.
- **Self-service:** `GET /me/setup-qr?connection_id=…[&save=true]`. It accepts no identity id;
  the identity is resolved from the signed-in user, so no other user's code is reachable.
  `save=true` returns a PNG attachment for same-phone import.
- **Credential handling:**
  - The audit event is **committed before** the image is returned.
  - The SVG/PNG is rendered server-side with segno 1.6.6, so the token never appears as text.
  - Response headers: `no-store`, `Pragma: no-cache`, `nosniff`, a sandboxing CSP and
    `no-referrer`.
  - Rate limit: 10 codes per hour per user and per address (Redis). With no limiter configured,
    the route fails closed (503).
  - An App User revoked on Central gets 409, recorded as `REFUSED`.
- **Revoke:**
  - `POST …/revoke` is refused (409) while active assignments use the App User. Otherwise it
    records REVOKING; apply reads the token, sends `DELETE /v1/sessions/{token}`, and confirms
    by readback.
  - A refused or uncertain revoke stays REVOKING, so a possibly live credential stays visible.
- **Replace** (`POST …/replace`), for a lost device or an exposed code:
  - The old identity goes to REVOKING regardless of assignments, and a new identity is
    provisioned (`replaces`).
  - It returns exactly the active assignments on the old App User **for reissue**; they are not
    rewritten, because Central cannot re-token an App User.
- **Issuance guard:** a collector with a current identity can be issued only their own App User,
  and no other collector's identity App User can be issued to them.
- **Authority:**
  - Coordinator: IF-4B.26's rule, over the identity's design or a design with an active
    assignment for its App User, checked before and (locked) after Central I/O.
  - Self-service: the signed-in user only.
- **Token redaction:** `httpx` logs request URLs at INFO, and a session-revoke URL contains the
  token. A filter on the `httpx`/`httpcore` loggers redacts `/v1/sessions/…` and `/v1/key/…`
  path segments.

## Schema: `if_collection_0004` (`down_revision='0135'`, slot agreed)

- **`fc_inbox.collector_identities`:**
  - no token column;
  - state checks; tenant-scoped FKs to users, connections and designs;
  - app role: SELECT, INSERT, and UPDATE(state, central_actor_id, revoked_by, revoked_at,
    updated_at); no DELETE.
- **`fc_inbox.collector_credential_events`:** append-only; SELECT and INSERT only.
- Both tables: forced RLS, and one `tenant_isolation` policy with USING and WITH CHECK on
  `app.tenant_id`. The raw inbox role has no access.
- A downgrade is refused while any identity or event exists.
- `readiness.py`:
  - `LATER_TABLES` generalizes the post-v0001 tables;
  - the new tables are required at every supported revision except the closed
    `PRE_IDENTITY_REVISIONS`;
  - `SUPPORTED_REVISIONS` gains `if_collection_0004`.

## Changes (worktree only)

- **Backend, 9 files:**
  - new: `collector_identity.py`, `setup_qr.py`, `installation_v0004.py`,
    `migrations/versions/if_collection_0004.py`;
  - changed: `central.py` (App User create/find/token/revoke, redaction filter), `readiness.py`,
    `api_contracts.py`, `router.py` (9 routes), `issuance.py` (guard).
- **Tests:** `tests/unit/test_field_collection_onboarding.py` (15) and
  `tests/integration/test_field_collection_onboarding_db.py` (9 journeys).
- **Dependency:** `segno==1.6.6` (pure Python). It is only in our test image,
  `opsyn-if-tests:onboarding` (pinned plus segno, `.if-tools/onboarding-image/Dockerfile`).
  Main's `requirements.txt` is unchanged; that needs the user's go-ahead and the restructuring
  session's all-clear.

## Verification (`prepare_onboarding.py`, `verify_onboarding.py`, compose project `opsyn-if-onboarding`)

Source: main's current backend, captured read-only (head 0135), plus the 9 owned files. That is
464 files; every other field_collection file equals main. Each DB stage got a fresh clone of the
0130 template, and the upgrade ran in its own process.

1. **Ruff:** clean.
2. **Unit (pass): 37/37.** The 15 new tests cover:
   - create confirmed by tag, with no duplicate;
   - lost and uncertain outcomes; refusal without the response body;
   - a duplicate tag refused rather than guessed;
   - live token read, revoke, already-revoked;
   - **no token in any log record at DEBUG** (the session URL is logged redacted);
   - QR payload round-trip with only the documented keys;
   - SVG and PNG with no token text.
3. **Migration (pass, `migration-run3.json`): 9/9.**
   - Catalog of both tables: forced RLS, policy, exact grants, raw role has none.
   - Partial unique indexes present.
   - Empty downgrade drops both tables and keeps `collector_grants`.
   - Readiness refuses a 0004 stamp without the tables (`schema_shape`), accepts 0135 without
     them, and accepts the real head.
   - A second current identity is refused by the index.
   - A nonempty downgrade is refused, and the tables and head are kept.
   - Runs 1 and 2 were harness defects in the index check: it was too strict, then it read a
     JSON string as a list. Retained.
4. **Onboarding journeys (pass, `onboarding-run1`): 9/9** with real JWT, restricted roles and
   PostGIS.
   - Earlier full runs found only test defects, retained as `regressions-run1` and
     `regressions-run2`:
     - assumptions about counts across tests, and a second fixture assignment that shares App
       User 123 (product correct, as in IF-4B.26B);
     - cleanup run as the app role, which correctly has no DELETE.
5. **Negative control (pass as intended, `negative-final`):** with coordinator authority over identities
   removed in memory, the self-service/IDOR journey **failed exactly once**, because another user reached a
   collector's setup code.
6. **Full regressions (pass, `regressions-final`): 41/41** at `if_collection_0004`, with the new code:
   - onboarding (9);
   - form access;
   - delivery;
   - issuance (with the new guard);
   - collector choices;
   - schema compatibility at the 0004 head.

## Not established / follow-ups

- **26C-L** (real Central test project plus phone) will settle:
  - the App User `server_url` format inside the QR;
  - the Central role our connection needs to create and revoke App Users;
  - Collect's handling of downloaded forms and unsent submissions after revoke and re-configure;
  - the full acceptance list from the user's spec.
- 26C-B UI, which needs coordinated `App.tsx`/`navigation.ts` edits.
- U32: the FC sweep slice now seeds an `identity_id` row. The sweep at 0004 runs after the
  regressions.

## Re-chain after 0138 (19 November)

Main's migration chain moved on:
- another workstream added 0136 (virtual cabinet) and 0137 (splice trays);
- the restructuring session added 0138 (legacy infrastructure retirement); the dev database is at 0138.

Changes, per the agreed rule:
- `if_collection_0004` now has `down_revision='0138'`.
- `readiness.py` adds 0136, 0137 and 0138 to `SUPPORTED_REVISIONS` and to `PRE_IDENTITY_REVISIONS`,
  because they precede 0004.
- Compatibility review: they change net_*/legacy tables only, and their new public tables are
  tenant-RLS and granted to the app role only. Nothing changes in `fc_inbox`, the review guard
  or our grants. Field collection reads only named `net_assets` columns.

Evidence at the 0135 parent is kept in `evidence/IF-4B.26C-A/head-0135/`.

Results at the new chain (fresh read-only capture of main, 470 files; fresh clones):
- unit **37/37**;
- migration **9/9** (`migration-0138.json`): 0130 -> ... -> 0138 -> if_collection_0004; readiness
  accepts 0138 without the new tables and refuses a 0004 stamp without them;
- negative control (`negative-0138`): the self-service/IDOR journey failed exactly once with coordinator
  authority removed, as intended;
- **full regressions (`regressions-0138`): 41/41**.

**U35 (restructuring session):** main's own `readiness.py` stops at 0135, so the dev database (at
0138) currently fails field-collection readiness with `schema_version`. The fix in main is
`SUPPORTED_REVISIONS` plus 0136–0138. **Done 19 November (user-approved; restructuring
session said "clear"):** one write at 13:54:01 UTC, exactly that line.
- Evidence, backup and hashes: `evidence/U35-readiness-0138/`.
- Post-checks: Ruff is clean; the modules import with 12 supported revisions; 0136–0138 require
  `collector_grants`; main's head is still `['0138']`.
- Readiness was not run against the dev database itself (that is the restructuring session's
  stack).

## 26C-B: UI (worktree only)

**New files in `src/features/field-collection/`:**
- `collection.onboarding.api.ts`: setup codes are fetched as `blob` with no-store request headers.
- `setupCode.ts`: view time, status-based error text, and the warned PNG save.
- `SetupCodeView.tsx`:
  - the code is shown from an object URL for 60 s;
  - then the image is removed and the URL revoked, and the page says the credential is still
    valid until revoked;
  - nothing goes into browser storage or the query cache.
- `CollectorSetupPage.tsx` (coordinator):
  - choose a design and a connection; collectors who already have an App User are disabled;
  - create, then apply, with the attempt frozen after a failure ("Resume same request" /
    "Retry same request");
  - show setup code, revoke (the 409 reason is shown), and replace (applies the new App User,
    then revokes the old one, and lists the assignments to reissue with links);
  - reconcile unfinished changes; history.
- `MyOdkSetupPage.tsx` (collector):
  - only the caller's own setups, by connection; no identity id is ever sent;
  - instructions for scanning from another screen and for same-phone import;
  - "Save code image for this phone" only after an explicit warning;
  - pending and revoking states explained, with no code offered.

**Tests:** `CollectorSetupPage.test.tsx` (10, covering both pages) and
`onboarding.navigation.test.ts`.

**Shared files:** `App.tsx` and `layouts/navigation.ts` get two lazy imports, two routes before
`field-collection/:workId`, and two navigation pages.
- They are applied at staging time as exact insertions into main's *current* copies, because the
  worktree's copies are stale.
- The diff is `evidence/IF-4B.26C-B/routes-navigation.diff`; the restructuring session reviewed it
  and saw no conflict.

**Gates on a staged snapshot** (`prepare_onboarding_ui.py`, `run_onboarding_ui.py`): main's frontend
read-only, plus 7 owned files, plus the route insertion.

| Gate | Result |
|---|---|
| typecheck | pass |
| ESLint | **0 problems** |
| onboarding and other navigation tests | pass (3/3) |
| field-collection Vitest | **63/63** |
| shell/navigation suite | pass |
| build | pass |
| main's full Vitest | **481/481** |

Retained runs:
- `run1-lint-warnings/`: 4 warnings, from helpers exported next to components and a `setState` in an
  effect body. Fixed by moving the helpers into `setupCode.ts` and moving the countdown transition
  into the timer callback.
- `run2-fake-timer-test/`: one test advanced 60 s in a single `act`, so React never rescheduled the
  countdown. Fixed in the test by advancing one second per tick; no product change.

**UI fix found by the browser run:** the design and connection selectors stayed enabled while their
options loaded, as the assignments page avoids. They now wait. All UI gates were rerun after the fix:
typecheck, **ESLint 0 problems**, **63/63**, navigation and build pass, and main's full Vitest is
**483/483** (`run3-before-loading-guard/` keeps the earlier set).

## Browser journey (`evidence/IF-4B.26C-B/browser/`)

Setup:
- a real shared app (JWT, RBAC, the host security middleware, Redis rate limiting);
- a fresh clone of the browser-fixture lineage, upgraded to `if_collection_0004` (chained after 0139);
- a controlled Central with a stateful App User directory (create, token readback, session revocation);
- the staged UI on :5181 and the backend on :18094, in compose project `opsyn-if-onboarding-browser`.

**Final run: 6/6 pass, with no external hosts contacted.**
1. The coordinator creates the collector's App User in the UI (intent, then apply), and the
   database shows it ACTIVE.
2. The coordinator shows the setup code. It comes from an object URL, is removed when hidden, and
   no token appears in page HTML, localStorage, sessionStorage or Cache Storage.
3. The collector sees their own code and saves it after the warning. The saved file is a PNG with
   no token text. The coordinator route by id answers 403 to the collector.
4. Replace: the old App User's token is revoked on Central and the new one is live. The
   collector's code works again.
5. Revoke: the Central token is gone, and the collector is offered no code.
6. The audit holds every disclosure (SHOW_QR, SELF_SHOW_QR, SELF_SAVE_QR, SELF_SHOW_QR) and every
   lifecycle step. The provider saw exactly 2 creates and 2 revokes. Every setup-code response is
   an inert PNG with no-store and nosniff.

The screenshots were inspected.

**Finding, product changed (run 4, `run4-csp-override/`):**
- The route's own `Content-Security-Policy: default-src 'none'; sandbox` was **replaced in the real
  app** by the shared security middleware (`app/core/infrastructure.py`, one CSP for every response).
  The DB tests use a bare FastAPI app, so they could not see this.
- Setup codes were SVG for display, which is active content if opened directly.
- **Fix in our module:** both routes now serve the code as a PNG (inert, whatever CSP the host
  applies); SVG rendering is no longer served.
- The shared middleware is unchanged. Letting a route keep its stricter CSP there is a possible
  follow-up for whoever owns `app/core`.

Other retained runs:
- `run1-placeholder-choice/` and `run3-disabled-connection/`: journey selection mistakes. It picked
  the placeholder option, then a paused connection's disabled option. Fixed in the journey.
- `run2-choice-before-load/`: the selectors were enabled while loading (the UI fix above).

## Re-chain after 0139 (20 November)

`0139_connection_allocation` (another workstream) landed in main with `down_revision='0138'`.
- Changes: `if_collection_0004` now has `down_revision='0139'`. `readiness.py` adds 0139 to
  `SUPPORTED_REVISIONS` and to `PRE_IDENTITY_REVISIONS`.
- Review: it adds columns to `net_cables`/`net_fiber_ends`, a splice-tray key and the tenant-RLS
  `net_connection_operations` table. Nothing in `fc_inbox`, the review guard or grants changes, and
  field collection doesn't read those tables.

Results at the new chain, with the PNG change (fresh capture of 472 files; fresh clones). Earlier
evidence is kept in `evidence/IF-4B.26C-A/head-0138-svg/`.

| Check | Result |
|---|---|
| unit | **37/37** |
| migration (`migration-0139.json`) | **9/9** |
| onboarding journeys | **9/9** |
| negative control | failed exactly once, as intended: the engineer got another collector's PNG |
| full regressions | **41/41** |

Retained along the way:
- The first onboarding attempt hit a test typo: a raw `0x89` byte where `` belonged
  (`test-source-before-png-typo-fix.json`).
- The shared test database crashed again at 09:32 UTC: a server process exited with code 2, and
  the server recovered cleanly. The container is capped at 384 MiB of memory and 64 MiB of shared
  memory, and held about 109 disposable `if_*` databases (about 3.5 GB).
- **Cleanup done 20 November (user-approved):** `pilot/drop_disposable_clones.py` first wrote a plan
  (`evidence/test-server-cleanup-2026-11-20/plan.json`), then dropped exactly **95**
  `if_bridge_*`/`if_assignment_*` clones (3.2 GB), with no FORCE and **0 refused**.
- Kept:
  - every template, source or parent database named in evidence, including the 0130 clone
    template `if_discovery_c4a1…` and the browser-lineage parent `if_brief_89a8…`; both
    fingerprints are unchanged;
  - every database still named by a current harness pointer;
  - every other prefix.
- **19 databases (540 MB) remain.** See `result.json`.

**Main's readiness and 0139 (done 20 November):**
- The dev database was moved to 0139 on the user's instruction, so main's readiness refused it.
- With the user's go-ahead, and after the restructuring session's "clear", `'0139'` was added to
  `SUPPORTED_REVISIONS` in main: one write, at 11:21:56 UTC, exactly that line.
- Evidence: `evidence/U35-readiness-0139/`.
- Post-checks: Ruff is clean; the modules import with 13 supported revisions; 0139 requires
  `collector_grants`; main's head is `['0139']`.
- Not run against the dev database itself.

## Copy into main (20 November, user-approved)

The copy ran only after the restructuring session's "clear". It had held writes while its gate
and browser runs were going, and its 6.2 gate passed 1708 tests first.

Pre-checks (re-run by `pilot/copy_onboarding_into_main.py` at write time):
- the worktree files equal the verified bytes;
- main's field-collection code equals the worktree, apart from the owned files;
- main's `App.tsx` and `navigation.ts` are unchanged since staging;
- main has a single head, `['0139']`;
- `segno` was absent from main.

Three network files had changed in main since our capture (`connection_work.py`, `fibre_paths.py`,
`topology.py`, from another workstream). Field collection doesn't use them.

**Landed 13:46:41 UTC, 20 files:**
- the 9 backend files;
- the 7 frontend files;
- the reviewed `App.tsx`/`navigation.ts` insertion;
- `segno>=1.6,<2.0` in `requirements.in`, and `segno==1.6.6` with its PyPI wheel and sdist
  hashes in the hash-locked `requirements.txt`.

Main's originals and every before/after hash are in `evidence/IF-4B.26C-copy-into-main/`.

Post-checks on main:
- single head `['if_collection_0004']`;
- Ruff is clean;
- `main` imports, and the field-collection router has 50 routes, including the 9 onboarding
  routes;
- readiness has 14 supported revisions, accepts 0004, and still accepts a 0139 database without
  the new tables;
- `segno` installs with `--require-hashes`;
- `tsc --noEmit` and ESLint are clean;
- field-collection Vitest **63/63**.

Not done here:
- applying 0004 to any shared or dev database (the dev database stays at 0139 until the user or
  the restructuring session applies it);
- the restructuring session's image rebuild and full gate;
- U32 (the FC tenant-sweep slice in main's suite);
- 26C-L (real Central and phone).

### U39: segno in the dev lock (20 November, user-approved)

The restructuring session found that main's test image installs `requirements-dev.txt` (its own
hash-locked file), which didn't list `segno`. The code didn't fail, but main's gate could not
exercise QR rendering: setup codes would answer "not installed".

**Fixed:** after its "clear", one write at 14:15:56 UTC added the `segno==1.6.6` block, with the
same wheel and sdist hashes and the `-c requirements.txt` / `-r requirements.in` via-comment that
`make lock` would produce, before `sentry-sdk`.
- The file's other uncommitted lines (from another workstream) are untouched.
- `segno` installs from the dev lock with `--require-hashes`.
- Evidence: `evidence/U39-segno-dev-lock/`.

The restructuring session's restarted gate (1708 passed, head `if_collection_0004`) ran before this
change; its image rebuild picks up `segno`.

## U32: field-collection tenant check for main's suite (21 November; worktree only)

The user asked for it. The new file is
`backend/tests/integration/test_tenant_sweep_field_collection.py`, one test, self-contained so it
runs in main's gate where field collection is **not** configured.
- It builds its own app around `register_collection_api`: the same JWT, `TenantMiddleware`, error
  handlers and the sweep's rolled-back `db_session`.
- Central is a recording transport. The evidence inbox and publication runtime are refusing
  stand-ins, so any use by tenant B would crash and be reported.
- It reuses `world`, `_fill` and `_sample` from `test_tenant_sweep_api`.
- It seeds one tenant-A record behind every FC path parameter, including `access_id` and
  `identity_id`.
- It requires that:
  - tenant A can read its work item;
  - tenant B's admin gets 403 or 404 on every parameterized FC route (at least 30, with valid
    bodies and the capture override);
  - there are no 5xx responses and zero provider calls.

Harness: `pilot/verify_u32.py`, compose `opsyn-if-tenant-sweep`, evidence `evidence/U32/`.
- Setup: a read-only capture of main (647 files) plus the new file; a fresh clone upgraded to heads
  (… -> 0139 -> if_collection_0004 -> 0140); run as main's gate does, with
  `FIELD_COLLECTION_CONFIG_FILE=''`.
- `run1`: the new test plus main's `test_tenant_sweep_api.py` gives **5/5 passed**.
- `negative` (the same file with tenant A's token): **fails as intended**, reporting 200/201 leaks
  that show tenant-A ids.
- Environment: our test database and Redis containers had exited (255) when Docker restarted; they
  were started again and recovered cleanly.

**Copied into main (21 November, user-requested; the restructuring session said "clear"):** the
new file only, at 08:11:31 UTC.
- It equalled the verified bytes, was absent in main, and the imported `test_tenant_sweep_api.py`
  was unchanged since verification. Ruff is clean.
- Evidence: `evidence/U32/copy-into-main/`.
- **The restructuring session's full gate, with it included, is green:** 1722 passed, 8 skipped,
  1 xfailed, 0 failed, at head 0140, in the rebuilt image with segno. **U32 is closed.**
- The same session reported that its own `opsyn_test` database on the `opsyn-mr-ci` server was
  half torn down (cause unknown) and recreated empty. This workstream never touches that
  server.

**Dev database and test image (restructuring session, reported 21 November):**
- On its user's instruction, at about 15:29 UTC on 20 November, `alembic upgrade head` took the dev
  database 0139 -> if_collection_0004 -> **0140**.
- Its test image (`opsyn-mr-ci-tests:latest`) was rebuilt from `requirements-dev.txt` and has segno
  1.6.6.
- Its 6.3 gate is green at head 0140 (1719 passed).
- 0140 came from another (Codex) session, at the user's request.

**0140 (U35 pattern):** main now has `0140_design_method` (`down_revision='if_collection_0004'`).
- It adds `designs.selected_method` (nullable, checked). Field collection reads only named
  `designs` columns, so it is compatible.
- Main's readiness does not list 0140, so a database upgraded to 0140 would be refused. The fix is
  `'0140'` in `SUPPORTED_REVISIONS` only (it follows 0004, so it requires the identity tables). It
  needs the user's go-ahead.

## 26C-L: live test on a real ODK Central and phone (23 November 2026)

**Setup**
- **Central:** the user's ODK Central v2026.3.2, behind a Cloudflare quick tunnel with a trusted
  certificate, project 1 "Opsyn" (user-chosen). The existing form `opsyn_infrastructure_capture`
  was never touched.
- **Opsyn account:** Project Manager on project 1, via a session token that the user saved to a
  git-ignored file. It was never printed.
- **Device:** a real Android phone with ODK Collect.
- **Opsyn host:**
  - compose `opsyn-if-live-central`;
  - the verified 26C source on a fresh disposable clone at `if_collection_0004`;
  - nothing mocked;
  - harness `pilot/prepare_live_central.py` and `pilot/serve_live_central.py`;
  - UI on :5182, driven in the built-in browser pane with the fixture's synthetic accounts.
- **Coordination:** the restructuring session paused gates, image rebuilds and Docker restarts for
  the window.

**Results (evidence: `evidence/IF-4B.26C-L/`):**

| # | What | Result |
|---|---|---|
| 1 | Publish the test form (prepare, validate, publish) | PASS: `opsyn_7oypiz67…` v1, confirmed by readback |
| 2 | Create the collector's App User | first attempt **REFUSED** by Central (HTTP 400.13, displayName max 64); recorded FAILED, slot freed. After the fix: **#11 ACTIVE** |
| 3 | Issue the assignment and grant form access | PASS: the picker listed App User #11 from Central; grant **confirmed on Central** |
| 4 | Coordinator shows the setup code; the phone scans it | PASS: Collect configured itself and downloaded the form. **The `server_url` format `<origin>/v1/key/<token>/projects/<id>` is proven on a device.** |
| 5 | Phone submits (GPS, photo) | PASS: 2 submissions from #11; one with a mistyped reference `Shjxjxhxbxbhx` and box `FAT001`, one correct |
| 6 | Opsyn discovery | first step **refused the whole page** because of the typo row. After the fix: **only the correct submission captured**, 2 of 2 attachments |
| 7 | Forward and separate review | accept **refused by the position tolerance rule** (the real GPS is far from the fixture asset's location); reject with a note recorded |
| 8 | Replace (lost phone) | PASS: **#11 revoked on Central** (no token, still listed); **#13 created**; reissue list = assignment 7662a92e |
| 9 | Revoked credential on the device | PASS: an offline-saved form failed to send with "authentication … does not have rights"; Central count unchanged |
| 10 | Reconfigure with the new code, then send the waiting form | the **waiting form survived** reconfiguration and **uploaded under #13**, still carrying the old reference |
| 11 | Discovery for the reissued assignment (e611a3f7, #13) | PASS: scan **SUCCEEDED with 0 captured**; the stale-reference submission is not attached |

Other observations:
- The phone briefly failed to resolve the tunnel hostname (its own DNS); a retry worked. Opsyn was
  not involved.
- The QR code was shown three times; each showing is audited.

**Two product defects found and fixed (worktree; live host ran with them, and the deltas are
recorded):**
1. `central.py`: Central limits App User `displayName` to 64 characters. The label is now shortened
   and the `[opsyn-<tag>]` suffix kept whole. A unit test was added; the fake Central now enforces
   the limit.
2. `discovery_page.py`: a reference that is not a canonical UUID (a collector's typo) is skipped
   instead of refusing the whole page; all other refusals are kept. A unit test was added.
- Unit tests: **32/32**.
- **Not yet done:** DB regressions on these two files, and the copy into main (needs the user's
  go-ahead).

**Behaviour to document for coordinators:**
- After a replace, forms already filled or saved on the phone keep the **old** assignment
  reference. Even when sent with the new code, Opsyn attaches them to **no** assignment. They need
  re-filling against the reissued assignment, or an explicit reconciliation feature (not built).
- Real positions are checked against the planned asset location, so live acceptance needs either
  matching fixture positions or an approved variation.

**Left on the user's Central:**
- the test form (v1);
- App Users #11 (revoked) and #13 (**active**: revoke it or keep it for more tests);
- three test submissions.
The session token in `.if-tools/live-central/central.token` expires about 24 hours after login.
Delete the file when finished.

### Live-test cleanup (25 November)

- Both copies of the Central session token were deleted:
  - `.if-tools/live-central/central.token`;
  - the live harness's private copy.
- No token file remains under `.if-tools`.
- App User #13 could **not** be revoked from here: the quick-tunnel address is gone and the
  token had expired. The user revokes it in Central's UI (project "Opsyn" → App Users → #13 →
  Revoke).
- Also left on the user's Central: the test form, App User #11 (revoked) and three test
  submissions.

## Stale-reference fix: forms filled before a replace (25 November; worktree only)

Closes the gap found in step 11 of the live test: a form filled under the old setup code, sent
after the collector scanned the replacement code, was attached to no assignment.

User decisions (25 Nov): **automatic, strict**; the old assignment is **left to the coordinator**
(no automatic retirement); no migration.

**Rule** (`reissue.py`, `previous_references`): a reissued assignment also accepts a reported
reference that names an earlier assignment only when all of these hold:
- the submission comes from **this** assignment's App User (the submitter filter is unchanged);
- that App User's identity replaced the earlier assignment's App User through Opsyn's own recorded
  chain (`collector_identities.replaces`, followed for the same tenant, connection and collector,
  at most 20 steps);
- the earlier assignment is for the same collector, asset, connection and published form version;
- the form still names this box (the box-code check is unchanged).

The old assignment never captures these forms: its chain has no predecessor, and its submitter
filter is the revoked App User. A form naming any other assignment is still skipped.

**Wiring:**
- `intake_values.matches_assignment` and `discovery_page.parse_page` take the accepted earlier
  references.
- `discovery.prepare_discovery` passes them to `CentralAdapter.discover_page`.
- `intake.capture_assigned` re-reads them inside the locked transaction (no provider I/O there).

**Reviewer visibility:** the receipt detail returns `previous_assignment`, the earlier reference
the form named (null otherwise). The evidence dialog shows "Filled under a previous assignment
(...) before the collector's setup code was replaced. Check that it describes this box."

**Verification** (`prepare_reissue.py`, `verify_reissue.py`, `prepare_reissue_ui.py`,
`run_reissue_ui.py`, compose project `opsyn-if-reissue`; evidence in
`evidence/IF-reissue-references/`):
- Unit: **54/54**. The new tests check that a predecessor reference is accepted only with the same
  App User and box, and that discovery finds it while still refusing a wrong box.
- DB (fresh clone upgraded to 0142, read-only capture of main plus 18 owned files): the new
  onboarding test replaces App User 123 with 124 and checks:
  - the reissued assignment accepts exactly the old one;
  - the old assignment accepts nothing;
  - an App User outside the chain, and another collector's work, are excluded.
  - Full suite (`regressions`): 97 tests ran, with **0 failures** and the same 9 inbox skips
    as before (those need `verify_inbox.py`).
  - One error: the new test's assertions passed, but its own `rollback()` ended the fixture's
    transaction before teardown. It now uses a savepoint, and the old test pin is kept as
    `test-source-before-teardown-fix.json`.
  - Re-run on a fresh clone at 0142 (`targeted`, the new test plus the existing replace
    test): **2/2**.
  - Unit tests after the change: **54/54**.
- Frontend (main's current UI with the 3 owned files overlaid): typecheck and lint clean; Vitest
  **65/65**, including the new reviewer-note test.
  - Main is ahead of the worktree in 5 other field-collection UI files: the restructuring
    session's polish. The snapshot keeps main's copies, recorded as `main_ahead_kept_from_main`.
- Not yet done: a live re-run on Central.

### Copy into main (2026-11-25 09:29:00 UTC, user-approved; restructuring session "clear")

- `copy_reissue_into_main.py` applied the change onto main's current files. Main's copies differed
  only by the 10 lines this change replaces (`replaced-lines.json`), and each result equals the
  worktree file.
- **New:** `reissue.py`. **Edited:** `intake_values.py`, `discovery_page.py`, `central.py`,
  `discovery.py`, `intake.py`, `workspace.py`, the intake and discovery unit tests,
  `collection.api.ts`, `CollectionWorkspacePage.tsx` and its test.
- Not copied: the onboarding DB test, since main's suite has no field-collection integration tests.
- Main's 5 newer field-collection screens were left untouched. They are not the restructuring
  session's work (it says it has not edited any field-collection frontend file).
- Backups and hashes: `evidence/IF-reissue-references/copy-into-main/`.
- Post-copy checks on main:
  - ruff clean; `main` imports;
  - unit `-k field_collection`: **100 passed, 4 skipped**;
  - `tsc` and ESLint clean;
  - field-collection Vitest **65/65**.
