# IF-4B.23B - Coordinator assignment workspace: implementation note

Date: 15 November 2026, Africa/Lagos. Status: **integrated; verified at schema
0130 in disposable actual JWT/API/PostGIS and browser scope**.
Requirements: [design](IF-4B.23-design.md),
[main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).

## Delivered behavior

Current project owners or settings administrators with deployment.update can
select authorized designs, released assets/packages, approved connections,
eligible collectors, different eligible reviewers, exact published forms and
exported mapping fields. A separate confirmation precedes creation. One mounted
attempt freezes its body and retry key; an uncertain response can resume that
same attempt. Retained assignment history/detail survives reload and rechecks
current capability, tenant and ownership. Denial clears previously visible data.

Issuance does not assign its coordinator capture or review rights. Only the
assigned capable collector obtains manual form instructions and forwards source
evidence; a separate assigned capable reviewer accepts the position. A changed
target is labeled factually without implying project completion. New authenticated
history reads are bounded and omit evidence, credentials and source collector IDs.
Three explicit assignment routes reuse existing navigation and shared auth.

## Verification

**Three native cases, 43 feature cases, 26 navigation regressions and four actual
shared-host browser journeys pass.** Repository ESLint, backend Ruff and complete
TypeScript/Vite build pass. Owner-list and exact retry-body/key negative controls
produce their intended failures; restored sources pass. Fresh UI verification
uses a recorded 15-second CLI timeout to accommodate shared-host pressure; no
repository-wide timeout change. An overnight run is excluded, and the fresh
104-second run supplies the passing result.
[Checks](evidence/IF-4B.23B/static-checks.json),
[native](evidence/IF-4B.23B/restored-tests.txt),
[UI](evidence/IF-4B.23B/frontend-unit.txt),
[browser](evidence/IF-4B.23B/browser-results.json).

The real browser journey loses the successful issuance response, retries the
identical request, reloads its retained identity, denies unassigned evidence and
temporarily revokes/restores ownership. The assigned low-role collector obtains
instructions and forwards controlled source XML/photos; the separate reviewer
accepts and reloads. Database proof shows **one issuance, delivery, capture and
dispatch**, two complete exact-byte evidence uploads, correct separate actors,
and accepted reported position. Original rows in **16 table groups** survive.
The asset remains INSTALLED, its package IN_PROGRESS and its design incomplete.
[Database proof](evidence/IF-4B.23B/browser-database-outcomes.json).
Desktop and phone screenshots were inspected:
[coordinator](evidence/IF-4B.23B/screenshots/coordinator-retained-assignment.png),
[collector](evidence/IF-4B.23B/screenshots/collector-phone-manual-values.png),
[review](evidence/IF-4B.23B/screenshots/separate-reviewer-accepted-position.png),
[phone reference](evidence/IF-4B.23B/screenshots/coordinator-phone-assignment-reference.png).

Source captures contain **439 backend and 400 frontend files**, nine integrated
code/test copies and 15 unchanged field-collection migration assets. Native DB:
if_bridge_63c58e4863644b87; browser DB: if_assignment_f65eeb42b84a43aa.
HTTP pilot and verified preview are stopped; disposable DB/Redis and failed
captures remain. Authenticated traces and credentials remain private.

## Retained failures and shared-work preservation

Initial UI failures exposed duplicate dialog labels and an incorrectly scoped
reviewer test selector; corrected behavior/assertions pass. Typecheck then found
an unsupported Testing Library role-query option, removed from the new test.
Host-pressure timeouts and the overnight result remain separate from the fresh
passing batch. Assertions and existing tests were not removed.

Copying the UI before its full typecheck was premature and disrupted the other
workstream (their U27). Future phases stage the combined snapshot and finish
gates before any shared integration copy. Do not mark U27 closed on their behalf.
Their subsequent migration 0131/readiness entry is preserved exactly, allowing
only its one-line addition and CRLF differences in the final comparison.
This phase's actual schema remains **0130**; **0131 is not claimed verified**.
[Observation](evidence/IF-4B.23B/external-readiness-observation.json).

## Next and limits

Proceed to IF-4B.24 explicit 0131 compatibility review and disposable schema/
restricted-role regression checks. No development/production migration, new
dependency, commit, push or rollout. Controlled Central transport in these
browser journeys is separate from earlier genuine server evidence and from
physical Android proof. The [user's provisional Android baseline](ANDROID_PILOT_BASELINE_2026-11-14.md)
remains a separate nonblocking milestone: Android 12+, at least 4 GB RAM,
Samsung Galaxy A-series/equivalent, Collect v2026.3.4 pending compatibility.
Collector provisioning, policy lifecycle, durable worker authority, broader
mappings, IF-5 workflows/customer migration and operational acceptance stay open.
