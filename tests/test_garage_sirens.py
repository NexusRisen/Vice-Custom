"""Roof light bar, police markers, and full customization controls (engine/garage.py sirens + UI workshop)."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401
import test_garage_upgrades as tu
import copyedits
import featurelib as fl
import garage
import garagepolice as gp
import money

ROOT = pathlib.Path(__file__).resolve().parent.parent
J = money.joaat
BAR_01 = 0x5d95d924
BAR_02 = 0xb7ec0dd7
BAR_03 = 0xe858eeb0


class SirenCatalog(unittest.TestCase):
    def test_roof_bars_match_joaat_and_contain_no_tracker(self):
        self.assertEqual(len(gp.ROOF_BARS), 5)
        for h, name, label in gp.ROOF_BARS:
            self.assertEqual(h, J(name), name)
            self.assertTrue(label)
            self.assertNotIn(h, garage.TRACKER_WORDS)
            self.assertNotIn(h, garage.TRACKER_ITEMS)


class SirenEdits(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': (0x11111111, BAR_02, 0x22222222) + gp.POLICE_MARKERS},
            {'model': 'chavosxs', 'spot': 1, 'key': 0x1002, 'words': (0x33333333, 0x44444444)},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_read_reports_sirens_and_bars(self):
        r = garage.read(self.b)
        self.assertEqual(len(r['sirens']['options']), 5)
        pol = self.car(self.b, '00001001')
        civ = self.car(self.b, '00001002')
        self.assertTrue(pol['sirenEdit'])
        self.assertEqual(pol['siren']['bar'], '%08x' % BAR_02)
        self.assertTrue(pol['siren']['markers'])
        self.assertTrue(pol['siren']['policeModel'])
        self.assertTrue(civ['sirenEdit'])
        self.assertIsNone(civ['siren']['bar'])
        self.assertFalse(civ['siren']['markers'])
        self.assertFalse(civ['siren']['policeModel'])

    def test_swap_remove_inject_and_idempotency(self):
        # Swap bar in place on buffalo6
        out1, log1 = garage.apply(self.b, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]})
        self.assertEqual(len(log1), 1)
        self.assertEqual(log1[0]['step'], 'sirens')
        self.assertEqual(self.car(out1, '00001001')['siren']['bar'], '%08x' % BAR_01)
        self.assertTrue(self.car(out1, '00001001')['siren']['markers'])
        # Idempotent re-apply
        self.assertEqual(garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}), (out1, []))
        # Remove bar + clear markers
        out2, _ = garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': None, 'markers': False}]})
        c2 = self.car(out2, '00001001')
        self.assertIsNone(c2['siren']['bar'])
        self.assertFalse(c2['siren']['markers'])
        # Inject bar + markers onto civilian car
        out3, _ = garage.apply(out2, {'experimental': True, 'sirens': [{'key': '00001002', 'bar': '%08x' % BAR_03, 'markers': True}]})
        c3 = self.car(out3, '00001002')
        self.assertEqual(c3['siren']['bar'], '%08x' % BAR_03)
        self.assertTrue(c3['siren']['markers'])
        self.assertIsNone(c3['trackerKind'])

    def test_refusals_and_copyedits_count(self):
        for choice, code in (
            ({'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}, 'experimental_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': '12345678'}]}, 'unknown_siren_bar'),
            ({'experimental': True, 'sirens': [{'key': '00001001'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '0000beef', 'bar': None}]}, 'stale_item'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': None}, {'key': '00001001', 'markers': False}]}, 'bad_request'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)
        self.assertEqual(copyedits.count({'garage': {'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}}), 1)


class OwnerAndConfigParts(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': (0x11111111, BAR_02, 0x22222222) + gp.POLICE_MARKERS},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_register_owner_in_place_and_idempotent(self):
        self.assertIsNone(self.car(self.b, '00001001')['owner'])
        out1, log1 = garage.apply(self.b, {'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(self.car(out1, '00001001')['owner'], 'jason')
        self.assertEqual(log1[0]['step'], 'owner')
        self.assertEqual(garage.apply(out1, {'owners': [{'key': '00001001', 'owner': 'jason'}]}), (out1, []))
        out2, _ = garage.apply(out1, {'owners': [{'key': '00001001', 'owner': 'lucia'}]})
        self.assertEqual(self.car(out2, '00001001')['owner'], 'lucia')
        out3, _ = garage.apply(out2, {'owners': [{'key': '00001001', 'owner': None}]})
        self.assertIsNone(self.car(out3, '00001001')['owner'])
        self.assertEqual(copyedits.count({'garage': {'owners': [{'key': '00001001', 'owner': 'jason'}]}}), 1)

    def test_custom_config_parts_build_strips_trackers_and_uses_base_spec(self):
        parts = ('11111111', '%08x' % BAR_02, '41c9fac3', 'bcd8a25f', '3a402c7e')
        req = garage._choice({'experimental': True, 'add': [{'model': '57a536c6', 'police': True, 'parts': list(parts), 'owner': 'jason'}]})
        self.assertEqual(req['add'][0]['owner'], garage.OWNER_JASON)
        self.assertNotIn(0x41c9fac3, req['add'][0]['parts'])
        self.assertNotIn(garage.ADVANCED_TRACKER, req['add'][0]['parts'])
        self.assertNotIn(garage.INTEGRATED_TRACKER, req['add'][0]['parts'])
        d = garage._custom_parts_build(0x57a536c6, req['add'][0]['parts'])
        self.assertEqual(d['spec'], J('lowline_base_spec'))
        self.assertEqual(d['words'], 2)
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'add': [{'model': '57a536c6', 'police': True, 'parts': ['11111111']}]})
        self.assertEqual(str(e.exception), 'experimental_only')

    def test_fire_ems_adds_support_character_ownership_and_base_spec(self):
        # Brigade (plain fire look), Pumper (config 0), Ambulance (config 4) all add without experimental, 0 trackers, and register owner
        cases = (
            ({'model': '5a9ec131', 'police': True, 'owner': 'jason'}, garage.OWNER_JASON, J('brigade_base_spec'), 0x5a9ec131),
            ({'model': '65bca221', 'police': True, 'variant': '3ae0c98b', 'owner': 'lucia'}, garage.OWNER_LUCIA, J('firetruk2_base_spec'), 0x65bca221),
            ({'model': '45d56ada', 'police': True, 'variant': 'f0c2ed76', 'owner': 'jason'}, garage.OWNER_JASON, J('ambulance_base_spec'), 0x45d56ada),
        )
        for add_item, expected_owner, expected_spec, mh in cases:
            s = fl.Save(self.b)
            v = garage._view(s.text(money.SEC_INV))
            ctx = garage._context(s, v)
            req = garage._choice({'add': [add_item]})
            self.assertFalse(req['experimental'])
            gives, adds = garage._plan(req, v, ctx)
            rows, recs, _objects = garage._build(v, ctx, gives, adds)
            veh = [r for r in rows if r['list'] == 2]
            self.assertEqual(len(veh), 1, add_item)
            self.assertEqual(veh[0][garage.V_OWNER] & 0xffffffff, expected_owner)
            (key, d, _plate), = recs
            raw, _crc = garage._record_raw_bytes(d, key=key)
            self.assertEqual(d['spec'], expected_spec)
            self.assertFalse(set(garage.record_words(raw)) & set(garage.TRACKER_WORDS))


class CustomizationUIWiring(unittest.TestCase):
    def test_ui_and_viewer_hooks(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        v3 = (ROOT / 'ui' / 'viewer3d.js').read_text(encoding='utf-8')
        for s in ('function gaSirenCtl(', 'function gaVisualModsCtl(', 'function gaOwnerCtl(', 'function gpTargetBar(',
                  'data-ga-siren-bar', 'data-ga-siren-markers', 'data-ga-mod-slot', 'data-ga-owner=', 'data-ga-pick-owner=',
                  'data-gp-sel="target-garage"', 'data-gp-sel="target-owner"', 'data-act="ga-pol-inject-cfg"',
                  'data-act="ge-inject-cfg"', 'data-act="ga-mod-rand"', 'data-act="ga-mod-stock"', 'data-act="ga-siren-reset"',
                  'data-act="ge-rand"', 'data-gp-sel="pattern"', 'data-gp-sel="audio"', 'data-ge-sel="pattern"',
                  'Auto body shop ready'):
            self.assertIn(s, app)
        for s in ('setSirenPattern(', 'setSirenAudio('):
            self.assertIn(s, v3)
        self.assertNotIn('\u2014', v3)


if __name__ == '__main__':
    unittest.main()
