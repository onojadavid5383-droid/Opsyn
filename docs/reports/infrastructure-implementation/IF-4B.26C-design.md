# IF-4B.26C — Collector onboarding: App User provisioning, setup QR (two modes), revocation

Date: 19 November 2026 (Africa/Lagos). Status: **design agreed; 26C-A next.**
Builds on: IF-4B.25 (App User picker), IF-4B.26 (form-access grants).

## User decisions (19 November)

- **Both onboarding modes in one phase**, built on one shared provisioning service:
  - **Coordinator QR:** an authorized coordinator shows a selected collector's setup QR in a
    short-lived, authenticated view.
  - **Collector self-service ("My ODK setup"):** a signed-in collector sees only their own setup.
- **Authority:** issuing coordinators (current project owner with `deployment.update`) and
  settings admins. This is the same authority as form access.
- **Lifecycle:** provision, then **revoke** and **re-provision** (replacement). Rename is out.
- **Migration:** `if_collection_0004`, slot coordinated with the restructuring session (after
  0135). It has the same tenant, forced-RLS and readiness rules as 0003.
- **Security floor:**
  - App User tokens are never stored in Opsyn's database, logs, analytics or browser storage.
  - The QR is treated as a credential: authenticated, rate-limited, no-store, audited.
  - Expiry of the QR *view* must not be presented as expiry of the credential.
  - Revocation uses Central's own mechanism.
  - Cross-user access and IDOR are refused.
- **Completion gate:** not complete until both flows pass end-to-end against a **real ODK
  Central test environment and a real ODK Collect device** (see "Gates").

## ODK facts this design relies on (docs.getodk.org, read 19 November)

- **Create:** `POST /v1/projects/{p}/app-users {displayName}`. The response includes `id` and
  `token`.
  - The App User starts with no rights; forms are granted per form (IF-4B.26 already does this).
- **Token readable later:** list and get-by-id return `token` while access is live. If `token`
  is absent, the App User has been revoked.
  - So Opsyn never needs to keep the token: it reads it from Central at display time.
- **Revoke:** `DELETE /v1/sessions/{token}`.
  - The App User stays listed and keeps its submission attribution.
  - Its QR stops working, and configured devices lose access.
  - There is **no re-token**: "Create a new App User if you need a new QR Code."
  - Re-provisioning therefore always creates a new App User (a new `central_actor_id`).
- **QR payload:** JSON with `general`, `admin` (both required, may be empty) and `project`
  (name/icon/color), zlib-compressed, then Base64, then a QR code.
  - Settings left out of the payload are reset to defaults on scan.
  - The App User `server_url` is `https://<host>/v1/key/{token}/projects/{p}`. This is
    inferred from the documented `/v1/key/{token}/…` prefix, not stated on the QR page, so it
    must be proven on a real Collect device.
- **Same device:** Collect supports *Import QR code* from an image saved on the device, and
  manual entry. No deep link or URL scheme is documented.
- **Not documented:** what Collect does with downloaded forms and finalized-but-unsent
  submissions after revocation, and whether they can be sent after re-configuring. This must
  be established on the device (acceptance test 7).
- **Not confirmed:** which Central project roles may create, list and revoke App Users. The docs
  table suggests Administrator and Project Manager. The approved connection's role must be
  confirmed on the real test Central.

## Shared backend (one service, two modes)

New `collector_identity.py`. Its tables hold no tokens:

- **`fc_inbox.collector_identities`:** one row per (tenant, connection, Opsyn user,
  generation):
  - `id`, `tenant_id`, `connection_id`, `project_id`, `user_id` (FK users, tenant-scoped);
  - `central_actor_id`, `display_tag`;
  - `state` (PROVISIONING | ACTIVE | REVOKED | UNCERTAIN);
  - `created_by`, `created_at`, `revoked_by`, `revoked_at`, `replaced_by`.
  - Partial unique index: at most one non-REVOKED row per (tenant, connection, user), so there
    are **no duplicate App Users**.
- **`fc_inbox.collector_credential_events`:** append-only audit:
  - `tenant_id`, `identity_id`, `actor_user_id`;
  - `action` (PROVISION | SHOW_QR | SELF_SHOW_QR | REVOKE | REPLACE);
  - `outcome`, `created_at`, `request_id`.
  - The app role gets INSERT and SELECT only.

**Provisioning** (durable intent first, as in publication and form access):
- Write PROVISIONING with a unique `display_tag`, for example `opsyn:<identity uuid>`.
- POST to Central once.
- Confirm by readback: list App Users and match the tag. An unclear result becomes UNCERTAIN
  and is reconciled by readback, never by a second create.

**Mapping rule:**
- The collector's App User is the identity's `central_actor_id`.
- Issuing an assignment (IF-4B.25) to a user with an ACTIVE identity uses that actor.
- A free-choice App User that conflicts with the user's ACTIVE identity is refused.

**Show QR** (both modes call one function, `setup_payload(identity)`):
- Authority check, then read the token from Central for that actor.
  - If `token` is absent, the identity is revoked: record it and answer 409.
- Build the Collect settings:
  - `general.server_url`;
  - empty `admin`;
  - `project.name` set to the connection's label;
  - nothing else, so the user's other Collect settings reset only as the docs describe.
