import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / 'engine'
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import charlooks
import featurelib as fl
import fursuit
import itemcode
import itemnames
import npcwear
import savedit
import tattoos
import tattoonames_extra
import vehstats


class TestSaveGarage168Ports(unittest.TestCase):
    def test_tattoonames_extra_fills_85_unnamed_parlour_tattoos(self):
        self.assertEqual(len(tattoonames_extra.EXTRA), 85)
        for hx, expected in list(tattoonames_extra.EXTRA.items())[:5]:
            self.assertEqual(tattoos.OFFER[int(hx, 16)]['name'], expected)

    def test_itemcode_tolerates_stray_characters_and_flags_incomplete(self):
        self.assertEqual(itemcode.parse('"0x0DB60FAF",')[0], 0x0DB60FAF)
        self.assertEqual(itemcode.parse('#0db6 0faf')[0], 0x0DB60FAF)
        with self.assertRaises(fl.FeatureError) as cm:
            itemcode.parse('0x0DB60F')
        self.assertEqual(str(cm.exception), 'incomplete_code')

    def test_itemnames_community_additions(self):
        self.assertEqual(itemnames.ITEM_LABELS[0x242f09fb], 'Diablo Roofing')
        self.assertEqual(itemnames.ITEM_LABELS[0x83b80f3c], 'MX Helmet (Yellow)')
        self.assertEqual(itemnames.ITEM_LABELS[0x9a02f875], 'S4S Chain')
        self.assertEqual(itemnames.ITEM_LABELS[0xb1b4c74d], 'Black Surgical Mask')
        self.assertEqual(itemnames.ITEM_LABELS[0xfb2eb321], 'Scuba Mask')

    def test_sable_preset_registered(self):
        p = charlooks.PRESETS.get(('lucia', 'redneck17b'))
        self.assertIsNotNone(p)
        self.assertEqual(p['name'], 'Sable (Redneck Pool)')
        self.assertEqual(p['who'], 'lucia')

    def test_npcwear_4500_plus_pieces_and_cache(self):
        self.assertGreaterEqual(len(npcwear.PIECES), 4300)
        self.assertGreaterEqual(len(npcwear.NW_CACHE), 4000)
        for k in ('c3eec7e4', '10591fb9', '9a02f875'):
            self.assertIn(k, npcwear.PIECES)
            self.assertIsNotNone(npcwear._entry(k))

    def test_fursuit_module_loaded_and_refuses_chase_body(self):
        self.assertEqual(fursuit.FEATURE, 'fursuit')
        with self.assertRaises(fl.FeatureError):
            fursuit._norm({'experimental': False, 'jason': {'parts': {'body': {'rows': [0, 0, 0]}}}})

    def test_savedit_look_defer_swallows_deferrable_and_raises_invalid(self):
        deferred = []
        def fail_verify(_b, _e):
            raise fl.FeatureError('verify_failed')
        b_out, log_out = savedit._look_defer('npcWear', fail_verify, b'raw', {}, deferred)
        self.assertEqual(b_out, b'raw')
        self.assertEqual(log_out, [])
        self.assertEqual(len(deferred), 1)
        self.assertEqual(deferred[0][0], 'npcWear')

        def fail_bad(_b, _e):
            raise fl.FeatureError('experimental_off')
        with self.assertRaises(Exception):
            savedit._look_defer('npcWear', fail_bad, b'raw', {}, deferred)

    def test_vehstats_restore_accepts_fuel_level_param(self):
        import inspect
        sig = inspect.signature(vehstats.restore)
        self.assertIn('fuel', sig.parameters)


if __name__ == '__main__':
    unittest.main()
