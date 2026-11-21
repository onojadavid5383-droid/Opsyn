# Chunk C.7: Import keywords per organisation, and handhole and manhole imports

DC-32, as the user decided it:
- Each organisation sets its own keywords in the frontend, like the product catalogue (2026-11-16).
- The keywords say whether an imported structure is **new** (built and bought) or **already exists** (reused, not bought).
- There are no keywords for homepasses, because homepasses don't move to the live map (2026-11-18).

## What the user sees

- **Product catalogue, new tab "Import keywords":** one section each for Poles, Handholes and Manholes. Each shows:
  - the attribute read;
  - the words meaning new;
  - the words meaning existing;
  - the attribute holding an existing structure's asset code;
  - who changed it last, and when.

  Holders of `catalogue.manage` can set, change or remove each layer's keywords; everyone else can read them. The
  server checks the permission again.
- **A design's inputs:**
  - Handholes and Manholes are new upload layers (points, GeoJSON or Excel), drawn on the design map.
  - They can be snapped to in manual design, the same as poles.
  - The auto design leaves them out and says so ("2 manholes are for manual design: the auto design routes aerial
    cables on poles").

## Rules (`design/import_keywords.py`, `design/inputs.py`)

- **The setting:**
  - Matching ignores case.
  - A keyword can't be in both lists.
  - At least one keyword is needed, plus both attribute names.
  - Keywords are trimmed and de-duplicated.
  - Only pole, handhole and manhole take a setting; anything else answers 404.
- **An import under a setting is all or nothing:** every feature must carry one of the keywords, or the file is
  rejected naming the row.
  - **Not accepted** (each rejected, naming the row):
    - a feature with no value;
    - a word that is in neither list;
    - an existing structure without a code;
    - an existing structure whose code is not a live asset of that type in this organisation, including a code of
      the wrong type or another organisation's asset. A guess is never made.
  - **Accepted:** each feature is stored with `import_status` (new or existing). An existing one also stores
    `live_asset_code`.
- **Without a setting:** imports work exactly as before.
- **An existing pole** reaches the auto-design engine carrying `live_asset_code`, which is the existing reuse path
  (1.x/2.x): it is reused, not bought.
- **The settings themselves** are per organisation (RLS forced). Another organisation neither sees nor uses them.

## Migration 0135

- **Version chain:** follows `if_collection_0003`, the slot agreed with the field-collection workstream. Added to
  its readiness list.
- **New table:** `design_import_keywords`, one row per organisation and layer, with forced RLS and the tenant policy.
- **Widened checks:** `design_inputs` and `design_input_uploads` now accept `handhole` and `manhole`.
- **Downgrade:** refused while keyword settings or handhole/manhole inputs or uploads exist. Nothing is deleted.
- **Verified on a fresh clone:** the field-collection session checked readiness against it (opsyn_app and
  if_inbox_raw sessions, the RLS policy, grants).
- **The dev database** is migrated to 0135.

## Not in this chunk

- **Underground routing by the auto design.** The engine designs aerial routes; handholes and manholes are for
  manual design. The underground route import stays reserved (named, not built).
- **A BOQ line for imported new chambers.** Manual design adds chambers as design assets, which the BOQ already
  prices through the catalogue mappings.

## Evidence (`evidence/chunk-C.7/`)

- **Backend:** new `test_import_keywords_db.py` (6 tests):
  - settings saved, listed, validated, and isolated per organisation;
  - pole import classifying new and existing;
  - rejection naming each row (no value, unknown word, no code, unknown code, wrong type, other organisation);
  - handhole and manhole layers, with and without a setting;
  - removing a setting;
  - auto-design inputs: an existing pole reused, chambers left to manual design.
- **Red checks (`red-green.txt`):** each fails, and green passes 6/6:
  - existing codes not checked against the network;
  - a keyword allowed in both lists;
  - the tenant filter removed from the code check;
  - the asset-type check removed (a FAT's code accepted as an existing pole);
  - an unknown word treated as new.
- **Frontend (`frontend.txt`):**
  - new `ImportKeywordsTab.tsx` in the catalogue page;
  - the layer list (`designFormat.ts`), snapping (`EditLayer.tsx`), shared types; two test fixtures updated;
  - new `import-keywords.test.tsx` (3 tests);
  - Vitest 468 passed; ESLint 0 errors (544 warnings, unchanged); tsc clean.
- **Browser:** new `import-keywords.e2e.ts`:
  - an admin sets the manhole keywords in the catalogue, and they persist across a reload;
  - a manhole import with an unknown existing code and an unknown word is rejected, naming rows 2 and 3;
  - a valid import (new, plus a live manhole's code) is saved and counted on the design;
  - the keywords are removed in the UI, and that persists.
- **Backend gate (CI command):** **1691 passed, 8 skipped, 1 xfailed**, 0 failed (`gate-full.txt`).
- **Browser, full suite (now 26 tests):** runs 3, 4 and 5 each **26 passed, 1 skipped** (10.7, 11.4, 10.8 min).
  - **Run 1** is not counted: the field-collection session's copy of `readiness.py` reloaded the dev backend at 07:29:36 UTC,
    mid-run, and the reference journey timed out waiting on a request (U27).
  - **Run 2** is not counted: the Playwright worker process crashed twice (0xC0000409, U34), and no assertion failed.
  - Logs: `browser-run-1..5.log`.
