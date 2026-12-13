# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""End-to-end verification of ported Character Looks / working NPC Swap (Lucia + Jason in one save)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))

import charlooks as L
import outfits as O
import savedit
import synth
import test_outfits as T

BASE = 0x44e21c90
LOOK = 0x3db5f65a
LOOK2 = 0x2750d0b2
WORN = 0x9d26590d
SAVED = 0xe251a9c6


def _cache():
    return [{'$0x36646bf7': {'$data': '0x00000000'}} for _ in range(23)]


def _synthetic_save():
    l_look = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['lucia'][g]]
    j_look = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]]
    l_over = {LOOK: (l_look, 0, 0), LOOK2: (l_look[:12], 0, 0), WORN: ([(0x239be3cc, BASE)], 0, 0), SAVED: ([(0x239be3cc, BASE)], T.OUTFIT, 0)}
    j_over = {LOOK: (j_look, 0, 0), LOOK2: (j_look[:12], 0, 0), WORN: ([(0x239be3cc, BASE)], 0, 0)}

    def entry(h, over):
        recs = []
        for slot in O.SLOTS:
            kits, label, flag = over.get(slot, (((0x239be3cc, BASE),) if slot == 0x1116fccb else (), 0, 0))
            recs.append(T.record(slot, kits, label, flag))
        rest = dict(T.EMPTY_REST)
        rest.update({
            L.K_ACTIVE: {'$data': '0x%08x' % WORN},
            L.K_LAST: {'$data': '0x%08x' % WORN},
            L.K_CACHE: _cache(),
        })
        return {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **rest}

    app_sec = synth.code_section(O.SEC, {'$0x32fe6867': [entry(0x072b3ff4, j_over), entry(0xd058819f, l_over)]})
    return T.save(app=app_sec)


class CharLooksPortTests(unittest.TestCase):
    def test_generated_and_proven_presets(self):
        gen = L.generated()
        self.assertGreater(len(gen['lucia']), 450)
        self.assertGreater(len(gen['jason']), 700)
        for pid in ('mandy', 'vicki', 'tal_sr', 'valentina'):
            self.assertIn(('lucia', pid), L.PRESETS)
            self.assertTrue(L.proven(L.PRESETS[('lucia', pid)]))
        self.assertIn(('jason', 'cal'), L.PRESETS)
        self.assertIn(('lucia', 'own'), L.PRESETS)
        self.assertIn(('jason', 'own'), L.PRESETS)

    def test_swap_both_lucia_and_jason_in_same_save_and_restore(self):
        b = _synthetic_save()
        before = L.read(b, lazy=True)
        self.assertIsNone(before.get('problem'))
        self.assertEqual(before['characters']['lucia']['now'], 'own')
        self.assertEqual(before['characters']['jason']['now'], 'own')

        # Swap BOTH Lucia -> Vicki (Proven on PS5/Xbox) AND Jason -> Cal in ONE savedit.apply()!
        out, log = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']},
                'jason': {'preset': 'cal', 'parts': ['face', 'hair', 'body']},
            }
        })
        self.assertTrue(any(x.get('what') == 'charlooks' and x.get('character') == 'lucia' for x in log))
        self.assertTrue(any(x.get('what') == 'charlooks' and x.get('character') == 'jason' for x in log))

        after = L.read(out, lazy=True)
        self.assertEqual(after['characters']['lucia']['now'], 'vicki')
        self.assertEqual(after['characters']['jason']['now'], 'cal')

        # Restore BOTH Lucia and Jason back to their own looks in one apply!
        restored, rlog = savedit.apply(out, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']},
                'jason': {'preset': 'own', 'parts': ['face', 'hair', 'body']},
            }
        })
        self.assertGreaterEqual(len(rlog), 2)
        final = L.read(restored, lazy=True)
        self.assertEqual(final['characters']['lucia']['now'], 'own')
        self.assertEqual(final['characters']['jason']['now'], 'own')


if __name__ == '__main__':
    unittest.main()
