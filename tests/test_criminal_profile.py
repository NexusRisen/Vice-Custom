"""The criminal profile on the World tab (engine/player.py, 1.50.0): a pick of the profiles a PS5 has shown for a score
(someasshole's TwistIt research: +4 read as Professional, -24.2 to -27 as Hardened), the range widened to +4, and the
profile's level ($0x5a5b3473) read and never written. On a minimal synthetic save (nothing here comes from a real save)."""
import json
import pathlib
import re
import struct
import sys
import unittest

ENGINE = pathlib.Path(__file__).resolve().parents[1] / 'engine'
sys.path.insert(0, str(ENGINE))

import featurelib as fl
import money
import player
import savebrowse

LEVEL = '$0x5a5b3473'


def save_bytes(lucia=-25.0, jason=-60.0, lucia_level=0, jason_level=3):
    """The two characters' attribute sets (criminal profile and its level, floats with six decimals as the game writes
    them) and the pair's relationship in the CHAR section, with empty PlayerAppearance and Inventory sections."""
    players = [{'$0xacec22be': {'$data': '0x%08x' % fl.h(name)}, '$0x749dbb9e': {'$content': 'int_array', '$data': [50] * 37},
                '$0x177caa16': '@%f' % v, LEVEL: lv} for name, v, lv in (('lucia', lucia, lucia_level), ('jason', jason, jason_level))]
    char = {'$0x7a47cb05': {'$0x22a87829': {'$0xdad204f6': players, '$0xab1347a3': 85, '$0x41319109': 100, '$0xe32a3fbf': 0,
                                            '$0x650b110b': 2, '$0x5a51aa09': False, '$0xa166f47a': False}}}
    text = re.sub(rb'"@(-?[0-9]+\.[0-9]+)"', rb'\1', json.dumps(char, separators=(',', ':')).encode())
    sections = [(player.CHAR, text), (player.LOOKS, b'{"$0x7a47cb05":{"$0x9653b39d":{}}}'), (money.SEC_INV, b'{}')]
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, t in sections:
        entries.append([h, 1, 0, len(head), len(t)])
        head += t
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', head, 16 + 20 * i, *e)
    return bytes(head)


def chars(b):
    return {c['key']: c for c in player.read(b)['characters']}


