# Skill and tool manifest — OpSyn GIS lifecycle restructuring

Recorded: 2026-11-04 (chunk 0.1). Agent: Claude Code (VS Code extension, Windows).
Install location: project skill directory `.claude/skills/<name>/` (Claude Code's recognised project-level
skill path). No user-level skills or plugins were changed. No existing skill was overwritten. Before this
chunk there was no project `.claude/skills/`, and `~/.claude/plugins/installed_plugins.json` was empty.

## External skills

| Work | Skill | Upstream | Resolved commit (commit date) | Installed path | Licence | Content check | Read in session | Skill-tool activation |
|---|---|---|---|---|---|---|---|---|
| Frontend design | `frontend-design` | https://github.com/anthropics/skills `skills/frontend-design` | `ca45fc496a3436251f191354091d557da31c15b5` (2026-10-28) | `.claude/skills/frontend-design/` | Apache-2.0 (bundled) | Markdown only | Yes, in full | Verified after restart (listed by Skill tool, 2026-11-04) |
| Browser testing | `webapp-testing` | https://github.com/anthropics/skills `skills/webapp-testing` | `ca45fc496a3436251f191354091d557da31c15b5` (2026-10-28) | `.claude/skills/webapp-testing/` | Apache-2.0 (bundled) | `scripts/with_server.py` (local subprocess launcher, no network); 3 Python examples | Yes, in full | Verified after restart (listed by Skill tool, 2026-11-04) |
| PostgreSQL review | `supabase-postgres-best-practices` | https://github.com/supabase/agent-skills `skills/supabase-postgres-best-practices` | `c9be0e931b7930f7d02126d04774d904c381e7d7` (2026-10-02) | `.claude/skills/supabase-postgres-best-practices/` | MIT (repo `LICENSE` copied in) | Markdown references only | `SKILL.md` in full; references read on demand | Verified after restart (listed by Skill tool, 2026-11-04) |
| Root-cause debugging | `systematic-debugging` | https://github.com/obra/superpowers `skills/systematic-debugging` | `22f0b463e7a5e579904dd6211a520321035526f7` (2026-11-03) | `.claude/skills/systematic-debugging/` | MIT (repo `LICENSE` copied in) | `find-polluter.sh` (local test bisection, no network); a `.ts` example | Yes, in full | Verified after restart (listed by Skill tool, 2026-11-04) |
| Evidence before completion | `verification-before-completion` | https://github.com/obra/superpowers `skills/verification-before-completion` | `22f0b463e7a5e579904dd6211a520321035526f7` (2026-11-03) | `.claude/skills/verification-before-completion/` | MIT (repo `LICENSE` copied in) | Markdown only | Yes, in full | Verified after restart (listed by Skill tool, 2026-11-04) |

Method: shallow, blob-filtered sparse clone of only the named path from each repository into the session
scratchpad, followed by a review of every `SKILL.md` and script (grep for network, exec and delete calls), then a
copy. `diff -rq` against upstream reported no differences apart from the added `LICENSE` files. The skill
content is unmodified.

Activation evidence: calling the Skill tool with `verification-before-completion` returned
`Unknown skill` in the installing session. Claude Code only registers skills at session start. Until
a restart, the skills are used by reading their `SKILL.md` directly, as was done in this session. **Required
resume step:** after restarting Claude Code, confirm that the six names appear in the skill list, or invoke
one, and update this table.

Subordination notes:
- `frontend-design` is written for distinctive new visual identities. For OpSyn it is applied *within* the
  existing design system (CSS variables `--bg*`, `--chalk*`, `--wire*`, IBM Plex fonts) for dense
  engineering workflows. No restyling of unrelated navigation and no decorative changes (user requirement §5).
- `webapp-testing` recommends Python Playwright scripts. The repository standard is saved
  `@playwright/test` TypeScript specs in `frontend/e2e/`. Python Playwright is not installed, and the
  skill's `with_server.py` is unused because the dev stack is already running under Docker.
- `supabase-postgres-best-practices` is applied to the SQLAlchemy, Alembic and PostGIS stack. It does not
  imply moving to Supabase.
- Superpowers skills reference other superpowers skills (for example `test-driven-development`) and subagent
  workflows. Those were not installed and are not used, and no subagents are launched because of them.

## Locally authored skill

| Skill | Path | Status | Scope |
|---|---|---|---|
| `opsyn-gis-lifecycle` | `.claude/skills/opsyn-gis-lifecycle/SKILL.md` | **Locally authored, not externally audited.** Written directly in the project skill path; the skill-creator eval loop was not run. Frontmatter parses (`name`, `description`). Activation verified after restart: `Skill(opsyn-gis-lifecycle)` loaded it. | PostGIS SRID 4326 and geography measurement; route versus cable versus installed length; explicit connectivity and containment; shared auto, manual and import validation; lineage and immutable revisions with stale-approval rejection; Decimal BOQ lineage, allowances, overrides and frozen baselines; transactional transitions, Alembic additive, backfill and downgrade rehearsal, RLS 0107 shape; field op-id dedupe, conflicts and attachment completeness; atomic idempotent publication, capacity measures and reservations, compensating corrections; reference fixture and negative checks. |

It is based on the review plan and on code inspected at commit `14dfd23`: Alembic head `0109`; design module tables
and services; the two parallel inventory families `net_*` and `infrastructure_*`; RLS deny-by-default from migration 0107;
the `create_all` test schema; and the restricted `opsyn_app` role for tenancy tests. The "observed" facts in it
must be re-verified in chunk 0.2.

## Browser and test tooling

| Tool | Result | Evidence |
|---|---|---|
| `@playwright/test` | Installed as a frontend devDependency `^1.64.1` with npm (repository package manager) | `npx playwright --version` → `Version 1.64.1` |
| Chromium browser | Installed (`chromium-1248`, `chromium_headless_shell-1248`) | `%LOCALAPPDATA%\ms-playwright` listing |
| Playwright config | `frontend/playwright.config.ts`: specs `e2e/**/*.e2e.ts`, base URL `OPSYN_E2E_BASE_URL` or `http://localhost:5173`, trace and screenshot kept on failure, artifacts in `frontend/e2e/.artifacts/` (gitignored) | Files committed to the working tree |
| Vitest isolation | E2E specs are not collected by Vitest | `npx vitest list --filesOnly` → 0 e2e entries |
| Playwright MCP / in-app browser / Claude in Chrome | **Not available** in this session (no such tools exposed) | Tool inventory |
| Python Playwright | Not installed (not required; see subordination note) | `ModuleNotFoundError: playwright` |
| Backend test runner | `docker-compose.test.yml` (PostGIS 16-3.4, Redis, restricted app role) available. A test DB container `opsyn-fttx-test-test-db-1` is running | `docker ps` |
| Dev stack | frontend :5173, backend :8000, Postgres, Redis, Celery all up | `docker ps` |

## Remaining blockers

1. ~~Skill-tool registration~~ Resolved 2026-11-04: after restart all six skills are listed by the Skill tool and `opsyn-gis-lifecycle` was invoked successfully.
2. No Playwright MCP or interactive browser tool is available. Saved `@playwright/test` specs are the browser
   evidence mechanism.
3. `npm audit` reports 12 moderate advisories, all in the ESLint, typescript-eslint and minimatch dev toolchain.
   None involve Playwright, so the install did not introduce them. They were not triaged in this chunk.
