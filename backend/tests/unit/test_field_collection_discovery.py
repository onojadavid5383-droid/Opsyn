"""OData scope, continuation safety and candidate-only discovery contracts."""
import copy
import json
import unittest
from urllib.parse import urlencode
from uuid import uuid4

import httpx

from app.modules.field_collection.api_contracts import DiscoveryRequest
from app.modules.field_collection.central import CentralAdapter, CentralError
from app.modules.field_collection.discovery_page import DiscoveryError, parse_page, query
from tests.unit.test_field_collection_delivery import brief_inputs
from tests.unit.test_field_collection_central import config

ORIGIN = 'https://central.test'
PATH = '/v1/projects/7/forms/example.svc/Submissions'
INSTANCE = 'uuid:00000000-0000-0000-0000-000000000011'
WORK = '00000000-0000-0000-0000-000000000012'


def row(**extra):
    return {'__id': INSTANCE, '__system': {'submitterId': '123'}, 'work_ref': WORK, 'box_id': 'BOX-1'} | extra


def parse(rows, **extra):
    return parse_page(json.dumps({'value': rows, **extra}).encode(), origin=ORIGIN, path=PATH,
                      actor_id=123, work_id=WORK, reference_field='work_ref', code_field='box_id', asset_code='BOX-1')


class DiscoveryPageJourney(unittest.TestCase):
    def test_only_matching_work_candidates_leave_selected_feed(self):
        unrelated = row(__id='uuid:' + str(uuid4()), work_ref=str(uuid4()))
        page = parse([row(), unrelated])
        self.assertEqual(page.candidates, (INSTANCE,))
        self.assertEqual(page.scanned, 2)
        self.assertIsNone(page.next_cursor)
        self.assertNotIn(unrelated['work_ref'], repr(page))

    def test_mistyped_or_missing_references_are_skipped_and_never_block_the_assigned_submission(self):
        # 26C-L live finding: a collector typed 'Shjxjxhxbxbhx' as the reference; that row used to refuse the page.
        typos = [row(__id='uuid:' + str(uuid4()), work_ref=value, box_id='FAT001')
                 for value in ('Shjxjxhxbxbhx', None, 'ABCDEF01-0000-4000-8000-0000000000AB', '', 12)]
        page = parse([*typos[:4], row()])
        self.assertEqual(page.candidates, (INSTANCE,))
        self.assertEqual(page.scanned, 5)
        self.assertEqual(parse(typos[4:]).candidates, ())

    def test_reissued_assignment_also_finds_forms_naming_its_replaced_assignment(self):
        old_work, other = str(uuid4()), str(uuid4())
        older = row(__id='uuid:' + str(uuid4()), work_ref=old_work)
        foreign = row(__id='uuid:' + str(uuid4()), work_ref=other)
        rows = json.dumps({'value': [row(), older, foreign]}).encode()
        common = dict(origin=ORIGIN, path=PATH, actor_id=123, work_id=WORK, reference_field='work_ref',
                      code_field='box_id', asset_code='BOX-1')
        self.assertEqual(parse_page(rows, **common).candidates, (INSTANCE,))
        self.assertEqual(parse_page(rows, **common, previous_references=(old_work,)).candidates,
                         (INSTANCE, older['__id']))
        # A predecessor's form still has to name this box.
        wrong_box = json.dumps({'value': [row(work_ref=old_work, box_id='BOX-2')]}).encode()
        with self.assertRaises(DiscoveryError):
            parse_page(wrong_box, **common, previous_references=(old_work,))

    def test_next_link_is_reduced_to_pinned_opaque_cursor(self):
        params = query(123, 'work_ref', 'box_id') | {'$skiptoken': 'opaque+/=token'}
        for prefix in (ORIGIN, ''):
            link = prefix + PATH + '?' + urlencode(params)
            page = parse([row()], **{'@odata.nextLink': link})
            self.assertEqual(page.next_cursor, 'opaque+/=token')
        self.assertEqual(query(123, 'work_ref', 'box_id', 'opaque+/=token')['$skiptoken'], 'opaque+/=token')

    def test_foreign_changed_duplicate_and_looping_continuations_are_refused(self):
        params = query(123, 'work_ref', 'box_id') | {'$skiptoken': 'next'}
        good = ORIGIN + PATH + '?' + urlencode(params)
        links = [good.replace(ORIGIN, 'https://other.test'), good.replace('/projects/7/', '/projects/8/'),
                 good + '&' + urlencode({'$top': '5'}), good + '#fragment',
                 ORIGIN + PATH + '?' + urlencode(params | {'$filter': '__system/submitterId eq 999'})]
        for link in links:
            with self.assertRaises(DiscoveryError):
                parse([row()], **{'@odata.nextLink': link})
        with self.assertRaises(DiscoveryError):
            parse_page(json.dumps({'value': [row()], '@odata.nextLink': good}).encode(), origin=ORIGIN, path=PATH,
                actor_id=123, work_id=WORK, reference_field='work_ref', code_field='box_id', asset_code='BOX-1', cursor='next')

    def test_malformed_identity_reference_scope_and_unbounded_pages_fail_closed(self):
        for changed in (row(__id='../../other'), row(box_id='OTHER'),
                        row(__system={'submitterId': True}), row(__system={'submitterId': 123}),
                        row(__system={'submitterId': '999'})):
            with self.assertRaises(DiscoveryError):
                parse([changed])
        with self.assertRaises(DiscoveryError):
            parse([row(), copy.deepcopy(row())])
        with self.assertRaises(DiscoveryError):
            parse([row()] * 6)
        with self.assertRaises(DiscoveryError):
            query(123, '__system', 'box_id')

    def test_request_requires_checkpoint_version_without_external_cursor_or_scope(self):
        self.assertEqual(DiscoveryRequest(checkpoint_version=0).checkpoint_version, 0)
        for body in ({'checkpoint_version': True}, {'checkpoint_version': -1},
                     {'checkpoint_version': 0, 'cursor': 'caller'}, {'checkpoint_version': 0, 'url': ORIGIN}):
            with self.assertRaises(ValueError):
                DiscoveryRequest(**body)


class DiscoveryAdapterJourney(unittest.IsolatedAsyncioTestCase):
    async def test_adapter_selects_minimal_fields_filters_actor_and_never_follows_next_link(self):
        item, artifact = brief_inputs()
        calls = []
        def handler(request):
            calls.append(request)
            self.assertEqual(request.url.params['$top'], '5')
            self.assertEqual(request.url.params['$filter'], '__system/submitterId eq 123')
            self.assertEqual(request.url.params['$select'], '__id,work_ref,box_id,__system/submitterId')
            return httpx.Response(200, json={'value': [row(work_ref=str(item['id']))],
                                            '@odata.nextLink': 'https://other.test/steal'})
        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            with self.assertRaises(CentralError):
                await adapter.discover_page(artifact, actor_id=123, work_id=item['id'], reference_field='work_ref',
                                            code_field='box_id', asset_code='BOX-1')
        self.assertEqual(len(calls), 1)
