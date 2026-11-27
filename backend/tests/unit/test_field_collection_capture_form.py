"""As-built capture form (field collection phase 2): pure form/list checks and Central HTTP contracts, no DB.

Structure only -- not a claim that ODK Validate or Collect accepts the form; that is checked against a real Central
in phase 11.
"""
import csv
import hashlib
import io
import json
import unittest
import xml.etree.ElementTree as ET

import httpx

from app.modules.field_collection.capture_form import (
    ENTITIES, ENTITY_PROPERTIES, ITEMS_FILE, STREETS_FILE, CaptureForm, CaptureFormError, attachments,
    capture_form_id, compile_capture_form, dataset_name, item_rows, street_key, street_rows,
)
from app.modules.field_collection.central import CentralAdapter, CentralConfig, CentralError

TENANT = '00000000-0000-0000-0000-000000000001'
PACKAGE = '00000000-0000-0000-0000-0000000000aa'
NS = {'h': 'http://www.w3.org/1999/xhtml', 'x': 'http://www.w3.org/2002/xforms'}
A, B, C = ('00000000-0000-0000-0000-00000000000%d' % n for n in (1, 2, 3))
GROUPS = [
    {'street': 'Ref Street 0', 'items': [{'id': A, 'code': 'FDT-1', 'type': 'FDT', 'borrowed_from': None,
                                          'capture_status': None}]},
    {'street': 'Ref, "Street" 1', 'items': [{'id': B, 'code': 'FAT-2', 'type': 'FAT', 'borrowed_from': 'Ref Street 0',
                                             'capture_status': 'INSTALLED'}]},
    {'street': None, 'items': [{'id': C, 'code': 'FAT-4', 'type': 'FAT', 'borrowed_from': None, 'capture_status': None}]},
]


def form(source='csv', **changes):
    values = dict(tenant_id=TENANT, deployment_id=PACKAGE, title='As-built PKG-1', version='c1', source=source)
    values.update(changes)
    return CaptureForm(**values)


def parsed(source='csv'):
    root = ET.fromstring(compile_capture_form(form(source)))
    model = root.find('h:head/x:model', NS)
    binds = {b.attrib['nodeset']: b.attrib for b in model.findall('x:bind', NS)}
    return root, model, binds


