"""IF-4B.26C App User provisioning/revocation HTTP contracts, setup-QR payload and token redaction.

Controlled Central only; real Central and ODK Collect compatibility is the 26C-L live gate."""
import json
import logging
import unittest
from itertools import count

import httpx

from app.modules.field_collection.central import (CentralAdapter, CentralError, ProvisioningRefused,
                                                  ProvisioningUncertain)
from app.modules.field_collection.setup_qr import collect_settings, decode_settings, encode_settings, render
from tests.unit.test_field_collection_central import config

TAG = 'opsyn-' + 'a' * 32
TOKEN = 'Tk!$abcDEF0123456789-secret._~token'


class FakeCentral:
    """Project 7 App Users with live tokens; create/revoke failure modes are explicit."""

    def __init__(self, *, users=None, mode='normal'):
        self.users = dict(users or {})  # id -> {'displayName','token'}
        self.mode, self.writes = mode, []
        self.ids = count(500)

    def listing(self):
        return [{'id': i, 'projectId': 7, 'displayName': u['displayName'], 'token': u['token'], 'deletedAt': None,
                 'type': 'field_key'} for i, u in sorted(self.users.items())]

    def __call__(self, request):
        path, method = request.url.path, request.method
        if method == 'GET' and path == '/v1/projects/7/app-users':
            if self.mode == 'readback-fails' and self.writes:
                return httpx.Response(503)
            return httpx.Response(200, json=self.listing())
        if method == 'GET' and path.startswith('/v1/projects/7/app-users/'):
            actor = int(path.rsplit('/', 1)[1])
            if actor not in self.users:
                return httpx.Response(404)
            if self.mode == 'readback-fails' and self.writes:
                return httpx.Response(503)
            return httpx.Response(200, json=next(r for r in self.listing() if r['id'] == actor))
        if method == 'POST' and path == '/v1/projects/7/app-users':
            self.writes.append(('POST', json.loads(request.content)['displayName']))
            if len(json.loads(request.content)['displayName']) > 64:  # real Central: 400.13, maxLength 64 (26C-L)
                return httpx.Response(400, json={'code': 400.13, 'details': {'maxLength': '64'}})
            if self.mode == 'lost-before':
                raise httpx.ConnectError('request never arrived')
            if self.mode == 'refused':
                return httpx.Response(403, content=b'source secret body')
            actor = next(self.ids)
            self.users[actor] = {'displayName': json.loads(request.content)['displayName'], 'token': f'new-token-{actor}'}
            if self.mode == 'lost-after':
                raise httpx.ReadTimeout('response lost after the write')
            return httpx.Response(200, json={'id': actor, 'token': self.users[actor]['token']})
        if method == 'DELETE' and path.startswith('/v1/sessions/'):
            token = httpx.URL(str(request.url)).path.removeprefix('/v1/sessions/')
            self.writes.append(('DELETE', 'session'))
            if self.mode == 'lost-before':
                raise httpx.ConnectError('request never arrived')
            if self.mode == 'refused':
                return httpx.Response(403)
            for user in self.users.values():
                if httpx.URL('/x/' + user['token']).path.removeprefix('/x/') == token or user['token'] == token:
                    user['token'] = None
            if self.mode == 'lost-after':
                raise httpx.ReadTimeout('response lost after the write')
            return httpx.Response(200, json={'success': True})
        return httpx.Response(404)


async def call(fake, method, *args):
    async with CentralAdapter(config(), transport=httpx.MockTransport(fake)) as adapter:
        return await getattr(adapter, method)(*args)


