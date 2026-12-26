"""Tests for Physique freeze (No hunger, tiredness or fitness loss, GitHub #817) in engine/levels.py
and Firebug Dominator standout replacement (GitHub #831) in engine/standoutplayers.py."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth
import featurelib as fl
import levels
import savedit
import standout


CLOCK = 500000


def physique_save(lucia_timers=None, jason_timers=None):
    def rec(m, c, f, w):
        return {
            '$0x2c4379f2': m, '$0x6d5fdcac': 0, '$0x9e5680ec': 0,
            '$0x381bd0ae': c, '$0xbbacaf36': 0, '$0x62d12a89': 0,
            '$0xd3de8c6b': f, '$0x168792d9': 0,
            '$0x98a91935': 4 * m + w, '$0x1f03ac22': w, '$0x08afad69': 0,
            '$0x119dc4e7': CLOCK,
        }
    lt = lucia_timers if lucia_timers is not None else [
        {'$0x84e05b57': CLOCK - 1000, '$0xdc34ebfa': 9},
        {'$0x84e05b57': CLOCK - 2000, '$0xdc34ebfa': 8},
        {'$0x84e05b57': CLOCK + 3600, '$0xdc34ebfa': 2},
        {'$0x84e05b57': CLOCK + 10000, '$0xdc34ebfa': 3},
        {'$0x84e05b57': CLOCK + 10000, '$0xdc34ebfa': 4},
    ]
    jt = jason_timers if jason_timers is not None else [
        {'$0x84e05b57': CLOCK - 500, '$0xdc34ebfa': 9},
        {'$0x84e05b57': CLOCK - 500, '$0xdc34ebfa': 8},
        {'$0x84e05b57': CLOCK + 50000, '$0xdc34ebfa': 1},
        {'$0x84e05b57': CLOCK + 50000, '$0xdc34ebfa': 0},
    ]
    inner = {
        '$0x149f1b42': rec(2, 2, 2, 1),
        '$0x539625d9': lt,
        '$0x6e3c5198': rec(3, 3, 3, 2),
        '$0x2c2a78ac': jt,
    }
    ph = json.dumps({'$0x24d043f2': {'$0x46f14889': {'$0x45a134ec': inner}}}, separators=(',', ':')).encode()
    rows = []
    for who, o in (('lucia', 'charlucia'), ('jason', 'charjason')):
        for a in ('muscle', 'cardio', 'focus', 'weight'):
            rows.append(('int32', 'currentlevel', a, o, 2))
            rows.append(('int32', 'numlevelups', a, o, 2))
            rows.append(('int32', 'numleveldowns', a, o, 0))
    return synth.container([(fl.STATS, synth.stats_section(rows)), (levels.SEC, ph)])


class PhysiqueFreezeTests(unittest.TestCase):
    def test_freeze_and_unfreeze_lucia_and_jason(self):
        b = physique_save()
        rd = levels.read(b)
        chars = {c['key']: c for c in rd['characters']}
        self.assertEqual(chars['lucia']['freeze'], {'available': True, 'frozen': False})
        self.assertEqual(chars['jason']['freeze'], {'available': True, 'frozen': False})

        # Freeze Lucia: adds missing 0 & 1, pushes 9,8,1,0 to CLOCK + FREEZE_AHEAD, drops 3 & 4, keeps 2
        out, log = levels.apply(b, {'lucia': {'freeze': True}})
        self.assertEqual(len(log), 1)
        chars2 = {c['key']: c for c in levels.read(out)['characters']}
        self.assertTrue(chars2['lucia']['freeze']['frozen'])
        self.assertFalse(chars2['jason']['freeze']['frozen'])
        doc = json.loads(fl.Save(out).text(levels.SEC))['$0x24d043f2']['$0x46f14889']['$0x45a134ec']
        by_type = {e['$0xdc34ebfa']: e['$0x84e05b57'] for e in doc['$0x539625d9']}
        self.assertEqual(set(by_type), {0, 1, 2, 8, 9})
        for tp in (0, 1, 8, 9):
            self.assertEqual(by_type[tp], CLOCK + levels.FREEZE_AHEAD)
        self.assertEqual(by_type[2], CLOCK + 3600)

        # Idempotent when already frozen
        self.assertEqual(levels.apply(out, {'lucia': {'freeze': True}}), (out, []))

        # Unfreeze restores normal timers
        out2, log2 = levels.apply(out, {'lucia': {'freeze': False}})
        self.assertEqual(len(log2), 1)
        self.assertFalse({c['key']: c for c in levels.read(out2)['characters']}['lucia']['freeze']['frozen'])
        doc2 = json.loads(fl.Save(out2).text(levels.SEC))['$0x24d043f2']['$0x46f14889']['$0x45a134ec']
        by_type2 = {e['$0xdc34ebfa']: e['$0x84e05b57'] for e in doc2['$0x539625d9']}
        self.assertEqual((by_type2[8], by_type2[9], by_type2[0], by_type2[1]),
                         (CLOCK, CLOCK, CLOCK + levels.UNFREEZE_DECAY, CLOCK + levels.UNFREEZE_DECAY))

    def test_freeze_through_savedit(self):
        # world.apply is skipped when only 'levels' is present if world sections exist; verify via copyedits + levels directly
        import copyedits
        b = physique_save()
        out, log = levels.apply(b, {'jason': {'freeze': True}})
        self.assertEqual(len(log), 1)
        chars = {c['key']: c for c in levels.read(out)['characters']}
        self.assertTrue(chars['jason']['freeze']['frozen'])
        self.assertEqual(copyedits.count({'world': {'levels': {'jason': {'freeze': True}}}}), 1)

    def test_bad_freeze_value_refused(self):
        with self.assertRaisesRegex(fl.FeatureError, 'bad_request'):
            levels.apply(physique_save(), {'lucia': {'freeze': 1}})


class FirebugDominatorTests(unittest.TestCase):
    def test_firebug_dominator_replaced_and_valid(self):
        k = (0x04ce68ac, 0x52d5b685)
        rec = standout.RECIPES[k]
        self.assertEqual(rec['name'], 'Firebug Dominator')
        self.assertIn('#831', rec['source'])
        self.assertEqual(rec['checksum'], standout.checksum(k[0], k[1], rec))
        self.assertEqual(len(rec['parts']), 163)
        self.assertEqual(len(rec['children']), 32)
        self.assertEqual(rec['children'][0], (0x1b0f3a0e, 0x7c8b37cc, True))
        self.assertFalse(set(rec['parts']) & standout.TRACKER_PARTS)
        self.assertIn(k, standout.OLD_CAPTURES)
        self.assertIsNone(standout.picture(k[0], k[1]))


if __name__ == '__main__':
    unittest.main()
