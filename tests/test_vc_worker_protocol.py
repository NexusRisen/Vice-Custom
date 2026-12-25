# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Tests for the Vice Custom-exclusive worker protocol and GarlicSaves backup failover."""
import hashlib
import hmac
import http.server
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import backends
import garlic
import relayworker

TOKEN = 'c' * 64
KEY = b'V' * 40


class ExclusiveRelayHandler(http.server.BaseHTTPRequestHandler):
    seen_headers = {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        ExclusiveRelayHandler.seen_headers = {k.lower(): v for k, v in self.headers.items()}
        if self.headers.get('X-VC-Client') != 'vice-custom' or self.headers.get('X-VC-Protocol') != 'vice-worker-v1':
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b'vice_custom_required')
            return
        when = self.headers.get('X-SG-Time', '')
        auth = self.headers.get('X-SG-Auth', '')
        expected = hmac.new(bytes.fromhex(TOKEN), body + when.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(auth, expected):
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('X-VC-Backend', 'vice-worker')
        self.send_header('Content-Length', str(len(KEY)))
        self.end_headers()
        self.wfile.write(KEY)


class ViceCustomWorkerProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), ExclusiveRelayHandler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/relay/keys' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_relay_worker_sends_exclusive_vc_headers(self):
        rw = relayworker.RelayWorker(url=self.url, token=TOKEN, version='1.8.0')
        got = rw.derive('00' * 16, '11' * 16)
        self.assertEqual(got, KEY)
        self.assertEqual(ExclusiveRelayHandler.seen_headers.get('x-vc-client'), 'vice-custom')
        self.assertEqual(ExclusiveRelayHandler.seen_headers.get('x-vc-protocol'), 'vice-worker-v1')

    def test_vicecustom_primary_with_garlic_backup_chain(self):
        with patch.dict(os.environ, {'VC_RELAY_TOKEN': TOKEN}):
            g = garlic.Garlic('https://garlicsaves.com', 'gsp_backup_key_1234567890', '')
            rt = backends.build_runtime({}, g)
            ids = [c['id'] for c in rt['chain']]
            self.assertEqual(ids[0], 'vicecustom')
            self.assertEqual(ids[1], 'garlic')
            self.assertTrue(rt['crypto_ready'])
            self.assertTrue(rt['keys_ready'])
            self.assertTrue(rt['prefer_local'])

    def test_legacy_garlic_primary_auto_migrates_to_vicecustom(self):
        with patch.dict(os.environ, {'VC_RELAY_TOKEN': TOKEN}):
            g = garlic.Garlic('https://garlicsaves.com', 'gsp_backup_key_1234567890', '')
            legacy_cfg = {'backends': {'primary': 'garlic'}}
            rt = backends.build_runtime(legacy_cfg, g)
            self.assertEqual(rt['cfg']['primary'], 'vicecustom')
            self.assertEqual(rt['chain'][0]['id'], 'vicecustom')
            # Once user explicitly saves vicecustom settings with primary='garlic', respect it
            explicit_cfg = {'backends': {'primary': 'garlic', 'vicecustom': {'enabled': True}}}
            rt2 = backends.build_runtime(explicit_cfg, g)
            self.assertEqual(rt2['cfg']['primary'], 'garlic')


if __name__ == '__main__':
    unittest.main()
