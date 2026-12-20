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

    def test_mud_park_party_custom_skin_hair_and_outfits_in_one_save(self):
        b = _synthetic_save()
        # Verify ambient metadata (outfits=40 & eth='cau') exposed in generated presets
        gen_l = {p['id']: p for p in L.generated()['lucia']}
        mpp = gen_l['ped_708499aa']
        self.assertEqual(mpp['name'], 'Mud Park Party (F)')
        self.assertEqual(mpp['outfits'], 40)
        self.assertEqual(mpp['eth'], 'cau')

        # Apply Mud Park Party (F) face + Deep/Black skin + Mandy hair + Thrillbilly Mud Club Camo Bikini in one commit
        camo = next(x for x in L.dress_presets()['lucia'] if x['id'] == 'mud_camo_bikini')
        mandy_hair = {k for k, _ in L.PRESETS[('lucia', 'mandy')]['hair'] if k in L.ALL_CACHE}
        self.assertTrue(mandy_hair)

        out, log = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {
                    'preset': 'ped_708499aa',
                    'parts': ['face', 'hair', 'body'],
                    'skin': 'afr',
                    'hairFrom': 'mandy',
                },
            },
            'npcDress': {
                'experimental': True,
                'lucia': {'kits': camo['kits']},
            },
        })
        cl_log = next(x for x in log if x.get('what') == 'charlooks')
        self.assertEqual(cl_log.get('skin'), 'afr')
        self.assertEqual(cl_log.get('hairFrom'), 'mandy')
        self.assertEqual(L.read(out, lazy=True)['characters']['lucia']['now'], 'ped_708499aa')

        t = fl.Save(out).text(L.LOOKS)
        st = L.worn_state(t, 'lucia')
        worn_kits = {k for k, _ in st['kits'][1]}
        cache_kits = {L._kitid(e) for e in st['cache'][1]}
        # Head from Mud Park Party (F), skin from 'afr', hair from Mandy, clothes from Mud Club Camo Bikini
        self.assertIn('2c961c9b', worn_kits)
        self.assertIn('2c961c9b', cache_kits)
        for sk in ('d16402d4', '19c25032'):
            self.assertIn(sk, worn_kits)
            self.assertIn(sk, cache_kits)
        for hk in mandy_hair:
            self.assertIn(hk, worn_kits)
            self.assertIn(hk, cache_kits)
        for ck, _ in camo['kits']:
            self.assertIn(ck, worn_kits)

        # Idempotent re-apply of customized look changes nothing
        out2, log2 = savedit.apply(out, {
            'charLooks': {
                'experimental': True,
                'lucia': {
                    'preset': 'ped_708499aa',
                    'parts': ['face', 'hair', 'body'],
                    'skin': 'afr',
                    'hairFrom': 'mandy',
                },
            }
        })
        self.assertEqual(log2, [])
        self.assertEqual(out2, out)

        # Restore removes custom head, hair, and skin cleanly
        restored, _ = savedit.apply(out, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}}
        })
        self.assertEqual(L.read(restored, lazy=True)['characters']['lucia']['now'], 'own')
        st_r = L.worn_state(fl.Save(restored).text(L.LOOKS), 'lucia')
        self.assertNotIn('d16402d4', {k for k, _ in st_r['kits'][1]})
        self.assertNotIn('2c961c9b', {k for k, _ in st_r['kits'][1]})

    def test_all_skin_tones_and_confirmed_look_hair_swap(self):
        b = _synthetic_save()
        tones = ('pale', 'cau', 'asi', 'lat', 'mea', 'afr', 'dark')
        # Verify every primary body skin tone for both Lucia and Jason uses a 100% unique GTA VI Albedo texture
        for who in ('lucia', 'jason'):
            seen_h, seen_f = set(), set()
            for code in tones:
                hk, fk = L.ETH.PEOPLE_SKIN[(who, code)]
                ah = json.loads(L.ALL_CACHE[hk])['$0xebacf18c'][0]['$0xe7cb9e1b']['$0xead733fc']['$data']
                af = json.loads(L.ALL_CACHE[fk])['$0xebacf18c'][0]['$0xe7cb9e1b']['$0xead733fc']['$data']
                self.assertNotIn(ah, seen_h, f'Duplicate hands albedo on {who}/{code}')
                self.assertNotIn(af, seen_f, f'Duplicate feet albedo on {who}/{code}')
                seen_h.add(ah)
                seen_f.add(af)

        for code in (*tones, 'own'):
            out, _ = savedit.apply(b, {
                'charLooks': {
                    'experimental': True,
                    'lucia': {'preset': 'ped_708499aa', 'parts': ['face', 'hair', 'body'], 'skin': code},
                }
            })
            st = L.worn_state(fl.Save(out).text(L.LOOKS), 'lucia')
            worn = {k for k, _ in st['kits'][1]}
            cache_ids = {L._kitid(e) for e in st['cache'][1]}
            if code == 'own':
                self.assertNotIn('806b7d17', worn)
            else:
                hk, fk = L.ETH.PEOPLE_SKIN[('lucia', code)]
                self.assertIn(hk, worn)
                self.assertIn(fk, worn)
                self.assertIn(hk, cache_ids)
                self.assertIn(fk, cache_ids)

        # Switching body skin on top of already-applied Mud Park Party (F) + Mud Club clothes keeps clothes & swaps skin
        camo = next(x for x in L.dress_presets()['lucia'] if x['id'] == 'mud_camo_bikini')
        s1, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'ped_708499aa', 'parts': ['face', 'hair', 'body']}},
            'npcDress': {'experimental': True, 'lucia': {'kits': camo['kits']}},
        })
        s2, l2 = savedit.apply(s1, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'ped_708499aa', 'parts': ['face', 'hair', 'body'], 'skin': 'mea'}},
        })
        self.assertEqual(l2[0].get('skin'), 'mea')
        worn_s2 = {k for k, _ in L.worn_state(fl.Save(s2).text(L.LOOKS), 'lucia')['kits'][1]}
        self.assertIn('48f70771', worn_s2)   # Deep Tan / Bronze hands
        self.assertIn('e1b598c9', worn_s2)   # Deep Tan / Bronze feet
        self.assertNotIn('806b7d17', worn_s2)
        for ck, _ in camo['kits']:
            self.assertIn(ck, worn_s2)

        # Story cast looks carry ethnicity tags for the face ethnicity filter
        rd = L.read(b, lazy=True)
        lu_cast = {p['id']: p for p in rd['presets']['lucia']}
        ja_cast = {p['id']: p for p in rd['presets']['jason']}
        self.assertEqual(lu_cast['mandy'].get('eth'), 'cau')
        self.assertEqual(lu_cast['vicki'].get('eth'), 'cau')
        self.assertEqual(lu_cast['tal_sr'].get('eth'), 'afr')
        self.assertEqual(lu_cast['nicole'].get('eth'), 'asi')
        self.assertEqual(lu_cast['andrea'].get('eth'), 'lat')
        self.assertEqual(ja_cast['hitman'].get('eth'), 'cau')
        self.assertEqual(ja_cast['drequan'].get('eth'), 'afr')

        # Confirmed CW look (mandy) also supports custom skin + swapped hair cleanly
        out_cw, log_cw = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mandy', 'parts': ['face', 'hair', 'body'], 'skin': 'lat', 'hairFrom': 'vicki'},
            }
        })
        self.assertEqual(log_cw[0].get('skin'), 'lat')
        self.assertEqual(log_cw[0].get('hairFrom'), 'vicki')
        st_cw = L.worn_state(fl.Save(out_cw).text(L.LOOKS), 'lucia')
        worn_cw = {k for k, _ in st_cw['kits'][1]}
        self.assertIn('499da9b2', worn_cw)
        self.assertIn('09a9d095', worn_cw)

    def test_all_dress_presets_pass_npcdress_apply(self):
        b = _synthetic_save()
        swapped, _ = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'ped_708499aa', 'parts': ['face', 'hair', 'body']},
                'jason': {'preset': 'ped_c06c2c4d', 'parts': ['face', 'hair', 'body']},
            }
        })
        presets = L.dress_presets()
        self.assertEqual(len(presets['lucia']), 8)
        self.assertEqual(len(presets['jason']), 3)
        for who in ('lucia', 'jason'):
            for dp in presets[who]:
                dressed, dlog = savedit.apply(swapped, {
                    'npcDress': {'experimental': True, who: {'kits': dp['kits']}}
                })
                self.assertTrue(any(x.get('what') == 'npcdress' for x in dlog), f'{who}/{dp["id"]}')
                worn = {k for k, _ in L.worn_state(fl.Save(dressed).text(L.LOOKS), who)['kits'][1]}
                for ck, _ in dp['kits']:
                    self.assertIn(ck, worn, f'{who}/{dp["id"]} missing {ck}')

    def test_trailer_mud_girl_exact_head_outfit_and_body_mud(self):
        b = _synthetic_save()
        rd = L.read(b, lazy=True)
        lu_by_id = {p['id']: p for p in rd['presets']['lucia']}
        self.assertIn('mud_park_trailer', lu_by_id)
        tm = lu_by_id['mud_park_trailer']
        self.assertEqual(tm['name'], 'Mud Park Party (Trailer Girl · Tanned)')
        self.assertEqual(tm['model'], '0x708499aa')
        self.assertEqual(tm['eth'], 'cau')
        self.assertFalse(tm['faceOnly'])

        dp = next(x for x in L.dress_presets()['lucia'] if x['id'] == 'mud_trailer_girl')
        out, log = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mud_park_trailer', 'parts': ['face', 'hair', 'body']},
            },
            'npcDress': {
                'experimental': True,
                'lucia': {'kits': dp['kits']},
            },
        })
        self.assertEqual(L.read(out, lazy=True)['characters']['lucia']['now'], 'mud_park_trailer')
        st = L.worn_state(fl.Save(out).text(L.LOOKS), 'lucia')
        worn = {k for k, _ in st['kits'][1]}
        cache_ids = {L._kitid(e) for e in st['cache'][1]}
        # Tanned Trailer Mud Girl: story-paletted 0x469caf38 (Palette 0xfcef23e3), eyes, lashes, Mud Park wavy hair, Tan body skin
        for k in ('469caf38', 'f6ab3946', '363897d8', '0b8fe25c', '48f70771', 'e1b598c9'):
            self.assertIn(k, worn)
            self.assertIn(k, cache_ids)
        head_cache = next(e for e in st['cache'][1] if L._kitid(e) == '469caf38')
        self.assertEqual(json.loads(head_cache)['$0x5ecf9331']['$data'], '0xfcef23e3')

        # Verify now() cleanly distinguishes mud_park_trailer from belinda_harrington & countryclubstaffbar
        bel_out, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'belinda_harrington', 'parts': ['face', 'hair', 'body']}}
        })
        self.assertEqual(L.read(bel_out, lazy=True)['characters']['lucia']['now'], 'belinda_harrington')
        cc_out, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 's_f_x_aa_countryclubstaffbar_00', 'parts': ['face', 'hair', 'body']}}
        })
        self.assertEqual(L.read(cc_out, lazy=True)['characters']['lucia']['now'], 's_f_x_aa_countryclubstaffbar_00')

        # All 6 White US Flag bikini / stained cutoffs / cap / boots / wristband pieces worn
        for ck, _ in dp['kits']:
            self.assertIn(ck, worn)
        # Idempotent re-apply
        out2, log2 = savedit.apply(out, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mud_park_trailer', 'parts': ['face', 'hair', 'body']},
            },
        })
        self.assertEqual(log2, [])
        self.assertEqual(out2, out)

    def test_face_complexion_override_cached_and_restored(self):
        b = _synthetic_save()
        rd = L.read(b, lazy=True)
        cx_ids = [c['id'] for c in rd.get('complexions') or []]
        self.assertIn('auto', cx_ids)
        self.assertIn('none', cx_ids)
        self.assertIn('vicki', cx_ids)
        self.assertIn('mandy', cx_ids)
        self.assertIn('val', cx_ids)

        # Every non-empty complexion kit ID is a real GTA VI complexion in ROLES
        for code, kit in L.COMPLEXION_KITS.items():
            if kit:
                self.assertEqual(L.ROLES.get(kit), 'complexion', f'{code}/{kit}')

        # Test all complexion options on Mud Park Trailer Girl (0x469caf38) + ambient Country Club (0x1993942f)
        for pid in ('mud_park_trailer', 's_f_x_aa_countryclubstaffbar_00'):
            for code, kit in L.COMPLEXION_KITS.items():
                out, log = savedit.apply(b, {
                    'charLooks': {
                        'experimental': True,
                        'lucia': {'preset': pid, 'parts': ['face', 'hair', 'body'], 'complexion': code},
                    }
                })
                self.assertEqual(log[0].get('complexion'), code)
                self.assertEqual(L.read(out, lazy=True)['characters']['lucia']['now'], pid)
                t = fl.Save(out).text(L.LOOKS)
                r0 = {k for k, _ in next(ks for sl, _, ks in L.records(t, 'lucia') if sl == LOOK)}
                st_cx = L.worn_state(t, 'lucia')
                worn_ids = {k for k, _ in st_cx['kits'][1]}
                cache_ids = {L._kitid(e) for e in st_cx['cache'][1]}
                if kit:
                    self.assertIn(kit, r0)
                    self.assertIn(kit, worn_ids)
                    if kit in L.ALL_CACHE:
                        self.assertIn(kit, cache_ids)
                else:
                    self.assertFalse(any(L._role('lucia', k) == 'complexion' for k in r0))
                    self.assertFalse(any(L._role('lucia', k) == 'complexion' for k in worn_ids))

        # Switching from one complexion (val) to another (mandy) replaces it cleanly in worn + look + cache
        out_val, log_val = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mud_park_trailer', 'parts': ['face', 'hair', 'body'], 'skin': 'cau', 'complexion': 'val'},
            }
        })
        self.assertEqual(log_val[0].get('skin'), 'cau')
        self.assertEqual(log_val[0].get('complexion'), 'val')
        out_val2, log_val2 = savedit.apply(out_val, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mud_park_trailer', 'parts': ['face', 'hair', 'body'], 'skin': 'cau', 'complexion': 'val'},
            }
        })
        self.assertEqual(log_val2, [])
        self.assertEqual(out_val2, out_val)

        out_sw, _ = savedit.apply(out_val, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'mud_park_trailer', 'parts': ['face', 'hair', 'body'], 'skin': 'cau', 'complexion': 'mandy'},
            }
        })
        st_sw = L.worn_state(fl.Save(out_sw).text(L.LOOKS), 'lucia')
        worn_sw = {k for k, _ in st_sw['kits'][1]}
        self.assertIn('14e0819e', worn_sw)
        self.assertNotIn('69967828', worn_sw)
        self.assertNotIn('69967828', {L._kitid(e) for e in st_sw['cache'][1]})

        # Stripping complexion on CW look (vicki) removes 3f39c350 from look records, worn, and render cache
        out_vicki_raw, _ = savedit.apply(b, {
            'charLooks': {
                'experimental': True,
                'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body'], 'complexion': 'none'},
            }
        })
        tv = fl.Save(out_vicki_raw).text(L.LOOKS)
        r0_v = {k for k, _ in next(ks for sl, _, ks in L.records(tv, 'lucia') if sl == LOOK)}
        st_v = L.worn_state(tv, 'lucia')
        worn_v = {k for k, _ in st_v['kits'][1]}
        cache_v = {L._kitid(e) for e in st_v['cache'][1]}
        self.assertNotIn('3f39c350', r0_v)
        self.assertNotIn('3f39c350', worn_v)
        self.assertNotIn('3f39c350', cache_v)

        # Restore back to own clears complexion from both worn and render cache cleanly
        restored, _ = savedit.apply(out_val, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}}
        })
        self.assertEqual(L.read(restored, lazy=True)['characters']['lucia']['now'], 'own')
        st_r = L.worn_state(fl.Save(restored).text(L.LOOKS), 'lucia')
        self.assertNotIn('69967828', {k for k, _ in st_r['kits'][1]})
        self.assertNotIn('69967828', {L._kitid(e) for e in st_r['cache'][1]})

        # Reject invalid complexion or complexion on 'own' / 'whole' recipe
        with self.assertRaises(fl.FeatureError):
            savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'mud_park_trailer', 'complexion': 'bogus'}}})
        with self.assertRaises(fl.FeatureError):
            savedit.apply(b, {'charLooks': {'experimental': True, 'lucia': {'preset': 'own', 'complexion': 'val'}}})
        with self.assertRaises(fl.FeatureError):
            savedit.apply(b, {'charLooks': {'experimental': True, 'jason': {'preset': 'hitman', 'complexion': 'val'}}})

    def test_vicki_drops_lucia_upper_body_and_decals_and_keeps_own_complexion(self):
        b = _synthetic_save()
        # Vicki drops Lucia's upper-body skin c4a50ff5 so Vicki's torso/tattoos show cleanly
        out_v, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']}}
        })
        tv = fl.Save(out_v).text(L.LOOKS)
        r0_v = {k for k, _ in next(ks for sl, _, ks in L.records(tv, 'lucia') if sl == LOOK)}
        self.assertNotIn('c4a50ff5', r0_v)
        for extra in ('4f23a9d1', 'dd500b66', '1da907af'):
            self.assertIn(extra, r0_v)
        # Stray Mandy/Vicki body decal d7ecebfc is surfaced in lookTattoos
        rd_v = L.read(out_v, lazy=True)
        self.assertIn('d7ecebfc', rd_v['characters']['lucia']['lookTattoos'])
        self.assertIn('bdee046e', rd_v['characters']['lucia']['lookTattoos'])

        # Switching Vicki -> ownSkin restores Lucia's c4a50ff5 cleanly
        out_vo, _ = savedit.apply(out_v, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body'], 'ownSkin': True}}
        })
        r0_vo = {k for k, _ in next(ks for sl, _, ks in L.records(fl.Save(out_vo).text(L.LOOKS), 'lucia') if sl == LOOK)}
        self.assertIn('c4a50ff5', r0_vo)

        # Restoring Vicki -> own puts c4a50ff5 back too
        out_own, _ = savedit.apply(out_v, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}}
        })
        r0_own = {k for k, _ in next(ks for sl, _, ks in L.records(fl.Save(out_own).text(L.LOOKS), 'lucia') if sl == LOOK)}
        self.assertIn('c4a50ff5', r0_own)

        # A look without its own complexion (e.g. ambient/people swap on Jason) preserves Jason's own complexion 55a08b23
        out_ppl, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'jason': {'preset': 'ped_c06c2c4d', 'parts': ['face', 'hair', 'body']}}
        })
        r0_ppl = {k for k, _ in next(ks for sl, _, ks in L.records(fl.Save(out_ppl).text(L.LOOKS), 'jason') if sl == LOOK)}
        self.assertIn('55a08b23', r0_ppl)
        # Explicit complexion='none' still strips Jason's own complexion 55a08b23
        out_raw, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'jason': {'preset': 'ped_c06c2c4d', 'parts': ['face', 'hair', 'body'], 'complexion': 'none'}}
        })
        r0_raw = {k for k, _ in next(ks for sl, _, ks in L.records(fl.Save(out_raw).text(L.LOOKS), 'jason') if sl == LOOK)}
        self.assertNotIn('55a08b23', r0_raw)

    def test_body_sliders_reconcile_stale_worn_and_render_cache_entries(self):
        b = _synthetic_save()
        # Apply Vicki first (Vicki caches shape kit c16b785b on layer e6ddd8d7 in BOTH worn and $0xcabbe057)
        out_v, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {'preset': 'vicki', 'parts': ['face', 'hair', 'body']}}
        })
        tv = fl.Save(out_v).text(L.LOOKS)
        st_v = L.worn_state(tv, 'lucia')
        self.assertIn('c16b785b', {k for k, _ in st_v['kits'][1]})
        self.assertIn('c16b785b', {L._kitid(e) for e in st_v['cache'][1]})

        # 1) Standalone body slider clearing layer e6ddd8d7 must clear stale c16b785b from worn AND $0xcabbe057
        out_clr, log_clr = savedit.apply(out_v, {
            'charLooks': {'experimental': True, 'lucia': {'shape': {'e6ddd8d7': ''}}}
        })
        self.assertTrue(log_clr[0]['worn'])
        self.assertTrue(log_clr[0]['cache'])
        st_clr = L.worn_state(fl.Save(out_clr).text(L.LOOKS), 'lucia')
        self.assertNotIn('c16b785b', {k for k, _ in st_clr['kits'][1]})
        self.assertNotIn('c16b785b', {L._kitid(e) for e in st_clr['cache'][1]})
        # Idempotent re-apply
        out_clr2, log_clr2 = savedit.apply(out_clr, {
            'charLooks': {'experimental': True, 'lucia': {'shape': {'e6ddd8d7': ''}}}
        })
        self.assertEqual((out_clr2, log_clr2), (out_clr, []))

        # 2) Standalone body slider switching layer e6ddd8d7 to cached kit 1283a1ae updates worn AND $0xcabbe057
        out_sw, _ = savedit.apply(out_v, {
            'charLooks': {'experimental': True, 'lucia': {'shape': {'e6ddd8d7': '1283a1ae'}}}
        })
        st_sw = L.worn_state(fl.Save(out_sw).text(L.LOOKS), 'lucia')
        self.assertIn('1283a1ae', {k for k, _ in st_sw['kits'][1]})
        self.assertNotIn('c16b785b', {k for k, _ in st_sw['kits'][1]})
        self.assertIn('1283a1ae', {L._kitid(e) for e in st_sw['cache'][1]})
        self.assertNotIn('c16b785b', {L._kitid(e) for e in st_sw['cache'][1]})

        # 3) Preset + shape override on Vicki (overriding both worn shape c16b785b and looked shape 9187134f)
        out_ps, _ = savedit.apply(b, {
            'charLooks': {'experimental': True, 'lucia': {
                'preset': 'vicki', 'parts': ['face', 'hair', 'body'],
                'shape': {'e6ddd8d7': '', 'e740422f': ''},
            }}
        })
        st_ps = L.worn_state(fl.Save(out_ps).text(L.LOOKS), 'lucia')
        self.assertNotIn('c16b785b', {k for k, _ in st_ps['kits'][1]})
        cache_ps = {L._kitid(e) for e in st_ps['cache'][1]}
        self.assertNotIn('c16b785b', cache_ps)
        self.assertNotIn('9187134f', cache_ps)


if __name__ == '__main__':
    unittest.main()
