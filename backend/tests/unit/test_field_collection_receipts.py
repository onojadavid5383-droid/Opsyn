"""Raw evidence preparation does not accept deployment or validate business facts."""
from dataclasses import replace
import struct
import unittest
import zlib
import xml.etree.ElementTree as ET

from app.modules.field_collection.artifact import build_artifact
from app.modules.field_collection.receipts import (
    Attachment, InboxScope, ReceiptError, SubmissionSnapshot, prepare_receipt,
)
from tests.unit.test_field_collection_artifact import publication

CONNECTION = '00000000-0000-0000-0000-000000000055'


def png(width=4, height=4):
    """A minimal, header-valid PNG: field photos must be real images (media guard)."""
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack('>I', len(ihdr)) + b'IHDR' + ihdr + struct.pack('>I', zlib.crc32(b'IHDR' + ihdr))
    return b'\x89PNG\r\n\x1a\n' + chunk + b'\x00\x00\x00\x00IEND\xaeB`\x82'


INSTANCE ='uuid:00000000-0000-0000-0000-000000000066'


def receipt_inputs():
    form, context = publication()
    artifact = build_artifact(form, context)
    root = ET.fromstring(artifact.xml)
    data = root.find('{http://www.w3.org/1999/xhtml}head/{http://www.w3.org/2002/xforms}model/{http://www.w3.org/2002/xforms}instance')[0]
    for key, value in {'box_id': 'BOX-1', 'outputs': '8', 'position': '6.4 3.4 0 5',
                       'photo': 'photo.png', 'report': 'report.txt'}.items():
        data.find(key).text = value
    data.find('meta/instanceID').text = INSTANCE
    raw = ET.tostring(data, encoding='utf-8')
    source = SubmissionSnapshot(INSTANCE, INSTANCE, raw, (
        Attachment('photo.png', png(), 'image/png'), Attachment('report.txt', b'report', 'text/plain'),
    ), {'instanceId': INSTANCE})
    return artifact, InboxScope(form.tenant_id, CONNECTION, 7), source


class ReceiptPreparationJourney(unittest.TestCase):
    def test_original_xml_and_reported_values_preserved_without_acceptance(self):
        artifact, scope, snapshot = receipt_inputs()
        prepared = prepare_receipt(artifact, scope, snapshot)
        self.assertEqual(prepared.snapshot.xml, snapshot.xml)
        self.assertEqual(prepared.reported_values['box_id'], 'BOX-1')
        self.assertEqual(prepared.expected_media, ('photo.png', 'report.txt'))
        self.assertEqual(prepared.issues, ())
        self.assertEqual(prepared.fingerprint, prepare_receipt(artifact, scope, snapshot).fingerprint)

    def test_missing_media_is_represented_and_completion_changes_observation(self):
        artifact, scope, snapshot = receipt_inputs()
        missing = replace(snapshot, attachments=(Attachment('photo.png', None),))
        result = prepare_receipt(artifact, scope, missing)
        self.assertEqual(result.expected_media, ('photo.png', 'report.txt'))
        self.assertEqual(result.issues, ())
        self.assertNotEqual(result.fingerprint, prepare_receipt(artifact, scope, snapshot).fingerprint)

    def test_untrusted_xml_is_retained_for_review(self):
        artifact, scope, snapshot = receipt_inputs()
        for xml in (b'broken', b'<!DOCTYPE data [<!ENTITY x "boom">]><data/>', b'\xff',
                    snapshot.xml.replace(b'version="1"', b'version="2"'),
                    snapshot.xml.replace(INSTANCE.encode(), b'uuid:wrong'),
                    snapshot.xml.replace(b'BOX-1', b''),
                    snapshot.xml.replace(b'</data>', b'<unrecognized>extra</unrecognized></data>')):
            with self.subTest(xml=xml[:30]):
                result = prepare_receipt(artifact, scope, replace(snapshot, xml=xml))
                self.assertTrue(result.issues)
                self.assertEqual(result.snapshot.xml, xml)

    def test_cross_tenant_bad_scope_and_source_ids_rejected(self):
        artifact, scope, snapshot = receipt_inputs()
        with self.assertRaises(ReceiptError):
            prepare_receipt(artifact, replace(scope, tenant_id=CONNECTION), snapshot)
        for changed in (replace(scope, connection_id='bad'), replace(scope, project_id=True)):
            with self.assertRaises(ReceiptError):
                prepare_receipt(artifact, changed, snapshot)
        with self.assertRaises(ReceiptError):
            prepare_receipt(artifact, scope, replace(snapshot, revision_id='../../x'))

    def test_unsafe_names_duplicates_and_oversize_are_rejected(self):
        artifact, scope, snapshot = receipt_inputs()
        for media in ((Attachment('../escape', b'x'),), (Attachment('a\\b', b'x'),),
                      (Attachment('a', b'x'), Attachment('a', b'y')),
                      (Attachment('big', b'x' * (10 * 1024 * 1024 + 1)),)):
            with self.subTest(names=[m.name for m in media]), self.assertRaises(ReceiptError):
                prepare_receipt(artifact, scope, replace(snapshot, attachments=media))

    def test_unexpected_media_is_retained_but_requires_review(self):
        artifact, scope, snapshot = receipt_inputs()
        source = replace(snapshot, attachments=snapshot.attachments + (Attachment('extra.txt', b'extra'),))
        result = prepare_receipt(artifact, scope, source)
        self.assertIn('unexpected_media', result.issues)
        self.assertEqual(len(result.snapshot.attachments), 3)

    def test_source_revision_is_distinct_from_logical_instance(self):
        artifact, scope, snapshot = receipt_inputs()
        revision = 'uuid:00000000-0000-0000-0000-000000000077'
        changed = replace(snapshot, revision_id=revision, xml=snapshot.xml.replace(INSTANCE.encode(), revision.encode()))
        result = prepare_receipt(artifact, scope, changed)
        self.assertEqual(result.snapshot.instance_id, INSTANCE)
        self.assertEqual(result.snapshot.revision_id, revision)
        self.assertEqual(result.issues, ())


if __name__ == '__main__':
    unittest.main()
