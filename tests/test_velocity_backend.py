import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))

import backends
import garlic
import velocity


class VelocityBackendTests(unittest.TestCase):
    def test_default_config_enables_velocity_failover(self):
        g = garlic.Garlic('https://garlicsaves.com', 'gsp_fake_test_key_123456')
        rt = backends.build_runtime({}, g)
        self.assertTrue(rt['cfg']['velocity']['enabled'])
        self.assertEqual(rt['cfg']['velocity']['url'], velocity.DEFAULT_BASE_URL)
        ids = [c['id'] for c in rt['chain']]
        self.assertEqual(ids, ['garlic', 'velocity'])
        self.assertIsInstance(rt['crypto'], backends.ChainCrypto)
        self.assertTrue(rt['crypto_ready'])
        self.assertTrue(rt['keys_ready'])

    def test_merge_settings_velocity_primary_and_disable(self):
        cur = backends.read_config({})
        m = backends.merge_settings(cur, {'primary': 'velocity', 'velocity': {'enabled': True, 'url': 'https://api.vty.dev'}})
        self.assertEqual(m['primary'], 'velocity')
        with self.assertRaises(ValueError):
            backends.merge_settings(cur, {'primary': 'velocity', 'velocity': {'enabled': False}})
        off = backends.merge_settings(cur, {'primary': 'garlic', 'velocity': {'enabled': False}})
        self.assertFalse(off['velocity']['enabled'])

    def test_chain_crypto_fails_over_from_garlic_to_velocity(self):
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / 'out'
            img = Path(td) / 'sdimg_SAVEDATASARC0001'
            img.write_bytes(b'fake-image')

            g = garlic.Garlic('https://garlicsaves.com', 'gsp_fake_test_key_123456')
            rt = backends.build_runtime({}, g)

            def fake_vel_decrypt(image_path, dest, **_kw):
                folder = Path(dest) / 'sdimg_SAVEDATASARC0001'
                folder.mkdir(parents=True, exist_ok=True)
                (folder / 'SARC0001').write_bytes(b'JSAV_OK')
                return str(folder)

            with mock.patch.object(g, 'decrypt', side_effect=garlic.FreeQueueClosed(503)), \
                 mock.patch.object(rt['velocity'], 'decrypt', side_effect=fake_vel_decrypt):
                got = rt['crypto'].decrypt(str(img), str(out_dir))

            self.assertTrue((Path(got) / 'SARC0001').is_file())
            self.assertEqual(rt['crypto'].failovers['decrypt'], 1)
            self.assertEqual(rt['crypto'].last_used[0], 'velocity')


if __name__ == '__main__':
    unittest.main()
