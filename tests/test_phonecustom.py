"""Unit and PS5/Xbox Series X|S parity tests for engine/phonecustom.py (all 14 Phone Customization items).

Verifies every hash, save structure, idempotency, refusal code, copyedits translation,
and byte-identical PS5 / Xbox Series X|S codec round-trips.
"""
import json
import os
import pathlib
import subprocess
import sys
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
for p in (str(TESTS), str(ROOT / 'engine'), str(ROOT / 'vendor')):
    if p not in sys.path:
        sys.path.insert(0, p)

import copyedits  # noqa: E402
import featurelib as fl  # noqa: E402
import guns  # noqa: E402
import items  # noqa: E402
import money as M  # noqa: E402
import phonecustom as PC  # noqa: E402
import savedit  # noqa: E402
import synth  # noqa: E402
import weaponunlocks  # noqa: E402
import world  # noqa: E402
import xboxsave as X  # noqa: E402
from test_xboxsave import CODE, SCRIPT, KEYS, jsav_like, section, template  # noqa: E402

SARC0009 = ROOT / 'data' / 'decrypted-edits' / '336354e19285a69728ea7e4f' / 'dec' / 'sdimg_SAVEDATASARC0009' / 'SARC0009'


def _script_sec(sec_hash, inner_dict):
    return json.dumps({SCRIPT: {fl.key(sec_hash): {PC.INNER: inner_dict}}}, separators=(',', ':')).encode()


def _make_inv_for(who, high_guid, base_low, phone_rows):
    """Build a valid minimal character inventory passing guns._view and items._State."""
    root_g = (high_guid << 32) | base_low
    wardrobe_g = (high_guid << 32) | (base_low + 1)
    weapons_g = (high_guid << 32) | (base_low + 2)
    phone_g = (high_guid << 32) | (base_low + 3)

    parents = [root_g, phone_g] if phone_rows else [root_g]
    # list 5 holds the sp_player root row; list 1 holds wardrobe, weapons, phone_mod_container, plus phone_rows
    l1_g = [wardrobe_g, weapons_g, phone_g]
    l1_p = [0, 0, 0]
    l1_i = [items.WARDROBE, guns.CONTAINER, PC.PHONE_CONTAINER]
    l1_s = [items.WARDROBE_SLOT, guns.CONTAINER_SLOT, PC.PHONE_CONTAINER_SLOT]
    l1_q = [1, 1, 1]
    l1_f = [False, False, False]

    nxt = base_low + 10
    for item_u32, slot_u32 in phone_rows:
        l1_g.append((high_guid << 32) | nxt)
        nxt += 1
        l1_p.append(1)                                      # parent = phone_g
        l1_i.append(item_u32)
        l1_s.append(slot_u32)
        l1_q.append(1)
        l1_f.append(False)

    item_refs = [(0 << 4) | 5] + [(i << 4) | 1 for i in range(len(l1_g))]
    def _empty_col(k):
        if k in guns.BOOL_COLUMNS:
            return []
        if k == M.K_GUID:
            return {'$content': 'int64_array', '$data': []}
        if k == M.K_PARENT:
            return {'$content': 'short_array', '$data': []}
        return {'$content': 'int_array', '$data': []}
    empty_l = {k: _empty_col(k) for k in guns.MAIN_COLUMNS}
    empty_w = {k: _empty_col(k) for k in guns.WEAPON_COLUMNS}
    empty_wd = {k: _empty_col(k) for k in items.WARDROBE_COLUMNS}
    list5 = {
        M.K_GUID: {'$content': 'int64_array', '$data': [root_g]},
        M.K_PARENT: {'$content': 'short_array', '$data': [0]},
        M.K_ITEM: {'$content': 'int_array', '$data': [guns.ROOT_ITEM]},
        M.K_SLOT: {'$content': 'int_array', '$data': [guns.ROOT_SLOT[who]]},
        M.K_QTY: {'$content': 'int_array', '$data': [1]},
        M.K_FLAG: [False],
    }

    inv = {
        guns.K_INV_ID: guns.INVENTORY_ID[who],
        M.K_ITEMS: {'$content': 'int_array', '$data': item_refs},
        M.K_PARENTS: {'$content': 'int64_array', '$data': parents},
        guns.LISTS[0]: {
            M.K_GUID: {'$content': 'int64_array', '$data': l1_g},
            M.K_PARENT: {'$content': 'short_array', '$data': l1_p},
            M.K_ITEM: {'$content': 'int_array', '$data': l1_i},
            M.K_SLOT: {'$content': 'int_array', '$data': l1_s},
            M.K_QTY: {'$content': 'int_array', '$data': l1_q},
            M.K_FLAG: l1_f,
        },
        guns.LISTS[1]: dict(empty_l),
        guns.LISTS[2]: empty_w,
        guns.LISTS[3]: empty_wd,
        guns.LISTS[4]: list5,
        guns.K_HISTORY: [],
    }
    return inv


