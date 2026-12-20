"""The roof light bar of police cars and the character a car is registered to (engine/garage.py LIGHTS AND SIREN and
OWNERS, pull request #132 by NexusRisen, both experimental), and the page's controls for them."""
import pathlib
import struct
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
POLICE_WORDS = (0x11111111, BAR_02, 0x22222222) + gp.POLICE_MARKERS


class SirenCatalog(unittest.TestCase):
    def test_roof_bars_are_the_games_and_no_tracker(self):
        self.assertEqual(len(gp.ROOF_BARS), 5)
        import garagepolicevariants as gpv
        used = {n for v in gpv.VARIANTS for n in v['roof_bar']}
        for h, name in gp.ROOF_BARS:
            self.assertEqual(h, J(name), name)
            self.assertIn(name, used)                       # every bar is one a game configuration uses
            self.assertNotIn(h, garage.TRACKER_WORDS)
            self.assertNotIn(h, garage.TRACKER_ITEMS)
            self.assertNotIn(h, gp.POLICE_MARKERS)


class SirenEdits(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': POLICE_WORDS},
            {'model': 'chavosxs', 'spot': 1, 'key': 0x1002, 'words': (0x33333333, 0x44444444)},
            {'model': 'buffalo6', 'spot': 2, 'key': 0x1003, 'words': (0x55555555, 0x66666666)},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_read_offers_police_cars_only(self):
        r = garage.read(self.b)
        self.assertEqual([o['name'] for o in r['sirens']['options']], [n for _h, n in gp.ROOF_BARS])
        self.assertTrue(r['sirens']['experimental'])
        pol = self.car(self.b, '00001001')
        self.assertTrue(pol['sirenEdit'])
        self.assertEqual(pol['siren'], {'bar': '%08x' % BAR_02, 'barName': 'cmn_siren_roofbar1_02', 'livery': None,
                                        'lights': None, 'sound': '%08x' % gp.POLICE_MARKERS[1]})
        for key in ('00001002', '00001003'):                # a civilian model, and a police model's civilian build
            c = self.car(self.b, key)
            self.assertFalse(c['sirenEdit'])
            self.assertEqual(c['sirenWhy'], 'not_police')
            self.assertIsNone(c['siren'])

    def test_swap_remove_and_idempotent(self):
        out1, log1 = garage.apply(self.b, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]})
        self.assertEqual([x['step'] for x in log1], ['sirens'])
        self.assertTrue(log1[0]['experimental'])
        words = garage.record_words(garage._record_raw(fl.payload(fl.Save(out1).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS][0]))
        self.assertEqual(tuple(words), (0x11111111, BAR_01, 0x22222222) + gp.POLICE_MARKERS)   # in the old bar's place
        self.assertEqual(garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}), (out1, []))
        out2, _ = garage.apply(out1, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': None}]})
        c2 = self.car(out2, '00001001')
        self.assertIsNone(c2['siren']['bar'])
        self.assertTrue(c2['sirenEdit'])                    # still a patrol car's record (its markers)
        out3, _ = garage.apply(out2, {'experimental': True, 'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_03}]})
        self.assertEqual(self.car(out3, '00001001')['siren']['bar'], '%08x' % BAR_03)
        self.assertIsNone(self.car(out3, '00001001')['trackerKind'])

    def test_refusals(self):
        for choice, code in (
            ({'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}, 'experimental_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': '12345678'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001'}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': None, 'markers': False}]}, 'bad_request'),
            ({'experimental': True, 'sirens': [{'key': '0000beef', 'bar': None}]}, 'stale_item'),
            ({'experimental': True, 'sirens': [{'key': '00001002', 'bar': '%08x' % BAR_01}]}, 'read_only'),
            ({'experimental': True, 'sirens': [{'key': '00001003', 'bar': '%08x' % BAR_01}]}, 'read_only'),
            ({'experimental': True, 'sirens': [{'key': '00001001', 'bar': None}, {'key': '00001001', 'bar': None}]}, 'bad_request'),
        ):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)
        self.assertEqual(copyedits.count({'garage': {'sirens': [{'key': '00001001', 'bar': '%08x' % BAR_01}]}}), 1)

    def test_on_an_added_police_car(self):
        base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])
        s = fl.Save(base)
        v = garage._view(s.text(money.SEC_INV))
        ctx = garage._context(s, v)
        req = garage._choice({'add': [{'model': '%08x' % J('buffalo6'), 'police': True, 'siren': {'bar': '%08x' % BAR_01}}],
                              'experimental': True})
        gives, adds = garage._plan(req, v, ctx)
        _rows, recs, _objects = garage._build(v, ctx, gives, adds)
        (key, d, _plate), = recs
        raw, _crc = garage._record_raw_bytes(d, key=key)
        words = garage.record_words(raw)
        self.assertIn(BAR_01, words)
        self.assertNotIn(BAR_02, words)
        self.assertFalse(set(words) & set(garage.TRACKER_WORDS))
        for add, exp, code in (({'model': '%08x' % J('buffalo6'), 'police': True, 'siren': {'bar': None}}, False, 'experimental_only'),
                               ({'model': '%08x' % J('chavosxs'), 'siren': {'bar': None}}, True, 'bad_request'),
                               ({'model': '%08x' % J('lowline'), 'police': True, 'parts': ['11111111']}, True, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage._choice({'add': [add], 'experimental': exp})
            self.assertEqual(str(e.exception), code, add)


class Owners(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([{'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': POLICE_WORDS}])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_in_place_and_idempotent(self):
        c = self.car(self.b, '00001001')
        self.assertIsNone(c['owner'])
        self.assertTrue(c['ownerEdit'])
        # Owners work without experimental: True
        out1, log1 = garage.apply(self.b, {'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(self.car(out1, '00001001')['owner'], 'jason')
        self.assertEqual(log1[0]['step'], 'owner')
        self.assertEqual(garage.apply(out1, {'owners': [{'key': '00001001', 'owner': 'jason'}]}), (out1, []))
        out2, _ = garage.apply(out1, {'owners': [{'key': '00001001', 'owner': 'lucia'}]})
        self.assertEqual(self.car(out2, '00001001')['owner'], 'lucia')
        out3, _ = garage.apply(out2, {'owners': [{'key': '00001001', 'owner': None}]})
        self.assertIsNone(self.car(out3, '00001001')['owner'])
        self.assertEqual(fl.Save(out3).text(money.SEC_INV), fl.Save(self.b).text(money.SEC_INV))   # as it was
        self.assertEqual(copyedits.count({'garage': {'owners': [{'key': '00001001', 'owner': 'jason'}]}}), 1)

    def test_refusals(self):
        for choice, code in (({'owners': [{'key': '00001001', 'owner': 'franklin'}]}, 'bad_request'),
                             ({'owners': [{'key': '00001001', 'owner': 'jason', 'x': 1}]}, 'bad_request'),
                             ({'owners': [{'key': '0000beef', 'owner': 'jason'}]}, 'stale_item'),
                             ({'add': [{'model': '%08x' % J('chavosxs'), 'owner': 'trevor'}]}, 'bad_request'),
                             ({'replace': [{'key': '00001001', 'model': '%08x' % J('chavosxs'), 'owner': 'michael'}]}, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)

    def test_never_over_a_value_the_game_doesnt_write(self):
        s = fl.Save(self.b)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        r = v['vehicles'][0]
        k = b'"%s":' % garage.K_VEH.encode()
        vs = t.index(k, money._main(t, 0)) + len(k)
        cols = {kk: a for kk, a, _z in fl.members(t, vs)}
        t = fl.typed_set(t, cols[garage.V_OWNER], r['pos'], b'0', b'-1')
        s.set_text(money.SEC_INV, t)
        b = s.build()
        self.assertFalse(self.car(b, '00001001')['ownerEdit'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'read_only')

    def test_on_an_add(self):
        s = fl.Save(self.b)
        v = garage._view(s.text(money.SEC_INV))
        ctx = garage._context(s, v)
        for owner, want in (('jason', garage.OWNER_JASON), ('lucia', garage.OWNER_LUCIA), (None, 0)):
            add = dict({'model': '%08x' % J('chavosxs')}, **({'owner': owner} if owner else {}))
            req = garage._choice({'add': [add]})
            gives, adds = garage._plan(req, v, ctx)
            rows, _recs, _objects = garage._build(v, ctx, gives, adds)
            (row,) = [r for r in rows if r['list'] == 2]
            self.assertEqual(row[garage.V_OWNER] & garage.M32, want)
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'add': [{'model': '%08x' % J('chavosxs'), 'edition': True, 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_on_replace_and_shared(self):
        import test_vehicle_share as tvs
        b = tvs.with_compendium(self.b)
        # Replace without experimental sets owner on the replacement vehicle
        out_r, log_r = garage.apply(b, {'replace': [{'key': '00001001', 'model': '%08x' % J('chavosxs'), 'owner': 'jason'}]})
        replaced = [v for v in garage.read(out_r)['vehicles'] if v['model'] == '%08x' % J('chavosxs')]
        self.assertEqual(len(replaced), 1)
        self.assertEqual(replaced[0]['owner'], 'jason')
        self.assertTrue(any(e.get('step') == 'vehicle' and e.get('owner') == 'jason' for e in log_r))
        # Direct add without experimental sets owner on the added vehicle
        out_a, log_a = garage.apply(b, {'add': [{'model': '%08x' % J('chavosxs'), 'owner': 'lucia'}]})
        added_plain = [v for v in garage.read(out_a)['vehicles'] if v['model'] == '%08x' % J('chavosxs')]
        self.assertEqual(len(added_plain), 1)
        self.assertEqual(added_plain[0]['owner'], 'lucia')
        self.assertTrue(any(e.get('step') == 'vehicle' and e.get('owner') == 'lucia' for e in log_a))
        # Shared vehicle import (add and replace) sets owner and passes _verify_shared
        import vehicleshare
        exp = vehicleshare.export(b, '00001001')
        free = next(sp['id'] for sp in garage.read(b)['spots'] if sp['free'] and not sp['experimental'])
        prev = vehicleshare.preview(b, exp['car'], {'spot': free}, owner='lucia')
        self.assertIsNone(prev['refused'])
        self.assertIsNotNone(prev['trial'])
        self.assertNotIn('refused', prev['trial'])
        out_s, log_s = garage.apply(b, {'experimental': True, 'shared': [{'code': exp['code'], 'spot': free, 'owner': 'lucia'}]})
        added = next(v for v in garage.read(out_s)['vehicles'] if v['spotId'] == free)
        self.assertEqual(added['owner'], 'lucia')
        self.assertTrue(any(e.get('step') == 'shared' and e.get('owner') == 'lucia' for e in log_s))
        # Same shared car + same owner is idempotent; different owner in same spot is spot_taken
        self.assertEqual(garage.apply(out_s, {'experimental': True, 'shared': [{'code': exp['code'], 'spot': free, 'owner': 'lucia'}]}), (out_s, []))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(out_s, {'experimental': True, 'shared': [{'code': exp['code'], 'spot': free, 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'spot_taken')
        # Shared car replacing a parked vehicle sets owner too
        out_sr, _ = garage.apply(b, {'experimental': True, 'shared': [{'code': exp['code'], 'replace': '00001001', 'owner': 'jason'}]})
        spot0 = self.car(b, '00001001')['spotId']
        self.assertEqual(next(v for v in garage.read(out_sr)['vehicles'] if v['spotId'] == spot0)['owner'], 'jason')

    def test_edition_and_non_garage_cars_are_read_only(self):
        import test_garage_remove as tr
        import test_vehicle_share as tvs
        b = tvs.with_compendium(self.b)
        # An added edition car stands in exclusive storage with V_PROP + V_PARK set: it must NOT be owner-editable
        ed_mh = next(mh for mh in garage.EDITIONS if mh not in garage.EDITION_EXPERIMENTAL)
        out_ed, _ = garage.apply(b, {'add': [{'model': '%08x' % ed_mh, 'edition': True, 'record': 'donor'}]})
        ed = next(v for v in garage.read(out_ed)['vehicles'] if v['where'] == 'exclusive')
        self.assertFalse(ed['ownerEdit'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(out_ed, {'owners': [{'key': 'guid:' + ed['guid'], 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'read_only')
        # A personal/pool storage car with lingering V_PROP + V_PARK must ALSO be read_only
        b_st = tr._make_phone_save([
            {'model': 'ganado', 'storage': 'personal', 'key': 0x2003, 'serial': 0x990003, 'owner': garage.OWNER_JASON},
        ])
        s = fl.Save(b_st)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        r = next(x for x in v['vehicles'] if x['cols'][garage.V_KEY] & garage.M32 == 0x2003)
        gar_prop = next(x['cols'][garage.V_PROP] for x in v['vehicles'] if x['cols'][garage.V_PROP])
        vs = t.index(b'"%s":' % garage.K_VEH.encode(), money._main(t, 0)) + len(garage.K_VEH) + 3
        cols = {kk: a for kk, a, _z in fl.members(t, vs)}
        t = fl.typed_set(t, cols[garage.V_PROP], r['pos'], garage._tok(r['cols'][garage.V_PROP]), garage._tok(gar_prop))
        t = fl.typed_set(t, cols[garage.V_PARK], r['pos'], garage._tok(r['cols'][garage.V_PARK]), garage._tok(garage._s32(garage.SPOT[0])))
        s.set_text(money.SEC_INV, t)
        b_st2 = s.build()
        c_st = self.car(b_st2, '00002003')
        self.assertEqual(c_st['where'], 'storage')
        self.assertFalse(c_st['ownerEdit'])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b_st2, {'owners': [{'key': '00002003', 'owner': 'lucia'}]})
        self.assertEqual(str(e.exception), 'read_only')

    def test_shared_record_key_cars_edit_by_guid(self):
        b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001},
            {'model': 'chavosxs', 'spot': 1, 'key': 0x1001},
        ])
        vs = garage.read(b)['vehicles']
        self.assertEqual(len(vs), 2)
        self.assertTrue(all(v['ownerEdit'] for v in vs))
        # By shared key fails cleanly with record_shared; by guid updates only that exact row
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'owners': [{'key': '00001001', 'owner': 'jason'}]})
        self.assertEqual(str(e.exception), 'record_shared')
        out, _ = garage.apply(b, {'owners': [{'key': 'guid:' + vs[1]['guid'], 'owner': 'lucia'}]})
        vs2 = garage.read(out)['vehicles']
        by_guid = {v['guid']: v for v in vs2}
        self.assertIsNone(by_guid[vs[0]['guid']]['owner'])
        self.assertEqual(by_guid[vs[1]['guid']]['owner'], 'lucia')


class PoliceKitConversion(unittest.TestCase):
    def setUp(self):
        self.b = tu._make_garage_save([
            {'model': 'buffalo6', 'spot': 0, 'key': 0x1001, 'words': (0x11111111, 0x22222222)},
            {'model': 'chavosxs', 'spot': 1, 'key': 0x1002, 'words': (0x33333333, 0x44444444)},
        ])

    def car(self, b, key):
        return next(v for v in garage.read(b)['vehicles'] if v['key'] == key)

    def test_convert_civilian_police_spec_car_full_hashes_and_revert(self):
        r = garage.read(self.b)
        self.assertEqual(len(r['policeKit']['roofBars']), 5)
        self.assertEqual(len(r['policeKit']['lightPatterns']), 7)
        c0 = self.car(self.b, '00001001')
        pk0 = c0['policeKit']
        self.assertTrue(pk0['editable'])
        self.assertTrue(pk0['hasPoliceSpec'])
        self.assertFalse(pk0['policeSpecActive'])
        self.assertFalse(pk0['current']['active'])
        self.assertIn('bullbar', pk0['equip'])
        self.assertIn('aerial', pk0['equip'])
        bb_hash = pk0['equip']['bullbar']['default']
        ae_hash = pk0['equip']['aerial']['default']
        liv_hash = pk0['liveries'][0]['hash']

        # Convert civilian '19 Buffalo to full police unit with real GTA VI hashes + police_spec
        choice = {'experimental': True, 'policeKit': [{
            'key': '00001001',
            'enable': True,
            'bar': '%08x' % BAR_02,
            'lights': '5603ac09',
            'sound': 'e98f6ca0',
            'markers': True,
            'livery': liv_hash,
            'policeSpec': True,
            'mods': {'bullbars': bb_hash, 'aerials': ae_hash},
        }]}
        out1, log1 = garage.apply(self.b, choice)
        self.assertTrue(any(e.get('step') == 'police_kit' for e in log1))
        c1 = self.car(out1, '00001001')
        pk1 = c1['policeKit']
        self.assertTrue(pk1['editable'])
        self.assertTrue(pk1['policeSpecActive'])
        self.assertTrue(pk1['current']['active'])
        self.assertEqual(pk1['current']['bar'], '%08x' % BAR_02)
        self.assertEqual(pk1['current']['lights'], '5603ac09')
        self.assertEqual(pk1['current']['sound'], 'e98f6ca0')
        self.assertTrue(pk1['current']['hasMarker'])
        self.assertEqual(pk1['current']['livery'], liv_hash)
        self.assertEqual(pk1['equip']['bullbar']['current'], bb_hash)
        self.assertEqual(pk1['equip']['aerial']['current'], ae_hash)
        self.assertIsNone(c1['trackerKind'])

        # Idempotent re-apply produces zero diff
        self.assertEqual(garage.apply(out1, choice), (out1, []))

        # Even while on police_spec, can swap roof bar & light pattern to State Trooper Blue without layout error
        out2, _ = garage.apply(out1, {'experimental': True, 'policeKit': [{
            'key': '00001001', 'bar': '%08x' % BAR_01, 'lights': '870403ea',
        }]})
        pk2 = self.car(out2, '00001001')['policeKit']
        self.assertEqual(pk2['current']['bar'], '%08x' % BAR_01)
        self.assertEqual(pk2['current']['lights'], '870403ea')
        self.assertTrue(pk2['policeSpecActive'])

        # Revert cleanly back to civilian (strips police hashes & restores base_spec)
        out3, _ = garage.apply(out2, {'experimental': True, 'policeKit': [{'key': '00001001', 'enable': False}]})
        pk3 = self.car(out3, '00001001')['policeKit']
        self.assertFalse(pk3['policeSpecActive'])
        self.assertFalse(pk3['current']['active'])
        self.assertIsNone(pk3['current']['bar'])
        self.assertIsNone(pk3['current']['lights'])
        self.assertIsNone(pk3['current']['sound'])
        self.assertFalse(pk3['current']['hasMarker'])

    def test_universal_civilian_car_hashes_and_refusals(self):
        c0 = self.car(self.b, '00001002')
        self.assertTrue(c0['policeKit']['editable'])
        self.assertFalse(c0['policeKit']['hasPoliceSpec'])
        # Requires experimental opt-in
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'policeKit': [{'key': '00001002', 'enable': True, 'bar': '%08x' % BAR_01}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        # Non-police-spec car refuses policeSpec=True cleanly
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'experimental': True, 'policeKit': [{'key': '00001002', 'policeSpec': True}]})
        self.assertEqual(str(e.exception), 'no_police_spec')
        # Rejects fake/unknown hashes
        for bad in (
            {'key': '00001002', 'bar': 'deadbeef'},
            {'key': '00001002', 'lights': 'deadbeef'},
            {'key': '00001002', 'sound': 'deadbeef'},
            {'key': '00001002', 'mods': {'bullbars': 'deadbeef'}},
        ):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, {'experimental': True, 'policeKit': [bad]})
            self.assertEqual(str(e.exception), 'bad_request', bad)
        # Writes real universal GTA VI police hashes into a non-police-spec car cleanly
        out, _ = garage.apply(self.b, {'experimental': True, 'policeKit': [{
            'key': '00001002', 'enable': True, 'bar': '%08x' % BAR_03, 'lights': 'eceabcd5', 'sound': 'e98f6ca0', 'markers': True,
        }]})
        pk = self.car(out, '00001002')['policeKit']
        self.assertTrue(pk['current']['active'])
        self.assertEqual(pk['current']['bar'], '%08x' % BAR_03)
        self.assertEqual(pk['current']['lights'], 'eceabcd5')
        self.assertEqual(pk['current']['sound'], 'e98f6ca0')
        self.assertTrue(pk['current']['hasMarker'])
        self.assertEqual(copyedits.count({'garage': {'policeKit': [{'key': '00001002', 'enable': True}]}}), 1)

    def test_non_police_vehicles_sync_inv_rows_survive_edits_and_share(self):
        import garagemods as gm
        import test_vehicle_share as tvs
        import vehicleshare as vs
        b0 = tvs.with_compendium(tu._make_garage_save([]))
        # Test three diverse non-police models: supercar (infernus2), exotic with roof lights (furia), pickup with bumper_f bullbar (contender)
        for name, rim_hex in (('infernus2', 'abb1e036'), ('furia', '82a28e34'), ('contender', '9f2e474b')):
            mh = J(name)
            b1, _ = garage.apply(b0, {'add': [{'model': fl.hexid(mh)}], 'experimental': True})
            c1 = next(v for v in garage.read(b1)['vehicles'] if v['model'] == fl.hexid(mh))
            key = c1['key']
            pk1 = c1['policeKit']
            self.assertTrue(pk1['editable'])
            self.assertFalse(pk1['hasPoliceSpec'])
            # All 5 universal GTA VI Police Issue rims are available on every non-police model with a rims slot
            self.assertEqual(len(pk1['equip']['policeRims']['options']), 5)
            mods_req = {ed['slot']: ed['default'] for ed in pk1['equip'].values()}
            mods_req['rims'] = rim_hex
            if name == 'contender':
                self.assertEqual(pk1['equip']['bullbar']['slot'], 'bumper_f')
            entry = {'key': key, 'enable': True, 'bar': '%08x' % BAR_02, 'lights': '5603ac09', 'sound': 'e98f6ca0',
                     'markers': True, 'mods': mods_req}
            b2, _ = garage.apply(b1, {'policeKit': [entry], 'experimental': True})
            # Verify SEC_INV shop item rows match every written equipment hash
            s2 = fl.Save(b2)
            v2 = garage._view(s2.text(garage.SEC_INV))
            recs2 = fl.payload(s2.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
            cm2 = garage._car_mods(v2, recs2)
            row2 = next(r for r in v2['vehicles'] if (r['cols'][garage.V_KEY] & garage.M32) == int(key, 16))
            for sl, part_hex in mods_req.items():
                want_it = gm.ITEM.get(int(part_hex, 16), 0)
                have_its = [k['item'] for k in cm2[row2['guid']]['slots'][sl]['rows']]
                self.assertEqual(have_its, [want_it] if want_it else [], (name, sl))
            # Verify subsequent plate, upgrade, owner, stance, and bulletproof edits preserve ALL police hashes
            c2 = self.car(b2, key)
            b3, _ = garage.apply(b2, {
                'plates': [{'key': key, 'from': c2['plate'] or '', 'to': 'VCP 911'}],
                'upgrades': [{'key': key, 'add': ['turbo']}],
                'owners': [{'key': key, 'owner': 'lucia'}],
                'stance': [{'key': key, 'set': {'suspension_all': -2}}],
                'bulletproof': [{'key': key, 'on': True}],
                'experimental': True,
            })
            c3 = self.car(b3, key)
            self.assertEqual(c3['policeKit']['current'], {
                'active': True, 'bar': '%08x' % BAR_02, 'lights': '5603ac09', 'sound': 'e98f6ca0',
                'hasMarker': True, 'hasRadio': True, 'livery': None,
            })
            self.assertEqual(c3['policeKit']['equip']['policeRims']['current'], rim_hex)
            # Verify vehicleshare export, export_with_edit, decode, catalogue_check, and re-import preserve police hashes
            exp = vs.export(b3, key)
            dec = vs.decode(exp['code'])
            vs.catalogue_check(dec)
            b4, _ = garage.apply(b0, {'shared': [{'code': exp['code']}], 'experimental': True})
            c4 = next(v for v in garage.read(b4)['vehicles'] if v['model'] == fl.hexid(mh))
            self.assertEqual(c4['policeKit']['current']['bar'], '%08x' % BAR_02)
            self.assertEqual(c4['policeKit']['equip']['policeRims']['current'], rim_hex)
            exp_stage = vs.export_with_edit(b1, key, {'policeKit': [entry]})
            self.assertIn('%08x' % BAR_02, vs.decode(exp_stage['code'])['words'])
            self.assertIn(rim_hex, vs.decode(exp_stage['code'])['words'])
            # Reverting clears police hashes AND removes the equipment shop rows cleanly
            b5, _ = garage.apply(b2, {'policeKit': [{'key': key, 'enable': False, 'mods': {sl: None for sl in mods_req}}],
                                      'experimental': True})
            c5 = self.car(b5, key)
            self.assertFalse(c5['policeKit']['current']['active'])
            self.assertIsNone(c5['policeKit']['equip']['policeRims']['current'])
            s5 = fl.Save(b5)
            v5 = garage._view(s5.text(garage.SEC_INV))
            recs5 = fl.payload(s5.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
            cm5 = garage._car_mods(v5, recs5)
            row5 = next(r for r in v5['vehicles'] if (r['cols'][garage.V_KEY] & garage.M32) == int(key, 16))
            for sl in mods_req:
                self.assertEqual(cm5[row5['guid']]['slots'][sl]['rows'], [], (name, sl))

    def test_add_new_non_police_car_with_police_kit_and_export_build(self):
        import test_vehicle_share as tvs
        import vehicleshare as vs
        b0 = tvs.with_compendium(tu._make_garage_save([]))
        mh = J('furia')
        eq = garage._equip_for_model(mh, ())
        pk_add = {'enable': True, 'bar': '%08x' % BAR_01, 'lights': '870403ea', 'sound': 'e98f6ca0', 'markers': True,
                  'mods': {'lights_roof': eq['roofLights']['default'], 'rims': 'e2da9594'}}
        out, log = garage.apply(b0, {'add': [{'model': fl.hexid(mh), 'policeKit': pk_add}], 'experimental': True})
        c = next(v for v in garage.read(out)['vehicles'] if v['model'] == fl.hexid(mh))
        self.assertTrue(c['policeKit']['current']['active'])
        self.assertEqual(c['policeKit']['current']['bar'], '%08x' % BAR_01)
        self.assertEqual(c['policeKit']['current']['lights'], '870403ea')
        self.assertEqual(c['policeKit']['equip']['policeRims']['current'], 'e2da9594')
        self.assertEqual(c['policeKit']['equip']['roofLights']['current'], eq['roofLights']['default'])
        self.assertTrue(any(e.get('policeKit') for e in log))
        eb = vs.export_build(b0, {'model': fl.hexid(mh), 'policeKit': pk_add})
        words = vs.decode(eb['code'])['words']
        self.assertIn('%08x' % BAR_01, words)
        self.assertIn('e2da9594', words)
        # Non-police model still refuses policeSpec=True on add
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(b0, {'add': [{'model': fl.hexid(mh), 'policeKit': {'policeSpec': True}}], 'experimental': True})
        self.assertEqual(str(ctx.exception), 'no_police_spec')

    def test_non_police_street_record_and_personal_car(self):
        import test_garage_remove as tgr
        # Street-form non-police vehicle record preserves conditionEdit & fuelEdit
        bs = tu._make_garage_save([{'model': 'infernus2', 'spot': 0, 'key': 0x2001, 'words': (0x11111111, 0x22222222), 'street': True}])
        bs2, _ = garage.apply(bs, {'policeKit': [{'key': '00002001', 'enable': True, 'bar': '%08x' % BAR_02,
                                                  'lights': '5603ac09', 'sound': 'e98f6ca0', 'markers': True}], 'experimental': True})
        cs2 = self.car(bs2, '00002001')
        self.assertTrue(cs2['policeKit']['current']['active'])
        self.assertTrue(cs2['conditionEdit'])
        self.assertTrue(cs2['fuelEdit'])
        # Personal non-police car (VEHICLE_STORAGE_PERSONAL) accepts Tag-1 hashes + Police Issue rims, logs cleanly, refuses policeSpec
        bp = tgr._make_phone_save([{'model': 'infernus2', 'key': 0x3001, 'storage': 'personal', 'words': (0x11111111, 0x22222222)}])
        bp2, lp2 = garage.apply(bp, {'policeKit': [{'key': '00003001', 'enable': True, 'bar': '%08x' % BAR_02,
                                                    'lights': '5603ac09', 'sound': 'e98f6ca0', 'markers': True,
                                                    'mods': {'rims': 'abb1e036'}}], 'experimental': True})
        cp2 = self.car(bp2, '00003001')
        self.assertTrue(cp2['policeKit']['current']['active'])
        self.assertEqual(cp2['policeKit']['equip']['policeRims']['current'], 'abb1e036')
        self.assertIn('personal vehicle', lp2[0]['label'])
        with self.assertRaises(fl.FeatureError) as ctx:
            garage.apply(bp, {'policeKit': [{'key': '00003001', 'policeSpec': True}], 'experimental': True})
        self.assertEqual(str(ctx.exception), 'read_only')

    def test_police_radio_hash_and_law_enforcement_with_character_owner(self):
        # 1. Non-police vehicle gets complete 3-part Police Core (scanner 0xbae6a806 + radio 0x4fd248b1 + siren sound)
        #    while registered to Lucia in the same edit, and strips all 3 cleanly on civilian revert
        b0 = tu._make_garage_save([{'model': 'infernus2', 'spot': 0, 'key': 0x4001, 'words': (0x11111111, 0x22222222)}])
        b1, _ = garage.apply(b0, {
            'policeKit': [{'key': '00004001', 'enable': True, 'bar': '%08x' % BAR_01,
                           'lights': '5603ac09', 'sound': 'e98f6ca0', 'markers': True}],
            'owners': [{'key': '00004001', 'owner': 'lucia'}],
            'experimental': True,
        })
        c1 = self.car(b1, '00004001')
        self.assertEqual(c1['owner'], 'lucia')
        self.assertTrue(c1['ownerEdit'])
        self.assertTrue(c1['policeKit']['current']['hasMarker'])
        self.assertTrue(c1['policeKit']['current']['hasRadio'])
        def words_of(b, key):
            recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
            rec = next(r for r in recs if (r[garage.K_REC_ID] & garage.M32) == int(key, 16))
            return garage.record_words(garage._record_raw(rec))
        w1 = words_of(b1, '00004001')
        self.assertIn(0xbae6a806, w1)
        self.assertIn(0x4fd248b1, w1)
        self.assertIn(0xe98f6ca0, w1)
        b2, _ = garage.apply(b1, {'policeKit': [{'key': '00004001', 'enable': False}], 'experimental': True})
        w2 = words_of(b2, '00004001')
        self.assertNotIn(0x4fd248b1, w2)
        self.assertNotIn(0xbae6a806, w2)
        self.assertEqual(self.car(b2, '00004001')['owner'], 'lucia')

        # 2. Native police_spec model (Bison 1800) activates Law Enforcement Mode (police_spec, NPC yield)
        #    AND stays registered to Jason, then switches to Lucia while keeping police_spec active
        bp0 = tu._make_garage_save([{'model': 'bison1800', 'spot': 0, 'key': 0x4002, 'words': (0x11111111, 0x22222222)}])
        bp1, _ = garage.apply(bp0, {
            'policeKit': [{'key': '00004002', 'enable': True, 'bar': '%08x' % BAR_02,
                           'lights': '5603ac09', 'sound': 'e98f6ca0', 'markers': True, 'policeSpec': True}],
            'owners': [{'key': '00004002', 'owner': 'jason'}],
            'experimental': True,
        })
        cp1 = self.car(bp1, '00004002')
        self.assertTrue(cp1['policeSpec'])
        self.assertTrue(cp1['policeKit']['policeSpecActive'])
        self.assertTrue(cp1['policeKit']['current']['hasRadio'])
        self.assertEqual(cp1['owner'], 'jason')
        self.assertTrue(cp1['ownerEdit'])
        bp2, _ = garage.apply(bp1, {'owners': [{'key': '00004002', 'owner': 'lucia'}]})
        cp2 = self.car(bp2, '00004002')
        self.assertTrue(cp2['policeSpec'])
        self.assertEqual(cp2['owner'], 'lucia')


class ThePage(unittest.TestCase):
    def test_controls_and_viewer(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        v3 = (ROOT / 'ui' / 'viewer3d.js').read_text(encoding='utf-8')
        for s in ('function gaSirenCtl(', 'function gaOwnerCtl(', 'function gpTargetBar(', 'data-ga-siren-bar',
                  'data-ga-owner=', 'data-ga-pick-owner=', 'data-ga-add-owner', 'data-ga-repl-owner=',
                  'data-act="ge-owner"', 'data-act="ge-owner-reset"', 'data-vsh="owner"', 'data-vsh-pending-owner=',
                  'data-gp-sel="target-garage"', 'data-gp-sel="target-owner"',
                  'data-act="ga-pol-add-config"', "gpSirenOpts(vw, 'gp', GP.busy)", "gpSirenOpts(vw, 'ge', GE.busy)",
                  "data-${pre}-sel=", 'Flashing lights: the light bar flashes while it is on.', 'lights: false, cfg: {}'):
            self.assertIn(s, app)
        # left out of 1.52.0: arbitrary configuration part lists, the police markers toggle, turning Experimental on
        # from a button, the fast strobe patterns
        for s in ('ge-inject-cfg', 'data-ga-siren-markers', 'data-act="ga-exp-on"', "parts: [...parts]", 'S.ga.exp = true'):
            self.assertNotIn(s, app)
        for s in ('setSirenPattern(', 'setSirenAudio('):
            self.assertIn(s, v3)
        for s in ("'strobe'", "'wigwag'"):
            self.assertNotIn(s, v3)
        self.assertNotIn('—', v3)

    def test_owner_does_not_require_experimental_in_ui(self):
        import shutil, subprocess
        if not shutil.which('node'):
            self.skipTest('Node.js is not installed')
        script = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8').replace(/\r\n/g, '\n');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const S = {drafts: {}, garage: {f: {
  catalogue: [{model: '11111111', name: 'chavosxs', label: 'Chavos XS', tag: 'garage_seen', class: 'Sedans', donor: {source: 'native'}}],
  properties: [], editionCars: [], standouts: [], vehicles: [{key: '00001001', ownerEdit: true, owner: null}], spots: [{id: 'aaaa0000:0'}]
}}, ga: {exp: false}};
const draftOf = f => S.drafts[f] ||= {};
const gaSirenOk = x => null;
const geModsOk = x => null;
const gaParsePlate = () => ({error: 'bad'});
const gaPlateText = () => '';
const gaBare = () => false;
const gaPickExp = () => false;
const gaTrunkExp = () => false;
const gaLooseId = v => v?.guid ? `guid:${v.guid}` : (v?.key || '');
const GA_EXP = new Set(['safehouse', 'impound']);
const gaTidy = () => {};
eval(
  take('  const gaDraft =', '  // a plate as read()') +
  take('  function gaIndex(G)', '  const gaCap =') +
  take('  function gaExpOff(file)', '  function gaReview(') + `
const g = gaDraft('f');
assert.equal(gaOwnerId('f', {key: '00001001', guid: '0000000000000001'}), '00001001');
S.garage.f.vehicles.push({key: '00001001', guid: '0000000000000002', ownerEdit: true, owner: null});
assert.equal(gaOwnerId('f', {key: '00001001', guid: '0000000000000002'}), 'guid:0000000000000002');
S.garage.f.vehicles.pop();
g.add['11111111:1'] = {uid: 1, model: '11111111', record: 'donor', owner: 'jason'};
g.owners['00001001'] = 'lucia';
g.replace['aaaa0000:0'] = {spot: 'aaaa0000:0', ident: '00001001', model: '11111111', owner: 'jason'};
assert.equal(gaNeedsExp('f'), false);
const e = gaEdit(g);
assert.equal(e.add[0].owner, 'jason');
assert.equal(e.owners[0].owner, 'lucia');
assert.equal(e.replace[0].owner, 'jason');
assert.equal(e.experimental, undefined);
gaExpOff('f');
assert.equal(g.add['11111111:1'].owner, 'jason');
assert.equal(g.owners['00001001'], 'lucia');
assert.equal(g.replace['aaaa0000:0'].owner, 'jason');
// Shared car owner round-trip via gaEdit + gaMerge
g.shared['s1'] = {uid: 's1', car: {model: '11111111'}, spot: 'aaaa0000:0', owner: 'lucia', label: 'Chavos XS'};
const e2 = gaEdit(g);
assert.equal(e2.shared[0].owner, 'lucia');
const d2 = {};
gaMerge(d2, e2, true);
assert.equal(Object.values(d2.garage.shared)[0].owner, 'lucia');
assert.equal(d2.garage.replace['00001001'].owner, 'jason');
assert.equal(Object.values(d2.garage.add)[0].owner, 'jason');
assert.equal(d2.garage.owners['00001001'], 'lucia');
`);
"""
        r = subprocess.run(['node', '-e', script, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
