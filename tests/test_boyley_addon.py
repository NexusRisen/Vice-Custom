import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / 'engine'
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import charlooks
import charlookscache
import charlookshash
import outfiteditor


class TestBoyley1996Addon(unittest.TestCase):
    def test_draw_cache_expanded(self):
        self.assertGreaterEqual(len(charlookscache.entries()), 44000)
        self.assertGreaterEqual(len(charlooks.ALL_CACHE), 44000)
        for hx in ('809a989f', '662d9bf7', '191c995c', '9690a6d0', '8b79f04a'):
            self.assertIn(hx, charlooks.ALL_CACHE)

    def test_states_of_body_piercings(self):
        sts = charlookshash.states_of('809a989f')
        self.assertEqual(len(sts), 21)
        self.assertEqual(sts[0], '44e21c90')
        self.assertIn('4b2b0cc9', sts)
        self.assertIn('aeffa9b4', sts)

    def test_from_line_parsing(self):
        self.assertEqual(charlookshash.from_line('809A989F 4B2B0CC9'), ('809a989f', '4b2b0cc9'))
        sheet_row = 'Body piercing\tNipple Studs + Rings\t800930D2\t809A989F\t4B2B0CC9'
        self.assertEqual(charlookshash.from_line(sheet_row), ('809a989f', '4b2b0cc9'))
        self.assertEqual(charlookshash.from_line('=809a989f:aeffa9b4'), ('809a989f', 'aeffa9b4'))
        self.assertIsNone(charlookshash.from_line('809a989f'))

    def test_where_of_recommendations(self):
        piercing = charlookshash.where_of('809a989f')
        self.assertIsNotNone(piercing)
        self.assertEqual(piercing['label'], 'Body Piercings')
        self.assertEqual(piercing['part'], 'piece')
        self.assertIsNone(piercing['slot'])

        bra = charlookshash.where_of('662d9bf7')
        self.assertIsNotNone(bra)
        self.assertEqual(bra['part'], 'piece')
        self.assertEqual(bra['slot'], '3edc3c10')

        peony = charlookshash.where_of('8b79f04a')
        self.assertIsNotNone(peony)
        self.assertEqual(peony['part'], 'overlay')
        self.assertTrue(peony['label'].startswith('Tattoo'))

    def test_check_api_payload(self):
        res = charlookshash.check('lucia', 'piece', '809A989F 4B2B0CC9')
        self.assertEqual(res['hash'], '809a989f')
        self.assertEqual(res['how'], 'line')
        self.assertEqual(res['lineState'], '4b2b0cc9')
        self.assertEqual(len(res['states']), 21)
        self.assertTrue(res['cache'])
        self.assertEqual(res['where']['label'], 'Body Piercings')

    def test_restate_swaps_existing_version_in_place(self):
        kits = [('aaaaaaaa', '44e21c90'), ('809a989f', '4b2b0cc9'), ('bbbbbbbb', '44e21c90')]
        out = charlookshash._restate(kits, '809a989f', {'state': 'aeffa9b4'})
        self.assertEqual(out, [('aaaaaaaa', '44e21c90'), ('809a989f', 'aeffa9b4'), ('bbbbbbbb', '44e21c90')])

    def test_outfiteditor_drawn_state(self):
        self.assertTrue(outfiteditor._drawn_state(0x809a989f, 0x4b2b0cc9))
        self.assertTrue(outfiteditor._drawn_state(0x809a989f, 0xaeffa9b4))
        self.assertFalse(outfiteditor._drawn_state(0x809a989f, 0xdeadbeef))

    def test_recipe_look_allows_prior_custom_hashes(self):
        alien = '%08x' % charlookshash.parse('sc_alien')[0]
        kind, (p, _), _, _, _ = charlooks._choice('jason', {'preset': 'hitman', 'hashes': [[alien, 'head']]})
        self.assertEqual(kind, 'preset')
        self.assertTrue(charlooks.recipe_of(p))
        self.assertNotIn('hashes', p)

        kind2, (p2, _), _, _, _ = charlooks._choice('lucia', {'preset': 'mandy', 'hashes': [[alien, 'head']]})
        self.assertEqual(kind2, 'preset')
        self.assertEqual(p2.get('hashes'), {alien: ('head', None)})

    def test_44k_catalog_query_and_search(self):
        r = charlookshash.catalog_query('lucia', cat='bras', q='', offset=0, limit=10)
        self.assertGreater(r['totalAll'], 40000)
        self.assertGreater(r['total'], 500)
        self.assertEqual(len(r['items']), 10)
        mandy = charlookshash.catalog_query('lucia', cat='all', q='mandy', offset=0, limit=20)
        hashes = {x['hash'] for x in mandy['items']}
        self.assertIn('662d9bf7', hashes)
        self.assertIn('8824ce5a', hashes)

    def test_mandy_pink_bikini_strips_outer_clothes_and_keeps_look_pieces(self):
        # Lucia wearing a catalogue top (4653283c Slim Fit Tank), pants (f612b169 Jeans), bra, shoes, and her head kit
        bundle = [
            {'part': 'piece', 'hash': '662d9bf7', 'slot': '3edc3c10',
             'stripSlots': ['025dd593', 'f3c4b861', '022bd537', '106d71ba', '2d09b655'], 'anyway': True},
            {'part': 'piece', 'hash': '191c995c', 'slot': '75eb6957',
             'stripSlots': ['7b3af719', '2d09b655'], 'anyway': True},
            {'part': 'piece', 'hash': '9690a6d0', 'slot': '85fc2386',
             'stripSlots': ['74b680fb'], 'anyway': True},
            {'part': 'piece', 'hash': '809a989f', 'state': '4b2b0cc9', 'anyway': True},
        ]
        ents = charlookshash.entries('lucia', bundle)
        self.assertEqual(len(ents), 4)
        # Find a real Lucia top, jeans, and an NPC top from ALL_CACHE
        import items
        l_code = items.WHO_CODE['lucia']
        l_top = '%08x' % next(k for k, v in items.ITEMS.items() if v.get('s') == '025dd593' and l_code in (v.get('c') or ''))
        l_pants = '%08x' % next(k for k, v in items.ITEMS.items() if v.get('s') == '7b3af719' and l_code in (v.get('c') or ''))
        mandy_head = '9b098d4e'
        worn_before = [(mandy_head, '44e21c90'), (l_top, '44e21c90'), (l_pants, '44e21c90')]
        worn_after = charlookshash.worn('lucia', worn_before, ents, {})
        kits_after = {k: s for k, s in worn_after}
        self.assertIn(mandy_head, kits_after)
        self.assertNotIn(l_top, kits_after)
        self.assertNotIn(l_pants, kits_after)
        self.assertEqual(kits_after['662d9bf7'], '44e21c90')
        self.assertEqual(kits_after['191c995c'], '44e21c90')
        self.assertEqual(kits_after['9690a6d0'], '44e21c90')
        self.assertEqual(kits_after['809a989f'], '4b2b0cc9')

    def test_custom_extras_does_not_skip_cache_on_sparse_zone(self):
        # Simulate a save whose zone 12..21 has an EMPTY_ENTRY before a non-empty user entry
        user_entry = b'{"$0x65121749":{"$data":"0x12345678"}}'
        entries = [charlooks.EMPTY_ENTRY] * charlooks.CACHE_N
        entries[13] = user_entry
        ents = charlookshash.entries('lucia', [
            {'part': 'piece', 'hash': '662d9bf7', 'slot': '3edc3c10', 'anyway': True},
            {'part': 'piece', 'hash': '191c995c', 'slot': '75eb6957', 'anyway': True},
            {'part': 'piece', 'hash': '9690a6d0', 'slot': '85fc2386', 'anyway': True},
            {'part': 'piece', 'hash': '809a989f', 'state': '4b2b0cc9', 'anyway': True},
        ])
        choice = ('custom', ents, None, None, None, {})
        st = {'kits': ((0, 10), []), 'cache': ((20, 30), entries), 'ptr': {}}
        _, info = charlooks.custom_extras(b'', 'lucia', choice, st)
        self.assertNotIn('cacheSkipped', info)
        self.assertIn('cache', info)
        self.assertIn(user_entry, info['cache'])
        for hx in ('662d9bf7', '191c995c', '9690a6d0', '809a989f'):
            self.assertIn(charlooks.ALL_CACHE[hx], info['cache'])


if __name__ == '__main__':
    unittest.main()