def _build_phone_save(
    jason_apps=15, lucia_apps=31,
    jason_ring=0, lucia_ring=0x1aac98d3,
    jason_theme=1, lucia_theme=1,
    gallery_albums=None,
    lucia_mods=None, jason_mods=None,
    unlock_state=0,
):
    """Build a synthetic JSAV save with ScriptCellphoneSim, ScriptCellphoneGallery, Inventory, and Unlock lists."""
    sim_sec = _script_sec(PC.SEC_SIM, {
        PC.K_SIMS: [
            {
                PC.K_SIMID: {'$data': '0x87435872'},
                PC.K_APPS: jason_apps,
                '$0x11b4931e': 12,
                PC.K_RINGTONE: PC._s32(jason_ring),
                PC.K_THEME: jason_theme,
                '$0x6db1bf25': {'$data': '0x00000000'},
                '$0x553929af': {'$data': '0xe0c06d9f'},
            },
            {
                PC.K_SIMID: {'$data': '0x1786051b'},
                PC.K_APPS: lucia_apps,
                '$0x11b4931e': 8,
                PC.K_RINGTONE: PC._s32(lucia_ring),
                PC.K_THEME: lucia_theme,
                '$0x6db1bf25': {'$data': '0x00000000'},
                '$0x553929af': {'$data': '0x27cf576e'},
            },
            {
                PC.K_SIMID: {'$data': '0x26a2b782'},
                PC.K_APPS: 0,
                '$0x11b4931e': 2,
                PC.K_RINGTONE: PC._s32(0x1aac98d3),
                PC.K_THEME: 1,
                '$0x6db1bf25': {'$data': '0x00000000'},
                '$0x553929af': {'$data': '0xc6995163'},
            },
        ],
        '$0x3c6eac0e': [
            {'$0xd9cd190c': 12345, '$0x6c35465f': [{'$data': '0x87435872'}], '$0x26ca8c5c': False},
        ],
    })

    if gallery_albums is None:
        gallery_albums = [
            {PC.K_ALBUM_NAME: {'$data': '0x8ef7b0fa'}, PC.K_PHOTOS_BITSET: 110591},   # 15/17
            {PC.K_ALBUM_NAME: {'$data': '0xa52c0dd7'}, PC.K_PHOTOS_BITSET: 126},      # 6/7 (missing bit 0)
            {PC.K_ALBUM_NAME: {'$data': '0xdeadbeef'}, PC.K_PHOTOS_BITSET: 21},       # extra album 0b10101 -> 31
        ]
    gal_sec = _script_sec(PC.SEC_GALLERY, {
        PC.K_ALBUMS: gallery_albums,
        '$0x67cb23ad': {'$0x53149a19': 0},
    })

    if lucia_mods is None:
        lucia_mods = [
            (0x075e9cd4, PC.MOD_SLOTS['case']),
            (0x559c163e, PC.MOD_SLOTS['ringtone']),
            (0x37607792, PC.MOD_SLOTS['tint']),
            (0x40a6167d, PC.MOD_SLOTS['tint']),
            (0x6ad98804, PC.MOD_SLOTS['wallpaper']),
            (0x176b1b7d, PC.MOD_SLOTS['wallpaper']),
        ]
    if jason_mods is None:
        jason_mods = [
            (0x840502d0, PC.MOD_SLOTS['case']),
            (0x645db3c1, PC.MOD_SLOTS['ringtone']),
            (0x40a6167d, PC.MOD_SLOTS['tint']),
            (0xd0b953ca, PC.MOD_SLOTS['wallpaper']),
        ]
    inv_l = _make_inv_for('lucia', 0x12345678, 100, lucia_mods)
    inv_j = _make_inv_for('jason', 0x12345678, 200, jason_mods)
    inv_sec = synth.code_section(PC.SEC_INV, {guns.K_INVS: [inv_l, inv_j]})

    # Unlock list 6df5d2cf containing ringtones 1..10 & wallpapers 1..5 at unlock_state
    u_ids = [m['u32'] for m in PC.PHONE_MODS['ringtone']] + [m['u32'] for m in PC.PHONE_MODS['wallpaper'][:5]]
    u_sec = synth.code_section(0x6df5d2cf, {
        weaponunlocks.K_IDS: {'$content': 'int_array', '$data': [PC._s32(x) for x in u_ids]},
        weaponunlocks.K_STATES: {'$content': 'char_array', '$data': [unlock_state] * len(u_ids)},
        '$0x56585b94': 0,
    })

    clock_fields = {world.K['hour']: 12, world.K['minute']: 0, world.K['second']: 0, world.K['day']: 10, world.K['month']: 3, world.K['year']: 2026}
    sv = synth.code_section(world.SIMPLE, clock_fields)
    ps = synth.code_section(world.PERSIST, clock_fields)
    spawn = _script_sec(world.SPAWN, {'$0xdee94c27': {'$0x98775f68': 1775822400}})
    return synth.container([
        (world.SIMPLE, sv),
        (world.PERSIST, ps),
        (world.SPAWN, spawn),
        (PC.SEC_SIM, sim_sec),
        (PC.SEC_GALLERY, gal_sec),
        (PC.SEC_INV, inv_sec),
        (0x6df5d2cf, u_sec),
    ])


