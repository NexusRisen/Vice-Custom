"""Unit tests for Stronger Vest (player.py vestArmour: 150 / 10,000 / 10,000,000)."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))

import featurelib as fl
import money
import player
import synth


def _make_save(lucia_armour=150.0, lucia_max=150.0, lucia_cached=True, lucia_worn=True):
    def parts(a, m):
        out = []
        for i in range(player.N_PARTS):
            av, mv = (a, m) if i == player.VEST_PART else (0.0, 0.0)
            out.append({player.K_ARMOUR: av, player.K_MAX: mv, player.K_PART_FLAG: False})
        return out

    def outfit_entry(who, a, m, cached, worn):
        kits = [{player.K_KIT: {'$data': '0x%08x' % player.VEST[who]}, player.K_KIT_STATE: {'$data': '0x%08x' % player.KIT_BASE}}] if worn else []
        return {
            '$key': {'$data': '0x%08x' % player.OUTFIT_KEY[who]},
            player.K_PARTS: parts(a, m),
            player.K_CACHED: cached,
            player.K_ACTIVE: {'$data': '0x9d26590d'},
            player.K_SAVED: [{'$key': {'$data': '0x9d26590d'}, player.K_KITS: kits}],
        }

    def inv_entry(who, has_vest, equipped):
        items = [player.VEST[who]] if has_vest else []
        slots = [player.VEST_SLOT] if has_vest else []
        flags = [equipped] if has_vest else []
        return {
            player.K_INVENTORY_ID: player.INVENTORY_ID[who],
            player.K_WARDROBE: {
                money.K_ITEM: {'$data': items},
                money.K_SLOT: {'$data': slots},
                money.K_FLAG: {'$data': flags},
            },
        }

    def attr_set(who):
        return {
            player.K_NAME: {'$data': '0x%08x' % player.SET_NAME[who]},
            player.K_ATTRS: {'$content': 'int_array', '$data': [50] * player.N_ATTRS},
            player.K_PROFILE: -25.0,
            player.K_PROFILE_LEVEL: 0,
        }

    char_sec = synth.code_section(player.CHAR, {
        player.K_SETS: [attr_set('jason'), attr_set('lucia')],
        player.K_REL: 69, player.K_REL_LOW: 22, player.K_REL_CAP: 100,
        player.K_REL_LEVEL: 2, player.K_REL_LOCKED: False, player.K_REL_OFF: False,
    })
    looks_sec = synth.code_section(player.LOOKS, {
        player.K_OUTFITS: [
            outfit_entry('jason', 0.0, 0.0, False, False),
            outfit_entry('lucia', lucia_armour, lucia_max, lucia_cached, lucia_worn),
        ]
    })
    inv_sec = synth.code_section(money.SEC_INV, {
        player.K_INVENTORIES: [
            inv_entry('jason', False, False),
            inv_entry('lucia', True, lucia_worn),
        ]
    })
    # Ensure floats have 6 decimals like real game saves
    looks_sec = looks_sec.replace(b':150.0,', b':150.000000,').replace(b':0.0,', b':0.000000,')
    char_sec = char_sec.replace(b':-25.0,', b':-25.000000,')
    return synth.container([(player.CHAR, char_sec), (player.LOOKS, looks_sec), (money.SEC_INV, inv_sec)])


class StrongVestTests(unittest.TestCase):
    def test_raise_and_restore_vest_armour(self):
        b = _make_save(150.0, 150.0, True, True)
        # 150 -> 10,000,000
        out, log = player.apply(b, {'lucia': {'vestArmour': 10000000}})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['to'], 10000000.0)
        v = next(c for c in player.read(out)['characters'] if c['key'] == 'lucia')['vest']
        self.assertEqual((v['state'], v['armour'], v['max']), ('worn', 10000000.0, 10000000.0))

        # Idempotent second apply changes nothing
        self.assertEqual(player.apply(out, {'lucia': {'vestArmour': 10000000}}), (out, []))

        # 10,000,000 -> 10,000 -> 150
        out2, _ = player.apply(out, {'lucia': {'vestArmour': 10000}})
        v2 = next(c for c in player.read(out2)['characters'] if c['key'] == 'lucia')['vest']
        self.assertEqual((v2['armour'], v2['max']), (10000.0, 10000.0))

        out3, _ = player.apply(out2, {'lucia': {'vestArmour': 150}})
        v3 = next(c for c in player.read(out3)['characters'] if c['key'] == 'lucia')['vest']
        self.assertEqual((v3['armour'], v3['max']), (150.0, 150.0))

    def test_rejects_no_vest_and_invalid_values(self):
        b = _make_save()
        with self.assertRaises(fl.FeatureError) as ctx:
            player.apply(b, {'jason': {'vestArmour': 10000}})
        self.assertEqual(str(ctx.exception), 'no_vest')
        with self.assertRaises(fl.FeatureError) as ctx:
            player.apply(b, {'lucia': {'vestArmour': 999999999}})
        self.assertEqual(str(ctx.exception), 'out_of_range')
        with self.assertRaises(fl.FeatureError) as ctx:
            player.apply(b, {'lucia': {'vestArmour': 10000, 'removeVest': True}})
        self.assertEqual(str(ctx.exception), 'bad_request')

    def test_armour_off_clears_super_vest(self):
        b = _make_save()
        out, _ = player.apply(b, {'lucia': {'vestArmour': 10000000}})
        lt = fl.Save(out).text(player.LOOKS)
        swaps, info = player._armour_off(lt, 'lucia', player._outfits(lt)['lucia'])
        self.assertEqual(info['armour'], 10000000.0)
        self.assertTrue(info['inOutfit'])
        self.assertTrue(swaps)


if __name__ == '__main__':
    unittest.main()