- Render the QR **server-side as SVG**, so the token is never a JSON field in the browser.
- Response headers: `Cache-Control: no-store, private`, `Pragma: no-cache`, and
  `Content-Disposition: inline`.
- Nothing is logged except the audit event, which holds no payload and no digest of it.
- Rate limits use the existing Redis limiter pattern from `export_security.py`, per user and
  per IP; for example 10 QR views per hour per user, then 429.

**Modes:**
- Coordinator: `GET /field-collection/collector-identities/{id}/setup-qr`. Authority is the
  issuing coordinator or a settings admin for that connection.
- Self-service: `GET /field-collection/me/setup-qr`. It takes **no id**: the identity is
  resolved from the authenticated user, so there is nothing to tamper with (IDOR-proof by
  construction).
  - Only ACTIVE identities qualify, on connections the user has an active assignment for.

**Revoke:**
- Refused (409) while the identity has active issued assignments, as with form-access revoke.
  The coordinator retires or reissues them first.
- Readback-first `DELETE /v1/sessions/{token}`. Confirmed when the token is absent.
- UNCERTAIN is reconciled by readback.

**Replace (re-provision):**
- One explicit action: provision a new identity (new App User), then revoke the old one, both
  audited and linked (`replaced_by`).
- Active assignments bound to the old actor are **listed for reissue**, not rewritten, because
  a work item's `central_actor_id` is part of its issued snapshot. Form grants for the new actor
  use the existing IF-4B.26 flow.

## Frontend

A new **"Field collection setup"** area:
- **Coordinator setup:** pick collector, provision, show QR, revoke, replace, history.
- **My ODK setup:** the collector's own QR and instructions.
- Collector assignment status, and clear error and recovery text.
- The QR view stays open briefly (for example 60 seconds, or until closed). The view then
  clears the image from the DOM and says "**The view closed; the credential is still valid
  until revoked.**"
- No `localStorage`/`sessionStorage`; the QR image is fetched without caching.
- **Same-device:** off by default. Option: an explicit "Save QR image to import on this phone"
  that warns the image is a live credential and records SELF_SHOW_QR with a `saved` flag. This
  needs your decision (see below).
- New routes and navigation entries touch `App.tsx` and `layouts/navigation.ts`, which are
  shared with the restructuring session, so that edit is coordinated with it before writing.

## Dependencies (shared files)

- QR rendering: a pure-Python SVG encoder (`segno`, no native code) in the backend
  requirements, and the pinned test image rebuilt with it. The frontend needs no QR library.
- This changes main's `requirements.txt`, so it must be coordinated with the restructuring
  session and needs your go-ahead.

## Stages and gates

- **26C-A, backend:**
  - service, routes and migration `if_collection_0004`, plus readiness entries;
  - controlled-Central tests: create, list, readback, revoke and replace;
  - UNCERTAIN reconciliation, no duplicates under retry or races;
  - IDOR and cross-tenant refusals (tenant sweep extended);
  - a no-token-in-logs scan;
  - cache headers and rate limits.
- **26C-B, UI:** both modes, Vitest, typecheck/ESLint/build, and browser journeys against
  controlled Central, including DOM clearing and no browser storage.
- **26C-L, live gate (required for "complete"):** a real ODK Central test environment plus a real
  ODK Collect device. Prove:
  - acceptance tests 1–8, including that the revoked credential fails on the device;
  - what happens to downloaded forms and unsent submissions after revocation and
    re-configuration;
  - the `server_url` format.
  - This needs a Central test project and connection token you provide, and a phone. Nothing in
    this workstream has used a live Central so far.

## Decisions settled (19 November)

1. **Same-device save: allowed with a warning.** "Save QR image" is an explicit action in
   *My ODK setup* only.
   - It warns that the image is a live credential until it is revoked.
   - Each save is audited (`SELF_SHOW_QR`, `saved=true`).
   - The image is served once with no-store headers and is never kept by Opsyn.
2. **Rendering: server-side SVG via `segno`.** It is a backend dependency.
   - Before it lands in main's `requirements.txt`: the user's go-ahead, then tell the
     restructuring session and wait until no gate of theirs is running, because it rebuilds
     their `opsyn-mr-ci` test image.
   - Until then, the worktree verifies with segno only in our own test image.
3. **Live gate: build first, provide later.** 26C-A and 26C-B are verified against a
   controlled Central. 26C-L waits for a Central test project, scoped token and phone from the
   user. **26C is not complete until 26C-L passes.**

**Coordination (restructuring session, 19 November):**
- `if_collection_0004` takes `down_revision='0135'`.
- Their 6.2 may add 0136 soon. Whoever lands first keeps their parent, and the other re-points
  before writing into main. If ours lands first, they chain to `if_collection_0004` and add
  0136 to `SUPPORTED_REVISIONS` only.
- The exact `App.tsx`/`navigation.ts` diff goes to them before it is written.
- Any write into main's backend waits for their all-clear (U27).

## Out of scope

Bulk provisioning, App User rename, project-level roles, unattended workers, the ODK
submission-to-Opsyn sync pipeline (unchanged), and any production deployment.
