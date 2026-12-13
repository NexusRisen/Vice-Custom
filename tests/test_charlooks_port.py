# Vice Custom - Copyright (C) 2026 NexusRisen - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""End-to-end verification of ported Character Looks / working NPC Swap (Lucia + Jason in one save)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))

import charlooks as L
import featurelib as fl
import itemcode
import items as IT
import npcdress
import npcpieces
import outfiteditor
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
    return [json.loads(L.EMPTY_ENTRY) for _ in range(23)]


def _synthetic_save():
    l_look = [(int(k, 16), BASE) for g in ('face', 'body', 'hair') for k in L.OWN_LOOK['lucia'][g]]
    j_look = [(int(k, 16), BASE) for g in ('face', 'body', 'hair') for k in L.OWN_LOOK['jason'][g]]
    l_over = {LOOK: (l_look, 0, 0), LOOK2: (l_look, 0, 0), WORN: ([(0x239be3cc, BASE)], 0, 0), SAVED: ([(0x239be3cc, BASE)], T.OUTFIT, 0)}
    j_over = {LOOK: (j_look, 0, 0), LOOK2: (j_look, 0, 0), WORN: ([(0x239be3cc, BASE)], 0, 0)}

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

        # Only looks with verified outfit draw-cache/pieces report 'outfit' in read().parts
        rd = L.read(_synthetic_save(), lazy=True)
        lucia_outfit = {e['id'] for e in rd['presets']['lucia'] if 'outfit' in (e.get('parts') or [])}
        jason_outfit = ({e['id'] for e in rd['presets']['jason'] if 'outfit' in (e.get('parts') or [])}
                        | {e['id'] for e in gen['jason'] if 'outfit' in (e.get('parts') or [])})
        self.assertEqual(lucia_outfit, {'mandy', 'vicki', 'tal_sr', 'valentina', 'nicole'})
        self.assertEqual(jason_outfit, {'hitman', 'tal_kb'})
        niko = next(e for e in rd['presets']['jason'] if e['id'] == 'hitman')
        self.assertTrue(niko.get('whole'))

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

    def test_ambient_people_looks_matched_body_skin_and_stripper_apply(self):
        ppl = [p for (_, _), p in L.PRESETS.items() if p.get('kind') == 'people']
        self.assertGreaterEqual(len(ppl), 1000)
        for p in ppl:
            self.assertEqual(len(p['body']), 2, f"Missing matched body skin for {p['id']}")
            for k, _ in p['body']:
                self.assertIn(k, L.ALL_CACHE, f"Body kit {k} missing from ALL_CACHE")
                self.assertIn(L.ROLES.get(k), ('hands', 'feet'))

        strip = L.PRESETS[('lucia', 's_f_x_pg_stripclubdancers_00')]
        self.assertEqual(strip['body'], [['d16402d4', '44e21c90'], ['19c25032', '44e21c90']])
        self.assertTrue(strip.get('skinMatched'))
        self.assertTrue(L.skin_unsure(strip))
        gen_entry = next(e for e in L.generated()['lucia'] if e['id'] == 's_f_x_pg_stripclubdancers_00')
        self.assertEqual(gen_entry['parts'], ['face', 'hair', 'body'])

        b = _synthetic_save()
        out, log = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 's_f_x_pg_stripclubdancers_00', 'parts': ['face', 'hair', 'body']},
            }
        })
        self.assertTrue(log[0]['cache'])
        self.assertNotIn('cacheSkipped', log[0])
        self.assertEqual(L.read(out, lazy=True)['characters']['lucia']['now'], 's_f_x_pg_stripclubdancers_00')

        t = fl.Save(out).text(L.LOOKS)
        rec_kits = {k for _, _, ks in L.records(t, 'lucia') for k, _ in ks}
        st = L.worn_state(t, 'lucia')
        worn_kits = {k for k, _ in st['kits'][1]}
        cache_kits = {L._kitid(e) for e in st['cache'][1]}
        for kit in ('d16402d4', '19c25032'):
            self.assertIn(kit, rec_kits)
            self.assertIn(kit, worn_kits)
            self.assertIn(kit, cache_kits)
        self.assertIn('6223edff', cache_kits)

        # Idempotent re-apply
        out2, log2 = savedit.apply(out, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 's_f_x_pg_stripclubdancers_00', 'parts': ['face', 'hair', 'body']},
            }
        })
        self.assertEqual(log2, [])
        self.assertEqual(out2, out)

        # ownSkin keeps Lucia's original body skin while keeping the NPC head/hair
        out_own, _ = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 's_f_x_pg_stripclubdancers_00', 'parts': ['face', 'hair', 'body'], 'ownSkin': True},
            }
        })
        st_own = L.worn_state(fl.Save(out_own).text(L.LOOKS), 'lucia')
        self.assertNotIn('d16402d4', {k for k, _ in st_own['kits'][1]})
        self.assertNotIn('19c25032', {k for k, _ in st_own['kits'][1]})

        # Restore removes the ambient body skin cleanly
        restored, _ = savedit.apply(out, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}}
        })
        self.assertEqual(L.read(restored, lazy=True)['characters']['lucia']['now'], 'own')
        st_r = L.worn_state(fl.Save(restored).text(L.LOOKS), 'lucia')
        self.assertNotIn('d16402d4', {k for k, _ in st_r['kits'][1]})
        self.assertNotIn('d16402d4', {L._kitid(e) for e in st_r['cache'][1]})

    def test_body_sliders_standalone_and_with_npc_look(self):
        self.assertEqual(len(L.SLIDERS), 35)
        self.assertGreater(len(L.SHAPE_LAYER), 500)
        b = _synthetic_save()
        s_butt = next(s for s in L.SLIDERS if s['name'] == 'Butt: shape')
        s_biceps = next(s for s in L.SLIDERS if s['name'] == 'Muscle: biceps')

        # Standalone sliders on Lucia
        out, log = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'shape': {s_butt['id']: s_butt['opts'][-1][1], s_biceps['id']: s_biceps['opts'][-1][1]}},
            }
        })
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['sliders'], 2)
        shape = L.read(out, lazy=True)['characters']['lucia']['shape']
        self.assertEqual(shape.get(s_butt['id']), s_butt['opts'][-1][1])
        self.assertEqual(shape.get(s_biceps['id']), s_biceps['opts'][-1][1])

        # Clear sliders back to base
        cleared, _ = savedit.apply(out, {
            'charLooks': {'experimental': True, 'lucia': {'shape': {s_butt['id']: '', s_biceps['id']: ''}}}
        })
        self.assertEqual(L.read(cleared, lazy=True)['characters']['lucia']['shape'], {})

        # Combined sliders + Strip Club Dancers NPC look
        comb, _ = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {
                    'preset': 's_f_x_pg_stripclubdancers_00',
                    'parts': ['face', 'hair', 'body'],
                    'shape': {s_butt['id']: s_butt['opts'][-1][1]},
                },
            }
        })
        rd = L.read(comb, lazy=True)
        self.assertEqual(rd['characters']['lucia']['now'], 's_f_x_pg_stripclubdancers_00')
        self.assertEqual(rd['characters']['lucia']['shape'].get(s_butt['id']), s_butt['opts'][-1][1])

    def test_npcdress_keeps_npc_look_and_outfiteditor_lookpieces(self):
        b = _synthetic_save()
        swapped, _ = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 's_f_x_pg_stripclubdancers_00', 'parts': ['face', 'hair', 'body']},
            }
        })
        l_garment = next('%08x' % g for g, e in IT.ITEMS.items()
                         if e.get('l') == 4 and 'L' in e.get('c', '') and g not in IT.OWNER_ONLY and g != 0x239be3cc)
        dressed, dlog = savedit.apply(swapped, {
            'npcDress': {'experimental': True, 'lucia': {'kits': [[l_garment, '44e21c90']]}}
        })
        self.assertTrue(any(x.get('what') == 'npcdress' for x in dlog))
        st = L.worn_state(fl.Save(dressed).text(L.LOOKS), 'lucia')
        worn_ids = {k for k, _ in st['kits'][1]}
        self.assertIn(l_garment, worn_ids)
        self.assertIn('6223edff', worn_ids)
        self.assertIn('d16402d4', worn_ids)
        self.assertIn('19c25032', worn_ids)

        # outfiteditor.read() separates active NPC lookPieces from clothes
        oe = outfiteditor.read(dressed)
        lucia_oe = next(c for c in oe['characters'] if c['key'] == 'lucia')
        look_pcs = set(lucia_oe['current'].get('lookPieces') or [])
        self.assertIn('6223edff', look_pcs)
        self.assertIn('d16402d4', look_pcs)
        self.assertNotIn(l_garment, look_pcs)

        # npcdress.hold / rekeep guard preserves NPC look pieces on unrelated save edits
        held = npcdress.hold(dressed)
        self.assertIn('lucia', held)

    def test_npcpieces_and_itemcode_lookup(self):
        info = npcpieces.info(0x9300b144)
        self.assertIsNotNone(info)
        self.assertEqual(info['name'], 'Gilet biker (Delights Bouncer)')
        self.assertEqual(info['fit'], 'mr1')
        self.assertEqual(info['who'], ['jason'])
        self.assertEqual(info['confirmed']['platform'], 'PS5')

        r = itemcode.lookup('0x9300B144')
        self.assertEqual(r['hash'], '9300b144')
        self.assertEqual(r['npc']['name'], 'Gilet biker (Delights Bouncer)')
        self.assertEqual(r['npc']['confirmed']['platform'], 'PS5')


if __name__ == '__main__':
    unittest.main()
