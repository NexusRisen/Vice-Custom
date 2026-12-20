import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

import avatarshare
import outfitshare
import showcase
import studio


class TestStudioBackend(unittest.TestCase):
    def test_local_manifest_and_all_10_scenes(self):
        with tempfile.TemporaryDirectory() as td:
            # Point remote base to unreachable localhost port so local website/studio fallback is exercised cleanly
            cfg = {'studio': {'base': 'http://127.0.0.1:1/studio/'}}
            mf = studio.manifest(cfg, cache_root=Path(td))
            self.assertTrue(mf['ok'])
            self.assertEqual(mf['format'], 'vice-custom-studio/1')
            self.assertEqual(len(mf['garages']), 5)
            self.assertEqual(len(mf['boutiques']), 5)
            for group in (mf['garages'], mf['boutiques']):
                for sc in group:
                    self.assertTrue(sc['url'].startswith('/api/studio/scene/scenes/'))
                    raw, ctype = studio.scene_bytes(cfg, sc['file'], cache_root=Path(td))
                    self.assertEqual(ctype, 'image/webp')
                    self.assertIsNotNone(raw)
                    self.assertEqual(raw[:4], b'RIFF')
                    self.assertEqual(raw[8:12], b'WEBP')
                    th, tctype = studio.scene_bytes(cfg, sc['thumb'], cache_root=Path(td))
                    self.assertEqual(tctype, 'image/webp')
                    self.assertIsNotNone(th)
                    self.assertEqual(th[:4], b'RIFF')

    def test_scene_and_render_allowlist_blocks_traversal(self):
        cfg = {'studio': {'base': 'http://127.0.0.1:1/studio/'}}
        for bad in ('../includes/db.php', 'scenes/../../secret.webp', 'scenes/bad.php', 'etc/passwd', ''):
            raw, ctype = studio.scene_bytes(cfg, bad)
            self.assertIsNone(raw)
            self.assertIsNone(ctype)
        for bad_img in ('../secret.webp', 'other/foo.webp', 'vehicles/a.png', 'vehicles/../../x.webp', ''):
            raw, ctype = studio.render_image_bytes(bad_img)
            self.assertIsNone(raw)
            self.assertIsNone(ctype)

    def test_wardrobe_boutique360_and_3d_figure_assets_and_wiring(self):
        for rel in (
            'clothes/fullbodysport_fr1_000_slim_ws00_full.webp',
            'clothes/fullbodysport_fr1_000_slim_ws00_full_spin.webp',
            'clothes/fullbodysport_mr1_000_slim_ws00_full.webp',
            'clothes/fullbodysport_mr1_000_slim_ws00_full_spin.webp',
        ):
            self.assertIsNotNone(studio.RENDER_REL_RE.match(rel), f'RENDER_REL_RE rejected {rel}')
        vcs = (ROOT / 'ui' / 'vcstudio.js').read_text(encoding='utf-8')
        v3 = (ROOT / 'ui' / 'viewer3d.js').read_text(encoding='utf-8')
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('CHAR_BASE_RENDER', vcs)
        self.assertIn('fullbodysport_fr1_000_slim_ws00_full', vcs)
        self.assertIn('fullbodysport_mr1_000_slim_ws00_full', vcs)
        self.assertIn('loadProceduralFigure(', v3)
        self.assertEqual(v3.count('loadProceduralFigure('), 1)
        self.assertIn('w3dPieceSpecs(', app)
        self.assertIn('Boutique 360', app)
        self.assertIn('3D Player Figure', app)


