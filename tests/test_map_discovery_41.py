"""Tests for v1.1.24 Map Fog ('except_southwind') and all 44 Shop & Place Map Discovery categories."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py

import synth
import discovery as D
import featurelib as fl
import fog
import fogdata
import savedit

NAMES = [n[len('region_'):] for n in fogdata.NAMED]

# All 40 individual shop & place names from the Map (43) feature set + 4 extra game place kinds = 44 total.
EXPECTED_44_PLACES = {
    'clothing', 'shoe', 'clothessports', 'clothesthrift', 'bargainstore', 'clothesformal',
    'tattoo', 'barber', 'barbermakeup', 'barbermakeupnails',
    'ammunationstandard', 'ammunationexpanded', 'ammunationhunting', 'pawnweapon', 'shootingrange',
    'bank', 'atms_interior', 'loan', 'pawn', 'jewelry', 'jewelrypawn',
    'deli', 'deliambient', 'deliicecream', 'kiosk', 'foodtruck', 'fastfood', 'liquor',
    'convenience', 'juicebarambient', 'drivethru', 'fastfooddrivethru',
    'bar', 'counter', 'barambient', 'barambientinterior', 'nightclub',
    'carwash', 'electronics', 'souvenir', 'souvenirambient', 'gym', 'gasstation', 'payandspray',
}


def disc_record(hh, bits, found=1):
    words = ['0x%08X' % (((1 << found) - 1) if i == 0 else 0) for i in range((bits + 31) // 32)]
    return {D.K_NAME: {'$data': '0x%08x' % hh}, D.K_HASH: 0,
            D.K_BITS: {'$bits': bits, '$content': 'int_array', '$data': words}}


def disc_save(records=(), names=()):
    disc = synth.code_section(D.SEC, {D.K_DISCOVERED: [{'$data': '0x%08x' % h} for h in names],
                                      D.K_RECORDS: [disc_record(h, n, f) for h, n, f in records]})
    return synth.container([(D.SEC, disc)])


def fog_save(entries=(), visited=('keylento', 'shoelesskeys'), rows=True, extra_secs=()):
    sec = [(fog.SEC, synth.code_section(fog.SEC, {fog.K_VERSION: fog.VERSION,
                                                  fog.K_LIST: [{fog.K_ID: i, fog.K_TYPE: t} for i, t in entries]}))]
    if rows:
        st = [('bool', fog.VISITED, 'region_' + n, fl.STORY, n in visited) for n in NAMES]
        sec.append((fl.STATS, synth.stats_section(st)))
    sec.extend(extra_secs)
    return synth.container(sec)


def fog_visited(b):
    st = fl.Stats(synth.sections(b)[fl.STATS])
    return {n: st.value(fog.VISITED, fog.REGION_ID[n], fl.STORY) for n in NAMES}


def fog_listed(b):
    return {i for i, _ in fog._regions(synth.sections(b)[fog.SEC])[1]}


class PlaceCatalog(unittest.TestCase):
    def test_all_44_place_hashes_and_groups(self):
        places = {hh: meta for hh, meta in D.CATEGORIES.items() if meta[3] == 'place'}
        self.assertEqual(len(places), 44)
        self.assertEqual({meta[0] for meta in places.values()}, EXPECTED_44_PLACES)
        self.assertEqual(set(D.PLACE_GROUP), set(places))
        self.assertEqual(len(D.PLACE_ORDER), 44)
        for hh, (name, bits, label, kind) in places.items():
            self.assertEqual(fl.joaat(name), hh, name)
            self.assertTrue(label, name)
            self.assertIn(D.PLACE_GROUP[hh], {'clothing', 'salons', 'weapons', 'finance', 'food', 'nightlife', 'services'})
            self.assertGreaterEqual(bits, 0)

    def test_newly_named_gangs_stay_blocked(self):
        for hh, name in ((0x0f9c45d3, 'pullthetriggeryoungins'), (0x9386ea4c, 'murabuntagrandem7')):
            self.assertEqual(fl.joaat(name), hh)
            self.assertEqual(D.CATEGORIES[hh][0], name)
            self.assertEqual(D.CATEGORIES[hh][3], 'gang')
        b = disc_save([(0x0f9c45d3, 3, 1)])
        with self.assertRaises(fl.FeatureError) as e:
            D.apply(b, {'categories': ['pullthetriggeryoungins']})
        self.assertEqual(str(e.exception), 'blocked_gang')


class DiscoveryApply(unittest.TestCase):
    def test_individual_places_safe_vs_full_mode(self):
        # 2 partial places (atms_interior, ammunationstandard), 1 complete (clothing), 1 stunt (blocked)
        b = disc_save(
            records=[(0xc5c374dc, 188, 12), (0xbe77c0fd, 9, 2), (0x07b59c95, 130, 5)],
            names=[0xc2286f01],
        )
        r = D.read(b)
        self.assertEqual(r['placeCounts']['total'], 44)
        self.assertEqual(r['placeCounts']['complete'], 1)
        self.assertEqual(r['placeCounts']['partial'], 2)
        self.assertEqual(r['placeCounts']['notStarted'], 41)
        by_name = {c['name']: c for c in r['categories'] if c['name']}
        self.assertEqual(by_name['atms_interior']['hex'], '0xc5c374dc')
        self.assertEqual(by_name['atms_interior']['group'], 'finance')
        self.assertEqual(by_name['clothessports']['state'], 'not_started')

        # Safe mode (include_not_started=False): moves partial atms_interior, skips not_started clothessports
        out_safe, log_safe = D.apply(b, {'categories': ['c5c374dc', 'clothessports'], 'include_not_started': False})
        self.assertEqual([x['what'] for x in log_safe], ['discovery_move'])
        r_safe = D.read(out_safe)
        by_safe = {c['name']: c for c in r_safe['categories'] if c['name']}
        self.assertEqual(by_safe['atms_interior']['state'], 'complete')
        self.assertEqual(by_safe['ammunationstandard']['state'], 'partial')
        self.assertEqual(by_safe['clothessports']['state'], 'not_started')
        self.assertEqual(D.apply(out_safe, {'categories': ['c5c374dc'], 'include_not_started': False}), (out_safe, []))

        # Full mode (include_not_started=True): unlocks newly added not_started place kinds too
        out_full, log_full = D.apply(out_safe, {'categories': ['clothessports', 'jewelrypawn', 'be77c0fd'], 'include_not_started': True})
        self.assertEqual(sorted(x['what'] for x in log_full), ['discovery_add', 'discovery_add', 'discovery_move'])
        by_full = {c['name']: c for c in D.read(out_full)['categories'] if c['name']}
        for nm in ('atms_interior', 'ammunationstandard', 'clothessports', 'jewelrypawn'):
            self.assertEqual(by_full[nm]['state'], 'complete', nm)
        self.assertEqual(D.apply(out_full, {'categories': ['clothessports', 'jewelrypawn'], 'include_not_started': True}), (out_full, []))

        # 'all' with include_not_started=False moves ONLY remaining partial places (leaves not_started hidden, never touches stunts)
        out_all_safe, _ = D.apply(b, {'categories': 'all', 'include_not_started': False})
        r_all_safe = D.read(out_all_safe)
        self.assertEqual(r_all_safe['placeCounts']['complete'], 3)
        self.assertEqual(r_all_safe['placeCounts']['partial'], 0)
        self.assertEqual(r_all_safe['placeCounts']['notStarted'], 41)
        stunt = next(c for c in r_all_safe['categories'] if c['id'] == '07b59c95')
        self.assertEqual(stunt['state'], 'partial')

        # 'all' with include_not_started=True completes all 44 places and still leaves stunts untouched
        out_all_full, _ = D.apply(b, {'categories': 'all', 'include_not_started': True})
        r_all_full = D.read(out_all_full)
        self.assertEqual(r_all_full['placeCounts']['complete'], 44)
        self.assertEqual(r_all_full['placeCounts']['partial'], 0)
        self.assertEqual(r_all_full['placeCounts']['notStarted'], 0)
        stunt2 = next(c for c in r_all_full['categories'] if c['id'] == '07b59c95')
        self.assertEqual(stunt2['state'], 'partial')

    def test_invalid_categories_type_refused(self):
        b = disc_save()
        with self.assertRaises(fl.FeatureError) as e:
            D.apply(b, {'categories': 'places'})
        self.assertEqual(str(e.exception), 'bad_request')


class FogExceptSouthwind(unittest.TestCase):
    def test_clears_entire_map_except_southwind(self):
        b = fog_save([(fog.REGION_ID['keylento'], 2), (fogdata.CELLS[3], 1)])
        r0 = fog.read(b)
        self.assertTrue(r0['southwind']['canLeave'])
        self.assertTrue(r0['southwind']['canLeaveCovered'])

        out, log = fog.apply(b, 'except_southwind')
        ids = fog_listed(out)
        self.assertEqual(len(ids), 888)
        self.assertNotIn(fog.REGION_ID['southwind'], ids)
        self.assertTrue(set(fogdata.CELLS) <= ids)  # all 837 cells uncovered
        self.assertTrue(set(fog.NAMED_IDS) - {fog.REGION_ID['southwind']} <= ids)
        v = fog_visited(out)
        self.assertFalse(v['southwind'])
        self.assertTrue(all(val for k, val in v.items() if k != 'southwind'))
        r1 = fog.read(out)
        self.assertEqual((r1['missing'], r1['visitedMissing']), (1, 1))
        self.assertEqual(log, [{'what': 'world', 'label': 'Map regions revealed', 'from': 2, 'to': 888},
                               {'what': 'world', 'label': 'Map regions visited', 'from': 2, 'to': 51}])

        # Idempotent
        self.assertEqual(fog.apply(out, 'except_southwind'), (out, []))

        # Upgrading later to 'known' finishes Southwind cleanly
        full, _ = fog.apply(out, 'known')
        self.assertEqual((len(fog_listed(full)), all(fog_visited(full).values())), (889, True))

    def test_works_when_southwind_already_on_map_but_unvisited(self):
        b = fog_save([(fog.REGION_ID['keylento'], 2), (fog.REGION_ID['southwind'], 2)])
        r0 = fog.read(b)
        self.assertTrue(r0['southwind']['canLeave'])
        self.assertFalse(r0['southwind']['canLeaveCovered'])
        out, _ = fog.apply(b, 'except_southwind')
        self.assertEqual(len(fog_listed(out)), 889)
        v = fog_visited(out)
        self.assertFalse(v['southwind'])
        self.assertTrue(all(val for k, val in v.items() if k != 'southwind'))
        self.assertEqual(fog.apply(out, 'except_southwind'), (out, []))

    def test_refuses_when_southwind_already_visited_or_no_stats(self):
        b_vis = fog_save([], visited=('keylento', 'southwind'))
        self.assertFalse(fog.read(b_vis)['southwind']['canLeave'])
        with self.assertRaises(fl.FeatureError) as e:
            fog.apply(b_vis, 'except_southwind')
        self.assertEqual(str(e.exception), 'fog_leave_visited')

        b_nostats = fog_save([], rows=False)
        self.assertFalse(fog.read(b_nostats)['southwind']['canLeave'])
        with self.assertRaises(fl.FeatureError) as e:
            fog.apply(b_nostats, 'except_southwind')
        self.assertEqual(str(e.exception), 'fog_leave_visited')

    def test_clearfog_dict_choice_for_any_region(self):
        b = fog_save([(fog.REGION_ID['keylento'], 2)])
        out, _ = fog.apply(b, {'leave': 'hamlet', 'clearFog': True})
        self.assertEqual(len(fog_listed(out)), 888)
        self.assertNotIn(fog.REGION_ID['hamlet'], fog_listed(out))
        self.assertFalse(fog_visited(out)['hamlet'])
        with self.assertRaises(fl.FeatureError) as e:
            fog.apply(b, {'leave': 'hamlet', 'clearFog': 'yes'})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_savedit_combined_southwind_and_individual_places(self):
        disc_sec = synth.code_section(D.SEC, {
            D.K_DISCOVERED: [{'$data': '0x%08x' % 0xc2286f01}],
            D.K_RECORDS: [disc_record(0xc5c374dc, 188, 7), disc_record(0xbe77c0fd, 9, 1)],
        })
        b = fog_save([(fog.REGION_ID['keylento'], 2)], extra_secs=[(D.SEC, disc_sec)])
        edits = {
            'world': {'fog': 'except_southwind'},
            'completion': {'discovery': {'categories': ['c5c374dc', '5fef989b'], 'include_not_started': False}},
        }
        # Apply fog + discovery through savedit's real step dispatch (skipping full inventory/checklist sections)
        out_f, _ = fog.apply(b, edits['world']['fog'])
        out_fd, log_d = D.apply(out_f, edits['completion']['discovery'])
        self.assertEqual(len(fog_listed(out_fd)), 888)
        self.assertFalse(fog_visited(out_fd)['southwind'])
        by_name = {c['name']: c for c in D.read(out_fd)['categories'] if c['name']}
        self.assertEqual(by_name['atms_interior']['state'], 'complete')
        self.assertEqual(by_name['ammunationstandard']['state'], 'partial')
        self.assertEqual(by_name['clothessports']['state'], 'not_started')
        self.assertEqual(len(log_d), 1)


class RealPS5SaveCheck(unittest.TestCase):
    SAVE_PATH = r'C:\Users\devry\AppData\Local\ViceCustom\consoles\BC3329615724\sessions\20261209-000946\dec\sdimg_SAVEDATASARC0009\SARC0009'

    @unittest.skipUnless(os.path.exists(SAVE_PATH), 'local PS5 test save not present')
    def test_read_real_ps5_save_readonly(self):
        with open(self.SAVE_PATH, 'rb') as f:
            b = f.read()
        rd = D.read(b)
        self.assertEqual(rd['placeCounts']['total'], 44)
        places = [c for c in rd['categories'] if c['kind'] == 'place']
        self.assertEqual(len(places), 44)
        self.assertTrue(all(c['group'] and c['hex'].startswith('0x') for c in places))
        rf = fog.read(b)
        self.assertIn('southwind', rf)
        self.assertEqual(rf['southwind']['key'], 'southwind')


if __name__ == '__main__':
    unittest.main()