class CaptureFormJourney(unittest.TestCase):
    def test_identity_is_stable_and_within_central_limits(self):
        self.assertEqual(capture_form_id(TENANT, PACKAGE), capture_form_id(TENANT, PACKAGE))
        self.assertLessEqual(len(capture_form_id(TENANT, PACKAGE)), 64)
        self.assertNotEqual(capture_form_id(TENANT, PACKAGE), capture_form_id(TENANT, A))
        self.assertTrue(dataset_name(TENANT, PACKAGE).startswith('opsyn_items_'))
        self.assertEqual(compile_capture_form(form()), compile_capture_form(form()))           # deterministic

    def test_bad_inputs_are_refused(self):
        for changes in ({'source': 'sheet'}, {'tenant_id': 'x'}, {'version': 'has space'}, {'title': ' '}):
            with self.assertRaises(CaptureFormError):
                form(**changes)

    def test_csv_form_flow(self):
        root, model, binds = parsed('csv')
        instances = {i.attrib.get('id'): i.attrib.get('src') for i in model.findall('x:instance', NS)}
        self.assertEqual(instances['streets'], f'jr://file-csv/{STREETS_FILE}')
        self.assertEqual(instances['items'], f'jr://file-csv/{ITEMS_FILE}')
        data = model.find('x:instance', NS)[0]
        self.assertEqual(data.attrib['id'], capture_form_id(TENANT, PACKAGE))
        self.assertEqual(data.attrib['version'], 'c1')
        self.assertIsNone(data.find('meta/entity'))
        # the item list is filtered by the street picked
        item = root.find("h:body/x:select1[@ref='/data/item']/x:itemset", NS)
        self.assertEqual(item.attrib['nodeset'], "instance('items')/root/item[street = /data/street]")
        # not installed: nothing more is asked
        self.assertIn("/data/installed = 'yes'", binds['/data/field_id']['relevant'])
        self.assertIn("/data/installed = 'yes'", binds['/data/position']['relevant'])
        self.assertEqual(binds['/data/position']['type'], 'geopoint')
        # a recapture needs a reason; an added box names its type and (except poles/handholes) its linked box
        self.assertIn("/captured = 'yes'", binds['/data/recapture_reason']['relevant'])
        self.assertEqual(binds['/data/new_type']['relevant'], "/data/action = 'add'")
        self.assertIn("/data/new_type != 'POLE'", binds['/data/linked_box']['required'])
        self.assertIn('regex(', binds['/data/field_id']['constraint'])
        self.assertEqual(binds['/data/package_id']['calculate'], f"'{PACKAGE}'")
        self.assertNotIn('status', [c.tag for c in data])                     # Installed vs Adjusted is never asked

    def test_entities_form_updates_the_picked_item(self):
        root, model, binds = parsed('entities')
        self.assertEqual(model.attrib[f'{{{ENTITIES}}}entities-version'], '2024.1.0')
        items = next(i for i in model.findall('x:instance', NS) if i.attrib.get('id') == 'items')
        self.assertEqual(items.attrib['src'], f'jr://file-csv/{dataset_name(TENANT, PACKAGE)}.csv')
        entity = model.find('x:instance', NS)[0].find('meta/entity')
        self.assertEqual(entity.attrib['dataset'], dataset_name(TENANT, PACKAGE))
        self.assertIsNotNone(entity.find('label'))
        self.assertEqual(binds['/data/meta/entity/@id']['calculate'], '/data/item')
        self.assertIn("/data/installed = 'yes'", binds['/data/meta/entity/@update']['calculate'])
        self.assertTrue(binds['/data/meta/entity/@baseVersion']['calculate'].endswith('/__version'))
        self.assertTrue(binds['/data/meta/entity/@trunkVersion']['calculate'].endswith('/__trunkVersion'))
        self.assertEqual(binds['/data/captured'][f'{{{ENTITIES}}}saveto'], 'captured')

    def test_list_rows_and_files(self):
        rows = item_rows(GROUPS)
        self.assertEqual([r['name'] for r in rows], [A, B, C])
        self.assertEqual(rows[1]['label'], 'FAT-2 (FAT) - from Ref Street 0 - captured')
        self.assertEqual(rows[1]['captured'], 'yes')
        self.assertEqual(rows[1]['street'], street_key('Ref, "Street" 1'))
        self.assertEqual(street_rows(GROUPS)[2]['label'], 'Street without a name')
        files = attachments(form('csv'), GROUPS)
        self.assertEqual(sorted(files), [ITEMS_FILE, STREETS_FILE])
        streets = list(csv.DictReader(io.StringIO(files[STREETS_FILE].decode())))
        self.assertEqual(streets[1]['label'], 'Ref, "Street" 1')                 # quoted, not split
        self.assertEqual(sorted(attachments(form('entities'), GROUPS)), [STREETS_FILE])   # the dataset is the list


def config():
    return CentralConfig(base_url='https://central.test', project_id=7, tenant_id=TENANT,
                         bearer_token='synthetic-test-token', allowed_origins=frozenset({'https://central.test'}))


