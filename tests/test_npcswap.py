"""npcswap.py: GTA VI NPC / player model swap in PlayerPed (0xe528fe31) and ScriptInitialSpawn (0xec2a7ce9).

Tests:
  * Catalog integrity (verified GTA VI ped hashes, zero GTA V legacy junk, zero child/null entries, featured NPCs).
  * Reading vanilla Lucia, vanilla Jason, NPC-swapped (synced and ped-only), zeroed PlayerPed, and broken layouts.
  * Swapping to story characters (Mandy, Vicki, Valentina, Cal, Raul), creatures (Alien), wildlife (Alligator),
    custom model names (auto-joaat), and custom 8-hex hashes.
  * Signed 32-bit vs unsigned 32-bit integer encoding (both high-bit-set negative i32 and positive i32 hashes).
  * syncSpawn=True (both PlayerPed and LastPlayerCharacter) vs syncSpawn=False (PlayerPed only, keepCharacter).
  * Restoring back to vanilla Lucia / Jason so teleport.read() passes again.
  * Byte-exactness outside the swapped integer token(s), idempotency, and all error refusals.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth

import featurelib as fl
import money
import npcswap
import npcswapdata as D
import teleport

LUCIA = fl.joaat('player_lucia')
JASON = fl.joaat('player_jason')


def make_save(ped_model=LUCIA, spawn_model=None, pos=(-3170.608154, -6655.684082, 3.280289), with_spawn=True):
    p = '{"$x":%.6f,"$y":%.6f,"$z":%.6f}' % pos
    ped = (
        '{"$0x7a47cb05":{"$0xe528fe31":{"$0x4e97df33":%d,"$0x0c928991":%s,"$0x2b1468f0":true,'
        '"$0x0834e1d0":155.306183,"$0x4802abf7":100.000000,"$0x1ab99a0d":772601983,"$0x1b02caf4":[]}}}'
        % (ped_model, p)
    ).encode()
    secs = [(0x765fb4e3, synth.code_section(0x765fb4e3, {'$0xc8893d05': 9})), (npcswap.PED, ped)]
    if with_spawn:
        sm = npcswap.signed32(ped_model if spawn_model is None else spawn_model)
        spawn = (
            '{"$0x24d043f2":{"$0xec2a7ce9":{"$0x45a134ec":{"$0xdee94c27":{"$0x2118c848":%s,"$0x72f469e2":%d,'
            '"$0xf9c3b122":0,"$0x353ff1e9":0,"$0xebc4f380":0.000000,"$0x98775f68":1568021826,"$0x6bc7b5af":false,'
            '"$0x5e5ae6ce":1795510198},"$0x9e1e8a1b":[{"$0x5f0b1a1e":0,"$0x0d9b8d5c":0}]}}}}'
            % (p, sm)
        ).encode()
        secs.append((npcswap.SPAWN, spawn))
    return synth.container(secs)


class CatalogIntegrity(unittest.TestCase):
    def test_all_hashes_match_joaat_and_no_duplicates(self):
        self.assertGreater(len(D.PEDS), 500)
        seen_h, seen_n = set(), set()
        for row in D.PEDS:
            hx, name, label, cat = row[0], row[1], row[2], row[3]
            self.assertEqual(len(hx), 8)
            self.assertRegex(hx, r'^[0-9a-f]{8}$')
            if name:
                self.assertEqual(int(hx, 16), fl.joaat(name), f'Hash mismatch for {name}')
                self.assertNotIn(name, seen_n, f'Duplicate name {name}')
                seen_n.add(name)
            self.assertNotIn(hx, seen_h, f'Duplicate hash {hx}')
            self.assertTrue(label)
            self.assertIn(cat, ('protagonist', 'story', 'creature', 'street', 'animal'))
            # No child/baby/null models
            self.assertNotIn('baby', name)
            self.assertNotIn('child', label.lower())
            self.assertNotEqual(name, 'cs_null')
            seen_h.add(hx)

    def test_key_gta6_characters_and_creatures_present(self):
        for name in (
            'player_lucia', 'player_jason', 'player_story000_00', 'player_story000_01',
            'cs_vicki', 'cs_mandy', 'cs_valentina', 'cs_cal', 'cs_raul', 'cs_brian_heder',
            'cs_boobie_ike', 'cs_drequan', 'cs_andy', 'cs_kent_paul',
            'sc_alien', 'crr_alligator_american_m_00', 'crm_dog_bulldogfrench_m_00',
        ):
            self.assertIn(name, D.BY_NAME, f'Missing expected GTA VI ped {name}')
        # Verify GTA V legacy characters are NOT present
        for gtav in ('cs_lamardavis_02', 'ig_stevehains', 'player_zero', 's_m_y_cop_01'):
            self.assertNotIn(gtav, D.BY_NAME)

    def test_nate_bozer_restored_story_peds_and_stripper_art(self):
        # Nate Bozer (mb1 skeleton) + other non-fr1/mr1 characters carry exact body fit and art
        nate = D.BY_NAME.get('cs_nate_bozer')
        self.assertIsNotNone(nate)
        self.assertEqual(nate[0], 'd915efa6')
        self.assertEqual(nate[4], 'mb1')
        self.assertTrue(nate[5].startswith('street_peds/'))
        self.assertTrue(nate[6].startswith('thumbs_hq/'))
        self.assertTrue(nate[8])
        for nm, fit in (
            ('cs_francisco_delgado', 'mb1'),
            ('cs_raina_koleva', 'fb1'),
            ('cs_shanese', 'fo1'),
            ('u_m_m_tower_able_00', 'mo1'),
        ):
            self.assertIn(nm, D.BY_NAME)
            self.assertEqual(D.BY_NAME[nm][4], fit)
        # Restored story peds previously dropped by broad substring skips
        for nm in (
            'cs_hitman', 'cs_cameron', 'cs_camila_fuentes', 'cs_mia_caminos', 'cs_lorena_caminos',
            'cs_chester', 'cs_chester_fuller', 'cs_cullen', 'cs_mam_matthews', 'cs_mattia', 'cs_watchdealer',
        ):
            self.assertIn(nm, D.BY_NAME, f'Missing restored story ped {nm}')
        # Ambient charlooks model cross-indexed with portrait & 3D GLB
        strip = D.BY_NAME.get('s_f_x_pg_stripclubdancers_00')
        self.assertIsNotNone(strip)
        self.assertEqual(strip[0], '77958696')
        self.assertTrue(strip[5].startswith('street_peds/'))
        self.assertTrue(strip[6].startswith('thumbs_hq/'))


class ReadAndResolve(unittest.TestCase):
    def test_read_vanilla_lucia_and_jason(self):
        rl = npcswap.read(make_save(LUCIA))
        self.assertIsNone(rl['problem'])
        self.assertEqual(rl['pedHash'], 'd058819f')
        self.assertEqual(rl['pedUnsigned'], 3495461279)
        self.assertEqual(rl['spawnHash'], 'd058819f')
        self.assertEqual(rl['spawnSigned'], -799506017)
        self.assertTrue(rl['synced'])
        self.assertTrue(rl['isVanilla'])
        self.assertFalse(rl['swapped'])
        self.assertEqual(rl['protagonist'], 'lucia')

        rj = npcswap.read(make_save(JASON))
        self.assertIsNone(rj['problem'])
        self.assertEqual(rj['pedHash'], '072b3ff4')
        self.assertEqual(rj['protagonist'], 'jason')
        self.assertTrue(rj['isVanilla'])

    def test_read_zeroed_playerped_refused(self):
        r = npcswap.read(make_save(ped_model=0, pos=(0.0, 0.0, 0.0)))
        self.assertEqual(r['problem'], 'npcswap_no_player')

    def test_resolve_all_input_forms(self):
        self.assertEqual(npcswap.resolve('lucia')['hash'], LUCIA)
        self.assertEqual(npcswap.resolve('jason')['hash'], JASON)
        self.assertEqual(npcswap.resolve('cs_vicki')['id'], '13ee48c8')
        self.assertEqual(npcswap.resolve('0xD7C0CDFF')['name'], 'cs_mandy')
        self.assertEqual(npcswap.resolve('d7c0cdff')['name'], 'cs_mandy')
        self.assertEqual(npcswap.resolve(0x13ee48c8)['name'], 'cs_vicki')
        custom = npcswap.resolve('custom_test_ped_99')
        self.assertEqual(custom['hash'], fl.joaat('custom_test_ped_99'))
        self.assertFalse(custom['known'])
        custom_hex = npcswap.resolve('0x12345678')
        self.assertEqual(custom_hex['hash'], 0x12345678)
        self.assertFalse(custom_hex['known'])

    def test_resolve_refuses_bad_and_blocked(self):
        for bad in ('', '   ', '0x00000000', 0, True, False, None, 'has spaces!', '../bad'):
            with self.assertRaises(fl.FeatureError):
                npcswap.resolve(bad)
        for blocked in ('cs_null', 'cs_kat_baby', 'some_child_ped'):
            with self.assertRaises(fl.FeatureError) as cm:
                npcswap.resolve(blocked)
            self.assertEqual(str(cm.exception), 'not_offered')


class ApplySwap(unittest.TestCase):
    def test_swap_synced_high_bit_hash_mandy(self):
        b0 = make_save(LUCIA)
        out, log = npcswap.apply(b0, {'model': 'cs_mandy', 'syncSpawn': True})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['toHash'], 'd7c0cdff')
        self.assertTrue(log[0]['syncSpawn'])

        r = npcswap.read(out)
        self.assertIsNone(r['problem'])
        self.assertEqual(r['pedHash'], 'd7c0cdff')
        self.assertEqual(r['pedUnsigned'], 0xd7c0cdff)
        self.assertEqual(r['spawnHash'], 'd7c0cdff')
        self.assertEqual(r['spawnSigned'], npcswap.signed32(0xd7c0cdff))
        self.assertLess(r['spawnSigned'], 0)
        self.assertTrue(r['synced'])
        self.assertTrue(r['swapped'])
        self.assertFalse(r['isVanilla'])

        # Idempotent: applying again changes nothing
        out2, log2 = npcswap.apply(out, {'model': 'cs_mandy', 'syncSpawn': True})
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_swap_synced_low_bit_hash_vicki_and_restore_lucia(self):
        b0 = make_save(LUCIA)
        swapped, _ = npcswap.apply(b0, {'model': 'cs_vicki'})
        r = npcswap.read(swapped)
        self.assertEqual(r['pedHash'], '13ee48c8')
        self.assertEqual(r['spawnHash'], '13ee48c8')
        self.assertEqual(r['spawnSigned'], 0x13ee48c8)

        restored, rlog = npcswap.apply(swapped, {'restore': 'lucia'})
        self.assertEqual(len(rlog), 1)
        self.assertEqual(restored, b0)                 # byte-for-byte identical to original Lucia save!
        self.assertIsNone(teleport.read(restored)['problem'])

    def test_swap_ped_only_keeps_protagonist_spawn(self):
        b0 = make_save(JASON)
        out, log = npcswap.apply(b0, {'model': 'crr_alligator_american_m_00', 'syncSpawn': False})
        self.assertEqual(len(log), 1)
        self.assertFalse(log[0]['syncSpawn'])

        r = npcswap.read(out)
        self.assertEqual(r['pedHash'], '9dc87641')
        self.assertEqual(r['spawnHash'], '072b3ff4')   # LastPlayerCharacter stayed Jason!
        self.assertEqual(r['protagonist'], 'jason')
        self.assertFalse(r['synced'])
        self.assertTrue(r['swapped'])

        # Verify ScriptInitialSpawn section bytes did not change at all
        e0, s0, _, _, _ = money._load(b0)
        e1, s1, _, _, _ = money._load(out)
        self.assertEqual(s0[money._sec(e0, npcswap.SPAWN)], s1[money._sec(e1, npcswap.SPAWN)])

    def test_swap_ped_only_with_keep_character(self):
        b0 = make_save(LUCIA)
        out, _ = npcswap.apply(b0, {'model': 'sc_alien', 'syncSpawn': False, 'keepCharacter': 'jason'})
        r = npcswap.read(out)
        self.assertEqual(r['pedHash'], 'c17299e9')
        self.assertEqual(r['spawnHash'], '072b3ff4')
        self.assertEqual(r['protagonist'], 'jason')

    def test_switch_lucia_to_jason_always_syncs_both(self):
        b0 = make_save(LUCIA)
        out, _ = npcswap.apply(b0, {'model': 'jason', 'syncSpawn': False})
        r = npcswap.read(out)
        self.assertEqual(r['pedHash'], '072b3ff4')
        self.assertEqual(r['spawnHash'], '072b3ff4')
        self.assertTrue(r['isVanilla'])
        self.assertEqual(teleport.read(out)['character'], 'jason')

    def test_byte_exact_other_fields_preserved(self):
        b0 = make_save(LUCIA)
        out, _ = npcswap.apply(b0, {'model': 'cs_cal', 'syncSpawn': True})
        e0, s0, _, _, _ = money._load(b0)
        e1, s1, _, _, _ = money._load(out)
        # Unrelated section byte-identical
        self.assertEqual(s0[money._sec(e0, 0x765fb4e3)], s1[money._sec(e1, 0x765fb4e3)])
        # PlayerPed only differs at the integer token
        p0 = s0[money._sec(e0, npcswap.PED)]
        p1 = s1[money._sec(e1, npcswap.PED)]
        self.assertEqual(p0.replace(str(LUCIA).encode(), str(fl.joaat('cs_cal')).encode(), 1), p1)

    def test_works_without_spawn_section(self):
        b0 = make_save(LUCIA, with_spawn=False)
        out, log = npcswap.apply(b0, {'model': 'cs_raul'})
        self.assertEqual(len(log), 1)
        r = npcswap.read(out)
        self.assertFalse(r['hasSpawn'])
        self.assertEqual(r['pedHash'], 'df66ba2a')

    def test_refuses_bad_requests(self):
        b0 = make_save(LUCIA)
        for bad in ({}, {'foo': 1}, {'restore': 'vicki'}, {'restore': 'lucia', 'model': 'cs_vicki'},
                    {'model': 'cs_vicki', 'syncSpawn': 'yes'}, {'model': 'cs_vicki', 'keepCharacter': 'cal'}):
            with self.assertRaises(fl.FeatureError):
                npcswap.apply(b0, bad)


class SaveditIntegration(unittest.TestCase):
    def test_savedit_apply_and_copyedits_count(self):
        import copyedits
        import savedit
        # Build a save that also has Persistence (needed by world.apply) and PlayerAppearance (needed by world.read)
        b0 = make_save(LUCIA)
        e0, s0, _, _, _ = money._load(b0)
        secs = [(e0[i][0], s0[i]) for i in range(len(e0))]
        secs.append((0x5399d3f4, synth.code_section(0x5399d3f4, {})))
        full = synth.container(secs)

        edits = {'world': {'npcswap': {'model': 'cs_vicki', 'syncSpawn': True}}}
        self.assertEqual(copyedits.count(edits), 1)
        out, log = savedit.apply(full, edits)
        self.assertTrue(any(x.get('what') == 'npcswap' for x in log))
        self.assertEqual(npcswap.read(out)['pedHash'], '13ee48c8')
        self.assertEqual(npcswap.read(out)['spawnHash'], '13ee48c8')

        # Restore back to Jason via savedit
        out2, log2 = savedit.apply(out, {'world': {'npcswap': {'restore': 'jason'}}})
        self.assertTrue(any(x.get('what') == 'npcswap' for x in log2))
        self.assertEqual(npcswap.read(out2)['pedHash'], '072b3ff4')
        self.assertEqual(teleport.read(out2)['character'], 'jason')

    def test_models3d_ped_allowlist_and_index(self):
        import models3d
        import npcswapdata
        idx = models3d.index({})
        peds = idx['six']['peds']
        self.assertGreaterEqual(len(peds), 700)
        # Story character (peds/), street ped (street_peds/), wildlife (peds/), and glb/characters_*
        for name in ('cs_vicki', 'cs_raul', 'sc_alien', 'crr_alligator_american_m_00', 'player_story000_00'):
            hx = '%08x' % fl.joaat(name)
            self.assertIn(hx, peds, f'missing 3D ped entry for {name}')
            rel, size = peds[hx]
            self.assertTrue(models3d.six_url(rel).startswith('https://six.mics.dev/explorer/assets/'))
        # Street ped sample (meshopt-compressed street_peds/)
        street_sample = next(r for r in npcswapdata.PEDS if r[5].startswith('street_peds/'))
        self.assertIn(street_sample[0], peds)
        self.assertTrue(models3d.six_url(street_sample[5]).startswith('https://six.mics.dev/explorer/assets/street_peds/'))
        # When six is off, peds map is empty
        self.assertEqual(models3d.index({'models3d': {'six': False}})['six']['peds'], {})


if __name__ == '__main__':
    unittest.main()
