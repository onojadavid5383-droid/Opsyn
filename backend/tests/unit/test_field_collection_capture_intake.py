"""Capture intake parsing (field collection phase 4): submission XML -> capture dict. Pure, no DB."""
import unittest

from app.modules.field_collection.capture_form import capture_form_id
from app.modules.field_collection.capture_intake import CaptureParseError, op_id, parse_capture

TENANT = '00000000-0000-0000-0000-000000000001'
PACKAGE = '00000000-0000-0000-0000-0000000000aa'
ITEM = '00000000-0000-0000-0000-000000000002'
FORM = capture_form_id(TENANT, PACKAGE)
INSTANCE = 'uuid:5b1e7d43-2f3a-4c8e-9d1e-0a2b3c4d5e6f'


def xml(form=FORM, instance=INSTANCE, prefix='', **values):
    fields = {'street': 's1', 'action': 'capture', 'item': ITEM, 'installed': 'yes', 'field_id': 'SITE-1',
              'position': '6.44 3.42 10 4.5', 'recapture_reason': '', 'new_type': '', 'linked_box': '',
              'captured_at': '2026-11-25T09:00:00.000+01:00', 'package_id': PACKAGE, **values}
    body = ''.join(f'<{k}>{v}</{k}>' for k, v in fields.items())
    return (f'{prefix}<data id="{form}" version="c1">{body}<meta><instanceID>{instance}</instanceID></meta></data>').encode()


class CaptureParsing(unittest.TestCase):
    def test_a_listed_item_installed(self):
        c = parse_capture(xml(), FORM, INSTANCE)
        self.assertEqual(c['action'], 'capture')
        self.assertEqual(c['item_id'], ITEM)
        self.assertTrue(c['installed'])
        self.assertEqual(c['position'], {'type': 'Point', 'coordinates': [3.42, 6.44]})     # lon, lat
        self.assertEqual(c['field_id'], 'SITE-1')
        self.assertEqual(c['package_id'], PACKAGE)

    def test_not_installed_records_nothing_more(self):
        c = parse_capture(xml(installed='no', position='', field_id=''), FORM, INSTANCE)
        self.assertFalse(c['installed'])
        self.assertNotIn('position', c)
        self.assertNotIn('field_id', c)

    def test_an_added_item(self):
        c = parse_capture(xml(action='add', item='', installed='', new_type='FAT', linked_box=ITEM), FORM, INSTANCE)
        self.assertIsNone(c['item_id'])
        self.assertEqual((c['new_type'], c['linked_box_id']), ('FAT', ITEM))

    def test_refusals(self):
        for bad in (xml(form='opsyn_cap_other'), xml(instance='uuid:00000000-0000-0000-0000-000000000009'),
                    xml(prefix='<!DOCTYPE x [<!ENTITY e "x">]>'), b'not xml', xml(action='other'),
                    xml(position='6.44 3.42 10 99')):                       # GPS accuracy worse than the limit
            with self.assertRaises(CaptureParseError):
                parse_capture(bad, FORM, INSTANCE)

    def test_op_id_is_stable_per_instance(self):
        self.assertEqual(op_id(TENANT, 'c', FORM, INSTANCE), op_id(TENANT, 'c', FORM, INSTANCE))
        self.assertNotEqual(op_id(TENANT, 'c', FORM, INSTANCE), op_id(TENANT, 'c', FORM, 'uuid:other'))
        self.assertLessEqual(len(op_id(TENANT, 'c', FORM, INSTANCE)), 100)


if __name__ == '__main__':
    unittest.main()