class CriminalProfile(unittest.TestCase):
    def test_read_names_the_profile_where_a_ps5_showed_it(self):
        c = chars(save_bytes(lucia=-25.0, jason=-60.0))
        self.assertEqual((c['lucia']['profile'], c['lucia']['profileTier'], c['lucia']['profileLevel']), (-25.0, 'hardened', 0))
        self.assertEqual((c['jason']['profile'], c['jason']['profileTier'], c['jason']['profileLevel']), (-60.0, 'irredeemable', 3))
        self.assertEqual(chars(save_bytes(lucia=4.0))['lucia']['profileTier'], 'professional')
        self.assertEqual(chars(save_bytes(lucia=-55.0, lucia_level=0))['lucia']['profileTier'], 'violent')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=0))['lucia']['profileTier'], 'psycho')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=1))['lucia']['profileTier'], 'psycho_breaking')
        self.assertEqual(chars(save_bytes(lucia=-100.0, lucia_level=2))['lucia']['profileTier'], 'psycho_breaking')
        self.assertEqual(chars(save_bytes(lucia=4.0, lucia_level=3))['lucia']['profileTier'], 'irredeemable')
        self.assertIsNone(chars(save_bytes(lucia=0.25, lucia_level=0))['lucia']['profileTier'])   # between the two: not mapped
        self.assertIsNone(chars(save_bytes(lucia=-60.0, lucia_level=0))['lucia']['profileTier'])  # unmapped score at level 0
        r = player.read(save_bytes())
        self.assertEqual([(p['key'], p['value'], p['level']) for p in r['profiles']], [
            ('professional', 4.0, 0), ('hardened', -25.0, 0), ('violent', -55.0, 0),
            ('psycho', -100.0, 0), ('psycho_breaking', -100.0, 2), ('irredeemable', -100.0, 3)])
        self.assertEqual((r['profileMin'], r['profileMax']), (-100.0, 4.0))
        self.assertEqual((r['profileLevelMin'], r['profileLevelMax']), (0, 3))

    def test_all_six_profiles_and_profile_level_round_trip(self):
        b = save_bytes(lucia=-25.0, jason=-25.0, lucia_level=0, jason_level=0)
        for key, score, lv in (
            ('professional', 4.0, 0),
            ('hardened', -25.0, 0),
            ('violent', -55.0, 0),
            ('psycho', -100.0, 0),
            ('psycho_breaking', -100.0, 2),
            ('irredeemable', -100.0, 3),
        ):
            with self.subTest(profile=key):
                out, log = player.apply(b, {'lucia': {'profile': score, 'profileLevel': lv}})
                c = chars(out)['lucia']
                self.assertEqual((c['profile'], c['profileLevel'], c['profileTier']), (score, lv, key))
                # idempotent: applying again changes nothing
                self.assertEqual(player.apply(out, {'lucia': {'profile': score, 'profileLevel': lv}})[1], [])
                # switching back to Professional clears level back to 0 cleanly
                back, back_log = player.apply(out, {'lucia': {'profile': 4.0, 'profileLevel': 0}})
                cb = chars(back)['lucia']
                self.assertEqual((cb['profile'], cb['profileLevel'], cb['profileTier'], cb['profileHeld']), (4.0, 0, 'professional', False))
                if key == 'professional':
                    self.assertEqual(back_log, [])
        # breaking point stage 1 ('Nearing Irredeemable') also works
        out1, log1 = player.apply(b, {'jason': {'profile': -100.0, 'profileLevel': 1}})
        self.assertEqual((chars(out1)['jason']['profile'], chars(out1)['jason']['profileLevel'], chars(out1)['jason']['profileTier']),
                         (-100.0, 1, 'psycho_breaking'))
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log1],
                         [('Criminal profile level (Jason)', 0, 1), ('Criminal profile (Jason)', -25.0, -100.0)])

    def test_profile_level_validation(self):
        b = save_bytes(lucia=-25.0, lucia_level=0)
        for bad in (-1, 4, 1.5, '2', True):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError) as e:
                player.apply(b, {'lucia': {'profileLevel': bad}})
            self.assertEqual(str(e.exception), 'out_of_range' if bad in (-1, 4) else 'bad_value')
        # combining profileForce with a non-zero profileLevel is contradictory
        with self.assertRaises(fl.FeatureError) as e:
            player.apply(save_bytes(lucia_level=3), {'lucia': {'profileForce': True, 'profileLevel': 2}})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_professional_is_written_and_the_level_left_alone(self):
        b = save_bytes()
        out, log = player.apply(b, {'lucia': {'profile': 4.0}})
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log], [('Criminal profile (Lucia)', -25.0, 4.0)])
        self.assertIn(b'"$0x177caa16":4.000000,"$0x5a5b3473":0', out)
        self.assertEqual(chars(out)['jason']['profileLevel'], 3)
        before, after = fl.Save(b).text(player.CHAR), fl.Save(out).text(player.CHAR)
        self.assertEqual(after.replace(b'4.000000', b'-25.000000', 1), before)       # nothing else changed
        self.assertEqual(player.apply(out, {'lucia': {'profile': 4.0}})[1], [])     # again: nothing to do

    def test_range(self):
        b = save_bytes()
        for v in (4.01, 9.0, -100.5):
            with self.subTest(v=v), self.assertRaises(fl.FeatureError) as e:
                player.apply(b, {'jason': {'profile': v}})
            self.assertEqual(str(e.exception), 'out_of_range')
        self.assertEqual(len(player.apply(b, {'jason': {'profile': -100.0}})[1]), 1)

    def test_the_level_is_read_only_in_the_save_data_browser(self):
        b = save_bytes()
        path = ['$0x7a47cb05', '$0x22a87829', '$0xdad204f6', 1, LEVEL]
        with self.assertRaises(savebrowse.BrowseError) as e:
            savebrowse.apply(b, [{'section': '22a87829', 'path': path, 'value': '3', 'newValue': 0}])
        self.assertEqual(str(e.exception), 'read_only')
        out, _ = savebrowse.apply(b, [{'section': '22a87829', 'path': path[:-1] + ['$0x177caa16'], 'value': '-60.000000', 'newValue': 4}])
        self.assertEqual(chars(out)['jason']['profile'], 4.0)

    def test_the_page_offers_a_pick(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('<select data-world-profile', js)
        self.assertIn('<select data-world-profile-level', js)
        self.assertNotIn("what: 'profile', who: c.key, label: 'Score'", js)        # the raw number field is gone
        for key in ('professional', 'hardened', 'violent', 'psycho', 'psycho_breaking', 'irredeemable'):
            self.assertIn(f'{key}:', js)

    def test_the_ps5_result_is_said_per_character(self):
        # the owner's PS5 (5 Dec 2026): Jason set to Professional showed Professional, Lucia still showed Irredeemable
        self.assertEqual(player.read(save_bytes())['risk']['profile'], {'jason': 'tested', 'lucia': 'experimental'})
        root = pathlib.Path(__file__).resolve().parents[1]
        js = (root / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("worldField('Criminal profile', P.risk?.profile?.[c.key] || 'experimental', help,", js)
        en = ['Tested on a PS5 for Jason: set to Professional, he showed as Professional.',
              'On a PS5, Lucia set to Professional still showed as Irredeemable: like the relationship, her profile may stay where the story holds it.']
        for s in en:
            self.assertIn(s, js)
        files = sorted((root / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 12)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '\u2014' not in d[s], (f.name, s))
                self.assertIn('Professional', d[s])


if __name__ == '__main__':
    unittest.main()
