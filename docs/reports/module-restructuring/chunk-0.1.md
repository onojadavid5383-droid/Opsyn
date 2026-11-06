# Chunk 0.1 — Skill and tool bootstrap

**Status:** implemented and verified locally, awaiting approval. Skill-tool registration is unverified until a session restart.

## User-visible behaviour implemented

There is no product behaviour change. The tooling now exists:
- the project can run saved browser tests with `cd frontend && npx playwright test` against the dev stack;
- six workflow skills are available in `.claude/skills/`.

## Acceptance criteria (stated before work)

1. The five named external skills are installed individually from their upstream path, with commit, path and
   licence recorded, unmodified, and with no existing skill overwritten.
2. A locally authored `opsyn-gis-lifecycle` skill exists in a supported path, is clearly labelled, is grounded
   in inspected code and the review plan, and its frontmatter parses.
3. Playwright is available through the repository package manager. A saved spec drives the real running app,
   including a backend round trip, and demonstrably fails when the app is unreachable.
4. Existing frontend checks are unaffected: Vitest does not collect e2e specs, and typecheck passes.
5. `skill-manifest.md` and `implementation-ledger.md` are written.

## Files changed

| File | Change |
|---|---|
| `.claude/skills/{frontend-design,webapp-testing,supabase-postgres-best-practices,systematic-debugging,verification-before-completion}/` | New. Upstream copies plus `LICENSE` |
| `.claude/skills/opsyn-gis-lifecycle/SKILL.md` | New. Locally authored |
| `frontend/package.json`, `frontend/package-lock.json` | `@playwright/test ^1.64.1` devDependency |
| `frontend/playwright.config.ts` | New |
| `frontend/e2e/smoke.e2e.ts` | New. Harness smoke spec |
| `.gitignore` | Ignore `frontend/e2e/.artifacts/` |
| `docs/reports/module-restructuring/{skill-manifest,implementation-ledger,chunk-0.1}.md` | New |

No backend code, services, migrations or database data changed. Nothing is committed.

## Skills used

`verification-before-completion` (each claim below has a command), `frontend-design` (read only; no UI
work in this chunk), and `webapp-testing` (reconnaissance-then-action pattern; selectors taken from
`LoginPage.tsx`).

## Verification commands and results

| Check | Command | Result |
|---|---|---|
| Upstream fidelity | `diff -rq <scratch clone>/skills/<name> .claude/skills/<name>` | No differences besides the added `LICENSE` |
| Frontmatter | Python regex parse of each `SKILL.md` | 6/6 OK (`name` and `description` present) |
| Skill-tool registration | `Skill(verification-before-completion)` | `Unknown skill`: restart required, **unverified** |
| Playwright version | `npx playwright --version` | `Version 1.64.1` |
| Browser binaries | `ls %LOCALAPPDATA%\ms-playwright` | `chromium-1248`, `chromium_headless_shell-1248` |
| Smoke spec (green) | `cd frontend && npx playwright test` | `1 passed`: `/` redirects to `/login`, labelled fields filled, POST `/auth/login` returns 4xx from the real backend, URL stays `/login`, no token stored |
| Smoke spec (red) | `OPSYN_E2E_BASE_URL=http://localhost:5999 npx playwright test` | `1 failed`: `net::ERR_CONNECTION_REFUSED`, failure screenshot saved under `frontend/e2e/.artifacts/test-results/` |
| Vitest isolation | `npx vitest list --filesOnly \| grep -c e2e` | `0` |
| Typecheck | `npm run typecheck` | exit 0 |
| Audit attribution | `npm audit --json` | 12 moderate, all in the ESLint toolchain, none from Playwright |

## Playwright journeys and artifacts

`frontend/e2e/smoke.e2e.ts`: unauthenticated redirect and rejected sign-in. The HTML report is at
`frontend/e2e/.artifacts/report/`. Console errors are recorded as a test annotation. This is a harness check only, not
lifecycle evidence.

## Pre-existing issues and limitations

- Skills are registered with the Skill tool only after a Claude Code restart. Until then they are used by reading `SKILL.md`.
- No Playwright MCP or interactive browser tool is available in this session.
- Python Playwright is not installed. The repository standard is TypeScript `@playwright/test`.
- The local skill's "observed" facts come from targeted inspection, not a full trace. Chunk 0.2 must verify them.
- The smoke test makes one failed login attempt on the dev stack using an `example.invalid` address. This may create an
  audit or rate-limit entry, but no data is otherwise written.
- The skill-creator eval loop was not run for the local skill.

## Next dependent chunk

0.2 — read-only current-state trace and evidence-based capability matrix.
