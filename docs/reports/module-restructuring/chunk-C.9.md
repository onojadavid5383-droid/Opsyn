# Chunk C.9: Project abbreviation and device identity

The user asked for this on 2026-11-21. It is outside the review plan's numbered chunks and follows the classification
addendum (C.x). Migration **0141**.

## What the user asked for, and the decisions

- **The design list:** shows the method that made each design as a plain label, **Hybrid** or **Manual**, not a
  control. This was done with 6.3's browser fixes.
- **A project abbreviation, given when the project is created.** It identifies devices: every device and cable added to
  the project's designs carries it, so each one can be traced to its project.
  - It is optional for now.
  - It is 2–10 letters or digits.
  - It is unique within the organisation while the project holds it. Typing one that's held says it already exists.
  - It is freed once all of the project's designs have been handed over.
- **Applied to manual design like the auto run.** The FTTx engine already put a per-run abbreviation into its tags
  (`FDT-KKO-01`).
- **Has nothing to do with BOQs.** BOQ and package numbers keep the ticket number.
- **At handover, the field engineer enters the id on the device**, and it replaces the proposed id.

**Decisions made here (to review):**
- **Stored form:** capitals. It can be typed in any case and is trimmed. Blank means none.
- **Manual codes** use the network's usual numbering with the tag second: `FAT-KKO-0001`. Each tag has its own
  sequence in the organisation, counting live and deleted codes too. So a reused abbreviation continues the numbering
  and never repeats a code.
- **"All its designs handed over"** means every design of the project is DEPLOYED. Rejected and superseded designs
  are ignored, because they will never be built.
  - The release happens in the handover's own transaction.
  - The value stays on the project as history: shown struck through on the project page, and hidden on the list cards.
- **The on-site id** is entered from Field updates ("Device id") on an installed device. It is:
  - a field submission (`DEVICE_ID`), reviewed and accepted like a position, never a variation (it's identity, not
    scope);
  - 1–100 letters, digits, `.`, `_`, `/` or `-`;
  - refused if another device of the same type already has it, live or in this design.
  - **Accepting it** makes it the device's code, and the proposed code is kept in `net_assets.proposed_code`. The live
    network inspector shows it as "Project reference".
- **Setting it later:** an existing project may be given an abbreviation, or have it changed, through
  `PUT /projects/{id}/abbreviation`. This is refused once its devices carry the current one, and after release.
  There's no UI for this yet; creation is the asked-for path.
- **Auto runs** take the project's abbreviation unless the run sets its own (`project_abbreviation` in the run
  settings).

## What changed

- **Migration 0141**, following 0140:
  - **`projects`:**
    - `abbreviation` (CHECK `^[A-Z0-9]{2,10}$`) and `abbreviation_released_at`;
    - a partial unique index `(tenant_id, abbreviation)` while held, so concurrent creates can't both win.
  - **`net_assets.proposed_code`.**
  - **`field_submissions.kind`** gains `DEVICE_ID`.
  - **Downgrade** refuses while any abbreviation, replaced code or device-id submission exists.
- **Backend:**
  - **New `projects/abbreviation.py`:** normalising and checking, availability, holder, release.
  - **New `design/device_codes.py`.**
  - **`network/codes.next_codes`** takes an optional `tag`.
  - **`all_modules.py`:**
    - create takes `abbreviation` (409 `ABBREVIATION_EXISTS`, 422 when malformed);
    - `GET /projects/abbreviation-available`;
    - `PUT /projects/{id}/abbreviation`;
    - the project output carries `abbreviation` and `abbreviation_released`.
  - **`design/operations.py`:** the three agreed `code = ...` lines in `_add_asset`, `_draw_cable` and `_split_cable`
    now use `device_codes`. Agreed with the cable-reroute session.
  - **`auto_design.queue_generate`:** the run defaults to the project's abbreviation.
  - **`deployment/submissions.py`:** the DEVICE_ID kind. **`deployment/router.py`:** the request literal.
  - **`deployment/service._publish`:** releases the abbreviation with the last handover.
  - **`network/schemas` and `service`:** `proposed_code` on the asset detail.
- **Frontend:**
  - **Projects page:** an "Abbreviation (optional)" field, checked while typing ("… already exists in your
    organisation", and Create is disabled), with the abbreviation chip on project cards.
  - **Project page header:** shows `(KKO)`.
  - **Deployment drawer, Field updates:** "Device id" on installed devices opens "Device id on site". Submissions read
    "Its id on site is …; it replaces the proposed code" and "no variation needed".
  - **Network inspector:** "Project reference". This is one line in `AssetInspector.tsx`, a file the virtual cabinet
    workstream is redesigning; nothing else in it was touched.
  - **API and types:** `projectsApi.abbreviationAvailable`, `designApi.submitDeviceId`, and the type fields.

## Evidence (`evidence/chunk-C.9/`)

- **`test_project_abbreviation_db.py` (7 tests):**
  - **The abbreviation:**
    - it is optional, checked and unique while held, and free in another organisation;
    - the database refuses a second holder, and refuses lower case.
  - **Codes:**
    - manual devices and cables carry the tag, each type with its own sequence, which counts live codes;
    - a project without an abbreviation keeps today's codes;
    - an auto run takes the project's abbreviation unless it sets its own.
  - **The on-site id:**
    - refused before installation, when malformed, and when clashing with a live code or another code in the design;
    - never a variation, and nothing changes before review;
    - on acceptance the code is replaced and the proposed code kept.
  - **Handover** (a real one, through `install_and_verify` and `promote`):
    - the live device keeps the site id and the proposed code;
    - the abbreviation is freed (kept as history), and another project can take it.
  - **An open design keeps the abbreviation held.** A superseded design doesn't, and the release happens once.
- **Red checks (`red-green.txt`), each caught:**
  - availability ignoring the holder;
  - no unique index;
  - codes ignoring the tag;
  - the auto run ignoring the project;
  - no clash check on the site id;
  - the proposed code dropped;
  - the release ignoring open designs;
  - never released.
  - **Green:** 7 passed.
- **Frontend:**
  - `project-abbreviation.test.tsx` (4 tests): the chip; the "already exists" warning disabling Create; creation with a
    free abbreviation (capitals); none when left empty.
  - Vitest **515 passed** (58 files); ESLint 0 errors; tsc clean.
- **Browser, `project-abbreviation.e2e.ts`:**
  - create a project with an abbreviation in the form, and it shows after a reload;
  - the same abbreviation for another project warns, can't be created, and the API refuses it (409);
  - a device added to its design is `FAT-<TAG>-0001`;
  - release, install, then "Device id on site" submits for review, and on acceptance the device's code is the site id.
- **Dev database:** migrated to 0141 at the start of this chunk. Field-collection readiness needs '0140' and '0141'
  (that session's change; it was offline).
- **Backend gate (CI command):** **1729 passed**, 8 skipped, 1 xfailed, 0 failed (`gate-full.txt`, head 0141). The
  tenant sweep covers the new `PUT /projects/{id}/abbreviation` (another tenant's project is 404).
- **Browser, full suite:** three clean runs, **29 passed, 1 skipped** each (30 tests), each on a fresh build. No
  backend reload and no 500; the machine was held awake.
