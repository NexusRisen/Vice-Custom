"""Tests for vehstats.py, per-car condition & radio edits, and fleet-wide car tools (Repair, Fuel, Clean, Bigger trunk, Radio)."""
import pathlib
import struct
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'engine'))

import featurelib as fl
import garage as G
import money as M
import test_garage_upgrades as tu
import vehstats as vst

J = M.joaat


def street_record(model_hash, fuel=0.35, dirt=0.72, damaged=True, plate=b'VIC CUS '):
    """Build a valid street-form vehicle record (header (len, 0, 10, 1) + tags 2..9 + end marker)."""
    hdr = bytearray(42)
    struct.pack_into('<IIII', hdr, 0, 0, 0, 10, 1)
    struct.pack_into('<I', hdr, 16, model_hash)
    struct.pack_into('<I', hdr, 20, model_hash)
    struct.pack_into('<IIII', hdr, 26, 1, 8, 0, 1)                # Tag-1 TLV header: tag=1, len=8, flag=0, wc=1
    words = struct.pack('<I', 0x05f7b77f)                         # Engine Upgrade Stage 4
    tlvs = [
        (2, struct.pack('<IIII', 0x10, 1, 0x3f800000, 0x3f800000) if damaged else vst.REPAIRED[2], 0),
        (3, struct.pack('<II', 1, 0xe7a4b1f5) if damaged else vst.REPAIRED[3], 1),
        (4, struct.pack('<II', 1, 0x12345678) if damaged else vst.REPAIRED[4], 1),
        (5, struct.pack('<fII', fuel, 0, 0), 1),
        (6, struct.pack('<IIf', 0, vst.DIRT_DEF, dirt), 0),
        (7, plate[:8], 0),
        (8, struct.pack('<IIf', 1, 0xabcdef01, 0.4) if damaged else vst.REPAIRED[8], 0),
        (9, struct.pack('<II', 1, 0x22222222) if damaged else vst.REPAIRED[9], 0),
    ]
    body = bytearray(hdr) + words
    for tag, data, flag in tlvs:
        body += struct.pack('<III', tag, len(data), flag) + data
    body += struct.pack('<III', 0xffffffff, 0, 0)
    struct.pack_into('<I', body, 0, len(body))
    return bytes(body)


def garage_save_with_street_parked_and_bike():
    """Save holding a street-record Toros (damaged/dirty/low fuel, 6-slot trunk), parked Thrax (2-slot native trunk,
    dollar repair cost), and parked SFB1000 motorcycle (0 native trunk: must be skipped by biggerTrunkAll!)."""
    b = tu._make_garage_save([
        {'model': 'toros', 'spot': 0, 'key': 0x1001, 'kids': [(G.S_TRUNK, G.TRUNK_ITEM[6])]},
        {'model': 'thrax', 'spot': 1, 'key': 0x1002},
        {'model': 'sfb1000', 'spot': 2, 'key': 0x1003},
    ])
    s = fl.Save(b)
    # Put a street-form record on Toros (record index 0)
    vt = s.text(G.SEC_VEH)
    recs = fl.payload(vt, G.SEC_VEH)[G.K_RECORDS]
    mh0 = G._record_model(bytes(recs[0][G.K_REC_BYTES]['$data']))
    sraw = street_record(mh0, fuel=0.25, dirt=0.80, damaged=True)
    vt2, _ = G._write_record_edits(vt, recs, (), (), raws=[{'index': 0, 'raw': sraw}])
    s.set_text(G.SEC_VEH, vt2)
    # Give both Toros and parked Thrax a dollar RepairCosts (750 and 420)
    t = s.text(G.SEC_INV)
    v = G._view(t)
    t2, _ = G._write_veh_col(t, v, G.V_REPAIR, [(v['vehicles'][0], 0, 750), (v['vehicles'][1], 0, 420)])
    s.set_text(G.SEC_INV, t2)
    return s.build()


class VehStatsUnit(unittest.TestCase):
    def test_condition_and_restore(self):
        raw = street_record(0x12345678, fuel=0.30, dirt=0.65, damaged=True)
        tl = G.record_tlvs(raw)
        self.assertIsNotNone(tl)
        c = vst.condition(raw, tl)
        self.assertEqual(c['damaged'], True)
        self.assertAlmostEqual(c['fuel'], 0.30, places=3)
        self.assertAlmostEqual(c['dirt'], 0.65, places=3)
        self.assertEqual(vst.perf(G.record_words(raw))['engine'], 4)

        fixed = vst.restore(raw, tl, repair=True, refuel=True, clean=True)
        c2 = vst.condition(fixed, G.record_tlvs(fixed))
        self.assertEqual(c2, {'fuel': 1.0, 'dirt': 0.0, 'damaged': False})
        self.assertEqual(struct.unpack_from('<I', fixed, 0)[0], len(fixed))
        self.assertEqual(vst.restore(fixed, G.record_tlvs(fixed), repair=True, refuel=True, clean=True), fixed)

    def test_repair_cost_bounds(self):
        self.assertIsNone(vst.repair_cost(0))
        self.assertEqual(vst.repair_cost(785), 785)
        self.assertIsNone(vst.repair_cost(289560590))
        self.assertIsNone(vst.repair_cost(True))


