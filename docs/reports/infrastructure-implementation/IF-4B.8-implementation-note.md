# IF-4B.8 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated bounded discovery/API/PostGIS scope; shared installation pending.
Branch/worktree: `feat/infra-field-collection`,
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.
Planning hashes: [IF-0 snapshots](planning-snapshots.json).

## Scope and acceptance

User authorized proceeding with discovery/checkpoint recovery. Add explicit
request-authorized, worker-callable services for bounded source page preparation
and one-candidate processing; do not invent an unattended privileged principal
or register a scheduler in another workstream's startup. Advance IF-R1/R2/R3/R7/R8
under [main field requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and [complementary verification](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
[Behavioral acceptance design](behavioural-test-plan.md) was recorded before testing.

Other agent acknowledgement remains absent. Only owned field_collection module,
named tests/fixtures/reports and main infrastructure plan/index documentation are
edited. Main's inspected handoff is 4.2 complete (0128), 4.3 next (0129), DC-38/39.
The frozen uncommitted 0127 test source is not that current combined baseline.
No shared lifecycle source, migrations, routes/startup, Celery or dependency locks.

## Implemented

- `discovery_page.py` / adapter: fixed five-row, 256 KiB OData discovery feed
  filtered to the bound collector; selects only identity, reference, box and
  submitter. Matching reference/box yields candidate IDs. Other valid work refs
  are discarded without retaining them as evidence or returning their row values.
  Opaque private paging tokens may encode source position identifiers; they are
  retained only as internal continuation metadata, not returned to API clients.
  Malformed identities/refs, wrong actor/box or excessive rows fail closed.
- Treat provider `nextLink` as untrusted metadata. Validate pinned origin/path,
  unchanged filter/selection/page size and unique query keys, then store only
  its bounded opaque token and rebuild a fixed endpoint request. No arbitrary
  link following, caller-selected URL/filter/cursor or timestamp watermark.
  Self/repeated continuations are refused. Mapping keys are conservatively
  limited to letter-leading ASCII identifiers for this initial OData path.
- `discovery.py` / three strict endpoints: actual JWT/tenant/current
  `asbuilt.capture` plus capturer assignment; reviewer/admin has no assignment
  bypass. Prepare verifies current exact form/App User/form grant and local
  work/package/artifact/binding/target, then commits immutable candidate IDs and
  continuation before processing. Same checkpoint preparation reuses its page;
  changed source feed cannot silently replace committed candidates.
- Each processing call performs one existing `capture_assigned` intake before
  any new row locks. This avoids provider I/O under locks retained from earlier
  captures in a multi-candidate transaction. Original XML/media remain durable
  through the independent restricted inbox; request transaction records work
  association, attempt, completion and checkpoint. Source/current local authority
  are rechecked; all existing validation/review services remain authoritative.
- Append-only attempts attest status observed at capture. Pending media, review
  issues or conflicts keep the candidate unconsumed. Pending progress selects
  the first index without currently complete, conflict-free recorded evidence;
  later conflict can make an earlier index unready again. New source revisions
  can add ready attempts without erasing old evidence. Completion locks referenced
  receipts in stable order and rechecks readiness through checkpoint commit.
- Completed page response is historical. End of feed increases cycle and resets
  cursor for a subsequent requested full pass, revisiting edits/late media. This
  is bounded discovery, not an infinite scheduler or distributed latest-state
  snapshot. No remote acknowledgement/delete, auto forward, acceptance, occupancy
  mutation or project-completion shortcut.
- `discovery_schema.sql`: narrow mutable checkpoint columns; immutable pages,
  attempts and completions; tenant-safe page/work/receipt FKs, FORCE RLS and
  lookup/reference indexes. A composite unique key is added to owned work-receipt
  associations for same-assignment attempt FKs. SELECT/INSERT-only grants on audit
  tables, narrowly listed UPDATE grants only on checkpoints. Candidate DDL is
  staged only in fresh generated disposable DBs.
- Old fixture extracted as a base class without inheriting its test cases. New
  harness mode selects eleven discovery cases plus three affected delivery/
  intake/review regressions. Separate in-memory negative/restored readiness modes
  target the late-conflict regression without modifying source or shared data.

Contracts: [discovery](../../../backend/app/modules/field_collection/DISCOVERY.md),
[API](../../../backend/app/modules/field_collection/API.md).

## Provider and recovery contracts

The [official OData API](https://docs.getodk.org/central-api-odata-endpoints/)
documents scoped field selection and opaque continuation. The local official
Central source at `de0d2a07fd7c9ff698cbc312e550dd40ff058340` and its integration
tests verify next-link query retention, numeric actor filtering and OData
submitter IDs as canonical decimal strings (`Edm.String`). The initial REST-style
integer expectation was corrected before DB test import, and focused tests rerun.
No unsupported order-by/skip-token combination is used. Hashes of relevant pinned
provider files are in `provider-discovery-contract.json`. No new live Central run.

Saved page precedes processing. Raw commit followed by association/attempt/
checkpoint failure leaves raw evidence recoverable; no checkpoint advances and
retry uses the saved page. Missing media/conflict is an explicit retained blocked
result, not acknowledgement of page completion. No caller skip/reset API is added.
Failures such as moved reference/collector or retired source pause for authorized
reconciliation; no broad operational error queue exists in this slice.

Locks follow existing design -> connection -> work/target -> checkpoint/receipt
serialization after network work. At most one intake runs per request. Current
receipt readiness is stabilized for completion; history is not rewritten if
source state changes after commit. Full scans are conservative and can repeat
bounded source reads; no scale, throughput, disaster restore or latest-state
guarantee is inferred. Future workers need verified durable delegation/session
scope, current authorization, bounded backoff and coordinated startup.

## Verification and corrections

63 focused checks pass, zero skips, including actual pinned ODK validation and
semantic negative/restored compiler proof. Six new pure/adapter checks cover
candidate scope/privacy, opaque token reduction, foreign/changed/duplicate/looping
links, malformed identities/actor/ref/box and row limits, strict request bodies,
minimal selected fields and no request to a foreign continuation. Ruff passes.

The first unfinished DB run passed its initial journeys. Code review then found
that counting historical ready attempts alone could advance after an earlier
receipt became conflicted. That run was stopped and its partial log retained as
`superseded-progress-check-run.txt`; it is not counted as final verification.
Progress now consults current receipt state, completion locks/rechecks those
receipts, and append-only attempts allow repaired revisions. A new critical
case first captures a candidate, introduces a later conflict, proves progress
pauses/revisits it, and recovers via a new current source revision.

Final designed batch: eleven discovery cases plus manual delivery through review,
raw-commit/link-failure recovery and generic/wrapper review serialization. It uses
actual JWT/RBAC, restricted PostGIS, request transactions, inbox commits and domain
services; provider transport is controlled. A two-candidate case inspects actual
PostgreSQL mutation locks during provider calls. Separate negative mode restores
only the old in-memory count behavior and requires the specific stale-progress
assertion failure, then restored mode must pass.

Final fresh DB `if_bridge_0d3d60198e9a40a8`: **14 passed, zero failures/errors/
skips, 1419.722 seconds**, Python 3.12.16. The 385 frozen source files match
before/after. Focused suite: **63 passed, zero skips, 20.260 seconds**, host Python
3.14.4; actual pinned ODK validation and semantic compiler negative/restored proof
pass. Current Ruff 0.17.4 check passes. These are separate suites, not a sum of
earlier overlapping runs.

Final static checks parse 43 scoped Python files, find no trailing whitespace,
resolve 207 local document targets, and rehash all 385 frozen source files after
both targeted proofs without changes. Only the owned Redis/PostGIS containers
are stopped; their exited states are verified in the static evidence.

Targeted proof reuses only that generated DB with fresh fixture identities.
The old count-only readiness function is patched in memory: one intentional
failure at `AssertionError: 1 != 0` (73.854 seconds), zero errors/skips. The same
case with the current implementation restored passes (98.553 seconds), zero
failures/errors/skips. No source file, RLS policy or shared database is mutated
for this negative proof. The runner accepts only `if_bridge_[0-9a-f]{16}` targets.

Evidence:
- [Behavioral log](evidence/IF-4B.8/tests.txt),
  [counts](evidence/IF-4B.8/test-counts.json),
  [source/scope](evidence/IF-4B.8/summary.json),
  [runtime/image](evidence/IF-4B.8/runtime.json).
- [Focused results](evidence/IF-4B.8/focused-summary.json),
  [focused log](evidence/IF-4B.8/focused-tests.txt),
  [real validator](evidence/IF-4B.8/odk-validation.json).
- [Intended readiness failure](evidence/IF-4B.8/discovery-red.txt),
  [negative counts](evidence/IF-4B.8/discovery-red-counts.json),
  [restored case](evidence/IF-4B.8/discovery-restored.txt),
  [restored counts](evidence/IF-4B.8/discovery-restored-counts.json).
- [Pinned provider contract](evidence/IF-4B.8/provider-discovery-contract.json),
  [superseded unfinished run](evidence/IF-4B.8/superseded-progress-check-run.txt),
  [final static/source/runtime-stop checks](evidence/IF-4B.8/static-checks.json).

Skills: direct local lifecycle, PostgreSQL/RLS/locking, verification and systematic
debugging guidance in [manifest](skill-manifest.md). No unrelated skill install,
plugin/frontend/browser or subagent work. Runtime libraries/image identity and
source scope are recorded under `evidence/IF-4B.8/`. Real validator is exercised
by the focused host checks, not this DB suite's selected regressions.

## Reproduce

Use existing ignored source/credentials and local test image; only owned services:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

Executed targeted commands after that full batch:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests --discovery-red if_bridge_0d3d60198e9a40a8
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests --discovery-restored if_bridge_0d3d60198e9a40a8
```

The runner refuses non-generated database names. These reuse the generated DB
with new fixture identities; they are not another full run. Owned Redis/PostGIS
runtimes are stopped after verification with volumes/data preserved; the earlier
Central pilot remains stopped. No shared Opsyn runtime is restarted or migrated.

## Remaining integration

No scheduler/unattended principal is installed. Owned services are explicit and
request-authorized; background delegation, lease/job lifecycle, operational error
queue/backoff, secret/runtime/inbox startup wiring and current-baseline migration/
backfill/downgrade remain coordinated work. User-FK hardening, export/retention,
production rate/load/recovery gates, closed/late-version policy and source-reference
reconciliation need integration review. Do not apply staging DDL to shared Opsyn
or mistake a raw receipt/checkpoint for accepted deployment.

Native prefill/device pilot/UI and the broader infrastructure/monitoring plan
remain incomplete. No customer/occupancy automation, commits, merges or pushes.
