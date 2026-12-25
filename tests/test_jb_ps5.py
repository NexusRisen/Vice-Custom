"""Tests for Direct Jailbroken PS5 bridge (engine/jbps5.py and /api/jb-ps5/* routes).

Covers:
- PS5 path validation and host validation
- Mock PS5 payload pull, immutable PC backup creation, and ASAV -> JSAV decode
- Editing and exporting encrypted bundle without modifying console saves
- Strict non-overwrite guards (confirmOverwrite=True required on both client and server)
- Verified push back to PS5 with account ID patching and pre-overwrite backup tracking
- ELF payload delivery to mock elfldr TCP listener
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import http.client
import io
import json
import os
import socket
import threading
import time
import unittest
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]

import app
import encsave
import jbps5
import xboxsave as X
from test_encrypted_saves import KEYSTONE, SMALL, asav_of, image, sfo
from test_platforms import money_jsav
from test_xboxsave import KEYS, template


PS5_SAVE_PATH = '/user/home/10000000/savedata_prospero/PPSA01547/sdimg_SAVEDATASARC0003'


def make_ps5_bundle(name='sdimg_SAVEDATASARC0003', jsav=None, account=bytes(8)):
    jsav = jsav or money_jsav()
    inner = encsave.inner_name(name)
    raw_img = image(SMALL)
    asav = asav_of(name, jsav)
    chives_json = json.dumps({
        'schema_version': 1,
        'platform': 'PS5',
        'title_id': 'PPSA01547',
        'save_directory': name.replace('sdimg_', ''),
        'save_format': 'ppr',
        'encrypted_name': name,
        'original_image_size_bytes': len(raw_img),
        'pfs': {
            'version': 2,
            'block_size_bytes': 65536,
            'block_count': len(raw_img) // 65536,
            'mode_raw': 13,
            'backup_header_count': 1,
            'fs_ext': 0,
        },
        'sfo': {'savedata_blocks': len(raw_img) // 65536, 'system_blocks': 0},
    }).encode('utf-8')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as zf:
        zf.writestr(inner, asav)
        zf.writestr('sce_sys/param.sfo', sfo(account))
        zf.writestr('sce_sys/keystone', KEYSTONE)
        zf.writestr('chives.json', chives_json)
        zf.writestr('PS5IMAGE', raw_img)
    return raw_img, buf.getvalue()


class MockPs5Payload:
    def __init__(self, raw_img, bundle_bytes, extra_slots=None):
        self.raw_img = raw_img
        self.bundle_bytes = bundle_bytes
        self.slots = {PS5_SAVE_PATH: (raw_img, bundle_bytes)}
        if extra_slots:
            self.slots.update(extra_slots)
        self.pulls = []
        self.pushes = []
        self.server = None
        self.port = 0

    def start(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                b = json.dumps(obj).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _check_vc_header(self):
                if self.headers.get('X-ViceCustom-JB') != 'vice-jb-v1':
                    self._json(403, {'ok': False, 'error': 'vicecustom_only', 'detail': 'Vice Custom only'})
                    return False
                return True

            def do_GET(self):
                if not self._check_vc_header():
                    return
                u = urllib.parse.urlsplit(self.path)
                q = urllib.parse.parse_qs(u.query)
                if u.path == '/api/jb/health':
                    return self._json(200, {'ok': True, 'service': 'vicecustom-jb-ps5', 'protocol': 'vice-jb-v1', 'version': '1.0.0', 'pprCreate': True})
                if u.path == '/api/jb/saves':
                    saves = []
                    for spath, (sraw, _) in parent.slots.items():
                        sname = spath.rsplit('/', 1)[-1]
                        saves.append({
                            'uid': '10000000',
                            'titleId': 'PPSA01547',
                            'saveName': sname,
                            'path': spath,
                            'size': len(sraw),
                            'mtime': 1795098000,
                            'isAutosave': sname == 'sdimg_sce_sdmemory',
                            'isStory': True,
                        })
                    return self._json(200, {'ok': True, 'saves': saves})
                if u.path == '/api/jb/raw':
                    p = (q.get('path') or [''])[0]
                    if p not in parent.slots:
                        return self._json(404, {'ok': False, 'error': 'not_found'})
                    sraw = parent.slots[p][0]
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(len(sraw)))
                    self.end_headers()
                    self.wfile.write(sraw)
                    return
                self._json(404, {'ok': False, 'error': 'not_found'})

            def do_POST(self):
                if not self._check_vc_header():
                    return
                u = urllib.parse.urlsplit(self.path)
                q = urllib.parse.parse_qs(u.query)
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n) if n else b''
                if u.path == '/api/jb/pull':
                    p = (q.get('path') or [''])[0]
                    if p not in parent.slots:
                        return self._json(404, {'ok': False, 'error': 'not_found'})
                    sbundle = parent.slots[p][1]
                    parent.pulls.append(p)
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/zip')
                    self.send_header('Content-Length', str(len(sbundle)))
                    self.end_headers()
                    self.wfile.write(sbundle)
                    return
                if u.path == '/api/jb/push':
                    if (q.get('confirm_overwrite') or [''])[0] != '1':
                        return self._json(400, {'ok': False, 'error': 'overwrite_not_confirmed'})
                    p = (q.get('path') or [''])[0]
                    aid = (q.get('aid') or [None])[0]
                    parent.pushes.append({'path': p, 'aid': aid, 'zip': body})
                    return self._json(200, {
                        'ok': True,
                        'path': p,
                        'backupPath': '/data/savegarage/backups/10000000/PPSA01547/sdimg_SAVEDATASARC0003_prewrite.img',
                        'size': len(parent.raw_img),
                    })
                self._json(404, {'ok': False, 'error': 'not_found'})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


class JbPs5Tests(unittest.TestCase):
    def test_path_and_host_validation(self):
        self.assertTrue(jbps5.valid_ps5_path(PS5_SAVE_PATH))
        self.assertFalse(jbps5.valid_ps5_path('/user/home/10000000/savedata_prospero/PPSA01547/../etc/passwd'))
        self.assertFalse(jbps5.valid_ps5_path('/data/other/sdimg_SAVEDATASARC0000'))
        self.assertFalse(jbps5.valid_ps5_path('/user/home/10000000/savedata_prospero/PPSA01547/not_sdimg'))
        self.assertTrue(jbps5.valid_host('192.168.1.50'))
        self.assertTrue(jbps5.valid_host('ps5.local'))
        self.assertFalse(jbps5.valid_host('http://192.168.1.50:9024'))

    def test_push_bundle_refuses_without_confirm(self):
        with self.assertRaises(jbps5.JbPs5Error) as ctx:
            jbps5.push_bundle('127.0.0.1', 9024, PS5_SAVE_PATH, b'PK\x03\x04', confirm_overwrite=False)
        self.assertEqual(ctx.exception.code, 'jb_overwrite_not_confirmed')

    def test_extract_allows_retail_ps5_trailer_mismatch_when_jsav_valid(self):
        jsav_orig = money_jsav(2500)
        asav = bytearray(asav_of('sdimg_SAVEDATASARC0000', jsav_orig))
        hdr = X.parse_header(bytes(asav))
        asav[hdr.end - 1] ^= 0xFF  # flip trailer byte only; AES-CTR/LZ4/JSAV remain intact
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as zf:
            zf.writestr('SARC0000', bytes(asav))
            zf.writestr('sce_sys/param.sfo', sfo(bytes(8)))
            zf.writestr('sce_sys/keystone', KEYSTONE)
        out = jbps5.extract_save_from_bundle(buf.getvalue(), 'sdimg_SAVEDATASARC0000', KEYS)
        self.assertFalse(out['tagOk'])
        self.assertEqual(out['jsav'], jsav_orig)

    def test_full_pull_backup_edit_export_and_guarded_push(self):
        raw_img, bundle = make_ps5_bundle(jsav=money_jsav(1000))
        mock_ps5 = MockPs5Payload(raw_img, bundle)
        mock_ps5.start()
        self.addCleanup(mock_ps5.stop)

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data_dir = pathlib.Path(tmp.name)

        orig_data = app.DATA
        orig_cfg = dict(app.CFG)
        orig_state = dict(app.STATE)
        orig_local = dict(app.LOCAL_PREVIOUS)
        srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        app_port = srv.server_address[1]

        def req(method, path, body=None):
            conn = http.client.HTTPConnection('127.0.0.1', app_port, timeout=15)
            headers = {'Host': '127.0.0.1:%d' % app_port}
            raw = b''
            if body is not None:
                raw = json.dumps(body).encode('utf-8')
                headers['Content-Type'] = 'application/json'
                headers['Content-Length'] = str(len(raw))
            conn.request(method, path, body=raw, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            conn.close()
            return resp.status, data, dict(resp.getheaders())

        def wait_job():
            for _ in range(100):
                st, raw, _ = req('GET', '/api/state')
                self.assertEqual(st, 200)
                doc = json.loads(raw)
                if doc['job']['status'] != 'running':
                    return doc
                time.sleep(0.05)
            self.fail('job timed out')

        try:
            app.DATA = data_dir
            app.CFG.clear()
            app._clear_session_fields(app.STATE)
            app.STATE.update(localEdit=False, jbPs5=None, encrypted=None, platform=None)
            app.LOCAL_PREVIOUS.clear()

            with patch.object(app, 'xbox_keys', return_value=KEYS):
                # 1. Save settings & list PS5 saves
                st, raw, _ = req('POST', '/api/jb-ps5/settings', {'host': '127.0.0.1', 'port': mock_ps5.port, 'elfldrPort': 9021})
                self.assertEqual(st, 200)
                st, raw, _ = req('GET', '/api/jb-ps5/saves?host=127.0.0.1&port=%d' % mock_ps5.port)
                self.assertEqual(st, 200)
                saves = json.loads(raw)['saves']
                self.assertEqual(len(saves), 1)
                self.assertEqual(saves[0]['saveName'], 'sdimg_SAVEDATASARC0003')

                # 1b. Read-only mission-name peek caches SFO metadata without touching PS5
                st, raw, _ = req('POST', '/api/jb-ps5/peek', {'host': '127.0.0.1', 'port': mock_ps5.port})
                self.assertEqual(st, 200)
                peeked = json.loads(raw)['saves']
                self.assertEqual(len(peeked), 1)
                self.assertIn('subtitle', peeked[0])
                self.assertEqual(mock_ps5.pushes, [])
                mock_ps5.pulls.clear()

                # 2. Pull & open (must NOT call push, must write immutable backup)
                st, raw, _ = req('POST', '/api/jb-ps5/open', {'host': '127.0.0.1', 'port': mock_ps5.port, 'path': PS5_SAVE_PATH})
                self.assertEqual(st, 200)
                state = wait_job()
                self.assertEqual(state['job']['status'], 'done')
                self.assertEqual(mock_ps5.pulls, [PS5_SAVE_PATH])
                self.assertEqual(mock_ps5.pushes, [])
                self.assertIsNotNone(state.get('jbPs5'))
                bpath = pathlib.Path(state['jbPs5']['backupPath'])
                self.assertTrue(bpath.is_file())
                with zipfile.ZipFile(bpath, 'r') as bzf:
                    self.assertIn('raw/sdimg_SAVEDATASARC0003', bzf.namelist())
                    self.assertIn('decrypted_bundle.zip', bzf.namelist())

                # 3. Export without modifying PS5
                sel = state['selectionId']
                st, raw, _ = req('POST', '/api/jb-ps5/export', {'selectionId': sel})
                self.assertEqual(st, 200)
                state = wait_job()
                self.assertEqual(state['job']['status'], 'done')
                self.assertEqual(mock_ps5.pushes, [])
                self.assertTrue(state['jbPs5']['export']['upToDate'])

                st, exp_zip, _ = req('GET', '/api/jb-ps5/download?selectionId=' + sel)
                self.assertEqual(st, 200)
                with zipfile.ZipFile(io.BytesIO(exp_zip), 'r') as zf:
                    self.assertIn('SARC0003', zf.namelist())
                    self.assertIn('PS5IMAGE', zf.namelist())
                    self.assertIn('sce_sys/keystone', zf.namelist())
                    jsav_back, hdr = X.decode(zf.read('SARC0003'), KEYS)
                    self.assertEqual(hdr.version, X.PS5)
                    self.assertEqual(jsav_back[:4], b'JSAV')

                # 4. Push WITHOUT confirmOverwrite must fail with 409 and send NOTHING
                st, raw, _ = req('POST', '/api/jb-ps5/push', {'selectionId': sel, 'targetPath': PS5_SAVE_PATH})
                self.assertEqual(st, 409)
                self.assertEqual(json.loads(raw)['error'], 'jb_overwrite_not_confirmed')
                self.assertEqual(mock_ps5.pushes, [])

                # 5. Push WITH confirmOverwrite=True succeeds and sends to PS5
                st, raw, _ = req('POST', '/api/jb-ps5/push', {
                    'selectionId': sel,
                    'targetPath': PS5_SAVE_PATH,
                    'confirmOverwrite': True,
                    'account': '0123456789abcdef',
                })
                self.assertEqual(st, 200)
                state = wait_job()
                self.assertEqual(state['job']['status'], 'done')
                self.assertEqual(len(mock_ps5.pushes), 1)
                self.assertEqual(mock_ps5.pushes[0]['path'], PS5_SAVE_PATH)
                self.assertEqual(mock_ps5.pushes[0]['aid'], '0123456789abcdef')
                self.assertTrue(state['jbPs5']['lastWrite']['upToDate'])
        finally:
            app.DATA = orig_data
            app.CFG.clear()
            app.CFG.update(orig_cfg)
            app.STATE.clear()
            app.STATE.update(orig_state)
            app.LOCAL_PREVIOUS.clear()
            app.LOCAL_PREVIOUS.update(orig_local)

    def test_cross_slot_push_packs_target_slot_name_and_backs_up_target(self):
        src_jsav = money_jsav(1000)
        tgt_jsav = money_jsav(9999)
        src_raw, src_bundle = make_ps5_bundle('sdimg_SAVEDATASARC0003', jsav=src_jsav)
        tgt_raw, tgt_bundle = make_ps5_bundle('sdimg_SAVEDATASARC0004', jsav=tgt_jsav)
        tgt_path = '/user/home/10000000/savedata_prospero/PPSA01547/sdimg_SAVEDATASARC0004'
        mock_ps5 = MockPs5Payload(src_raw, src_bundle, extra_slots={tgt_path: (tgt_raw, tgt_bundle)})
        mock_ps5.start()
        self.addCleanup(mock_ps5.stop)

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        orig_data = app.DATA
        orig_cfg = dict(app.CFG)
        orig_state = dict(app.STATE)
        orig_local = dict(app.LOCAL_PREVIOUS)
        srv = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        app_port = srv.server_address[1]

        def req(method, path, body=None):
            conn = http.client.HTTPConnection('127.0.0.1', app_port, timeout=15)
            raw = b'' if body is None else json.dumps(body).encode('utf-8')
            headers = {'Host': '127.0.0.1:%d' % app_port}
            if body is not None:
                headers.update({'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
            conn.request(method, path, body=raw, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            conn.close()
            return resp.status, data

        def wait_job():
            for _ in range(100):
                _, raw = req('GET', '/api/state')
                doc = json.loads(raw)
                if doc['job']['status'] != 'running':
                    return doc
                time.sleep(0.05)
            self.fail('job timed out')

        try:
            app.DATA = pathlib.Path(tmp.name)
            app.CFG.clear()
            app._clear_session_fields(app.STATE)
            app.STATE.update(localEdit=False, jbPs5=None, encrypted=None, platform=None)
            app.LOCAL_PREVIOUS.clear()
            with patch.object(app, 'xbox_keys', return_value=KEYS):
                req('POST', '/api/jb-ps5/settings', {'host': '127.0.0.1', 'port': mock_ps5.port, 'elfldrPort': 9021})
                st, _ = req('POST', '/api/jb-ps5/open', {'host': '127.0.0.1', 'port': mock_ps5.port, 'path': PS5_SAVE_PATH})
                self.assertEqual(st, 200)
                state = wait_job()
                sel = state['selectionId']
                st, _ = req('POST', '/api/jb-ps5/push', {'selectionId': sel, 'targetPath': tgt_path, 'confirmOverwrite': True})
                self.assertEqual(st, 200)
                state = wait_job()
                self.assertEqual(state['job']['status'], 'done')
                self.assertEqual(len(mock_ps5.pushes), 1)
                self.assertEqual(mock_ps5.pushes[0]['path'], tgt_path)
                self.assertIn(tgt_path, mock_ps5.pulls)
                with zipfile.ZipFile(io.BytesIO(mock_ps5.pushes[0]['zip']), 'r') as zf:
                    self.assertIn('SARC0004', zf.namelist())
                    self.assertNotIn('SARC0003', zf.namelist())
                    jsav_pushed, _ = X.decode(zf.read('SARC0004'), KEYS)
                    self.assertEqual(jsav_pushed, src_jsav)
                tgt_backups = list((pathlib.Path(tmp.name) / 'jb-ps5' / 'backups' / '127.0.0.1' / '10000000' / 'PPSA01547').glob('sdimg_SAVEDATASARC0004_*.zip'))
                self.assertEqual(len(tgt_backups), 1)
        finally:
            app.DATA = orig_data
            app.CFG.clear()
            app.CFG.update(orig_cfg)
            app.STATE.clear()
            app.STATE.update(orig_state)
            app.LOCAL_PREVIOUS.clear()
            app.LOCAL_PREVIOUS.update(orig_local)

    def test_send_elfldr_streams_real_elf(self):
        elf_path = ROOT / 'assets' / 'ps5' / 'vicecustom-jb-ps5.elf'
        self.assertTrue(elf_path.is_file())
        raw_img, bundle = make_ps5_bundle()
        mock_ps5 = MockPs5Payload(raw_img, bundle)
        mock_ps5.start()
        self.addCleanup(mock_ps5.stop)

        received = []
        srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv_sock.bind(('127.0.0.1', 0))
        srv_sock.listen(1)
        elfldr_port = srv_sock.getsockname()[1]
        self.addCleanup(srv_sock.close)

        def accept_one():
            conn, _ = srv_sock.accept()
            chunks = []
            while True:
                b = conn.recv(65536)
                if not b:
                    break
                chunks.append(b)
            conn.close()
            received.append(b''.join(chunks))

        threading.Thread(target=accept_one, daemon=True).start()
        health = jbps5.send_elfldr('127.0.0.1', elf_path, elfldr_port=elfldr_port, jb_port=mock_ps5.port)
        self.assertTrue(health['ok'])
        self.assertEqual(received[0], elf_path.read_bytes())

    def test_auto_deploy_falls_back_to_payload_manager_api(self):
        elf_path = ROOT / 'assets' / 'ps5' / 'vicecustom-jb-ps5.elf'
        raw_img, bundle = make_ps5_bundle()
        mock_ps5 = MockPs5Payload(raw_img, bundle)
        mock_ps5.start()
        self.addCleanup(mock_ps5.stop)

        uploaded = {}

        class MockPldMgr(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == '/list_payloads':
                    # Mirror real itsPLK/ps5-payload-manager JSON schema (items[], slot stripped of trailing -ps5).
                    body = json.dumps({
                        'self': {'id': 'pldmgr', 'running_version': '1.0', 'pending_version': ''},
                        'items': [{
                            'slot': 'local/vicecustom-jb',
                            'path': '/data/pldmgr/payloads/local/vicecustom-jb/vicecustom-jb-ps5.elf',
                            'kind': 'local',
                            'filename': 'vicecustom-jb-ps5.elf',
                        }],
                    }).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == '/processes_list':
                    body = json.dumps({
                        'processes': [
                            {'pid': 42, 'name': 'savegarage-jb-ps5.elf', 'memory': 1.2, 'is_daemon': False},
                            {'pid': 99, 'name': 'kstuff.elf', 'memory': 5.0, 'is_daemon': True},
                        ]
                    }).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if self.path.startswith('/manage:upload?'):
                    uploaded['marker'] = self.headers.get('X-PLDMGR-Request')
                    uploaded['query'] = self.path
                    n = int(self.headers.get('Content-Length') or 0)
                    uploaded['data'] = self.rfile.read(n)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'OK')
                    return
                if self.path.startswith('/process_kill?'):
                    uploaded.setdefault('killed', []).append(self.path)
                    body = b'{"ok":true,"message":"Killed"}'
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path.startswith('/loadpayload:'):
                    arg = urllib.parse.unquote(self.path[len('/loadpayload:'):])
                    if arg != 'local/vicecustom-jb' and arg != 'vicecustom-jb-ps5.elf':
                        err = b'Invalid payload name\n'
                        self.send_response(400)
                        self.send_header('Content-Type', 'text/plain')
                        self.send_header('Content-Length', str(len(err)))
                        self.end_headers()
                        self.wfile.write(err)
                        return
                    uploaded['launch'] = self.path
                    uploaded['launch_marker'] = self.headers.get('X-PLDMGR-Request')
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'OK')
                    return
                self.send_response(404)
                self.end_headers()

        pm = ThreadingHTTPServer(('127.0.0.1', 0), MockPldMgr)
        pm_port = pm.server_address[1]
        threading.Thread(target=pm.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (pm.shutdown(), pm.server_close()))

        # Pick an unused local port for elfldr so auto_deploy cleanly falls back to Payload Manager.
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(('127.0.0.1', 0))
        dead_elfldr_port = s.getsockname()[1]
        s.close()

        res = jbps5.auto_deploy('127.0.0.1', elf_path, elfldr_port=dead_elfldr_port, pldmgr_port=pm_port, jb_port=mock_ps5.port)
        self.assertEqual(res['method'], 'pldmgr')
        self.assertEqual(res['port'], pm_port)
        self.assertEqual(uploaded['marker'], '1')
        self.assertIn('filename=vicecustom-jb-ps5.elf', uploaded['query'])
        self.assertIn('mode=replace', uploaded['query'])
        self.assertEqual(uploaded['data'], elf_path.read_bytes())
        self.assertEqual(uploaded.get('killed'), ['/process_kill?pid=42'])
        self.assertEqual(uploaded['launch'], '/loadpayload:local/vicecustom-jb')
        self.assertEqual(uploaded['launch_marker'], '1')
        self.assertEqual(jbps5._pldmgr_slug('vicecustom-jb-ps5.elf'), 'vicecustom-jb')
        self.assertEqual(jbps5._find_pldmgr_slot({}, 'vicecustom-jb-ps5.elf'), 'local/vicecustom-jb')

    def test_release_versions_stay_in_sync_and_detect_outdated_elf(self):
        import re
        main_c = (ROOT / 'ps5-payload' / 'src' / 'main.c').read_text('utf-8')
        m = re.search(r'#define\s+JB_PAYLOAD_VERSION\s+"([^"]+)"', main_c)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), jbps5.PAYLOAD_VERSION)
        self.assertTrue(jbps5.payload_outdated({'version': '1.0.0'}))
        self.assertTrue(jbps5.payload_outdated({'version': '1.68.0-jb-ps5.2'}))
        self.assertTrue(jbps5.payload_outdated({'version': 'unknown'}))
        self.assertFalse(jbps5.payload_outdated({'version': jbps5.PAYLOAD_VERSION}))

    def test_list_saves_flags_outdated_ps5_payload(self):
        raw_img, bundle = make_ps5_bundle()
        mock_ps5 = MockPs5Payload(raw_img, bundle)
        mock_ps5.start()
        self.addCleanup(mock_ps5.stop)
        orig_cfg = dict(app.CFG)
        orig_health = dict(app.JB_LAST_HEALTH)
        try:
            app.CFG['jbPs5'] = {'host': '127.0.0.1', 'port': mock_ps5.port, 'elfldrPort': 9021}
            res = app.jb_list_saves('127.0.0.1', mock_ps5.port)
            self.assertEqual(res['ps5PayloadVersion'], '1.0.0')
            self.assertTrue(res['ps5PayloadOutdated'])
            st = app.jb_status_public()
            self.assertEqual(st['payloadVersion'], jbps5.PAYLOAD_VERSION)
            self.assertEqual(st['ps5PayloadVersion'], '1.0.0')
            self.assertTrue(st['ps5PayloadOutdated'])
        finally:
            app.CFG.clear()
            app.CFG.update(orig_cfg)
            app.JB_LAST_HEALTH.clear()
            app.JB_LAST_HEALTH.update(orig_health)


if __name__ == '__main__':
    unittest.main()
