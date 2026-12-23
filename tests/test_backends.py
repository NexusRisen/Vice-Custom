# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Unit & integration tests for multi-backend PS5 save-crypto & transfer-key failover (engine/backends.py + app.py)."""
import email.message
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import backends
import garlic
import localworker


def http_call(app, method, path, body=None):
    raw = json.dumps(body).encode('utf-8') if body is not None else b''
    h = app.H.__new__(app.H)
    h.client_address = ('127.0.0.1', 50000)
    h.path = path
    h.command = method
    h.request_version = 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if body is not None:
        h.headers['Content-Type'] = 'application/json'
        h.headers['Content-Length'] = str(len(raw))
    h.rfile = io.BytesIO(raw)
    h.wfile = io.BytesIO()
    if method == 'GET':
        h.do_GET()
    else:
        h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class StubBackend:
    """Controllable decrypt/encrypt/resign/derive backend for ChainCrypto & ChainKeyDeriver tests."""

    def __init__(self, name, fail=None, payload=b'JSAV_OK', key_bytes=b'\x42' * 40):
        self.SERVICE = name
        self.fail = fail
        self.payload = payload
        self.key_bytes = key_bytes
        self.calls = []

    def reachable(self):
        return self.fail is None

    def _maybe_fail(self):
        if self.fail is not None:
            raise self.fail

    def decrypt(self, img_path, out_dir, **kw):
        self.calls.append(('decrypt', img_path))
        self._maybe_fail()
        top = Path(out_dir) / 'sdimg_SAVEDATASARC0001'
        top.mkdir(parents=True, exist_ok=True)
        (top / 'SARC0001').write_bytes(self.payload)
        return str(top)

    def encrypt(self, src_dir, acct, out_path, **kw):
        self.calls.append(('encrypt', acct))
        self._maybe_fail()
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.payload)
        return str(p)

    def resign(self, img_path, acct, out_path, **kw):
        self.calls.append(('resign', acct))
        self._maybe_fail()
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.payload)
        return str(p)

    def derive(self, c_hex, s_hex, **kw):
        self.calls.append(('derive', c_hex))
        self._maybe_fail()
        return self.key_bytes


class ConfigAndValidationTests(unittest.TestCase):
    def test_valid_server_url_rules(self):
        self.assertEqual(backends.valid_server_url(''), '')
        self.assertEqual(backends.valid_server_url('https://backup.example.com/'), 'https://backup.example.com')
        self.assertEqual(backends.valid_server_url('http://192.168.1.40:8080/'), 'http://192.168.1.40:8080')
        self.assertEqual(backends.valid_server_url('http://localhost:9000'), 'http://localhost:9000')
        self.assertEqual(backends.valid_server_url('http://ps5worker.local:8080'), 'http://ps5worker.local:8080')
        for bad in [
            'http://public.example.com',
            'ftp://backup.example.com',
            'https://user:pass@backup.example.com',
            'https://backup.example.com?x=1',
            'https://backup.example.com#frag',
            'not-a-url',
        ]:
            with self.assertRaises(ValueError, msg=bad):
                backends.valid_server_url(bad)

    def test_legacy_worker_config_is_migrated(self):
        cfg = {'worker': {'host': '192.168.1.77', 'keyPort': 9122, 'jobPort': 9123}}
        got = backends.read_config(cfg)
        self.assertTrue(got['local']['enabled'])
        self.assertEqual(got['local']['host'], '192.168.1.77')
        self.assertEqual(got['local']['keyPort'], 9122)
        self.assertEqual(got['local']['jobPort'], 9123)

    def test_merge_settings_preserves_and_clears_secondary_key(self):
        cur = backends.read_config({})
        m1 = backends.merge_settings(cur, {
            'secondary': {
                'enabled': True,
                'url': 'https://backup.example.com',
                'label': 'My Backup',
                'apiKey': 'gsp_secret_test_key_1234567890',
            }
        })
        self.assertEqual(m1['secondary']['apiKey'], 'gsp_secret_test_key_1234567890')
        # Omitting apiKey preserves the existing secret
        m2 = backends.merge_settings(m1, {'primary': 'secondary', 'secondary': {'label': 'Renamed'}})
        self.assertEqual(m2['primary'], 'secondary')
        self.assertEqual(m2['secondary']['apiKey'], 'gsp_secret_test_key_1234567890')
        self.assertEqual(m2['secondary']['label'], 'Renamed')
        # Passing apiKey='' explicitly clears it
        m3 = backends.merge_settings(m2, {'secondary': {'apiKey': ''}})
        self.assertEqual(m3['secondary']['apiKey'], '')

    def test_merge_settings_rejects_disabled_primary(self):
        cur = backends.read_config({})
        with self.assertRaises(ValueError):
            backends.merge_settings(cur, {'primary': 'local'})
        with self.assertRaises(ValueError):
            backends.merge_settings(cur, {'primary': 'secondary'})

    def test_mask_key_never_exposes_full_secret(self):
        secret = 'gsp_AbCdEfGhIjKlMnOpQrStUvWxYz'
        hint = backends.mask_key(secret)
        self.assertEqual(hint, 'gsp_…WxYz')
        self.assertNotIn('AbCdEfGh', hint)


