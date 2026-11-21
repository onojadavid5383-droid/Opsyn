"""Snapshot-to-publication artifact journey, including an optional real validator."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import sys

from app.modules.field_collection.artifact import (
    ArtifactError, build_artifact, verify_artifact, validate_with_odk, ValidatorError,
)
from app.modules.field_collection.compiler import ExportContext, PublishedForm

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/field_collection/published_installation.json'


def publication():
    form = PublishedForm(**json.loads(FIXTURE.read_text(encoding='utf-8')))
    context = ExportContext(form.tenant_id, frozenset(f['field_key'] for f in form.field_snapshot), 'policy-v1')
    return form, context


class ArtifactJourney(unittest.TestCase):
    def test_published_snapshot_to_reproducible_bundle(self):
        form, context = publication()
        first = build_artifact(form, context)
        second = build_artifact(form, context)
        self.assertEqual(first, second)
        verify_artifact(first)
        manifest = json.loads(first.manifest)
        self.assertEqual(manifest['xml_sha256'], hashlib.sha256(first.xml).hexdigest())
        self.assertEqual(manifest['publication']['version_id'], form.version_id)
        self.assertEqual(manifest['publication']['tenant_id'], form.tenant_id)
        self.assertEqual(manifest['mapping_version'], '1')
        self.assertEqual(manifest['resources'], [])
        self.assertEqual(manifest['captured_media_fields'], ['photo', 'report'])
        self.assertNotIn('policy-v1', first.manifest.decode())
        self.assertEqual(set(first.files()), {'form.xml', 'manifest.json'})
        self.assertNotIn('validated', manifest)

    def test_tampered_artifact_rejected(self):
        artifact = build_artifact(*publication())
        for bad in (replace(artifact, xml=artifact.xml + b' '),
                    replace(artifact, manifest=b'{}'), replace(artifact, manifest=b'not-json')):
            with self.subTest(bad=bad.manifest[:20]), self.assertRaises(ArtifactError):
                verify_artifact(bad)

    def test_different_source_versions_and_policies_change_provenance(self):
        form, context = publication()
        baseline = build_artifact(form, context)
        changed = build_artifact(replace(form, version_number=2), context)
        self.assertNotEqual(baseline.xml, changed.xml)
        self.assertNotEqual(baseline.manifest, changed.manifest)
        policy = build_artifact(form, replace(context, policy_reference='policy-v2'))
        self.assertEqual(baseline.xml, policy.xml)
        self.assertNotEqual(baseline.manifest, policy.manifest)

    def test_manifest_cannot_relabel_another_tenants_xml(self):
        artifact = build_artifact(*publication())
        for name, value in [('tenant_id', '00000000-0000-0000-0000-000000000099'),
                            ('version_number', 2), ('version_number', True)]:
            manifest = json.loads(artifact.manifest)
            manifest['publication'][name] = value
            with self.subTest(name=name), self.assertRaises(ArtifactError):
                verify_artifact(replace(artifact, manifest=json.dumps(manifest).encode()))
        for name in ('field_keys', 'captured_media_fields'):
            manifest = json.loads(artifact.manifest)
            manifest[name] = ['wrong']
            with self.subTest(name=name), self.assertRaises(ArtifactError):
                verify_artifact(replace(artifact, manifest=json.dumps(manifest).encode()))

    def test_validation_tool_absence_or_bad_pin_is_not_success(self):
        artifact = build_artifact(*publication())
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / 'missing.jar'
            with self.assertRaises(ValidatorError):
                validate_with_odk(artifact, java_path=missing, jar_path=missing,
                                  expected_jar_sha256='0' * 64)
            jar = Path(directory) / 'fake.jar'
            jar.write_bytes(b'not a validator')
            with self.assertRaises(ValidatorError):
                validate_with_odk(artifact, java_path=Path(sys.executable), jar_path=jar,
                                  expected_jar_sha256='0' * 64)


@unittest.skipUnless(os.environ.get('IF_ODK_JAVA') and os.environ.get('IF_ODK_JAR'),
                     'Set IF_ODK_JAVA, IF_ODK_JAR and IF_ODK_JAR_SHA256 for actual ODK validation.')
class RealOdkValidationJourney(unittest.TestCase):
    def validate(self, artifact):
        return validate_with_odk(
            artifact, java_path=Path(os.environ['IF_ODK_JAVA']),
            jar_path=Path(os.environ['IF_ODK_JAR']),
            expected_jar_sha256=os.environ['IF_ODK_JAR_SHA256'],
        )

    def test_actual_odk_parser_accepts_installation_artifact(self):
        artifact = build_artifact(*publication())
        result = self.validate(artifact)
        self.assertTrue(result.valid, result.stdout + result.stderr)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.jar_sha256, os.environ['IF_ODK_JAR_SHA256'].lower())

    def test_actual_odk_parser_rejects_broken_reference(self):
        artifact = build_artifact(*publication())
        bad_xml = artifact.xml.replace(b'ref="/data/box_id"', b'ref="/data/nonexistent"')
        self.assertNotEqual(bad_xml, artifact.xml)
        manifest = json.loads(artifact.manifest)
        manifest['xml_sha256'] = hashlib.sha256(bad_xml).hexdigest()
        # Recomputed integrity deliberately isolates parser behavior, not hash checking.
        bad = replace(artifact, xml=bad_xml, manifest=json.dumps(manifest).encode())
        result = self.validate(bad)
        self.assertFalse(result.valid)
        self.assertNotEqual(result.exit_code, 0)

    def test_actual_odk_parser_accepts_every_supported_type(self):
        from app.modules.field_collection.compiler import CHOICE_TYPES, TYPE_MAPPING
        form, context = publication()
        for kind in TYPE_MAPPING:
            with self.subTest(kind=kind):
                field = {'field_key': 'value', 'label': 'Value', 'field_type': kind}
                if kind in CHOICE_TYPES:
                    field['options'] = [{'value': 'a', 'label': 'A'}]
                sample = replace(form, field_snapshot=[field])
                scope = replace(context, allowed_field_keys=frozenset({'value'}))
                result = self.validate(build_artifact(sample, scope))
                self.assertTrue(result.valid, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
