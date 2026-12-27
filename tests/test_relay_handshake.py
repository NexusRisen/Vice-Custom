import base64
import hashlib
import hmac
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import ed25519
import relayworker

TEST_TOKEN = 'a1' * 32
MASTER_KEY = b'test-server-master-secret-32byte'
TEST_ED_SEED = b'\x33' * 32
TEST_ED_PUB_HEX = ed25519.public_key(TEST_ED_SEED).hex()


def _b64u_enc(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _b64u_dec(s: str) -> bytes:
    pad = len(s) % 4
    if pad:
        s += '=' * (4 - pad)
    return base64.urlsafe_b64decode(s)


class _MockGuardState:
    def __init__(self, legacy_only=False, with_ed25519=True, tamper_ed=False):
        self.legacy_only = legacy_only
        self.with_ed25519 = with_ed25519
        self.tamper_ed = tamper_ed
        self.used_challenges = set()
        self.used_nonces = set()
        self.challenges_issued = 0
        self.sessions_issued = 0
        self.keys_calls = 0
        self.crypt_calls = 0
        self.force_expire_next = False
        self.last_headers = {}


def _make_handler(state: _MockGuardState):
    tok_bin = bytes.fromhex(TEST_TOKEN)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            if self.path == '/relay/challenge':
                if state.legacy_only:
                    self.send_response(404)
                    self.end_headers()
                    return
                state.challenges_issued += 1
                ch = os.urandom(16).hex()
                ts = int(time.time())
                sig = hmac.new(MASTER_KEY, f'vc-ch-v1|{ch}|{ts}'.encode(), hashlib.sha256).hexdigest()
                ch_obj = {'alg': 'vc-handshake-v1', 'challenge': ch, 'ts': ts, 'exp': ts + 60, 'sig': sig}
                if state.with_ed25519:
                    ch_obj['alg'] = 'vc-ed25519-v1'
                    esig = ed25519.sign(TEST_ED_SEED, f'vc-ch-v1|{ch}|{ts}'.encode('ascii')).hex()
                    if state.tamper_ed:
                        esig = ('00' if esig[:2] != '00' else 'ff') + esig[2:]
                    ch_obj['ed_sig'] = esig
                body = json.dumps(ch_obj).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            ln = int(self.headers.get('Content-Length') or '0')
            body = self.rfile.read(ln)
            state.last_headers = {k.lower(): v for k, v in self.headers.items()}

            if self.path == '/relay/session':
                req = json.loads(body.decode('utf-8'))
                ch = req['challenge']
                ts = int(req['ts'])
                ch_sig = req['ch_sig']
                expected_ch_sig = hmac.new(MASTER_KEY, f'vc-ch-v1|{ch}|{ts}'.encode(), hashlib.sha256).hexdigest()
                if not hmac.compare_digest(expected_ch_sig, ch_sig) or ch in state.used_challenges:
                    self.send_response(403)
                    self.end_headers()
                    self.wfile.write(b'bad_challenge')
                    return
                state.used_challenges.add(ch)
                msg = f"vc-session-v1\n{ch}\n{ts}\n{req['client_id']}\n{req['ver']}\n{req['nonce']}".encode('ascii')
                expected_proof = hmac.new(tok_bin, msg, hashlib.sha256).hexdigest()
                if not hmac.compare_digest(expected_proof, req['proof']):
                    self.send_response(403)
                    self.end_headers()
                    self.wfile.write(b'forbidden')
                    return
                state.sessions_issued += 1
                exp = int(time.time()) + 900
                payload = {'v': 1, 'cid': req['client_id'], 'ver': req['ver'], 'ch': ch, 'iat': int(time.time()), 'exp': exp}
                b64 = _b64u_enc(json.dumps(payload).encode())
                tsig = hmac.new(MASTER_KEY, f'vc-ticket-v1|{b64}'.encode(), hashlib.sha256).hexdigest()
                se_obj = {'ticket': f'vc1.{b64}.{tsig}', 'exp': exp, 'ttl': 900}
                if state.with_ed25519:
                    se_obj['ed_sig'] = ed25519.sign(TEST_ED_SEED, f'vc-ticket-v1|{b64}'.encode('ascii')).hex()
                out = json.dumps(se_obj).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return

            if self.path == '/relay/keys':
                when = self.headers.get('X-SG-Time', '')
                auth = self.headers.get('X-SG-Auth', '')
                ticket = self.headers.get('X-VC-Session', '')
                nonce = self.headers.get('X-VC-Nonce', '')
                if ticket:
                    if state.force_expire_next:
                        state.force_expire_next = False
                        self.send_response(401)
                        self.end_headers()
                        self.wfile.write(b'session_expired')
                        return
                    if nonce in state.used_nonces:
                        self.send_response(403)
                        self.end_headers()
                        self.wfile.write(b'replay_detected')
                        return
                    state.used_nonces.add(nonce)
                    parts = ticket.split('.')
                    payload = json.loads(_b64u_dec(parts[1]).decode())
                    sk = hmac.new(tok_bin, f"vc-sk-v1\n{parts[2]}\n{payload['ch']}".encode('ascii'), hashlib.sha256).digest()
                    expected = hmac.new(sk, body + when.encode() + ('|' + nonce).encode('ascii'), hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(expected, auth):
                        self.send_response(403)
                        self.end_headers()
                        self.wfile.write(b'forbidden')
                        return
                else:
                    expected = hmac.new(tok_bin, body + when.encode(), hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(expected, auth):
                        self.send_response(403)
                        self.end_headers()
                        self.wfile.write(b'forbidden')
                        return
                state.keys_calls += 1
                resp = b'\x42' * 40
                self.send_response(200)
                self.send_header('Content-Length', str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
                return

            if self.path == '/relay/crypt':
                op = self.headers.get('X-SG-Op', '')
                name = self.headers.get('X-SG-Name', '')
                account = self.headers.get('X-SG-Account', '')
                when = self.headers.get('X-SG-Time', '')
                auth = self.headers.get('X-SG-Auth', '')
                ticket = self.headers.get('X-VC-Session', '')
                nonce = self.headers.get('X-VC-Nonce', '')
                digest = hashlib.sha256(body).hexdigest()
                if ticket:
                    if nonce in state.used_nonces:
                        self.send_response(403)
                        self.end_headers()
                        self.wfile.write(b'replay_detected')
                        return
                    state.used_nonces.add(nonce)
                    parts = ticket.split('.')
                    payload = json.loads(_b64u_dec(parts[1]).decode())
                    sk = hmac.new(tok_bin, f"vc-sk-v1\n{parts[2]}\n{payload['ch']}".encode('ascii'), hashlib.sha256).digest()
                    msg = f"sg-crypt-v1\n{op}\n{name}\n{account}\n{when}\n{digest}\n{nonce}".encode('ascii')
                    expected = hmac.new(sk, msg, hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(expected, auth):
                        self.send_response(403)
                        self.end_headers()
                        self.wfile.write(b'forbidden')
                        return
                state.crypt_calls += 1
                resp = b'\x55' * 0x2000
                self.send_response(200)
                self.send_header('Content-Length', str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
                return

            self.send_response(404)
            self.end_headers()

    return Handler


class RelayHandshakeTests(unittest.TestCase):
    def setUp(self):
        self._orig_pub = os.environ.get('VC_RELAY_SERVER_PUBKEY')
        os.environ['VC_RELAY_SERVER_PUBKEY'] = TEST_ED_PUB_HEX

    def tearDown(self):
        if self._orig_pub is None:
            os.environ.pop('VC_RELAY_SERVER_PUBKEY', None)
        else:
            os.environ['VC_RELAY_SERVER_PUBKEY'] = self._orig_pub

    def _start(self, legacy_only=False, with_ed25519=True, tamper_ed=False):
        state = _MockGuardState(legacy_only=legacy_only, with_ed25519=with_ed25519, tamper_ed=tamper_ed)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _make_handler(state))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, state, f'http://127.0.0.1:{srv.server_port}/relay'

    def test_tampered_ed25519_server_signature_is_rejected(self):
        srv, state, base = self._start(with_ed25519=True, tamper_ed=True)
        try:
            relayworker._SESSION.invalidate(base, TEST_TOKEN)
            w = relayworker.RelayWorker(url=base + '/keys', token=TEST_TOKEN, version='2.0.23')
            ticket, sk, cid = relayworker._SESSION.acquire(w.curl, base, TEST_TOKEN, '2.0.23')
            self.assertIsNone(ticket)
            self.assertIsNone(sk)
            self.assertEqual(state.sessions_issued, 0)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_encrypted_handshake_caches_session_and_rotates_nonces(self):
        srv, state, base = self._start()
        try:
            relayworker._SESSION.invalidate(base, TEST_TOKEN)
            w = relayworker.RelayWorker(url=base + '/keys', token=TEST_TOKEN, version='2.0.23')
            k1 = w.derive('00' * 16, '11' * 16)
            k2 = w.derive('22' * 16, '33' * 16)
            self.assertEqual(k1, b'\x42' * 40)
            self.assertEqual(k2, b'\x42' * 40)
            self.assertEqual(state.challenges_issued, 1)
            self.assertEqual(state.sessions_issued, 1)
            self.assertEqual(state.keys_calls, 2)
            self.assertEqual(len(state.used_nonces), 2)
            self.assertIn('x-vc-session', state.last_headers)
            self.assertIn('x-vc-nonce', state.last_headers)
            self.assertIn('x-vc-hwid', state.last_headers)
            hw = state.last_headers['x-vc-hwid']
            self.assertEqual(len(hw), 32)
            self.assertEqual(hw, relayworker.hardware_fingerprint())
        finally:
            srv.shutdown()
            srv.server_close()

    def test_auto_rehandshakes_on_session_expired(self):
        srv, state, base = self._start()
        try:
            relayworker._SESSION.invalidate(base, TEST_TOKEN)
            w = relayworker.RelayWorker(url=base + '/keys', token=TEST_TOKEN, version='2.0.23')
            w.derive('00' * 16, '11' * 16)
            state.force_expire_next = True
            k2 = w.derive('aa' * 16, 'bb' * 16)
            self.assertEqual(k2, b'\x42' * 40)
            self.assertEqual(state.sessions_issued, 2)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_crypt_uses_session_ticket(self):
        srv, state, base = self._start()
        try:
            relayworker._SESSION.invalidate(base, TEST_TOKEN)
            c = relayworker.RelayCrypto(url=base + '/crypt', token=TEST_TOKEN, version='2.0.23')
            with tempfile.TemporaryDirectory() as td:
                src = os.path.join(td, 'save.zip')
                out = os.path.join(td, 'out.img')
                with open(src, 'wb') as f:
                    f.write(b'PK\x03\x04test-workspace')
                c.encrypt(src, '0123456789abcdef', out)
                self.assertEqual(os.path.getsize(out), 0x2000)
                self.assertEqual(state.sessions_issued, 1)
                self.assertEqual(state.crypt_calls, 1)
                self.assertIn('x-vc-session', state.last_headers)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_legacy_server_fallback_when_challenge_404(self):
        srv, state, base = self._start(legacy_only=True)
        try:
            relayworker._SESSION.invalidate(base, TEST_TOKEN)
            w = relayworker.RelayWorker(url=base + '/keys', token=TEST_TOKEN, version='2.0.23')
            k = w.derive('00' * 16, '11' * 16)
            self.assertEqual(k, b'\x42' * 40)
            self.assertEqual(state.sessions_issued, 0)
            self.assertEqual(state.keys_calls, 1)
            self.assertNotIn('x-vc-session', state.last_headers)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()