class SecondaryProviderTests(unittest.TestCase):
    def test_keyless_secondary_omits_worker_key_header_without_not_signed_in(self):
        sec = backends.SecondaryProvider('http://192.168.1.55:8080', key=None, proxy='')
        captured = {}

        def fake_curl(self_obj, args, timeout=60, key=True, data=None, stall=None):
            captured['key'] = key
            return (200, {}, b'{}')

        with patch.object(garlic.Garlic, '_curl', fake_curl):
            sec._curl(['http://192.168.1.55:8080/api/v1/health'], key=True)
        self.assertFalse(captured['key'])

    def test_keyed_secondary_keeps_worker_key_header(self):
        sec = backends.SecondaryProvider('https://backup.example.com', key='gsp_valid_key_1234567890', proxy='')
        captured = {}

        def fake_curl(self_obj, args, timeout=60, key=True, data=None, stall=None):
            captured['key'] = key
            return (200, {}, b'{}')

        with patch.object(garlic.Garlic, '_curl', fake_curl):
            sec._curl(['https://backup.example.com/api/v1/health'], key=True)
        self.assertTrue(captured['key'])


class ChainCryptoAndKeyDeriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.g = garlic.Garlic('https://garlicsaves.com', 'gsp_user_key_1234567890', '')
        self.g.stop = threading.Event()

    def tearDown(self):
        self.tmp.cleanup()

    def test_three_tier_failover_garlic_to_local_to_secondary(self):
        b1 = StubBackend('GarlicSaves', fail=garlic.Unavailable(503))
        b2 = StubBackend('Local PS5', fail=localworker.LocalWorkerError('PS5 off'))
        b3 = StubBackend('Secondary Backup', payload=b'JSAV_FROM_SECONDARY')
        events = []
        chain = backends.ChainCrypto(
            [('garlic', 'GarlicSaves', b1), ('local', 'Local PS5', b2), ('secondary', 'Secondary Backup', b3)],
            primary_garlic=self.g,
            notify=lambda op, ph, err, lbl: events.append((op, ph, lbl)),
        )
        out = self.dir / 'dec'
        top = chain.decrypt(str(self.dir / 'sdimg'), str(out))
        self.assertEqual((Path(top) / 'SARC0001').read_bytes(), b'JSAV_FROM_SECONDARY')
        self.assertEqual(chain.failovers['decrypt'], 2)
        self.assertEqual(chain.last_used, ('secondary', 'Secondary Backup'))
        self.assertEqual(events, [
            ('decrypt', 'start', 'Local PS5'),
            ('decrypt', 'failed', 'Local PS5'),
            ('decrypt', 'start', 'Secondary Backup'),
            ('decrypt', 'done', 'Secondary Backup'),
        ])
        # Verify isolated temp dirs were cleaned up
        leftovers = [p.name for p in out.iterdir() if p.name.startswith('.sg-')]
        self.assertEqual(leftovers, [])

    def test_damaged_copy_check_triggers_failover(self):
        b1 = StubBackend('GarlicSaves', payload=b'CORRUPT')
        b2 = StubBackend('Secondary Backup', payload=b'JSAV_GOOD')
        chain = backends.ChainCrypto(
            [('garlic', 'GarlicSaves', b1), ('secondary', 'Secondary Backup', b2)],
            primary_garlic=self.g,
        )

        def check_good(path):
            if not (Path(path) / 'SARC0001').read_bytes().startswith(b'JSAV'):
                raise ValueError('bad save')

        top = chain.decrypt(str(self.dir / 'sdimg'), str(self.dir / 'dec_chk'), check=check_good)
        self.assertEqual((Path(top) / 'SARC0001').read_bytes(), b'JSAV_GOOD')
        self.assertEqual(chain.failovers['decrypt'], 1)

    def test_non_retryable_job_failed_and_cancelled_do_not_failover(self):
        b1 = StubBackend('GarlicSaves', fail=garlic.JobFailed('corrupt save header'))
        b2 = StubBackend('Secondary Backup')
        chain = backends.ChainCrypto(
            [('garlic', 'GarlicSaves', b1), ('secondary', 'Secondary Backup', b2)],
            primary_garlic=self.g,
        )
        with self.assertRaises(garlic.JobFailed):
            chain.encrypt(str(self.dir), '0000000000000001', str(self.dir / 'out.bin'))
        self.assertEqual(len(b2.calls), 0)

        # Worker-specific populated CoW failure DOES fail over
        b1.fail = garlic.JobFailed('Cannot finalize the populated CoW image')
        out_path = chain.encrypt(str(self.dir), '0000000000000001', str(self.dir / 'out_cow.bin'))
        self.assertEqual(Path(out_path).read_bytes(), b'JSAV_OK')
        self.assertEqual(len(b2.calls), 1)

        # Cancelled never fails over
        b1.fail = garlic.Cancelled()
        with self.assertRaises(garlic.Cancelled):
            chain.resign(str(self.dir / 'in.bin'), '0000000000000001', str(self.dir / 'out_res.bin'))
        self.assertEqual(len(b2.calls), 1)

    def test_key_deriver_chain_falls_back_in_order(self):
        k1 = StubBackend('Local PS5', fail=localworker.LocalWorkerError('timeout'))
        k2 = StubBackend('Secondary Backup', key_bytes=b'\x99' * 40)
        kd = backends.ChainKeyDeriver([('local', 'Local PS5', k1), ('secondary', 'Secondary Backup', k2)])
        got = kd.derive('00' * 16, '11' * 16)
        self.assertEqual(got, b'\x99' * 40)
        self.assertEqual(kd.SERVICE, 'Secondary Backup')

    def test_build_runtime_local_ps5_with_codec_keys_needs_no_garlic_signin(self):
        unsigned_g = garlic.Garlic('https://garlicsaves.com', None, '')
        unsigned_g.stop = threading.Event()
        cfg = {
            'backends': {
                'primary': 'local',
                'local': {'enabled': True, 'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 9023},
                'secondary': {'enabled': False, 'url': '', 'apiKey': '', 'label': 'Secondary Backup'},
            }
        }
        rt = backends.build_runtime(cfg, unsigned_g, codec_keys={'dummy': b'1'})
        self.assertTrue(rt['crypto_ready'])
        self.assertTrue(rt['keys_ready'])
        self.assertTrue(rt['prefer_local'])
        self.assertEqual(rt['chain'][0]['id'], 'local')
        self.assertTrue(rt['chain'][0]['crypto'])


class AppBackendEndpointsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as app_mod
        cls.app = app_mod

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_key = self.app.G.key
        self.old_refused = self.app.G.refused_key
        self.patches = [
            patch.object(self.app, 'DATA', self.data),
            patch.dict(self.app.CFG, {}, clear=True),
            patch.dict(self.app.SIGNIN, {'status': 'idle', 'error': None, 'code': None, 'link': None, 'http': None}),
            patch.object(self.app, 'DEV_KEY', ''),
        ]
        for p in self.patches:
            p.start()
        self.app.G.key = None
        self.app.G.refused_key = None
        self.app.rebuild_backends()

    def tearDown(self):
        self.app.G.key = self.old_key
        self.app.G.refused_key = self.old_refused
        for p in reversed(self.patches):
            p.stop()
        self.app.rebuild_backends()
        self.tmp.cleanup()

    def test_donor_api_key_save_mask_and_signout(self):
        app = self.app
        self.assertFalse(app.has_crypto_backend())
        secret = 'gsp_LbAJTu7DRNZAvgxNWJrIxlmfX6f2X96r9LjXvIzpV8U'
        code, st = http_call(app, 'POST', '/api/backend/garlic-key', {'key': secret})
        self.assertEqual(code, 200)
        self.assertTrue(st['garlic']['signedIn'])
        self.assertEqual(st['garlic']['authKind'], 'apikey')
        self.assertEqual(st['garlic']['keyHint'], 'gsp_…pV8U')
        # Raw secret must NEVER appear anywhere in public state JSON
        self.assertNotIn(secret, json.dumps(st))
        self.assertTrue(app.has_crypto_backend())
        # Verify stored in config.json under app.SIGNED_IN
        saved = json.loads((self.data / 'config.json').read_text('utf-8'))
        self.assertEqual(saved[app.SIGNED_IN]['workerKey'], secret)
        self.assertEqual(saved[app.SIGNED_IN]['authKind'], 'apikey')

        # Sign out clears it cleanly
        code, g = http_call(app, 'POST', '/api/signout', {})
        self.assertEqual(code, 200)
        self.assertFalse(g['signedIn'])
        self.assertFalse(app.has_crypto_backend())

    def test_backend_settings_hot_reload_and_needs_signin_gate(self):
        app = self.app
        # Without GarlicSaves key or alt backend, /api/pair (with a console selected) returns 409 not_signed_in
        with patch.dict(app.STATE, {'console': {'host': '192.168.1.10', 'name': 'PS5'}}):
            code, body = http_call(app, 'POST', '/api/pair', {})
        self.assertEqual((code, body.get('error')), (409, 'not_signed_in'))

        # Configure Secondary Backup Provider + Local Exploited PS5
        sec_key = 'gsp_secondary_backup_secret_987654321'
        code, st = http_call(app, 'POST', '/api/backend/settings', {
            'primary': 'secondary',
            'local': {'enabled': True, 'host': '192.168.1.99', 'keyPort': 9022, 'jobPort': 9023},
            'secondary': {
                'enabled': True,
                'label': 'Home Resign Box',
                'url': 'https://resign.example.com',
                'apiKey': sec_key,
            },
        })
        self.assertEqual(code, 200, st)
        be = st['backends']
        self.assertEqual(be['primary'], 'secondary')
        self.assertTrue(be['cryptoReady'])
        self.assertTrue(be['keysReady'])
        self.assertTrue(be['secondary']['hasKey'])
        self.assertEqual(be['secondary']['keyHint'], 'gsp_…4321')
        self.assertNotIn(sec_key, json.dumps(st))
        self.assertTrue(app.has_crypto_backend())
        self.assertTrue(app.enc_crypto_ready())
        self.assertEqual([c['id'] for c in be['chain']], ['secondary', 'garlic', 'local'])
        self.assertIsInstance(app.W, backends.ChainCrypto)
        self.assertIsInstance(app.LOCAL_WORKER, backends.ChainKeyDeriver)

        # GET /api/backend/settings returns sanitized state with zero secrets
        code, got = http_call(app, 'GET', '/api/backend/settings')
        self.assertEqual(code, 200)
        self.assertNotIn(sec_key, json.dumps(got))
        self.assertEqual(got['primary'], 'secondary')

    def test_backend_test_endpoints(self):
        app = self.app
        with patch.object(localworker, 'check', return_value={'ok': True, 'keys': True, 'jobs': True, 'error': None}):
            code, res = http_call(app, 'POST', '/api/backend/test', {
                'kind': 'local', 'host': '192.168.1.50', 'keyPort': 9022, 'jobPort': 9023,
            })
        self.assertEqual(code, 200)
        self.assertTrue(res['ok'])
        self.assertTrue(res['keysOk'])
        self.assertTrue(res['jobsOk'])

        with patch.object(backends, 'test_http_provider', return_value={'ok': True, 'status': 200, 'detail': 'Reachable', 'latencyMs': 42}):
            code, res = http_call(app, 'POST', '/api/backend/test', {
                'kind': 'secondary', 'url': 'https://backup.example.com',
            })
        self.assertEqual(code, 200)
        self.assertTrue(res['ok'])
        self.assertEqual(res['status'], 200)

    def test_free_oauth_and_optional_priority_key_switch_without_overwriting(self):
        app = self.app
        free_secret = 'gsw_free_oauth_token_1234567890abcdef'
        prio_secret = 'gsp_priority_donor_key_9876543210zyxw'

        # 1. Free GarlicSaves OAuth sign-in is active by default
        app.keep_signin({'worker_key': free_secret, 'installation_id': 'inst-free-1', 'username': 'VicePlayer'})
        g0 = app.garlic_state()
        self.assertTrue(g0['signedIn'])
        self.assertEqual(g0['authKind'], 'oauth')
        self.assertTrue(g0['hasFree'])
        self.assertEqual(g0['freeUsername'], 'VicePlayer')
        self.assertFalse(g0['hasPriority'])
        self.assertEqual(app.G.key, free_secret)

        # 2. Saving an optional Priority Donor API key activates Priority while preserving Free
        code, st = http_call(app, 'POST', '/api/backend/garlic-key', {'key': prio_secret})
        self.assertEqual(code, 200)
        g1 = st['garlic']
        self.assertEqual(g1['authKind'], 'apikey')
        self.assertTrue(g1['hasFree'])
        self.assertEqual(g1['freeUsername'], 'VicePlayer')
        self.assertTrue(g1['hasPriority'])
        self.assertEqual(g1['priorityKeyHint'], 'gsp_…zyxw')
        self.assertEqual(app.G.key, prio_secret)
        self.assertNotIn(free_secret, json.dumps(st))
        self.assertNotIn(prio_secret, json.dumps(st))

        # 3. 1-click switch back to Free keeps Priority saved too
        code, st2 = http_call(app, 'POST', '/api/backend/garlic-mode', {'mode': 'oauth'})
        self.assertEqual(code, 200)
        self.assertEqual(st2['garlic']['authKind'], 'oauth')
        self.assertEqual(st2['garlic']['username'], 'VicePlayer')
        self.assertTrue(st2['garlic']['hasPriority'])
        self.assertEqual(app.G.key, free_secret)

        # 4. 1-click switch back to Priority works anytime
        code, st3 = http_call(app, 'POST', '/api/backend/garlic-mode', {'mode': 'apikey'})
        self.assertEqual(code, 200)
        self.assertEqual(st3['garlic']['authKind'], 'apikey')
        self.assertEqual(app.G.key, prio_secret)

        # 5. Removing only the Priority key automatically restores the saved Free OAuth account
        code, st4 = http_call(app, 'POST', '/api/backend/garlic-key', {'key': ''})
        self.assertEqual(code, 200)
        self.assertTrue(st4['garlic']['signedIn'])
        self.assertEqual(st4['garlic']['authKind'], 'oauth')
        self.assertTrue(st4['garlic']['hasFree'])
        self.assertFalse(st4['garlic']['hasPriority'])
        self.assertEqual(app.G.key, free_secret)

        # 6. Full sign-out clears both active and saved credentials
        code, g5 = http_call(app, 'POST', '/api/signout', {})
        self.assertEqual(code, 200)
        self.assertFalse(g5['signedIn'])
        self.assertFalse(g5['hasFree'])
        self.assertFalse(g5['hasPriority'])

    def test_free_queue_closed_403_preserves_signin_and_triggers_failover(self):
        g = garlic.Garlic('https://garlicsaves.com', 'gsw_free_oauth_token_1234567890abcdef', '')
        body = json.dumps({'error': 'free_queue_closed', 'message': 'Free queue is closed right now', 'reopen_in': 120}).encode()
        with self.assertRaises(garlic.FreeQueueClosed) as ctx:
            g._refusal(403, {'content-type': 'application/json'}, body)
        self.assertEqual(ctx.exception.reason, 'free_queue_closed')
        self.assertEqual(ctx.exception.retry_after, 120)
        # Must NOT mark the user's Free OAuth key as revoked/disabled
        self.assertFalse(g.refused())

        # ChainCrypto fails over cleanly to backup backend on FreeQueueClosed
        b1 = StubBackend('GarlicSaves', fail=garlic.FreeQueueClosed(403))
        b2 = StubBackend('Secondary Backup', payload=b'JSAV_FALLBACK_OK')
        chain = backends.ChainCrypto([('garlic', 'GarlicSaves', b1), ('secondary', 'Secondary Backup', b2)], primary_garlic=g)
        top = chain.decrypt(str(self.data / 'sdimg'), str(self.data / 'dec_fq'))
        self.assertEqual((Path(top) / 'SARC0001').read_bytes(), b'JSAV_FALLBACK_OK')
        self.assertEqual(chain.failovers['decrypt'], 1)

    def test_queue_stats_open_cooldown_and_closed_states(self):
        g = garlic.Garlic('https://garlicsaves.com', None, '')
        samples = [
            ({'workers_online': 46, 'queued': 0, 'free_queued': 0, 'priority_queued': 0,
              'free_queue_closed': True, 'free_queue_cooldown': False, 'free_queue_reopen_in': 0},
             'closed', False, True, False),
            ({'workers_online': 46, 'queued': 0, 'free_queued': 0, 'priority_queued': 1,
              'free_queue_closed': False, 'free_queue_cooldown': True, 'free_queue_reopen_in': 180},
             'cooldown', False, True, False),
            ({'workers_online': 46, 'queued': 2, 'free_queued': 2, 'priority_queued': 0,
              'free_queue_closed': False, 'free_queue_cooldown': False, 'free_queue_reopen_in': 0},
             'ready', True, True, True),
        ]
        for raw, exp_level, exp_free_open, exp_prio_open, exp_can_key in samples:
            g._qstats['data'] = None
            with patch.object(g, '_curl', return_value=(200, {}, json.dumps(raw).encode())):
                st = g.queue_stats(force=True)
            self.assertTrue(st['ok'])
            self.assertEqual(st['level'], exp_level)
            self.assertEqual(st['freeOpen'], exp_free_open)
            self.assertEqual(st['priorityOpen'], exp_prio_open)
            self.assertEqual(st['canKeyInTime'], exp_can_key)

    def test_html_401_does_not_mark_priority_key_refused_and_chunked_falls_back(self):
        key = 'gsp_PriorityDonorKeyValid1234567890abcdef'
        g = garlic.Garlic('https://garlicsaves.com', key, '')
        html_401 = b'<!doctype html>\n<html lang=en><title>401 Unauthorized</title></html>'
        # HTML 401 from a web-only endpoint must NOT mark the Priority key as refused
        g._refusal(401, {'content-type': 'text/html; charset=utf-8'}, html_401)
        self.assertFalse(g.refused())

        # JSON 401 from the API still marks the key refused and raises KeyDisabled
        with self.assertRaises(garlic.KeyDisabled):
            g._refusal(401, {'content-type': 'application/json'}, b'{"error":"Invalid API key"}')
        self.assertTrue(g.refused())
        g.refused_key = None

        # Large file (> CHUNK_SIZE): /api/upload/init returns HTML 401 -> falls back cleanly to multipart /api/v1/jobs
        big = self.data / 'big_save.bin'
        big.write_bytes(b'X' * 128)
        calls = []

        def fake_curl(args, **kw):
            calls.append(args)
            url = next((a for a in args if isinstance(a, str) and a.startswith('http')), '')
            if url.endswith('/api/upload/init'):
                return 401, {'content-type': 'text/html; charset=utf-8'}, html_401
            if url.endswith('/api/v1/jobs'):
                return 200, {'content-type': 'application/json'}, b'{"job_id":"job_ok_123"}'
            raise AssertionError(f'Unexpected URL: {url}')

        with patch.object(g, 'CHUNK_SIZE', 64), patch.object(g, '_curl', side_effect=fake_curl):
            jid = g._submit({'operation': 'decrypt', 'platform': 'ps5'}, str(big), 'big_save.bin')
        self.assertEqual(jid, 'job_ok_123')
        self.assertFalse(g.refused())
        self.assertEqual(len(calls), 2)
        self.assertTrue(any(a.startswith('files=@') for a in calls[1]))

    def test_retry_priority_mode_clears_refused_without_losing_priority(self):
        app = self.app
        secret = 'gsp_PriorityRetryTestKey1234567890abcdef'
        code, _ = http_call(app, 'POST', '/api/backend/garlic-key', {'key': secret})
        self.assertEqual(code, 200)
        app.G.refused_key = secret
        code, st1 = http_call(app, 'GET', '/api/state')
        self.assertEqual(code, 200)
        self.assertTrue(st1['garlic']['refused'])
        self.assertEqual(st1['garlic']['authKind'], 'apikey')

        # Clicking "Retry Priority Key" calls /api/backend/garlic-mode with mode='apikey'
        code, st2 = http_call(app, 'POST', '/api/backend/garlic-mode', {'mode': 'apikey'})
        self.assertEqual(code, 200)
        self.assertFalse(st2['garlic']['refused'])
        self.assertEqual(st2['garlic']['authKind'], 'apikey')


if __name__ == '__main__':
    unittest.main()
