"""Tests for v1.66.0 ported features: npcwear, eyecolour, assetcache/models3d disk cache, qr.js, and UI safety/rail wiring."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import assetcache  # noqa: E402
import charlooks as L  # noqa: E402
import copyedits  # noqa: E402
import eyecolour  # noqa: E402
import featurelib as fl  # noqa: E402
import models3d  # noqa: E402
import npcwear  # noqa: E402
import savedit  # noqa: E402

REAL_SAVE = ROOT / 'data' / 'decrypted-edits' / '336354e19285a69728ea7e4f' / 'dec' / 'sdimg_SAVEDATASARC0009' / 'SARC0009'


class AssetCacheTests(unittest.TestCase):
    def test_enabled_and_safe_rel(self):
        self.assertFalse(assetcache.enabled({}))
        self.assertFalse(assetcache.enabled({'models3d': {}}))
        self.assertFalse(assetcache.enabled({'models3d': {'cache': 'yes'}}))
        self.assertTrue(assetcache.enabled({'models3d': {'cache': True}}))
        self.assertEqual(assetcache.safe_rel('manifest.json'), 'manifest.json')
        self.assertEqual(assetcache.safe_rel('garage/36f2d2cf/body.glb'), 'garage/36f2d2cf/body.glb')
        for bad in ('../secret.json', 'a/../b.glb', '.hidden.glb', 'a/.env.json', 'foo.exe', '/abs/a.glb', 'a\\b.glb'):
            self.assertIsNone(assetcache.safe_rel(bad), bad)

    def test_get_caches_and_refreshes_json(self):
        with tempfile.TemporaryDirectory() as td:
            calls = []

            def fake_fetch(url, dest):
                calls.append(url)
                dest.write_bytes(b'{"v":%d}' % len(calls))
                return True

            # Non-HTTPS upstream is refused
            self.assertIsNone(assetcache.get(td, 'manifest.json', 'http://evil.example/', fetcher=fake_fetch))
            self.assertEqual(calls, [])

            # First hit fetches; second hit serves from disk without fetching
            raw1, ct1 = assetcache.get(td, 'manifest.json', 'https://vicecustom.net/assets3d/', fetcher=fake_fetch)
            self.assertEqual((raw1, ct1), (b'{"v":1}', 'application/json'))
            raw2, _ = assetcache.get(td, 'manifest.json', 'https://vicecustom.net/assets3d/', fetcher=fake_fetch)
            self.assertEqual(raw2, b'{"v":1}')
            self.assertEqual(len(calls), 1)

            # Stale .json (> 7 days) refreshes automatically
            p = Path(td) / 'manifest.json'
            old = time.time() - assetcache.REFRESH_LISTS - 60
            os.utime(p, (old, old))
            raw3, _ = assetcache.get(td, 'manifest.json', 'https://vicecustom.net/assets3d/', fetcher=fake_fetch)
            self.assertEqual(raw3, b'{"v":2}')
            self.assertEqual(len(calls), 2)

    def test_fetch_pins_https_on_redirects(self):
        src = (ROOT / 'engine' / 'assetcache.py').read_text('utf-8')
        self.assertIn("'--proto', '=https', '--proto-redir', '=https'", src)

    def test_models3d_index_and_six_meta_disk_cache(self):
        cfg = {'models3d': {'cache': True, 'six': True}}
        idx = models3d.index(cfg, 'http://127.0.0.1:8787/assets3d-local/')
        self.assertEqual(idx['assets']['base'], 'http://127.0.0.1:8787/assets3d-local/')
        self.assertTrue(idx['assets']['cache'])
        # Invalid local_base is ignored
        idx_bad = models3d.index(cfg, 'https://evil.example/assets3d-local/')
        self.assertEqual(idx_bad['assets']['base'], models3d.DEFAULT_ASSETS)
        self.assertNotIn('cache', idx_bad['assets'])

        # six_meta caches validated JSON under cache_root/six
        sample_meta = next(iter(models3d.SIX_META_FILES))
        with tempfile.TemporaryDirectory() as td:
            hits = []

            def fake_get(url, proxy):
                hits.append(url)
                return b'{"ok":true}'

            b1 = models3d.six_meta(cfg, sample_meta, get=fake_get, cache_root=Path(td))
            b2 = models3d.six_meta(cfg, sample_meta, get=fake_get, cache_root=Path(td))
            self.assertEqual(b1, b'{"ok":true}')
            self.assertEqual(b2, b'{"ok":true}')
            self.assertEqual(len(hits), 1)


@unittest.skipUnless(REAL_SAVE.is_file(), 'Real test save SARC0009 not present')
class NpcWearAndEyeColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = REAL_SAVE.read_bytes()

    def test_npcwear_apply_idempotent_and_refusals(self):
        r = npcwear.read(self.save)
        self.assertTrue(r['jason']['on'])
        self.assertTrue(r['lucia']['on'])
        self.assertEqual(len(r['jason']['offer']), 5)
        self.assertEqual(len(r['lucia']['offer']), 6)

        # Experimental gate & validation refusals
        for edit, code in (
            ({'jason': {'kits': [['c3eec7e4', '44e21c90']]}}, 'experimental_off'),
            ({'experimental': True, 'jason': {'kits': [['deadbeef', '44e21c90']]}}, 'not_allowed'),
            ({'experimental': True, 'lucia': {'kits': [['c3eec7e4', '44e21c90']]}}, 'not_compatible'),
            ({'experimental': True, 'lucia': {'kits': [['10591fb9', '44e21c90'], ['d59862c3', '44e21c90']]}}, 'slot_clash'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                npcwear.apply(self.save, edit)
            self.assertEqual(str(e.exception), code, edit)

        # Apply through savedit + idempotent second call
        edit = {
            'experimental': True,
            'jason': {'kits': [['c3eec7e4', '44e21c90'], ['9a02f875', '44e21c90']]},
            'lucia': {'kits': [['10591fb9', '44e21c90'], ['4d64dcd4', '44e21c90']]},
        }
        out, log = savedit.apply(self.save, {'npcWear': edit})
        self.assertEqual(len(log), 2)
        self.assertEqual(npcwear.apply(out, edit), (out, []))
        r2 = npcwear.read(out)
        self.assertIn('c3eec7e4', r2['jason']['worn'])
        self.assertIn('9a02f875', r2['jason']['worn'])
        self.assertIn('10591fb9', r2['lucia']['worn'])
        self.assertIn('4d64dcd4', r2['lucia']['worn'])
        self.assertEqual(copyedits.count({'npcWear': edit}), 4)

    def test_eyecolour_apply_revert_and_refusals(self):
        r = eyecolour.read(self.save)
        self.assertTrue(r['lucia']['on'])
        self.assertTrue(r['jason']['on'])
        orig_lucia = r['lucia']['current']

        for edit, code in (
            ({'lucia': {'kit': '56fa904d'}}, 'experimental_off'),
            ({'experimental': True, 'lucia': {'kit': 'deadbeef'}}, 'not_allowed'),
            ({'experimental': True, 'jason': {'kit': '56fa904d'}}, 'not_compatible'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                eyecolour.apply(self.save, edit)
            self.assertEqual(str(e.exception), code, edit)

        # Swap Lucia to community-confirmed Blue, verify idempotent, then revert back
        out, log = savedit.apply(self.save, {'eyeColour': {'experimental': True, 'lucia': {'kit': '56fa904d'}}})
        self.assertEqual(eyecolour.read(out)['lucia']['current'], '56fa904d')
        self.assertEqual(len(log), 1)
        self.assertEqual(eyecolour.apply(out, {'experimental': True, 'lucia': {'kit': '56fa904d'}}), (out, []))
        reverted, _ = eyecolour.apply(out, {'experimental': True, 'lucia': {'kit': orig_lucia}})
        self.assertEqual(eyecolour.read(reverted)['lucia']['current'], orig_lucia)
        self.assertEqual(copyedits.count({'eyeColour': {'experimental': True, 'lucia': {'kit': '56fa904d'}}}), 1)


class UiAndQrTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_qr_generator_svg(self):
        script = r"""