class ProvisioningContract(unittest.IsolatedAsyncioTestCase):
    async def test_create_is_confirmed_by_tag_readback_and_repeats_find_the_same_app_user(self):
        fake = FakeCentral()
        actor, created = await call(fake, 'create_app_user', 'field.tech', TAG)
        self.assertTrue(created)
        self.assertEqual(fake.users[actor]['displayName'], f'field.tech [{TAG}]')
        self.assertEqual(await call(fake, 'create_app_user', 'field.tech', TAG), (actor, False))
        self.assertEqual(len(fake.writes), 1, 'no duplicate App User')

    async def test_long_usernames_are_shortened_to_centrals_64_character_display_name(self):
        fake = FakeCentral()
        label = 'workspace.collector.7c97411a1160491f.b84ab9'  # the 26C-L live username that Central refused
        actor, created = await call(fake, 'create_app_user', label, TAG)
        name = fake.users[actor]['displayName']
        self.assertTrue(created)
        self.assertLessEqual(len(name), 64)
        self.assertTrue(name.endswith(f' [{TAG}]') and name.startswith('workspace.collector'))
        self.assertEqual(await call(fake, 'create_app_user', label, TAG), (actor, False), 'readback still finds it by tag')

    async def test_lost_create_response_is_confirmed_without_a_second_create(self):
        fake = FakeCentral(mode='lost-after')
        actor, created = await call(fake, 'create_app_user', 'field.tech', TAG)
        self.assertTrue(created and actor in fake.users)
        self.assertEqual(len(fake.writes), 1)

    async def test_lost_create_request_is_uncertain_and_a_reapply_reads_before_writing(self):
        fake = FakeCentral(mode='lost-before')
        with self.assertRaises(ProvisioningUncertain):
            await call(fake, 'create_app_user', 'field.tech', TAG)
        fake.mode = 'normal'
        actor, created = await call(fake, 'create_app_user', 'field.tech', TAG)
        self.assertTrue(created)
        self.assertEqual(len(fake.writes), 2)
        self.assertEqual([u['displayName'] for u in fake.users.values()], [f'field.tech [{TAG}]'])

    async def test_refused_create_reports_status_without_body_and_creates_nothing(self):
        fake = FakeCentral(mode='refused')
        with self.assertRaises(ProvisioningRefused) as error:
            await call(fake, 'create_app_user', 'field.tech', TAG)
        self.assertIn('HTTP 403', str(error.exception))
        self.assertNotIn('secret', str(error.exception))
        self.assertEqual(fake.users, {})

    async def test_two_app_users_with_one_tag_are_refused_not_guessed(self):
        fake = FakeCentral(users={1: {'displayName': f'a [{TAG}]', 'token': 'x1'},
                                  2: {'displayName': f'b [{TAG}]', 'token': 'x2'}})
        with self.assertRaises(CentralError):
            await call(fake, 'create_app_user', 'field.tech', TAG)
        self.assertEqual(fake.writes, [])

    async def test_invalid_tag_or_label_never_reaches_central(self):
        fake = FakeCentral()
        for label, tag in (('ok', 'opsyn-short'), ('bad\nlabel', TAG), ('', TAG), ('x' * 181, TAG)):
            with self.assertRaises(CentralError):
                await call(fake, 'create_app_user', label, tag)
        self.assertEqual(fake.writes, [])

    async def test_token_is_read_live_and_absent_once_revoked(self):
        fake = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}})
        self.assertEqual(await call(fake, 'app_user_token', 9), TOKEN)
        self.assertIsNone(await call(fake, 'app_user_token', 10))
        self.assertTrue(await call(fake, 'revoke_app_user', 9))
        self.assertIsNone(await call(fake, 'app_user_token', 9))
        self.assertFalse(await call(fake, 'revoke_app_user', 9), 'already revoked: no second write')
        self.assertEqual(fake.writes, [('DELETE', 'session')])

    async def test_lost_revoke_response_is_confirmed_and_lost_request_is_uncertain(self):
        lost_after = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}}, mode='lost-after')
        self.assertTrue(await call(lost_after, 'revoke_app_user', 9))
        lost_before = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}}, mode='lost-before')
        with self.assertRaises(ProvisioningUncertain):
            await call(lost_before, 'revoke_app_user', 9)
        self.assertEqual(lost_before.users[9]['token'], TOKEN)

    async def test_refused_revoke_keeps_the_credential_and_says_so(self):
        fake = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}}, mode='refused')
        with self.assertRaises(ProvisioningRefused):
            await call(fake, 'revoke_app_user', 9)
        self.assertEqual(fake.users[9]['token'], TOKEN)

    async def test_unconfirmable_revoke_is_uncertain(self):
        fake = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}}, mode='readback-fails')
        with self.assertRaises(ProvisioningUncertain):
            await call(fake, 'revoke_app_user', 9)


class TokenNeverLogged(unittest.IsolatedAsyncioTestCase):
    async def test_revoke_and_token_reads_leave_no_token_in_any_log_record(self):
        records = []

        class Keep(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())
        handler, root = Keep(level=logging.DEBUG), logging.getLogger()
        levels = {name: logging.getLogger(name).level for name in ('', 'httpx', 'httpcore')}
        root.addHandler(handler)
        for name in levels:
            logging.getLogger(name).setLevel(logging.DEBUG)
        try:
            fake = FakeCentral(users={9: {'displayName': 'c', 'token': TOKEN}})
            await call(fake, 'app_user_token', 9)
            await call(fake, 'revoke_app_user', 9)
            await call(fake, 'create_app_user', 'field.tech', TAG)
        finally:
            root.removeHandler(handler)
            for name, level in levels.items():
                logging.getLogger(name).setLevel(level)
        self.assertTrue(any('/v1/sessions/[REDACTED]' in message for message in records), records)
        joined = '\n'.join(records)
        for secret in (TOKEN, 'abcDEF0123456789', 'new-token-'):
            self.assertNotIn(secret, joined)


class SetupPayload(unittest.TestCase):
    def test_payload_is_collect_settings_zlib_base64_with_only_the_documented_keys(self):
        settings = collect_settings('https://central.example', 7, TOKEN, 'Opsyn  pilot\nA')
        data = encode_settings(settings)
        self.assertEqual(decode_settings(data), settings)
        self.assertEqual(set(settings), {'general', 'admin', 'project'})
        self.assertEqual(settings['admin'], {})
        self.assertEqual(settings['project'], {'name': 'Opsyn pilot A'})
        self.assertEqual(settings['general'], {'server_url': 'https://central.example/v1/key/'
                                               'Tk%21%24abcDEF0123456789-secret._~token/projects/7'})

    def test_invalid_origin_project_or_missing_token_are_refused(self):
        for args in (('http://central.example', 7, TOKEN), ('https://central.example/x', 7, TOKEN),
                     ('https://central.example', 0, TOKEN), ('https://central.example', 7, '')):
            with self.assertRaises(ValueError):
                collect_settings(*args, 'p')

    def test_svg_and_png_render_and_encode_the_payload(self):
        try:
            import segno  # noqa: F401
        except ImportError:
            self.skipTest('segno is not installed in this environment')
        data = encode_settings(collect_settings('https://central.example', 7, TOKEN, 'p'))
        svg, png = render(data, 'svg'), render(data, 'png')
        self.assertTrue(svg.startswith(b'<svg') and b'<script' not in svg)
        self.assertTrue(png.startswith(b'\x89PNG'))
        self.assertNotIn(TOKEN.encode(), svg + png, 'the token is only inside the QR modules, never as text')
        with self.assertRaises(ValueError):
            render(data, 'html')
