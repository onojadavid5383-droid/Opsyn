# Chunk C.4: The engineering project workspace

**Status: implemented and verified; complete.** No migration and no backend change.

## What changed

- **The project page** (`ProjectDetailPage.tsx`):
  - **Tabs:** an engineering project (DC-28 flag) opens on **Design** and has the tabs **Design, BOQ, Deployment, As-built**, then Timeline and Stage
    comments, as a real `tablist` / `tab`. A task-workflow project keeps Timeline and Stage comments only.
  - **Old links:** `?tab=designs` is an alias for Design.
  - **Defaulting:** with no tab in the URL, the page picks Design or Timeline by the project, and choosing Timeline stays on Timeline.
    `useUrlTab` drops the parameter for its fallback, so the fallback is a neutral `default`.
- **Design tab** (`ProjectDesigns.tsx`): each design offers **Manual design**, **Auto design** and **BOQ**. These are the same design with a different
  starting panel, because both methods share one model and one validation (DC-30).
- **The map** (`DesignWorkspace.tsx`): `?panel=auto|manual|boq|deployment` opens that panel once the design loads, once per design and panel.
- **BOQ, Deployment and As-built tabs** (`features/projects/ProjectWorkspace.tsx`), all reading existing records:
  - **BOQ:** the project's BOQ chain from `/boqs?project_id=`, in sequence. It shows the master and the children with their parent, status and
    amount, and links to the BOQ Manager.
  - **Deployment:** one row per design, with design status, construction state (not started, under construction, handed over) and installed and
    verified %. Each row opens the design's deployment panel.
  - **As-built:** says plainly that as-built acceptance isn't available yet (3.5), and what it will do.

## Evidence

- **Vitest** (`project-workspace.test.tsx`, 3):
  - the chain is sorted by sequence: the master first, then a child "Child of PRJ-1-MBOQ-0001", linking `/boqs/r1`;
  - only this project is requested;
  - a project with no BOQ gets the empty state;
  - As-built is honest, and the panel link format is right.
  - **Full suite: 360/360.**
- **Browser** (`e2e/project-workspace.e2e.ts`, read-only, reference project):
  - the tabs, in order, with Design selected by default;
  - BOQ shows the project's chain with the master (`-MBOQ-`) first;
  - Deployment has one row per design;
  - As-built shows its notice;
  - Timeline stays selected;
  - `?tab=designs` lands on Design;
  - **Auto design** opens the map with the Auto design drawer, **Manual design** opens it with Manual pressed and no Auto drawer, and **BOQ** opens
    it with the Bill of quantities drawer.
  - **Green** in 51 s. **Red check:** with the map's panel handling disabled, the Auto step fails; then restored.
- **Typecheck and lint:** clean.

## Full runs

- **Browser, full suite ×3:** **13 passed, 1 skipped in each run** (7.3, 7.3 and 7.0 min). The skip is `fttx-consistency.e2e.ts`, which needs
  `FTTX_E2E_INPUTS`.
- **Vitest:** 360/360. **Typecheck and lint:** clean.
- **Backend:** unchanged in this chunk (last CI 1401 at C.3).

## Notes

- **Writing the journey showed two things:**
  - **Time budget:** a spec without its own budget gets Playwright's 30 s for the *whole* test.
  - **Leaving the map early:** if a test leaves the map before the design has loaded, the dev backend keeps serving the abandoned design requests
    (inputs, features, BOQ, validation), and the next page waits 30 s or more behind them.
  - **The fix:** the spec now sets 180 s and waits for the design's features before leaving each map visit. This is a dev-stack performance
    characteristic (single worker, 1–2 s per design request), not a defect in the change. It is recorded for the performance chunk (6.5).
- The Deployment tab issues one `GET /designs/{id}/deployment` per design. That is fine for a handful of designs. A project-level roll-up endpoint is
  for later, only if projects grow large.