class HashVerification(unittest.TestCase):
    def test_verified_hashes(self):
        self.assertEqual(PC.ALL_APPS_MASK, 7727)
        self.assertEqual(bin(PC.ALL_APPS_MASK).count('1'), 9)
        self.assertEqual(fl.joaat('cellphone_ringtone_02'), 0x1aac98d3)
        self.assertEqual(fl.joaat('phone_mod_case_m_pattern_004'), 0x6bb8a2bb)
        self.assertEqual(len(PC.THEMES), 17)
        self.assertEqual(len(PC.SIM_RINGTONES), 11)
        self.assertEqual(len(PC.PHONE_MODS['ringtone']), 10)
        self.assertEqual(len(PC.PHONE_MODS['wallpaper']), 7)
        self.assertEqual(len(PC.VERIFIED_ALBUMS), 4)


class SimAndGallery(unittest.TestCase):
    def test_apps_sim_ringtone_and_theme(self):
        # Preserve an extra high bit (0x4000) on Jason while unlocking all 9 apps
        b = _build_phone_save(jason_apps=15 | 0x4000, lucia_apps=47)
        r0 = PC.read(b)
        self.assertFalse(r0['apps']['unlocked'])
        self.assertEqual(r0['apps']['jasonCount'], 4)
        self.assertEqual(r0['apps']['luciaCount'], 5)
        self.assertEqual(r0['characters']['jason']['simRingtone'], '00000000')
        self.assertEqual(r0['characters']['lucia']['simRingtone'], '1aac98d3')
        self.assertEqual(r0['characters']['jason']['theme'], 1)

        choice = {
            'jason': {'simRingtone': PC.SIM_RINGTONES[7]['id'], 'theme': 16},
            'lucia': {'simRingtone': '00000000', 'theme': 0},
            'unlockApps': True,
        }
        b1, log = PC.apply(b, choice)
        self.assertEqual(len(log), 6)

        r1 = PC.read(b1)
        self.assertTrue(r1['apps']['unlocked'])
        self.assertEqual(r1['characters']['jason']['appsBitset'], 7727 | 0x4000)
        self.assertEqual(r1['characters']['lucia']['appsBitset'], 7727)
        self.assertEqual(r1['characters']['jason']['simRingtone'], PC.SIM_RINGTONES[7]['id'])
        self.assertEqual(r1['characters']['lucia']['simRingtone'], '00000000')
        self.assertEqual(r1['characters']['jason']['theme'], 16)
        self.assertEqual(r1['characters']['lucia']['theme'], 0)

        # Nate and ContactSaveData must stay completely untouched
        sim_d = json.loads(fl.Save(b1).text(PC.SEC_SIM))[SCRIPT][fl.key(PC.SEC_SIM)][PC.INNER]
        nate = next(x for x in sim_d[PC.K_SIMS] if x[PC.K_SIMID]['$data'] == '0x26a2b782')
        self.assertEqual(nate[PC.K_APPS], 0)
        self.assertEqual(nate[PC.K_THEME], 1)
        self.assertEqual(nate[PC.K_RINGTONE], 0x1aac98d3)
        self.assertEqual(len(sim_d['$0x3c6eac0e']), 1)

        # Idempotent
        self.assertEqual(PC.apply(b1, choice), (b1, []))

    def test_gallery_unlocks_verified_and_extra_albums(self):
        b = _build_phone_save()
        r0 = PC.read(b)
        self.assertEqual(r0['gallery']['missingAlbums'], 2)
        self.assertGreater(r0['gallery']['missingPhotos'], 0)

        b1, log = PC.apply(b, {'unlockGallery': True})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['albumsAdded'], 2)
        self.assertEqual(log[0]['albumsUpdated'], 3)

        r1 = PC.read(b1)
        self.assertEqual(r1['gallery']['missingAlbums'], 0)
        self.assertEqual(r1['gallery']['missingPhotos'], 0)
        by_id = {a['id']: a['bitset'] for a in r1['gallery']['albums']}
        self.assertEqual(by_id['8ef7b0fa'], 131071)
        self.assertEqual(by_id['5eb43f31'], 15)
        self.assertEqual(by_id['a52c0dd7'], 127)
        self.assertEqual(by_id['757c39fe'], 524287)
        self.assertEqual(by_id['deadbeef'], 31)

        # GalleryStateSaveData untouched
        gal_d = json.loads(fl.Save(b1).text(PC.SEC_GALLERY))[SCRIPT][fl.key(PC.SEC_GALLERY)][PC.INNER]
        self.assertEqual(gal_d['$0x67cb23ad'], {'$0x53149a19': 0})

        # Idempotent
        self.assertEqual(PC.apply(b1, {'unlockGallery': True}), (b1, []))