class CentralCaptureContract(unittest.IsolatedAsyncioTestCase):
    async def test_new_form_goes_through_a_draft_with_its_attachments(self):
        xml = compile_capture_form(form())
        files = attachments(form(), GROUPS)
        fid = capture_form_id(TENANT, PACKAGE)
        calls, published = [], {'done': False}

        def handler(request):
            calls.append((request.method, request.url.path, dict(request.url.params)))
            path = request.url.path
            if request.method == 'GET' and path.endswith(f'/forms/{fid}'):
                if not published['done']:
                    return httpx.Response(404)
                return httpx.Response(200, json={'version': 'c1', 'publishedAt': '2026-11-25T00:00:00Z'})
            if request.method == 'GET' and path.endswith(f'/forms/{fid}.xml'):
                return httpx.Response(200, content=xml)
            if path.endswith('/draft/publish'):
                published['done'] = True
            return httpx.Response(200, json={})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            receipt = await adapter.publish_capture_form(fid, 'c1', xml, files)
        self.assertFalse(receipt.reused)
        self.assertEqual(receipt.xml_sha256, hashlib.sha256(xml).hexdigest())
        writes = [(m, p.split(f'/forms/{fid}')[-1] or p, q) for m, p, q in calls if m == 'POST']
        self.assertEqual(writes[0], ('POST', '/v1/projects/7/forms', {'publish': 'false'}))
        self.assertEqual({w[1] for w in writes[1:3]}, {f'/draft/attachments/{n}' for n in files})
        self.assertEqual(writes[3], ('POST', '/draft/publish', {'version': 'c1'}))

    async def test_the_same_version_is_reused_and_bad_names_refused(self):
        xml = compile_capture_form(form())
        fid = capture_form_id(TENANT, PACKAGE)

        def handler(request):
            if request.method != 'GET':
                raise AssertionError('nothing is written for an unchanged form')
            if request.url.path.endswith('.xml'):
                return httpx.Response(200, content=xml)
            return httpx.Response(200, json={'version': 'c1', 'publishedAt': '2026-11-25T00:00:00Z'})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            self.assertTrue((await adapter.publish_capture_form(fid, 'c1', xml, {})).reused)
            for bad in ({'../x.csv': b''}, {'list.txt': b''}):
                with self.assertRaises(CentralError):
                    await adapter.publish_capture_form(fid, 'c1', xml, bad)
            with self.assertRaises(CentralError):
                await adapter.publish_capture_form('opsyn_other', 'c1', xml, {})

    async def test_entities_are_created_updated_and_a_capture_is_never_undone(self):
        name = dataset_name(TENANT, PACKAGE)
        rows = item_rows(GROUPS)
        rows[0] = {**rows[0], 'captured': 'no'}
        on_central = {
            rows[0]['name']: {'version': 3, 'label': 'FDT-1 (FDT) - captured',
                              'data': {**{k: rows[0][k] for k in ENTITY_PROPERTIES}, 'captured': 'yes'}},
            rows[1]['name']: {'version': 1, 'label': rows[1]['label'], 'data': {k: rows[1][k] for k in ENTITY_PROPERTIES}},
        }
        writes = []

        def handler(request):
            uuid = request.url.path.rsplit('/', 1)[-1]
            if request.method == 'GET':
                if uuid in on_central:
                    return httpx.Response(200, json={'currentVersion': on_central[uuid]})
                return httpx.Response(404)
            writes.append((request.method, uuid, dict(request.url.params), json.loads(request.content)))
            return httpx.Response(200, json={})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            counts = await adapter.sync_entities(name, rows, ENTITY_PROPERTIES)
        # A: captured on Central, Opsyn says no -> stays captured (unchanged); B: same -> unchanged; C: new
        self.assertEqual(counts, {'created': 1, 'updated': 0, 'unchanged': 2})
        self.assertEqual(writes[0][0], 'POST')
        self.assertEqual(writes[0][3]['uuid'], C)
        with self.assertRaises(CentralError):
            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                await adapter.sync_entities('not_ours', rows, ENTITY_PROPERTIES)


    async def test_capture_form_access_is_read_written_and_confirmed(self):
        fid = capture_form_id(TENANT, PACKAGE)
        grantees = {5}
        writes = []

        def handler(request):
            if request.method == 'GET':
                return httpx.Response(200, json=[{'id': a, 'type': 'field_key', 'deletedAt': None} for a in sorted(grantees)])
            actor = int(request.url.path.rsplit('/', 1)[-1])
            writes.append((request.method, actor))
            (grantees.add if request.method == 'POST' else grantees.discard)(actor)
            return httpx.Response(200, json={})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            self.assertEqual(await adapter.capture_form_access(fid), {5})
            self.assertFalse(await adapter.set_capture_form_access(5, fid, grant=True))     # already granted: no write
            self.assertTrue(await adapter.set_capture_form_access(9, fid, grant=True))
            self.assertTrue(await adapter.set_capture_form_access(5, fid, grant=False))
            with self.assertRaises(CentralError):
                await adapter.set_capture_form_access(0, fid, grant=True)
        self.assertEqual(writes, [('POST', 9), ('DELETE', 5)])
        self.assertEqual(grantees, {9})


if __name__ == '__main__':
    unittest.main()
