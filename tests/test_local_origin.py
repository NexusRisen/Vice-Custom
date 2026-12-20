import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))

import localorigin
import platforms
import xboxsave as X


def _fake_ctr_crypt(keys, data):
    """Deterministic CTR stream cipher stand-in for tests when cryptography is not installed."""
    out = bytearray(len(data))
    blk = 0
    for i in range(0, len(data), 32):
        ks = hashlib.sha256(keys.key + keys.counter + blk.to_bytes(4, 'big')).digest()
        chunk = data[i:i + 32]
        for j, b in enumerate(chunk):
            out[i + j] = b ^ ks[j]
        blk += 1
    return bytes(out)


FAKE_KEYS = X.Keys(
    key=bytes.fromhex('11' * 32),
    counter=bytes.fromhex('22' * 16),
    inner=(0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19),
    outer=(0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555, 0x66666666, 0x77777777, 0x88888888),
)


def _make_jsav(tag='initial'):
    h = 0x12345678
    block_json = json.dumps({'SaveData': {'$0x%08x' % h: {'Tag': tag, 'Cash': 5000}}}).encode('utf-8')
    prefix = b'{"CodeSaveBlocks":['
    suffix = b'],"ScriptSaveBlocks":[]}\x00\x00\x00\x00'
    off = 16 + 20 + len(prefix)
    hdr = b'JSAV' + struct.pack('<III', 3, 1, 0) + struct.pack('<5I', h, 0, 0, off, len(block_json))
    return hdr + prefix + block_json + suffix


def _seed_origin_slot(title_root, slot, jsav, version=1, title='Test Mission', now=1797000000):
    asav = platforms.make_asav(jsav, FAKE_KEYS, slot, X.XBOX, title=title, percent=25.0)
    asav = platforms.newest(asav, jsav, FAKE_KEYS, now=now)
    files = platforms.slot_files(asav)
    vdir = localorigin.saves_dir_for(title_root) / platforms.container_folder(slot) / ('v%d' % version)
    vdir.mkdir(parents=True, exist_ok=True)
    for k, v in files.items():
        (vdir / k).write_bytes(v)
    return asav