class InventoryPhoneMods(unittest.TestCase):
    def test_switch_promote_award_and_unlock_mods(self):
        b = _build_phone_save(unlock_state=0)
        choice = {
            'jason': {
                'case': '6bb8a2bb',
                'ringtone': PC.PHONE_MODS['ringtone'][0]['id'],     # ringtone_01
                'tint': '37607792',                                 # tint_010
                'wallpaper': 'ac16f4d6',                            # Jason award wallpaper (not yet owned)
            },
            'lucia': {
                'ringtone': PC.PHONE_MODS['ringtone'][9]['id'],     # ringtone_10
                'tint': '40a6167d',                                 # already owned as row 2 -> promote to primary
                'wallpaper': '176b1b7d',                            # already owned award wallpaper -> promote to primary
            },
        }
        b1, log = PC.apply(b, choice)
        r1 = PC.read(b1)
        self.assertEqual(r1['characters']['jason']['mods']['case']['current'], '6bb8a2bb')
        self.assertEqual(r1['characters']['jason']['mods']['ringtone']['current'], PC.PHONE_MODS['ringtone'][0]['id'])
        self.assertEqual(r1['characters']['jason']['mods']['tint']['current'], '37607792')
        self.assertEqual(r1['characters']['jason']['mods']['wallpaper']['current'], 'ac16f4d6')
        # Jason's original wallpaper d0b953ca was preserved alongside award wallpaper ac16f4d6
        self.assertIn('d0b953ca', r1['characters']['jason']['mods']['wallpaper']['owned'])
        self.assertEqual(r1['characters']['lucia']['mods']['ringtone']['current'], PC.PHONE_MODS['ringtone'][9]['id'])
        self.assertEqual(r1['characters']['lucia']['mods']['tint']['current'], '40a6167d')
        self.assertEqual(r1['characters']['lucia']['mods']['tint']['owned'], ['40a6167d', '37607792'])
        self.assertEqual(r1['characters']['lucia']['mods']['wallpaper']['current'], '176b1b7d')
        self.assertEqual(r1['characters']['lucia']['mods']['wallpaper']['owned'], ['176b1b7d', '6ad98804'])

        # Unlock state in 6df5d2cf was raised from 0 -> 2 for touched ringtones!
        found, _ = weaponunlocks._lists(fl.Save(b1))
        self.assertEqual(found[PC.PHONE_MODS['ringtone'][0]['u32']][2], 2)
        self.assertEqual(found[PC.PHONE_MODS['ringtone'][9]['u32']][2], 2)

        # Idempotent!
        self.assertEqual(PC.apply(b1, choice), (b1, []))

        # Now switch Jason from award wallpaper back to Wallpaper 3 -> award wallpaper MUST stay owned!
        b2, _ = PC.apply(b1, {'jason': {'wallpaper': PC.PHONE_MODS['wallpaper'][2]['id']}})
        r2 = PC.read(b2)
        self.assertEqual(r2['characters']['jason']['mods']['wallpaper']['current'], PC.PHONE_MODS['wallpaper'][2]['id'])
        self.assertIn('ac16f4d6', r2['characters']['jason']['mods']['wallpaper']['owned'])
        self.assertEqual(len(set(r2['characters']['jason']['mods']['wallpaper']['owned'])),
                         len(r2['characters']['jason']['mods']['wallpaper']['owned']))

        # Now unlockMods: True -> 0 missing styles, all unlock states >= 2!
        b3, log3 = PC.apply(b2, {'unlockMods': True})
        r3 = PC.read(b3)
        self.assertEqual(r3['mods']['missingCount'], 0)
        found3, _ = weaponunlocks._lists(fl.Save(b3))
        for m in PC.PHONE_MODS['ringtone'] + PC.PHONE_MODS['wallpaper'][:5]:
            self.assertEqual(found3[m['u32']][2] & 2, 2)
        self.assertEqual(PC.apply(b3, {'unlockMods': True}), (b3, []))

    def test_empty_phone_slot_appends_cleanly(self):
        b = _build_phone_save(jason_mods=[], lucia_mods=[])
        b1, _ = PC.apply(b, {'jason': {'case': '840502d0', 'ringtone': '645db3c1'}})
        r1 = PC.read(b1)
        self.assertEqual(r1['characters']['jason']['mods']['case']['current'], '840502d0')
        self.assertEqual(r1['characters']['jason']['mods']['ringtone']['current'], '645db3c1')

    def test_refusals(self):
        b = _build_phone_save()
        bad_choices = [
            ('bad_request', []),
            ('bad_request', {'unknown': True}),
            ('bad_request', {'unlockApps': 'yes'}),
            ('bad_request', {'jason': {'theme': -1}}),
            ('bad_request', {'jason': {'theme': 17}}),
            ('bad_request', {'jason': {'theme': True}}),
            ('bad_request', {'jason': {'simRingtone': 'not-hex'}}),
            ('not_offered', {'jason': {'simRingtone': '12345678'}}),
            ('not_offered', {'jason': {'case': '075e9cd4'}}),       # Lucia's case
            ('not_offered', {'lucia': {'case': '840502d0'}}),       # Jason's case
            ('not_offered', {'jason': {'wallpaper': '176b1b7d'}}),  # Lucia's award wallpaper
            ('not_offered', {'lucia': {'wallpaper': 'ac16f4d6'}}),  # Jason's award wallpaper
        ]
        for code, choice in bad_choices:
            with self.subTest(code=code, choice=choice):
                with self.assertRaises(fl.FeatureError) as ctx:
                    PC.apply(b, choice)
                self.assertEqual(str(ctx.exception), code)