const fs = require('node:fs');
const assert = require('node:assert/strict');
global.window = {};
eval(fs.readFileSync(process.argv[1], 'utf8'));
assert.equal(typeof window.SGQR.svg, 'function');
const s1 = window.SGQR.svg('https://garlicsaves.com/activate?code=ABCD-1234', 'Sign in QR');
assert.ok(s1.startsWith('<svg ') && s1.includes('class="qr"') && s1.includes('aria-label="Sign in QR"'));
const s2 = window.SGQR.svg('http://192.168.1.42:8787/', 'LAN QR');
assert.ok(s2.startsWith('<svg ') && s2.includes('<path '));
assert.equal(window.SGQR.svg('x'.repeat(250), 'Too long'), '');
"""
        r = subprocess.run(['node', '-e', script, str(ROOT / 'ui' / 'qr.js')], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_ui_markers_and_clean_branding(self):
        app = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        self.assertIn('<script defer src="qr.js"></script>', html)
        self.assertIn('id="foot-qr"', html)
        for marker in (
            'function lanQr(', 'window.SGQR', 'function cryptoRail(', 'if (!c) return \'\';',
            'Don’t delete your only copy unless you are sure you can send back.',
            'Chapter 5 “Bird in the Hand” warning:',
            'function nwMain(', 'function ecMain(', 'data-act="wd-nw-toggle"', 'data-act="wd-ec-pick"',
            'npcWear:', 'eyeColour:',
        ):
            self.assertIn(marker, app)


if __name__ == '__main__':
    unittest.main()
