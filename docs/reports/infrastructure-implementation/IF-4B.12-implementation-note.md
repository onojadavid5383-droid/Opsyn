# IF-4B.12 implementation note

Date: 13 November 2026 (Africa/Lagos).
Status: verified in isolated owned runtime/API/PostGIS scope; shared installation pending.
Location: `feat/infra-field-collection` in
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.

The user now directs automatic progression after each verified phase and its
implementation note. This slice advances package C's validator execution limits
and package B's owned resource lifecycle under the current
[complementary plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#112-remaining-collection-and-integration-packages)
and [main plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md), mapped to IF-R1/R2/R3/R7/R8.
Next independent slice is approved-reference credential rotation (IF-4B.13).
No shared source ownership or unattended identity is inferred from continuation.

## Changes and acceptance

The old publication `to_thread(subprocess.run)` path could outlive a cancelled
request. Replace only the publication runtime path with owned cancellable OS
children, bounded admission/queue/diagnostics/artifact/Java heap, private temporary
storage and a minimal environment. Managed lifespan closes active/queued
validation before its inbox pool. Keep existing artifact/policy/JAR identities,
publication transactions, permissions and synchronous explicit CLI validator.
See the [resource contract](../../../backend/app/modules/field_collection/VALIDATION.md),
[runner](../../../backend/app/modules/field_collection/validator_runtime.py),
[test design](behavioural-test-plan.md),
[real-process unit journeys](../../../backend/tests/unit/test_field_collection_validator_resources.py),
[synthetic child](../../../backend/tests/fixtures/field_collection/validator_child.py)
and [authenticated API/DB journeys](../../../backend/tests/integration/test_field_collection_validator_resources_db.py).

82 focused checks pass with zero skips, including actual pinned Java accepting
valid/rejecting invalid forms and real-process cancellation, timeout, output,
queue/deadline/shutdown recovery and environment isolation. Initial Ruff found an
unused test import; it is removed before native verification. The first combined
patch had a context mismatch and applied nothing; inspection confirmed this,
then the corrected patch added the harness/tests. No failing product behavior
was hidden. Pipe cleanup follows the
[official Python guidance](https://docs.python.org/3.12/library/asyncio-subprocess.html)
on draining pipes and bounded memory; it discards in chunks after killing rather
than buffering unlimited diagnostics.

The first native batch passed its full real-validator recovery journey, then
failed a fixture assertion (two tests run, one failure, zero errors/skips): it
counted all publication intents for a shared reference tenant, including the
first case's valid intent. The intended rule concerns this test's form version.
Both assertions now filter tenant plus `schema_version_id`. Retain the
[initial failure](evidence/IF-4B.12/fixture-red.txt) and
[counts](evidence/IF-4B.12/fixture-red-counts.json); the replacement full run uses
a fresh generated DB. No product rule was weakened.

The replacement batch passed five resource/publication/startup cases, then an
older generic review fixture errored before its test body: its environment-mode
allowlist omitted the new resource mode and did not seed the required default
connection. The fixture now inspects the actual installed `fc_inbox.connections`
schema instead of maintaining a growing list of test flags. Preserve its
[failure](evidence/IF-4B.12/fixture-connection-red.txt) and
[counts](evidence/IF-4B.12/fixture-connection-red-counts.json) (six run, one error,
zero failures/skips); a new fresh full batch follows. No production FK, grant,
RLS rule or review behavior changed.

Prepared a [shared integration review](SHARED_INTEGRATION_REVIEW.md) from current
host source and handoff, listing concrete startup/graph/config/auth/frontend
boundaries. Requested current ownership status asynchronously while continuing
owned work. The main complementary plan now records automatic phase progression;
it does not infer another agent's handover from silence.

Native verification uses the unchanged 389-file 0129 source snapshot and frozen
`if_collection_0001`, with a fresh generated DB. The cleanup negative disables
only `_stop` in memory; the cancellation assertion must detect a live child,
while test teardown contains the intentional orphan. Restore cleanup, repeat,
then run seven managed publication/resource/affected API/PostGIS cases. Actual
ODK is used for retry/publication; synthetic children prove resource failure
boundaries, not form validity. Provider transport is controlled.

## Limits and continuation

No shared registration, production credentials/OS isolation, full programme CI,
live source/client/browser, disaster restore or production load is claimed.
Limits are per runtime; heap/processor options are not OS memory/CPU quotas or
a descendant-process sandbox. Shared owner/baseline integration and packages
C-H/IF-5 remain open to the extent listed in the current complementary plan.
Earlier seven migration checks are separate IF-4B.10 evidence, not rerun here.
After fresh native verification, record counts/runtime/source/static evidence
and proceed directly to IF-4B.13 without requesting another phase confirmation.

## Verified results and resumption

Fresh DB `if_bridge_8c7350e883cd49e4`: **7 API/PostGIS checks pass
in 272.642 seconds**, zero failures/errors/skips. Focused suite:
**82 pass**, zero skips, including actual pinned ODK and
compiler semantic negative/restored proof. Scoped Ruff passes. The intended
resources negative fails once at its target assertion; the restored case passes.
These counts do not sum or rerun every historical migration/startup suite.

- [API log](evidence/IF-4B.12/tests.txt), [counts](evidence/IF-4B.12/test-counts.json),
  [source/scope/database](evidence/IF-4B.12/summary.json).
- [Negative](evidence/IF-4B.12/resources-red.txt),
  [negative counts](evidence/IF-4B.12/resources-red-counts.json),
  [restored](evidence/IF-4B.12/resources-restored.txt),
  [restored counts](evidence/IF-4B.12/resources-restored-counts.json).
- [Focused log](evidence/IF-4B.12/focused-tests.txt),
  [summary](evidence/IF-4B.12/focused-summary.json),
  [ODK result](evidence/IF-4B.12/odk-validation.json),
  [Ruff](evidence/IF-4B.12/ruff.txt), [actual runtime](evidence/IF-4B.12/runtime.json).
- [Before source hashes](evidence/IF-4B.12/source-before.json),
  [after](evidence/IF-4B.12/source-after.json),
  [owned source fingerprint](evidence/IF-4B.12/owned-source-final.json),
  [final static/service checks](evidence/IF-4B.12/static-checks.json).

Reproduce from the worktree with the existing ignored tools/credentials/unchanged
0129 snapshot and `compose.bridge.yml` plus `compose.resources.yml`; the pilot README
contains the exact command. Run the focused pinned validator command and scoped
Ruff used by prior notes. Do not overwrite source captures or apply old staged
SQL to shared Opsyn. Native runtime is Python 3.12.16/FastAPI 0.115.14/
SQLAlchemy 2.1.6/asyncpg 0.29.0; actual Java 25.0.2 and the established ODK JAR
pin run in the captured dependency image. Host focused Python is 3.14.4.

At this checkpoint owned Redis/PostGIS are stopped with volumes retained;
Central stays stopped. Source snapshots and the frozen v0001 helper/revision/
assets are rehashed, with local links and Python syntax checked at finalization.
No shared lifecycle/auth/router/startup/migration/dependency source or dev/production
service was changed. No commit, merge or push. Continuous execution moves to the
next independent phase after this note without routine confirmation.