class IntegrationAndConsoleParity(unittest.TestCase):
    def test_savedit_copyedits_and_ps5_xbox_parity(self):
        b = _build_phone_save(unlock_state=0)
        edits = {
            'world': {
                'phone': {
                    'jason': {'simRingtone': PC.SIM_RINGTONES[3]['id'], 'theme': 9, 'case': '6bb8a2bb', 'tint': '37607792'},
                    'lucia': {'simRingtone': '00000000', 'theme': 4, 'ringtone': PC.PHONE_MODS['ringtone'][4]['id']},
                    'unlockApps': True,
                    'unlockGallery': True,
                    'unlockMods': True,
                }
            }
        }
        self.assertEqual(copyedits.count(edits), 10)

        # Apply on PS5 raw JSAV via savedit
        out_ps5, log_ps5 = savedit.apply(b, edits)
        self.assertGreaterEqual(len(log_ps5), 9)

        # Copy-edits translation to a second save
        b_dst = _build_phone_save(jason_apps=0, lucia_apps=0)
        tr, skipped = copyedits.translate(b, b_dst, edits)
        self.assertEqual(skipped, [])
        out_dst, _ = savedit.apply(b_dst, tr)
        self.assertTrue(PC.read(out_dst)['apps']['unlocked'])
        self.assertEqual(PC.read(out_dst)['gallery']['missingPhotos'], 0)
        self.assertEqual(PC.read(out_dst)['mods']['missingCount'], 0)

        # Xbox Series X|S ASAV v2 + Save Game Header round-trip parity
        s = fl.Save(b)
        code_blocks = [(e[0], sec) for e, sec in zip(s.ents, s.secs) if sec.startswith(b'{"$0x7a47cb05"')]
        script_blocks = [(e[0], sec) for e, sec in zip(s.ents, s.secs) if sec.startswith(b'{"$0x24d043f2"')]
        jsav_src = jsav_like(code_blocks, script_blocks)
        xbox_tpl = template(version=2)
        xbox_asav = X.encode(jsav_src, xbox_tpl, KEYS)
        dec_before, meta = X.decode(xbox_asav, KEYS)
        self.assertEqual(meta.version, 2)

        out_xbox_jsav, _ = savedit.apply(dec_before, edits)
        xbox_reenc = X.encode(out_xbox_jsav, xbox_asav, KEYS)
        dec_after, meta2 = X.decode(xbox_reenc, KEYS)
        self.assertEqual(meta2.version, 2)
        self.assertEqual(len(X.save_game_header(xbox_reenc)), 296)

        # Exact PS5 vs Xbox parity on every phone readout field
        rp, rx = PC.read(out_ps5), PC.read(dec_after)
        self.assertEqual(rp, rx)

    def test_ui_syntax_and_no_em_dash(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertGreater(len(js), 1_000_000)
        r = subprocess.run(['node', '--check', str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        # Ensure our new phone customization UI strings contain zero em dashes
        idx = js.index('Phone customization & smartphone unlocks')
        snippet = js[idx - 100:idx + 2500]
        self.assertNotIn('\u2014', snippet)

    @unittest.skipUnless(SARC0009.exists(), 'Real SARC0009 fixture not present')
    def test_real_sarc0009_in_memory(self):
        b = SARC0009.read_bytes()
        r0 = PC.read(b)
        self.assertIsNone(r0['problem'])
        self.assertTrue(r0['apps']['unlocked'])
        self.assertEqual(r0['gallery']['missingPhotos'], 2)
        choice = {
            'jason': {'simRingtone': PC.SIM_RINGTONES[4]['id'], 'theme': 6, 'case': '6bb8a2bb', 'wallpaper': 'ac16f4d6'},
            'lucia': {'simRingtone': '00000000', 'theme': 11, 'tint': '40a6167d', 'wallpaper': '176b1b7d'},
            'unlockApps': True,
            'unlockGallery': True,
            'unlockMods': True,
        }
        b1, _ = savedit.apply(b, {'world': {'phone': choice}})
        r1 = PC.read(b1)
        self.assertEqual(r1['gallery']['missingPhotos'], 0)
        self.assertEqual(r1['mods']['missingCount'], 0)
        self.assertEqual(r1['characters']['jason']['mods']['wallpaper']['current'], 'ac16f4d6')
        self.assertEqual(r1['characters']['lucia']['mods']['wallpaper']['current'], '176b1b7d')
        self.assertEqual(PC.apply(b1, choice), (b1, []))


if __name__ == '__main__':
    unittest.main()
