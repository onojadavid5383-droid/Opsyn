# IF-2 implementation note

Date: 11 November 2026 (Africa/Lagos). Status: focused library verification complete; not integrated into Opsyn.

## Scope and requirements

IF-R1/R3/R7/R8; main-plan §§8.7, 10–11. Criteria: reproducible XML/manifest, source/version/policy fingerprints, captured-media declaration, actual pinned ODK parser acceptance and rejection of intentionally invalid forms. No validation success without running the validator.

## Implemented

- `artifact.py` builds deterministic `form.xml`/`manifest.json` with immutable publication identity, mapping version, exact source-snapshot and policy-reference hashes, XML digest and captured-media field names. Static resources are empty because external lookup/media mappings are unsupported.
- Manifest verification binds tenant/schema/version, field list and media declaration to actual XML, preventing a manifest from relabeling another tenant's XML. Integrity hashes are not signatures or authorization.
- Explicit local validator invocation checks the JAR pin, enforces a bounded timeout, uses no shell, and distinguishes rejection from tooling failure. Validation result is bound to the exact XML digest for later publication.
- New artifact tests and `verify_field_collection.py` provide a repeatable fixture-to-artifact-to-real-parser journey, plus an intentional wrong integer mapping red check performed only in memory and restored afterward.

## Tooling and skills

Read task-assigned local skills recorded in `skill-manifest.md`. Installed isolated tools under ignored `.if-tools/python`, without editing shared manifests/lockfiles: pyxform 4.5.0 (bundles ODK Validate 1.20.0), jdk4py 25.0.2.1 (Temurin Java 25.0.2+10), Ruff 0.17.4. Tool installation and invocation required elevation because installed tool files are owned by the user account; no global Git or dependency configuration was changed.

Validator SHA-256: `92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3`, matching the bundled release metadata. Sources: [ODK Validate 1.20.0](https://github.com/getodk/validate/releases/tag/v1.20.0), [ODK XForms spec](https://getodk.github.io/xforms-spec/), official PyPI package metadata for the pinned tooling. No validator binaries are tracked in the implementation diff.

## Verification

Run from the isolated worktree:

```powershell
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py docs/reports/infrastructure-implementation/verify_field_collection.py --config backend/pyproject.toml
```

Final exact counts/results live in [evidence summary](evidence/IF-2/summary.json), [test log](evidence/IF-2/tests.txt), [actual validation output](evidence/IF-2/odk-validation.json), [semantic red check](evidence/IF-2/semantic-red.txt) and [restored check](evidence/IF-2/semantic-restored.txt). The runner includes every supported type in actual ODK validation, and a broken reference is rejected. Initial missing-module red evidence is retained as IF-2-red.txt. If environment variables are absent, direct unittest skips external validation; the verification runner requires real tools and fails on any skip.

## Fixed and limitations

Hardened malformed policy container and reserved XML-name validation during review; added corresponding compiler negatives. Hardened artifact metadata/XML consistency before adding the provider adapter. No unrelated source fixes.

No DB, browser, actual mobile/client/server pilot, production Python 3.12 run, full application CI, restore exercise or performance gate is claimed. Python 3.14.4 was used. Artifacts are backend-library outputs, not an exposed product workflow. The serialized source snapshot remains owned by published form storage; its fingerprint is not a replacement backup. Continue IF-3 within owned adapter files; actual server/client pilot and shared integration need their environments/ownership gates.
