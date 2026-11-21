"""Repeatable isolated IF-1/IF-2 verification, fixture output and negative proof.

Run from the worktree root. Explicit validator paths and pin are required;
the runner never installs tools or changes the shared development stack.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / 'backend'
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'tests/unit'))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--java', required=True, type=Path)
    parser.add_argument('--jar', required=True, type=Path)
    parser.add_argument('--jar-sha256', required=True)
    args = parser.parse_args()
    os.environ.update(IF_ODK_JAVA=str(args.java.resolve()), IF_ODK_JAR=str(args.jar.resolve()),
                      IF_ODK_JAR_SHA256=args.jar_sha256.lower())
    evidence = ROOT / 'docs/reports/infrastructure-implementation/evidence/IF-2'
    evidence.mkdir(parents=True, exist_ok=True)
    suite = unittest.defaultTestLoader.discover(str(BACKEND / 'tests/unit'), pattern='test_field_collection_*.py')
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    (evidence / 'tests.txt').write_text(log.getvalue(), encoding='utf-8')
    print(log.getvalue())
    if not result.wasSuccessful() or result.skipped:
        return 1

    # Break only in-memory compiler behavior, then prove a semantic journey fails.
    # Shared or worktree source is never edited for this red check.
    from app.modules.field_collection import compiler
    tests = importlib.import_module('test_field_collection_compiler')
    mutated = unittest.TestSuite([tests.CompilerJourney('test_installation_snapshot_to_typed_form_without_mutation')])
    red_log = io.StringIO()
    with patch.dict(compiler.TYPE_MAPPING, {'integer': ('input', 'string')}):
        red = unittest.TextTestRunner(stream=red_log, verbosity=2).run(mutated)
    (evidence / 'semantic-red.txt').write_text(red_log.getvalue(), encoding='utf-8')
    if red.wasSuccessful() or not red.failures or red.errors:
        print('Semantic negative proof did not fail on the intended assertion.')
        return 1
    print('Semantic red check: wrong integer mapping detected; original mapping restored.')
    final_log = io.StringIO()
    final = unittest.TextTestRunner(stream=final_log, verbosity=2).run(
        tests.CompilerJourney('test_installation_snapshot_to_typed_form_without_mutation'))
    (evidence / 'semantic-restored.txt').write_text(final_log.getvalue(), encoding='utf-8')
    if not final.wasSuccessful():
        return 1

    from app.modules.field_collection.artifact import build_artifact, validate_with_odk
    artifact_tests = importlib.import_module('test_field_collection_artifact')
    artifact = build_artifact(*artifact_tests.publication())
    for name, content in artifact.files().items():
        (evidence / name).write_bytes(content)
    validated = validate_with_odk(artifact, java_path=args.java, jar_path=args.jar,
                                  expected_jar_sha256=args.jar_sha256)
    (evidence / 'odk-validation.json').write_text(json.dumps(asdict(validated), indent=2), encoding='utf-8')
    summary = {'tests_run': result.testsRun, 'skipped': len(result.skipped),
               'python': sys.version, 'semantic_red_detected': True,
               'xml_sha256': hashlib.sha256(artifact.xml).hexdigest(),
               'odk_valid': validated.valid, 'odk_jar_sha256': validated.jar_sha256}
    (evidence / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    return 0 if validated.valid else 1


if __name__ == '__main__':
    raise SystemExit(main())