class LocalOriginTests(unittest.TestCase):
    def setUp(self):
        self._ctr_patch = mock.patch.object(X, 'ctr_crypt', side_effect=_fake_ctr_crypt)
        self._ctr_patch.start()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._ctr_patch.stop()
        self._tmp.cleanup()

    def test_resolve_title_root_variants(self):
        t = self.root / 'app.skuza.vodka' / 'data' / '7952987A'
        sdir = localorigin.saves_dir_for(t)
        sdir.mkdir(parents=True)
        self.assertEqual(localorigin.resolve_title_root(t), t.resolve())
        self.assertEqual(localorigin.resolve_title_root(t.parent), t.resolve())
        self.assertEqual(localorigin.resolve_title_root(t / 'saves'), t.resolve())
        self.assertEqual(localorigin.resolve_title_root(sdir), t.resolve())

    def test_detect_and_scan_highest_version_ignoring_settings(self):
        appdata = self.root / 'Roaming'
        localappdata = self.root / 'Local'
        vodka_root = appdata / 'app.skuza.vodka' / 'data' / '7952987A'
        victory_root = localappdata / 'victory' / 'data' / '7952987A'

        # Seed SARC0001 with v1 (old) and v3 (newer), plus a non-story SettingsProfileSettings container
        _seed_origin_slot(vodka_root, 'SARC0001', _make_jsav('old'), version=1, title='Old Mission', now=1797000100)
        _seed_origin_slot(vodka_root, 'SARC0001', _make_jsav('new'), version=3, title='New Mission', now=1797000200)
        _seed_origin_slot(vodka_root, 'SARC0015', _make_jsav('auto'), version=2, title='Auto Mission', now=1797000300)
        settings_dir = localorigin.saves_dir_for(vodka_root) / platforms.container_folder('SettingsProfileSettings') / 'v1'
        settings_dir.mkdir(parents=True)
        (settings_dir / 'manifest').write_bytes(platforms.manifest('SettingsProfileSettings', 'Settings', ['0']))

        victory_root.mkdir(parents=True)

        env = {'APPDATA': str(appdata), 'LOCALAPPDATA': str(localappdata)}
        with mock.patch.object(localorigin, 'running_game_processes', return_value=[]):
            res = localorigin.detect_origins(env=env)

        vodka = next(o for o in res['origins'] if o['platform'] == 'vodka')
        self.assertTrue(vodka['exists'])
        self.assertEqual([s['slot'] for s in vodka['saves']], ['SARC0015', 'SARC0001'])
        s1 = next(s for s in vodka['saves'] if s['slot'] == 'SARC0001')
        self.assertEqual(s1['version'], 3)
        self.assertEqual(s1['title'], 'New Mission')
        self.assertTrue(s1['supported'])

    def test_read_edit_send_back_and_restore(self):
        vodka_root = self.root / 'app.skuza.vodka' / 'data' / '7952987A'
        backup_root = self.root / 'backups' / 'local-pc'
        orig_jsav = _make_jsav('before-edit')
        _seed_origin_slot(vodka_root, 'SARC0002', orig_jsav, version=4, title='Chapter 2', now=1797001000)

        # 1. Read & decrypt directly from origin
        opened = localorigin.read_origin_slot(vodka_root, 'SARC0002', FAKE_KEYS)
        self.assertEqual(opened['jsav'], orig_jsav)
        self.assertEqual(opened['version'], 4)
        self.assertEqual(opened['title'], 'Chapter 2')

        # 2. Refuse send-back while game is running unless force=True
        edited_jsav = _make_jsav('after-edit-999999')
        with self.assertRaises(localorigin.OriginError) as ctx:
            localorigin.write_origin_slot(
                vodka_root, 'SARC0002', edited_jsav, FAKE_KEYS, backup_root,
                platform='vodka', template_asav=opened['asav'],
                original_sha256=hashlib.sha256(orig_jsav).hexdigest(),
                title=opened['title'], now=1797002000,
                running_procs=['game_scarlett_master.exe'],
            )
        self.assertEqual(ctx.exception.code, 'local_origin_game_running')

        # 3. Safe send-back writes v5, creates backup, and round-trips cleanly
        sent = localorigin.write_origin_slot(
            vodka_root, 'SARC0002', edited_jsav, FAKE_KEYS, backup_root,
            platform='vodka', template_asav=opened['asav'],
            original_sha256=hashlib.sha256(orig_jsav).hexdigest(),
            title=opened['title'], now=1797002000,
            running_procs=[],
        )
        self.assertTrue(sent['ok'])
        self.assertEqual(sent['previousVersion'], 4)
        self.assertEqual(sent['version'], 5)
        self.assertTrue(Path(sent['writtenDir']).is_dir())
        self.assertTrue((Path(sent['backupDir']) / 'backup-info.json').is_file())
        self.assertTrue((Path(sent['backupDir']) / platforms.container_folder('SARC0002') / 'v4' / '0').is_file())

        # Re-reading from origin now returns v5 with edited bytes
        reopened = localorigin.read_origin_slot(vodka_root, 'SARC0002', FAKE_KEYS)
        self.assertEqual(reopened['version'], 5)
        self.assertEqual(reopened['jsav'], edited_jsav)
        self.assertGreater(reopened['time'], opened['time'])

        # 4. Restore backup removes v5 and brings v4 back as current
        restored = localorigin.restore_origin_backup(backup_root, sent['backupId'], running_procs=[])
        self.assertTrue(restored['ok'])
        self.assertEqual(restored['removedVersion'], 5)
        self.assertEqual(restored['restoredVersion'], 4)
        self.assertFalse(Path(sent['writtenDir']).exists())

        after_restore = localorigin.read_origin_slot(vodka_root, 'SARC0002', FAKE_KEYS)
        self.assertEqual(after_restore['version'], 4)
        self.assertEqual(after_restore['jsav'], orig_jsav)


if __name__ == '__main__':
    unittest.main()