class TestAvatarShareParity(unittest.TestCase):
    def _sample_outfit(self, who='lucia'):
        return outfitshare.encode(who, [('11223344', '44e21c90'), ('55667788', '44e21c90')], 'cbe62f7c', 0)

    def test_round_trip_python(self):
        oc = self._sample_outfit('lucia')
        spec = {
            'character': 'lucia',
            'preset': 'mud_park_trailer',
            'presetName': 'Mud Park Party Girl',
            'parts': ['face', 'hair', 'body'],
            'skin': 'tan',
            'complexion': 'fair_mandy',
            'hairFrom': 'vicki',
            'shape': {'height': 0.25, 'muscle': -0.1},
            'outfitCode': oc,
            'scene': 'boutique_neon_lounge',
        }
        code = avatarshare.encode(spec)
        self.assertTrue(code.startswith('SGA1-L-'))
        dec = avatarshare.decode(code)
        self.assertEqual(dec['character'], 'lucia')
        self.assertEqual(dec['preset'], 'mud_park_trailer')
        self.assertEqual(dec['skin'], 'tan')
        self.assertEqual(dec['complexion'], 'fair_mandy')
        self.assertEqual(dec['hairFrom'], 'vicki')
        self.assertEqual(dec['shape'], {'height': 0.25, 'muscle': -0.1})
        self.assertEqual(dec['outfitCode'], oc)
        self.assertEqual(dec['scene'], 'boutique_neon_lounge')

    def test_checksum_and_validation_errors(self):
        code = avatarshare.encode({'character': 'jason', 'preset': 'cal', 'shape': {'muscle': 0.5}})
        self.assertTrue(code.startswith('SGA1-J-'))
        # Flip last character to trigger CRC-32 mismatch
        flipped = code[:-1] + ('A' if code[-1] != 'A' else 'B')
        with self.assertRaises(avatarshare.AvatarShareError):
            avatarshare.decode(flipped)
        # Empty build rejected
        with self.assertRaises(avatarshare.AvatarShareError):
            avatarshare.encode({'character': 'lucia'})
        # Character mismatch with outfit rejected
        with self.assertRaises(avatarshare.AvatarShareError):
            avatarshare.encode({'character': 'jason', 'preset': 'cal', 'outfitCode': self._sample_outfit('lucia')})
        # Out of bounds slider rejected
        with self.assertRaises(avatarshare.AvatarShareError):
            avatarshare.encode({'character': 'lucia', 'shape': {'muscle': 9.9}})

    def test_cross_language_python_and_node_parity(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node not installed')
        spec = {
            'character': 'lucia',
            'preset': 'mud_park_trailer',
            'presetName': 'Trailer Mud Girl',
            'parts': ['face', 'hair', 'body'],
            'skin': 'lat',
            'shape': {'height': 0.15, 'weight': -0.2},
            'scene': 'boutique_luxury',
        }
        py_code = avatarshare.encode(spec)
        js_script = f"""
        const av = require({json.dumps(str(ROOT / 'ui' / 'avatarshare.js'))});
        const dec = av.decode({json.dumps(py_code)});
        const re = av.encode(dec);
        console.log(JSON.stringify({{dec, re}}));
        """
        proc = subprocess.run([node, '-e', js_script], capture_output=True, text=True, check=True)
        res = json.loads(proc.stdout)
        self.assertEqual(res['re'], py_code)
        self.assertEqual(res['dec']['preset'], 'mud_park_trailer')
        self.assertEqual(res['dec']['shape'], {'height': 0.15, 'weight': -0.2})


class TestShowcaseAvatarValidation(unittest.TestCase):
    def test_va_code_normalization(self):
        self.assertEqual(showcase.normalize_code('va-ab23-cd45'), 'VA-AB23-CD45')
        self.assertEqual(showcase.normalize_code('VAAB23CD45'), 'VA-AB23-CD45')
        self.assertEqual(showcase.normalize_code('vo-1234-5678'), 'VO-1234-5678')
        self.assertEqual(showcase.normalize_code('vv-1234-5678'), 'VV-1234-5678')
        self.assertEqual(showcase.normalize_code('vc-1234-5678'), 'VC-1234-5678')
        self.assertIsNone(showcase.normalize_code('VX-1234-5678'))

    def test_publish_rejects_bad_avatar_locally(self):
        res = showcase.publish({}, lambda **kw: None, {'kind': 'avatar', 'payload': 'SGA1-L-notvalid'})
        self.assertFalse(res['ok'])
        self.assertIn('Avatar code did not pass local check', res['error'])


if __name__ == '__main__':
    unittest.main()
