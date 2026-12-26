"""Unit tests for ImHex-style engine/hexview.py (JSAV regions, wildcard search, entropy, patching, validation)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))

import hexview
import synth


class HexViewTests(unittest.TestCase):
    def setUp(self):
        self.save = synth.container([
            (0x0635cbd9, b'{"$0x7a47cb05":{"$0x0635cbd9":{"cash":12345}}}'),
            (0x9653b39d, b'{"$0x7a47cb05":{"$0x9653b39d":{"vest":150}}}'),
        ])

    def test_parse_jsav_regions(self):
        info = hexview.parse_regions(self.save)
        self.assertEqual(info['format'], 'JSAV')
        self.assertEqual(info['sections'], 2)
        names = [r['name'] for r in info['regions']]
        self.assertTrue(any('JSAV Header' in n for n in names))
        self.assertIn('Stats', names)
        self.assertIn('PlayerAppearance', names)

    def test_search_hex_wildcards_and_text(self):
        res_hex = hexview.search(self.save, '4A 53 ?? 56', mode='hex')
        self.assertEqual(res_hex['count'], 1)
        self.assertEqual(res_hex['matches'][0]['offset'], 0)

        res_txt = hexview.search(self.save, '12345', mode='text')
        self.assertEqual(res_txt['count'], 1)
        self.assertEqual(res_txt['matches'][0]['region'], 'Stats')

    def test_patch_and_validate_catches_broken_json(self):
        idx = self.save.index(b'12345')
        patched, changed = hexview.apply_patches(self.save, [{'offset': idx, 'bytes': '39 39 39 39 39'}])
        self.assertEqual(changed, 5)
        self.assertIn(b'99999', patched)
        self.assertTrue(hexview.validate_bytes(patched, is_main=True)['valid'])

        # Breaking JSON syntax must be flagged
        bad, _ = hexview.apply_patches(self.save, [{'offset': idx, 'bytes': '7D 7D'}])
        chk = hexview.validate_bytes(bad, is_main=True)
        self.assertFalse(chk['valid'])
        self.assertTrue(any('Broken JSON' in w for w in chk['warnings']))

        # Breaking JSAV magic must be flagged
        bad_hdr, _ = hexview.apply_patches(self.save, [{'offset': 0, 'bytes': '00 00'}])
        chk2 = hexview.validate_bytes(bad_hdr, is_main=True)
        self.assertFalse(chk2['valid'])

    def test_entropy_profile(self):
        ent = hexview.entropy_profile(self.save, bins=32)
        self.assertGreater(len(ent['bins']), 0)
        self.assertIn('ascii', ent['classes'])


if __name__ == '__main__':
    unittest.main()
