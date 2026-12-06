"""Tests for the experimental Car trunk outfits & loadout cleaner (engine/trunkoutfits.py) and its app/UI wiring."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on sys.path)

import app as web_app
import copyedits
import featurelib as fl
import money
import player as P
import savedit
import trunkoutfits as TO

ROOT = pathlib.Path(__file__).resolve().parents[1]

LUCIA_INV = TO.INV_ID['lucia']
JASON_INV = TO.INV_ID['jason']
CAT_OUTFITS = 0x857a36bb
CAT_HATS = 0x851ebbd3
CAT_EYEWEAR = 0x3d13303b
CAT_MASKS = 0x04d4c7f4
CAT_OTHER = 0x8a5f032a

WORKOUT = fl.joaat('character_player_outfit_workout')       # 0x5a9a00a4
SAVED_1 = fl.joaat('character_player_outfit_saved_001')     # 0x08bd7232
GHOST_L = 0x525c5035
GHOST_J = 0x8d2da743
SHADES_L = 0x88488729                                       # Square Shades (Yellow & Black)
CAP_J = 0x5871bdc2                                          # Mud Club Cap (Slate, Brown & White)


def _s32(x):
    x &= fl.M32
    return x - (1 << 32) if x & 0x80000000 else x


def _inv_section(lucia_items=(), jason_items=()):
    def entry(inv_id, items_list):
        return {
            P.K_INVENTORY_ID: inv_id,
            P.K_WARDROBE: {
                money.K_ITEM: {'$data': [_s32(i) for i in items_list]},
                money.K_SLOT: {'$data': [0 for _ in items_list]},
                money.K_FLAG: {'$data': [False for _ in items_list]},
            },
        }
    return synth.code_section(money.SEC_INV, {
        P.K_INVENTORIES: [entry(LUCIA_INV, lucia_items), entry(JASON_INV, jason_items)],
    })


def _script_outfits_section(rows, last_worn=None):
    arr = [
        {TO.K_INV: inv, TO.K_CAT: _s32(cat), TO.K_ITEM: _s32(item)}
        for inv, cat, item in rows
    ]
    inner = {
        TO.K_LIST: arr,
        '$0x3614fa8b': last_worn if last_worn is not None else [{'$0x3e226822': LUCIA_INV, '$0x91e5dfe8': _s32(CAT_OUTFITS), '$0x063fa3f2': _s32(GHOST_L)}],
    }
    doc = {TO.SCRIPT: {fl.key(TO.SEC): {TO.INNER: inner}}}
    return json.dumps(doc, separators=(',', ':')).encode('utf-8')


def _sample_save(rows=None, lucia_ward=(SHADES_L,), jason_ward=(WORKOUT, CAP_J)):
    if rows is None:
        rows = [
            # Lucia trunk outfits (5 slots): ghost in slot 0
            (LUCIA_INV, CAT_OUTFITS, GHOST_L),
            (LUCIA_INV, CAT_OUTFITS, 0),
            (LUCIA_INV, CAT_OUTFITS, 0),
            (LUCIA_INV, CAT_OUTFITS, 0),
            (LUCIA_INV, CAT_OUTFITS, 0),
            # Untouched world-pickup category for Lucia
            (LUCIA_INV, CAT_OTHER, 0x50b58792),
            (LUCIA_INV, CAT_OTHER, 0),
            # Lucia eyewear (3 slots)
            (LUCIA_INV, CAT_EYEWEAR, SHADES_L),
            (LUCIA_INV, CAT_EYEWEAR, 0),
            (LUCIA_INV, CAT_EYEWEAR, 0),
            # Jason hats (3 slots)
            (JASON_INV, CAT_HATS, CAP_J),
            (JASON_INV, CAT_HATS, 0),
            (JASON_INV, CAT_HATS, 0),
            # Jason trunk outfits (5 slots): ghost in slot 0, Workout Wear in slot 1
            (JASON_INV, CAT_OUTFITS, GHOST_J),
            (JASON_INV, CAT_OUTFITS, WORKOUT),
            (JASON_INV, CAT_OUTFITS, 0),
            (JASON_INV, CAT_OUTFITS, 0),
            (JASON_INV, CAT_OUTFITS, 0),
        ]
    return synth.container([
        (money.SEC_INV, _inv_section(lucia_ward, jason_ward)),
        (TO.SEC, _script_outfits_section(rows)),
        (fl.STATS, synth.stats_section([('int32', 'sp_cash', 0, fl.STORY, 100)])),
    ])


class TrunkOutfitsReadTests(unittest.TestCase):
    def test_read_resolves_names_and_detects_ghosts(self):
        b = _sample_save()
        info = TO.read(b)
        self.assertIsNone(info['problem'])
        self.assertEqual(info['risk'], 'experimental')
        by_who = {c['key']: c for c in info['characters']}

        lucia = by_who['lucia']
        self.assertEqual(lucia['used'], 2)
        self.assertEqual(lucia['ghostCount'], 1)
        l_cats = {c['key']: c for c in lucia['categories']}
        self.assertEqual((l_cats['outfits']['used'], l_cats['outfits']['capacity']), (1, 5))
        s0 = l_cats['outfits']['slots'][0]
        self.assertEqual(s0['item'], '525c5035')
        self.assertFalse(s0['known'])
        self.assertFalse(s0['inWardrobe'])
        self.assertTrue(s0['ghost'])
        self.assertEqual(s0['ghostReason'], 'not_in_wardrobe')

        self.assertEqual((l_cats['eyewear']['used'], l_cats['eyewear']['capacity']), (1, 3))
        e0 = l_cats['eyewear']['slots'][0]
        self.assertEqual(e0['item'], '88488729')
        self.assertEqual(e0['label'], 'Square Shades (Yellow & Black)')
        self.assertTrue(e0['inWardrobe'])
        self.assertFalse(e0['ghost'])

        jason = by_who['jason']
        self.assertEqual(jason['used'], 3)
        self.assertEqual(jason['ghostCount'], 1)
        j_cats = {c['key']: c for c in jason['categories']}
        self.assertEqual((j_cats['outfits']['used'], j_cats['outfits']['capacity']), (2, 5))
        self.assertEqual(j_cats['outfits']['slots'][0]['item'], '8d2da743')
        self.assertTrue(j_cats['outfits']['slots'][0]['ghost'])
        self.assertEqual(j_cats['outfits']['slots'][1]['item'], '5a9a00a4')
        self.assertEqual(j_cats['outfits']['slots'][1]['label'], 'Workout Wear')
        self.assertTrue(j_cats['outfits']['slots'][1]['inWardrobe'])
        self.assertFalse(j_cats['outfits']['slots'][1]['ghost'])
        self.assertEqual(j_cats['hats']['slots'][0]['label'], 'Mud Club Cap (Slate, Brown & White)')

    def test_saved_outfit_empty_flagged_as_ghost(self):
        rows = [
            (LUCIA_INV, CAT_OUTFITS, SAVED_1),
            (LUCIA_INV, CAT_OUTFITS, 0),
        ]
        b = _sample_save(rows=rows, lucia_ward=(SAVED_1,), jason_ward=())
        fake_outfits = {'characters': [{'key': 'lucia', 'problem': None, 'inUse': 0}, {'key': 'jason', 'problem': None, 'inUse': 0}]}
        info = TO.read(b, saved_outfits=fake_outfits)
        s0 = info['characters'][0]['categories'][0]['slots'][0]
        self.assertEqual(s0['label'], 'Saved Outfit 1')
        self.assertTrue(s0['ghost'])
        self.assertEqual(s0['ghostReason'], 'saved_outfit_empty')

    def test_missing_section_returns_problem(self):
        b = synth.container([(fl.STATS, synth.stats_section([('int32', 'sp_cash', 0, fl.STORY, 100)]))])
        info = TO.read(b)
        self.assertEqual(info['problem'], 'trunk_outfits_layout')
        self.assertEqual(info['characters'], [])


class TrunkOutfitsApplyTests(unittest.TestCase):
    def test_clear_ghost_compacts_forward_and_preserves_other_bytes(self):
        b = _sample_save()
        out, log = TO.apply(b, {'lucia': {'outfits': ['525c5035']}, 'jason': {'outfits': ['8d2da743']}})
        self.assertEqual(len(log), 2)
        self.assertTrue(all(x['what'] == 'trunkOutfits' and x['experimental'] is True for x in log))

        # Every section except ScriptOutfits is byte-for-byte identical.
        s0, s1 = synth.sections(b), synth.sections(out)
        self.assertEqual(set(s0), set(s1))
        for sec_h in s0:
            if sec_h != TO.SEC:
                self.assertEqual(s0[sec_h], s1[sec_h])

        # Last-worn array $0x3614fa8b and untouched world-pickup category 0x8a5f032a stay untouched.
        d0 = json.loads(s0[TO.SEC])[TO.SCRIPT][fl.key(TO.SEC)][TO.INNER]
        d1 = json.loads(s1[TO.SEC])[TO.SCRIPT][fl.key(TO.SEC)][TO.INNER]
        self.assertEqual(d0['$0x3614fa8b'], d1['$0x3614fa8b'])
        self.assertEqual(len(d0[TO.K_LIST]), len(d1[TO.K_LIST]))
        other_before = [r for r in d0[TO.K_LIST] if (r[TO.K_CAT] & fl.M32) == CAT_OTHER]
        other_after = [r for r in d1[TO.K_LIST] if (r[TO.K_CAT] & fl.M32) == CAT_OTHER]
        self.assertEqual(other_before, other_after)

        # Read back: Lucia has 0/5 outfits; Jason compacted Workout Wear into slot 0 and 0 into slot 1.
        after = {c['key']: c for c in TO.read(out)['characters']}
        l_out = next(c for c in after['lucia']['categories'] if c['key'] == 'outfits')
        self.assertEqual(l_out['used'], 0)
        self.assertEqual([sl['item'] for sl in l_out['slots']], [None, None, None, None, None])

        j_out = next(c for c in after['jason']['categories'] if c['key'] == 'outfits')
        self.assertEqual(j_out['used'], 1)
        self.assertEqual([sl['item'] for sl in j_out['slots']], ['5a9a00a4', None, None, None, None])

        # Idempotent re-apply: applying the exact same choice again changes nothing and keeps Workout Wear intact!
        out2, log2 = TO.apply(out, {'lucia': {'outfits': ['525c5035']}, 'jason': {'outfits': ['8d2da743']}})
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_clear_all_category(self):
        b = _sample_save()
        out, log = TO.apply(b, {'jason': {'outfits': 'all'}})
        self.assertEqual(len(log), 2)
        after = {c['key']: c for c in TO.read(out)['characters']}
        j_out = next(c for c in after['jason']['categories'] if c['key'] == 'outfits')
        j_hats = next(c for c in after['jason']['categories'] if c['key'] == 'hats')
        l_out = next(c for c in after['lucia']['categories'] if c['key'] == 'outfits')
        self.assertEqual(j_out['used'], 0)
        self.assertEqual(j_hats['used'], 1)
        self.assertEqual(l_out['used'], 1)

        # Re-applying 'all' is a no-op
        out2, log2 = TO.apply(out, {'jason': {'outfits': 'all'}})
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_refusals(self):
        b = _sample_save()
        for bad in (
            'outfits',
            {'trevor': {'outfits': 'all'}},
            {'lucia': 'all'},
            {'lucia': {'weapons': 'all'}},
            {'lucia': {'outfits': ['not-a-hex']}},
            {'lucia': {'outfits': ['00000000']}},
            {'lucia': {'outfits': [123]}},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(fl.FeatureError) as ctx:
                    TO.apply(b, bad)
                self.assertEqual(str(ctx.exception), 'bad_request')

    def test_savedit_copyedits_and_summarize_integration(self):
        b = _sample_save()
        edits = {'trunkOutfits': {'lucia': {'outfits': ['525c5035']}, 'jason': {'outfits': ['8d2da743']}}}
        self.assertEqual(copyedits.count(edits), 2)
        self.assertEqual(copyedits.count({'trunkOutfits': {'jason': {'outfits': 'all'}}}), 1)
        self.assertIn('trunkOutfits', copyedits.PARTS)
        skipped = []
        copied = copyedits._trunk_outfits(b, edits['trunkOutfits'], skipped)
        self.assertEqual(copied, edits['trunkOutfits'])
        self.assertEqual(skipped, [])
        self.assertEqual(copyedits._trunk_outfits(b, {'jason': {'outfits': 'all'}}, []), {'jason': {'outfits': 'all'}})
        # Absent hashes are dropped cleanly when copying to a save where they are already gone
        out, log = savedit.apply(b, edits)
        copied_after = copyedits._trunk_outfits(out, edits['trunkOutfits'], [])
        self.assertEqual(copied_after, {})
        self.assertEqual(len(log), 2)
        summary = web_app.summarize(log)
        self.assertEqual(len(summary), 2)
        self.assertEqual(summary[0]['to'], 'cleared')
        self.assertIn('Trunk outfits cleared (Lucia)', summary[0]['label'])

    def test_ui_wiring_and_no_em_dashes(self):
        py_src = (ROOT / 'engine' / 'trunkoutfits.py').read_text('utf-8')
        self.assertNotIn('\u2014', py_src)
        js_src = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        for tok in (
            'wdTrunkOutfits',
            'wdTrunkBanner',
            'wd-trunk-toggle',
            'wd-trunk-clear-cat',
            'wd-trunk-clear-ghosts',
            'wd-trunk-clear-ghosts-both',
            'wd-trunk-undo',
            'wd-trunk-jump',
            'e.trunkOutfits',
            'trunkOutfits:',
            'save_trunk_outfits_layout',
        ):
            self.assertIn(tok, js_src)
        # Ensure our inserted trunkOutfits block in ui/app.js has no em-dashes
        start = js_src.index('function wdTrunkBanner')
        end = js_src.index('function ofMain(s, who)')
        self.assertNotIn('\u2014', js_src[start:end])


if __name__ == '__main__':
    unittest.main()
