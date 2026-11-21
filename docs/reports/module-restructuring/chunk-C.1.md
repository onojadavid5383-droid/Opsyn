# Chunk C.1: Navigation: Engineering holds Infrastructure and Projects

**Status: implemented and verified; complete.** No migration and no backend change. Decisions DC-28 (later, C.3), DC-29, DC-30, DC-31.

## What changed

`frontend/src/layouts/navigation.ts` is the single source for the sidebar, section menu, breadcrumbs, command palette and mobile nav.

- **Section rename:** *Engineer* became **Engineering**, with Infrastructure, **Projects**, BOQs and Product catalogue, in that order.
- **Projects moved:** it left *Operate* for *Engineering*. Its section menu has two pages:
  - **Engineering projects** (`/projects`);
  - **Design runs** (`/fttx-designer`, the former FTTx Designer, DC-30).
- **FTTx Designer entry removed** from the sidebar. Its routes are unchanged, so bookmarks such as `/fttx-designer` and `/fttx-designer/:runId`
  resolve to *Engineering › Projects › Design runs (› Details)*. The palette finds it through Projects (keywords "fttx designer", "auto design",
  "manual design", "design runs").
- **Tasks:** unchanged under *Operate*. The *Internal tasks* and *External tasks* pages arrive in C.2, together with the filtering, so neither page
  ever shows an unfiltered list.

## Evidence

- **Vitest** (`src/__tests__/shell.test.tsx`):
  - **New test:** Engineering's areas are exactly Infrastructure, Projects, BOQs, Product catalogue, and there is no `fttx` area. Breadcrumbs for
    `/projects`, `/fttx-designer`, `/fttx-designer/run-1`, `/boqs/req-1`, `/catalogue` and `/infrastructure/upload` are under Engineering, and
    `/fttx-designer/run-1` marks the "Design runs" page. Tasks are still under Operate.
  - **Updated:** project breadcrumbs, and the palette test, where typing "fttx" now lands under Projects.
  - **Full Vitest: 348/348** (the count includes tests other sessions added since 2.6).
- **Browser** (`e2e/navigation.e2e.ts`, new, read-only):
  - the Engineering list's links are, in order, Infrastructure, Projects, BOQs, Product catalogue, and no FTTx Designer link is left;
  - Tasks are under Operate;
  - Projects, then the section menu's Design runs, opens `/fttx-designer` with Projects marked current;
  - a bookmarked `/fttx-designer` shows *Projects › Design runs*;
  - Infrastructure, BOQs and Product catalogue open their pages.
  - **Green.** **Red check:** with `navigation.ts` from HEAD swapped in, the spec fails on the Engineering list; then restored.
- **Typecheck and lint:** clean.

## Notes

- The section menu is named by its heading ("Projects"), not "Projects pages". `SectionTabs` uses `"<area> pages"`. Both are existing behaviour.
- The Design runs page still says "FTTx Designer" in its heading. Folding runs into a project's Design is C.5.
