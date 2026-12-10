"""Expanded weapon catalog, storage locations, and verified weapon removal (v1.1.21)."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401
import copyedits
import featurelib as fl
import gamekits
import guns
import money as M
import savedit
from test_guns_copy_recipes import make_save
from test_guns_variants import all_weapons

J = M.joaat
REAL_PS5_SAVE = r'C:\Users\devry\AppData\Local\ViceCustom\consoles\BC3329615724\sessions\20261209-000946\dec\sdimg_SAVEDATASARC0009\SARC0009'


class ExpandedCatalogAndRemoval(unittest.TestCase):
    def test_all_extra_recipes_add_cleanly_and_are_idempotent(self):
        b = make_save(comp_weapons=all_weapons())
        extra_ids = [fl.hexid(guns._h(sp)) for sp in list(gamekits.EXTRA_RECIPES) + list(gamekits.EXTRA_HASH_RECIPES)]
        self.assertEqual(len(extra_ids), 23)
        out, log = savedit.apply(b, {'guns': {'experimental': {'lucia': extra_ids}}})
        self.assertTrue(any(x.get('label') == 'Guns added (Lucia)' for x in log))
        rd = guns.read(out)
        lucia = next(c for c in rd['characters'] if c['key'] == 'lucia')
        held_by_id = {w['id']: w for w in lucia['held']}
        for hid in extra_ids:
            self.assertIn(hid, held_by_id)
            self.assertTrue(held_by_id[hid]['label'])
            self.assertNotIn('Weapon 0x', held_by_id[hid]['label'])
            self.assertEqual(held_by_id[hid]['location'], 'armory')
            self.assertTrue(held_by_id[hid]['removable'])
        # Idempotent on re-apply
        out2, log2 = savedit.apply(out, {'guns': {'experimental': {'lucia': extra_ids}}})
        self.assertEqual((out2, log2), (out, []))

    def test_remove_weapon_drops_tree_history_and_keeps_others(self):
        rifle = J('weaponspec_autorifle_assault_default')
        pistol = J('weaponspec_pistol_service_default')
        grenade = J('weaponspec_thrown_grenade_default')
        flashlight = J('weaponspec_tool_flashlight_default')
        rifle_tree = [
            (-1, J('weaponkit_autorifle_assault_001'), 0x055baf0c, 1, True),
            (0, J('weaponmod_autorifle_assault_barrel_regular_01'), 0xfa402287, 1, True),
            (0, J('weaponmod_autorifle_assault_sight_regular_01'), 0x2015fc8a, 1, True),
        ]
        pistol_tree = [
            (-1, J('weaponkit_pistol_service_001'), J('slotid_weaponkit_pistol_service'), 1, True),
        ]
        lucia_w = [
            (guns.UNARMED, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ()),
            (rifle, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], rifle_tree),
            (pistol, guns.OWNED_SLOT, 'container', guns.INVENTORY_ID['lucia'], guns.INVENTORY_ID['lucia'], pistol_tree),
            (grenade, guns.UNOWNED_SLOT, 'container', guns.INVENTORY_ID['lucia'], 0, ()),
            (flashlight, guns.TOOL_SLOT, 'root', guns.INVENTORY_ID['lucia'], 0, ()),
        ]
        b = make_save(lucia_w=lucia_w, lucia_ammo=[(J('ammo_thrown_grenade'), 5)], comp_weapons=[rifle, pistol, grenade])
        before_rd = guns.read(b)
        l_held = {w['id']: w for w in before_rd['characters'][0]['held']}
        self.assertEqual(l_held[fl.hexid(pistol)]['location'], 'wheel')
        self.assertEqual(l_held[fl.hexid(rifle)]['location'], 'armory')
        self.assertEqual(l_held[fl.hexid(flashlight)]['location'], 'tool')
        self.assertFalse(l_held[fl.hexid(flashlight)]['removable'])

        # Remove rifle + grenade via savedit.apply
        out, log = savedit.apply(b, {'guns': {'remove': {'lucia': [fl.hexid(rifle), fl.hexid(grenade)]}}})
        self.assertTrue(any(x.get('label') == 'Weapons removed (Lucia)' for x in log))
        after_rd = guns.read(out)
        l_after = {w['id']: w for w in after_rd['characters'][0]['held']}
        self.assertNotIn(fl.hexid(rifle), l_after)
        self.assertNotIn(fl.hexid(grenade), l_after)
        self.assertIn(fl.hexid(pistol), l_after)
        self.assertIn(fl.hexid(flashlight), l_after)
        # Grenade ammo row was also dropped so grenade returns to offered ('can_add') rather than ammo_only
        self.assertIn(fl.hexid(grenade), {g['id'] for g in after_rd['characters'][0]['offered']})
        # Rifle removed from OwnedWeaponsHistory
        _, invs = guns._inventories(fl.Save(out).text(M.SEC_INV))
        v = guns._view(invs[0], 'lucia')
        self.assertNotIn(rifle, v['history'])
        self.assertIn(pistol, v['history'])
        # Idempotent re-apply changes nothing
        out2, log2 = savedit.apply(out, {'guns': {'remove': {'lucia': [fl.hexid(rifle), fl.hexid(grenade)]}}})
        self.assertEqual((out2, log2), (out, []))
        # Can cleanly re-add both removed weapons right back!
        out3, _ = savedit.apply(out, {'guns': {'lucia': [fl.hexid(grenade)], 'experimental': {'lucia': [fl.hexid(rifle)]}}})
        l_re = {w['id'] for w in guns.read(out3)['characters'][0]['held']}
        self.assertIn(fl.hexid(rifle), l_re)
        self.assertIn(fl.hexid(grenade), l_re)

    def test_remove_refusals_and_copyedits(self):
        pistol = J('weaponspec_pistol_service_default')
        b = make_save(lucia_w=[(guns.UNARMED, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ()),
                               (pistol, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ())],
                      comp_weapons=[pistol])
        # Unarmed cannot be removed
        with self.assertRaises(fl.FeatureError) as e:
            guns.apply(b, {'remove': {'lucia': [fl.hexid(guns.UNARMED)]}})
        self.assertEqual(str(e.exception), 'not_offered')
        # Same weapon in add + remove in one call -> bad_request
        with self.assertRaises(fl.FeatureError) as e2:
            guns.apply(b, {'lucia': [fl.hexid(pistol)], 'remove': {'lucia': [fl.hexid(pistol)]}})
        self.assertEqual(str(e2.exception), 'bad_request')
        # copyedits filters removals to weapons actually held by destination
        dst = make_save(lucia_w=[(guns.UNARMED, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], ())],
                        comp_weapons=[pistol])
        skipped = []
        copied = copyedits._guns(dst, {'remove': {'lucia': [fl.hexid(pistol)]}}, skipped)
        self.assertEqual(copied, {})
        self.assertTrue(any(x['why'] == 'not_in_save' for x in skipped))


@unittest.skipUnless(os.path.isfile(REAL_PS5_SAVE), 'real PS5 save not present on this machine')
class RealPs5SaveRoundTrip(unittest.TestCase):
    def test_sarc0009_zero_blank_labels_and_combined_add_remove(self):
        with open(REAL_PS5_SAVE, 'rb') as f:
            b = f.read()
        w = savedit.weapons(savedit.section(b, M.SEC_INV))
        self.assertGreater(len(w), 150)
        self.assertEqual([x for x in w if not x['label']], [])

        rd = guns.read(b)
        lucia = next(c for c in rd['characters'] if c['key'] == 'lucia')
        jason = next(c for c in rd['characters'] if c['key'] == 'jason')
        self.assertGreater(len(lucia['held']), 80)
        self.assertGreater(len(jason['held']), 75)

        # Pick 2 owned weapons to remove from Lucia (Kozlov KVGA-12 + Goodwin Comshot 12) and 3 missing to add
        rem_ids = ['62315124', '8a47693c']
        add_ids = [g['id'] for g in lucia['experimental'][:3]]
        out, log = savedit.apply(b, {
            'guns': {'remove': {'lucia': rem_ids}, 'experimental': {'lucia': add_ids}},
            'consumables': {'lucia': 'all'},
        })
        self.assertTrue(any(x.get('label') == 'Weapons removed (Lucia)' for x in log))
        self.assertTrue(any(x.get('label') == 'Guns added (Lucia)' for x in log))
        rd2 = guns.read(out)
        lucia2_ids = {x['id'] for x in rd2['characters'][0]['held']}
        for rid in rem_ids:
            self.assertNotIn(rid, lucia2_ids)
        for aid in add_ids:
            self.assertIn(aid, lucia2_ids)


if __name__ == '__main__':
    unittest.main()
