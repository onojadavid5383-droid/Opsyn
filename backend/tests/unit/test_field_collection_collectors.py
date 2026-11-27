"""Bounded source-directory contracts; no real client compatibility claim."""
import json
import unittest

import httpx

from app.modules.field_collection.central import CentralAdapter, CentralError
from tests.unit.test_field_collection_central import config


def actor(identity=123, **extra):
    return {'id':identity,'displayName':'Crew '+str(identity),'projectId':7,
        'token':'synthetic-directory-token','type':'field_key',**extra}


class CollectorDirectoryContract(unittest.IsolatedAsyncioTestCase):
    async def test_minimal_ordered_pages_and_revoked_accounts_discard_credentials(self):
        rows=[actor(300,token=None),actor(123),actor(200,deletedAt='2026-11-15',properties={'private':'hidden'})]
        async with CentralAdapter(config(), transport=httpx.MockTransport(lambda request:httpx.Response(200,json=rows))) as adapter:
            first=await adapter.list_collectors(limit=2)
            self.assertEqual(first,{'success':True,'data':[{'id':123,'display_name':'Crew 123','active':True},
                {'id':200,'display_name':'Crew 200','active':False}],'has_more':True,'next_cursor':200})
            last=await adapter.list_collectors(after=200,limit=2)
            self.assertEqual(last['data'],[{'id':300,'display_name':'Crew 300','active':False}])
            self.assertFalse(last['has_more'])
            self.assertIsNone(last['next_cursor'])
            for secret in ('token','properties','hidden','synthetic-directory-token'):
                self.assertNotIn(secret,json.dumps(first)+json.dumps(last))

    async def test_malformed_or_wrong_scope_fails_without_partial_directory(self):
        cases=[{},[actor(),actor()],[actor(projectId=8)],[actor(id=True)],[actor(displayName='bad\nlabel')],
            [actor(token=[])],[actor(id=2**53)],[actor(displayName='x'*257)],['invalid']]
        for rows in cases:
            with self.subTest(rows_type=type(rows).__name__):
                async with CentralAdapter(config(),transport=httpx.MockTransport(lambda request:httpx.Response(200,json=rows))) as adapter:
                    with self.assertRaises(CentralError):
                        await adapter.list_collectors()

    async def test_unpaged_source_is_bounded_by_bytes_and_rows(self):
        responses=[httpx.Response(200,json=[actor(i+1) for i in range(1001)]),
            httpx.Response(200,content=b'x',headers={'Content-Length':'1048577'}),
            httpx.Response(200,content=b'x'*1048577),httpx.Response(200,content=b'invalid json')]
        for response in responses:
            async with CentralAdapter(config(),transport=httpx.MockTransport(lambda request:response)) as adapter:
                with self.assertRaises(CentralError):
                    await adapter.list_collectors()

    async def test_invalid_bounds_never_contact_provider_and_failures_are_sanitized(self):
        calls=[]
        def refused(request):
            calls.append(request)
            return httpx.Response(403,content=b'source secret body')
        async with CentralAdapter(config(),transport=httpx.MockTransport(refused)) as adapter:
            for arguments in ({'limit':0},{'limit':51},{'after':True},{'after':0},{'after':2**53}):
                with self.assertRaises(CentralError):
                    await adapter.list_collectors(**arguments)
            self.assertFalse(calls)
            with self.assertRaises(CentralError) as error:
                await adapter.list_collectors()
            self.assertNotIn('source secret body',str(error.exception))