class GarageFleetAndRadio(unittest.TestCase):
    def test_radio_catalog_has_all_19_featured_stations(self):
        feat = [x['label'] for x in G.CAR_RADIO_CATALOG if x['featured']]
        self.assertEqual(len(feat), 19)
        for name in ('Emotion 98.3', 'Back Country Radio', 'The Chamber 106.6', 'Dirty South Classics',
                     'Flash FM', 'Honey FM', 'Kaleidoscope FM', 'Leonida Jazz Radio', 'Radio La Ola',
                     'Stockyard FM', 'Symphony FM', 'The Wipe', 'VCRR', 'Vice City FM', 'V-Rock',
                     'WKTT', 'Worldwide FM', 'The Vault Radio', 'Media Player'):
            self.assertIn(name, feat)
        self.assertIn(0, G.CAR_RADIO_BY_HASH)

    def test_per_car_and_fleet_actions(self):
        b = garage_save_with_street_parked_and_bike()
        r0 = G.read(b)
        by0 = {v['key']: v for v in r0['vehicles']}
        toros0, thrax0, bike0 = by0['00001001'], by0['00001002'], by0['00001003']
        self.assertTrue(toros0['conditionEdit'])
        self.assertTrue(toros0['condition']['damaged'])
        self.assertAlmostEqual(toros0['condition']['fuel'], 0.25, places=2)
        self.assertAlmostEqual(toros0['condition']['dirt'], 0.80, places=2)
        self.assertEqual(toros0['repairCost'], 750)
        self.assertEqual(thrax0['repairCost'], 420)
        self.assertFalse(thrax0['conditionEdit'])
        self.assertEqual(r0['fleet']['damagedCount'], 2)
        self.assertEqual(r0['fleet']['lowFuelCount'], 1)
        self.assertEqual(r0['fleet']['dirtyCount'], 1)
        self.assertEqual(r0['fleet']['biggerTrunkCount'], 2)       # Toros + Thrax only; motorcycle skipped!

        vrock = fl.hexid(J('radio_v_rock'))
        out, log = G.apply(b, {'fleet': {'repairAll': True, 'refuelAll': True, 'cleanAll': True,
                                         'biggerTrunkAll': True, 'radioAll': vrock}})
        r1 = G.read(out)
        by1 = {v['key']: v for v in r1['vehicles']}
        self.assertEqual(by1['00001001']['condition'], {'fuel': 1.0, 'dirt': 0.0, 'damaged': False})
        self.assertIsNone(by1['00001001']['repairCost'])
        self.assertIsNone(by1['00001002']['repairCost'])
        self.assertEqual(by1['00001001']['trunk']['size'], 10)
        self.assertEqual(by1['00001002']['trunk']['size'], 10)
        self.assertEqual(by1['00001003']['trunk']['size'], 0)      # motorcycle safely untouched!
        for k in ('00001001', '00001002', '00001003'):
            self.assertEqual(by1[k]['radio'], vrock)
            self.assertEqual(by1[k]['radioLabel'], 'V-Rock')
        self.assertEqual(r1['fleet']['damagedCount'], 0)
        self.assertEqual(r1['fleet']['biggerTrunkCount'], 0)

        # Idempotent second apply
        out2, log2 = G.apply(out, {'fleet': {'repairAll': True, 'refuelAll': True, 'cleanAll': True,
                                             'biggerTrunkAll': True, 'radioAll': vrock}})
        self.assertEqual((out2, log2), (out, []))

        # Per-car radio switch to Emotion 98.3 and then Radio Off
        emo = fl.hexid(J('radio_emotion'))
        out3, _ = G.apply(out, {'radios': [{'guid': by1['00001001']['guid'], 'station': emo}]})
        self.assertEqual(G.read(out3)['vehicles'][0]['radioLabel'], 'Emotion 98.3')
        self.assertEqual(G.read(out3)['vehicles'][1]['radioLabel'], 'V-Rock')
        out4, _ = G.apply(out3, {'radios': [{'guid': by1['00001001']['guid'], 'station': '00000000'}]})
        self.assertEqual(G.read(out4)['vehicles'][0]['radioLabel'], 'Radio Off')


if __name__ == '__main__':
    unittest.main()
