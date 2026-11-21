"""HTTP contract checks, not a claim of real Central/client interoperability."""
from dataclasses import replace
import hashlib
import unittest

import httpx

from app.modules.field_collection.artifact import OdkValidation, build_artifact
from app.modules.field_collection.central import CentralAdapter, CentralConfig, CentralError, PublicationConflict
from tests.unit.test_field_collection_artifact import publication
from tests.unit.test_field_collection_receipts import INSTANCE, receipt_inputs


def config(**extra):
    values = dict(base_url='https://central.test', project_id=7,
                  tenant_id=publication()[0].tenant_id, bearer_token='synthetic-test-token',
                  allowed_origins=frozenset({'https://central.test'}))
    values.update(extra)
    return CentralConfig(**values)


def artifact_and_validation():
    artifact = build_artifact(*publication())
    validation = OdkValidation(True, 0, '', '', '0' * 64, hashlib.sha256(artifact.xml).hexdigest())
    return artifact, validation


class CentralContractJourney(unittest.IsolatedAsyncioTestCase):
    async def test_collector_authority_requires_current_matching_project_token(self):
        for token, expected in [('synthetic-app-token', True), (None, False)]:
            def handler(request):
                return httpx.Response(200, json={'id': 123, 'projectId': 7, 'token': token})
            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                self.assertEqual(await adapter.collector_active(123), expected)
        async with CentralAdapter(config(), transport=httpx.MockTransport(lambda request: httpx.Response(
                200, json={'id': 123, 'projectId': 8, 'token': 'synthetic'}))) as adapter:
            with self.assertRaises(CentralError):
                await adapter.collector_active(123)

    async def test_capture_is_revision_pinned_and_keeps_missing_media(self):
        artifact, _, source = receipt_inputs()
        paths = []

        def handler(request):
            path = request.url.path
            paths.append(path)
            if path.endswith('.xml'):
                return httpx.Response(200, content=source.xml)
            if path.endswith('/attachments'):
                return httpx.Response(200, json=[{'name': 'photo.png', 'exists': True}, {'name': 'report.txt', 'exists': False}])
            if path.endswith('/photo.png'):
                return httpx.Response(200, content=b'photo', headers={'content-type': 'image/png'})
            return httpx.Response(200, json={'instanceId': INSTANCE, 'currentVersion': {'instanceId': INSTANCE}})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            result = await adapter.capture_submission(artifact, INSTANCE)
        self.assertEqual(result.revision_id, INSTANCE)
        self.assertEqual(result.attachments[0].content, b'photo')
        self.assertIsNone(result.attachments[1].content)
        self.assertTrue(all('/versions/' in path for path in paths[1:]))

    async def test_capture_rejects_bad_manifest_and_oversized_bytes(self):
        artifact, _, source = receipt_inputs()
        for invalid in ('unsafe', 'duplicate', 'oversize'):
            def handler(request):
                path = request.url.path
                if path.endswith('.xml'):
                    if invalid == 'oversize':
                        return httpx.Response(200, content=b'x', headers={'content-length': '999999999'})
                    return httpx.Response(200, content=source.xml)
                if path.endswith('/attachments'):
                    listing = [{'name': '../escape', 'exists': True}] if invalid == 'unsafe' else [
                        {'name': 'same', 'exists': True}, {'name': 'same', 'exists': False}]
                    return httpx.Response(200, json=listing)
                return httpx.Response(200, json={'instanceId': INSTANCE, 'currentVersion': {'instanceId': INSTANCE}})
            with self.subTest(invalid=invalid):
                async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                    with self.assertRaises(CentralError):
                        await adapter.capture_submission(artifact, INSTANCE)

    async def test_create_retry_and_readback_are_idempotent(self):
        artifact, validation = artifact_and_validation()
        state = {'xml': None, 'posts': 0}

        def handler(request):
            self.assertEqual(request.headers['authorization'], 'Bearer synthetic-test-token')
            self.assertEqual(request.url.host, 'central.test')
            if request.method == 'POST':
                self.assertEqual(request.url.params['publish'], 'true')
                self.assertEqual(request.headers['content-type'], 'application/xml')
                state['xml'] = request.content
                state['posts'] += 1
                return httpx.Response(200, json={'success': True})
            if state['xml'] is None:
                return httpx.Response(404)
            if request.url.path.endswith('.xml'):
                return httpx.Response(200, content=state['xml'])
            return httpx.Response(200, json={'version': '1', 'publishedAt': '2026-11-11T00:00:00Z'})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            first = await adapter.ensure_published(artifact, validation)
            second = await adapter.ensure_published(artifact, validation)
        self.assertEqual(state['posts'], 1)
        self.assertFalse(first.reused)
        self.assertTrue(second.reused)
        self.assertEqual(first.xml_sha256, second.xml_sha256)
        self.assertEqual(first.project_id, 7)

    async def test_existing_different_form_or_version_never_overwritten(self):
        artifact, validation = artifact_and_validation()
        for metadata, xml in [({'version': '2', 'publishedAt': 'date'}, artifact.xml),
                              ({'version': '1', 'publishedAt': 'date'}, b'other'),
                              ({'version': '1', 'publishedAt': None}, artifact.xml)]:
            calls = []

            def handler(request):
                calls.append(request.method)
                return httpx.Response(200, content=xml) if request.url.path.endswith('.xml') else httpx.Response(200, json=metadata)

            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                with self.assertRaises(PublicationConflict):
                    await adapter.ensure_published(artifact, validation)
            self.assertNotIn('POST', calls)

    async def test_wrong_tenant_or_unbound_validation_makes_no_request(self):
        artifact, validation = artifact_and_validation()

        def forbidden(request):
            self.fail('Unsafe artifact reached HTTP transport.')

        for settings, proof in [(config(tenant_id='00000000-0000-0000-0000-000000000099'), validation),
                                (config(), replace(validation, valid=False)),
                                (config(), replace(validation, xml_sha256='0' * 64))]:
            async with CentralAdapter(settings, transport=httpx.MockTransport(forbidden)) as adapter:
                with self.assertRaises(CentralError):
                    await adapter.ensure_published(artifact, proof)

    async def test_auth_failure_redirect_and_server_errors_do_not_leak_secrets(self):
        artifact, validation = artifact_and_validation()
        for status in (401, 403, 302, 500):
            calls = []

            def handler(request):
                calls.append(request)
                return httpx.Response(status, headers={'location': 'https://evil.test'},
                                      text='synthetic-test-token secret-server-body')

            async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
                with self.assertRaises(CentralError) as error:
                    await adapter.ensure_published(artifact, validation)
            self.assertNotIn('synthetic-test-token', str(error.exception))
            self.assertNotIn('secret-server-body', str(error.exception))
            self.assertEqual(len(calls), 1)

    async def test_lost_post_response_reconciles_without_second_write(self):
        artifact, validation = artifact_and_validation()
        state = {'xml': None, 'posts': 0}

        def handler(request):
            if request.method == 'POST':
                state['xml'] = request.content
                state['posts'] += 1
                raise httpx.ReadTimeout('synthetic-test-token must not leak', request=request)
            if state['xml'] is None:
                return httpx.Response(404)
            if request.url.path.endswith('.xml'):
                return httpx.Response(200, content=state['xml'])
            return httpx.Response(200, json={'version': '1', 'publishedAt': 'date'})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            receipt = await adapter.ensure_published(artifact, validation)
        self.assertEqual(state['posts'], 1)
        self.assertTrue(receipt.reused)

    async def test_create_conflict_reconciles_the_existing_form(self):
        artifact, validation = artifact_and_validation()
        state = {'created': False}

        def handler(request):
            if request.method == 'POST':
                state['created'] = True
                return httpx.Response(409)
            if not state['created']:
                return httpx.Response(404)
            if request.url.path.endswith('.xml'):
                return httpx.Response(200, content=artifact.xml)
            return httpx.Response(200, json={'version': '1', 'publishedAt': 'date'})

        async with CentralAdapter(config(), transport=httpx.MockTransport(handler)) as adapter:
            self.assertTrue((await adapter.ensure_published(artifact, validation)).reused)

    def test_configuration_is_explicit_and_token_not_in_repr(self):
        self.assertNotIn('synthetic-test-token', repr(config()))
        for change in ({'base_url': 'http://central.test'}, {'base_url': 'https://central.test/redirect'},
                       {'base_url': 'https://user:password@central.test'}, {'project_id': True},
                       {'allowed_origins': frozenset()}, {'bearer_token': 'secret\nheader'}):
            with self.subTest(change=change), self.assertRaises(CentralError):
                config(**change)


if __name__ == '__main__':
    unittest.main()
