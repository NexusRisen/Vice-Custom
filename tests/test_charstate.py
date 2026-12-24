"""Tests for engine/charstate.py (hygiene, wetness/hair messiness, bullet scars & death/revive records,
cheat-taint scrub, death/suicide/busted stat wipe), engine/player.py extensions (relationshipLevel,
relationshipRaiseCap, per-character body armour bar), savekeys.NAMES['HairMessiness'], and savedit/copyedits wiring."""
import json
import pathlib
import re
import sys
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ENGINE = TESTS.parent / 'engine'
for p in (str(TESTS), str(ENGINE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import synth  # noqa: E402
import charstate  # noqa: E402
import copyedits  # noqa: E402
import featurelib as fl  # noqa: E402
import money as M  # noqa: E402
import player as P  # noqa: E402
import savedit  # noqa: E402
import savekeys  # noqa: E402

OUTFIT = 0x9d26590d
BASE = 0x44e21c90
SHIRT = {'lucia': M.joaat('garment_s01_tanktopcasual_fr1_000_028'),
         'jason': M.joaat('garment_s01_tanktopcasual_mr1_001_044')}


def _outfit_entry(who, armour=0.0, top=0.0, cached=False, rpg=None, proj_decals=None):
    parts = [{P.K_ARMOUR: '@%f' % (armour if i == P.VEST_PART else 0.0),
              P.K_MAX: '@%f' % (top if i == P.VEST_PART else 0.0),
              P.K_PART_FLAG: False} for i in range(P.N_PARTS)]
    kits = [{'$0x65121749': {'$data': '0x%08x' % SHIRT[who]}, '$0x3eaddcd7': {'$data': '0x%08x' % BASE}}]
    entry = {
        '$key': '0x%08x' % P.OUTFIT_KEY[who],
        P.K_SAVED: [{'$key': '0x%08x' % OUTFIT, P.K_KITS: kits, '$0x890aca98': [],
                     '$0xce95106e': {'$data': '0x00000000'}, '$0xd690d968': 0}],
        P.K_ACTIVE: {'$data': '0x%08x' % OUTFIT},
        P.K_PARTS: parts,
        P.K_CACHED: cached,
        charstate.K_PROJ_DECALS: list(proj_decals or []),
    }
    if rpg is not None:
        entry[charstate.K_RPG] = rpg
    return entry


def _inventory(who, has_vest=True):
    rows = [(P.VEST[who], P.VEST_SLOT, False)] if has_vest else []
    col = lambda kind, vals: {'$content': kind, '$data': vals} if vals else {'$content': kind}
    wardrobe = {
        M.K_GUID: col('int64_array', [1000 + i for i in range(len(rows))]),
        M.K_PARENT: col('int_array', [0] * len(rows)),
        M.K_ITEM: col('int_array', [r[0] for r in rows]),
        M.K_SLOT: col('int_array', [r[1] for r in rows]),
        M.K_QTY: col('int64_array', [1] * len(rows)),
        M.K_FLAG: [r[2] for r in rows],
    }
    return {P.K_INVENTORY_ID: P.INVENTORY_ID[who] - (1 << 32), P.K_WARDROBE: wardrobe}


def build_save(*,
               lucia_rpg=None, jason_rpg=None,
               lucia_proj=None, jason_proj=None,
               lucia_armour=(0.0, 0.0, False), jason_armour=(50.0, 150.0, True),
               pers_entries=None,
               simple_vars=None, persistence=None,
               stat_rows=None,
               rel=(52, 22, 69, 2, False, False),
               profiles=(-25.0, -40.0)):
    """Build a compact synthetic JSAV container with all sections charstate & player inspect."""
    if lucia_rpg is None:
        lucia_rpg = {
            charstate.K_DIRT: '@420.500000',
            charstate.K_DIRT_SKIN: '@125.000000',
            charstate.K_SWEAT: '@0.350000',       # normalized float 0..1
            charstate.K_WET_WHOLE: '@0.800000',
            charstate.K_WET_RAIN: '@0.500000',
            charstate.K_WET_HAIR: '@0.400000',
            charstate.K_HAIR_MESS: '@0.750000',
        }
    if jason_rpg is None:
        jason_rpg = {
            charstate.K_DIRT: 1500,               # integer token format preserved
            charstate.K_DIRT_SKIN: '@900.000000',
            charstate.K_SWEAT: 60,                # 0..100 integer format
            charstate.K_WET_WHOLE: '@0.600000',
            charstate.K_WET_RAIN: 0,
            charstate.K_WET_HAIR: '@0.200000',
            charstate.K_HAIR_MESS: 1,
        }
    if lucia_proj is None:
        lucia_proj = [{'id': 1}, {'id': 2}]
    if jason_proj is None:
        jason_proj = [{'id': 9}]
    if pers_entries is None:
        pers_entries = [
            {
                '$key': '0x%08x' % fl.joaat('player_jason'),
                charstate.K_PACKED_DECALS: [{'d': 1}],
                charstate.K_DEATH_INFOS: [{'t': 100}, {'t': 200}],
                charstate.K_REVIVE_INFOS: [{'r': 1}],
            },
            {
                '$0xbdd63bb7': {'$data': '0x%08x' % fl.joaat('player_lucia')},
                charstate.K_PACKED_DECALS: [{'d': 2}, {'d': 3}],
                charstate.K_DEATH_INFOS: [],
                charstate.K_REVIVE_INFOS: [{'r': 2}],
            },
            {
                # Story NPC: MUST NOT be touched by healScars
                '$key': '0x%08x' % fl.joaat('npc_raul_bautista'),
                charstate.K_PACKED_DECALS: [{'npc': 99}],
                charstate.K_DEATH_INFOS: [{'npc_death': 7}],
                charstate.K_REVIVE_INFOS: [{'npc_revive': 8}],
            },
        ]
    if simple_vars is None:
        simple_vars = {charstate.K_MONEY_CHEATED: True, '$0x11111111': 42}
    if persistence is None:
        persistence = {'nested': {charstate.K_MONEY_CHEATED: 3, '$0x22222222': False}}
    if stat_rows is None:
        stat_rows = [
            ('int32', 'timescheated', 0, fl.STORY, 4),
            ('int32', 'timescheated', 0, 'player_story000_01', 2),
            ('int32', 'deaths', 0, fl.STORY, 7),
            ('int32', 'deaths', 0, 'player_story000_01', 5),
            ('int32', 'deaths', 'drowned', 'player_story000_00', 2),
            ('int32', 'suicides', 0, fl.STORY, 3),
            ('int32', 'busted', 0, fl.STORY, 6),
            ('int32', 'busted', 0, 'player_story000_00', 1),
            ('int32', 'diedinmission', 0, fl.STORY, 4),
            ('int32', 'kills', 0, fl.STORY, 123),
        ]

    val, low, cap, lvl, locked, disabled = rel
    players = [
        {'$0xacec22be': {'$data': '0x%08x' % fl.h('lucia')},
         '$0x749dbb9e': {'$content': 'int_array', '$data': [50] * 37},
         P.K_PROFILE: '@%f' % profiles[0], P.K_PROFILE_LEVEL: 0},
        {'$0xacec22be': {'$data': '0x%08x' % fl.h('jason')},
         '$0x749dbb9e': {'$content': 'int_array', '$data': [50] * 37},
         P.K_PROFILE: '@%f' % profiles[1], P.K_PROFILE_LEVEL: 0},
    ]
    char_sec = synth.code_section(P.CHAR, {
        '$0xdad204f6': players,
        P.K_REL: val, P.K_REL_LOW: low, P.K_REL_CAP: cap,
        P.K_REL_LEVEL: lvl, P.K_REL_LOCKED: locked, P.K_REL_OFF: disabled,
    })
    char_sec = re.sub(rb'"@(-?[0-9]+\.[0-9]+)"', rb'\1', char_sec)

    looks_sec = synth.code_section(P.LOOKS, {
        P.K_OUTFITS: [
            _outfit_entry('jason', *jason_armour, rpg=jason_rpg, proj_decals=jason_proj),
            _outfit_entry('lucia', *lucia_armour, rpg=lucia_rpg, proj_decals=lucia_proj),
        ]
    })
    looks_sec = re.sub(rb'"@(-?[0-9]+\.[0-9]+)"', rb'\1', looks_sec)

    inv_sec = synth.code_section(M.SEC_INV, {P.K_INVENTORIES: [_inventory('lucia'), _inventory('jason')]})
    pers_sec = synth.code_section(charstate.PERS, {'$0xdeadbeef': pers_entries})
    sv_sec = synth.code_section(0x765fb4e3, simple_vars)
    perst_sec = synth.code_section(0x5399d3f4, persistence)
    stats_sec = synth.stats_section(stat_rows)

    return synth.container([
        (P.CHAR, char_sec),
        (P.LOOKS, looks_sec),
        (M.SEC_INV, inv_sec),
        (charstate.PERS, pers_sec),
        (0x765fb4e3, sv_sec),
        (0x5399d3f4, perst_sec),
        (0xec2a7ce9, synth.code_section(0xec2a7ce9, {})),
        (fl.STATS, stats_sec),
    ])


class SaveKeyTests(unittest.TestCase):
    def test_hair_messiness_hash_registered(self):
        self.assertEqual(fl.joaat('HairMessiness'), 0x1fb56dd2)
        self.assertEqual(savekeys.KEY_NAMES.get(0x1fb56dd2), 'HairMessiness')


class CharStateReadTests(unittest.TestCase):
    def test_read_reports_all_fields_and_counts(self):
        b = build_save()
        info = charstate.read(b)
        self.assertEqual(info['feature'], 'charstate')
        self.assertTrue(info['hasLooks'])
        self.assertTrue(info['hasRpg'])
        self.assertTrue(info['hasPers'])
        self.assertTrue(info['dirtyAny'])
        self.assertTrue(info['wetAny'])

        by_key = {c['key']: c for c in info['characters']}
        self.assertEqual(by_key['lucia']['dirtiness'], 420.5)
        self.assertEqual(by_key['lucia']['dirtinessSkin'], 125.0)
        self.assertEqual(by_key['lucia']['sweatScale'], 35.0)       # 0.35 -> 35%
        self.assertEqual(by_key['lucia']['hairMessiness'], 0.75)
        self.assertEqual(by_key['jason']['dirtiness'], 1500.0)
        self.assertEqual(by_key['jason']['sweatScale'], 60.0)       # int 60 -> 60%

        # Scars: only Jason + Lucia counted (NPC entry ignored)
        self.assertEqual(info['scars'], {
            'projDecals': 3,    # 2 lucia + 1 jason
            'persDecals': 3,    # 1 jason + 2 lucia (NPC's 1 ignored)
            'deaths': 2,        # 2 jason (NPC's 1 ignored)
            'revives': 2,       # 1 jason + 1 lucia (NPC's 1 ignored)
            'total': 10,
        })
        self.assertEqual(info['cheats']['timesCheated'], 4)
        self.assertEqual(info['cheats']['statRows'], 2)
        self.assertEqual(info['cheats']['moneyCheatedFlags'], 2)
        self.assertTrue(info['cheats']['tainted'])

        self.assertEqual(info['records']['deaths'], 7)
        self.assertEqual(info['records']['suicides'], 3)
        self.assertEqual(info['records']['busted'], 6)
        self.assertEqual(info['records']['diedinmission'], 4)
        self.assertEqual(info['records']['nonzeroRows'], 7)


class CharStateApplyTests(unittest.TestCase):
    def test_clear_dirt_preserves_formats_and_is_idempotent(self):
        b = build_save()
        out, log = charstate.apply(b, {'clearDirt': True})
        self.assertEqual(len(log), 1)
        info = charstate.read(out)
        self.assertFalse(info['dirtyAny'])
        self.assertTrue(info['wetAny'])                             # wetness untouched
        # Check float vs int formatting preserved in PlayerAppearance
        lt = fl.Save(out).text(P.LOOKS)
        self.assertIn(b'"$0x00621e80":0.000000', lt)                # Lucia float
        self.assertIn(b'"$0x00621e80":0,', lt)                      # Jason int
        self.assertIn(b'"$0x0a320cad":0.000000', lt)                # Lucia float sweat
        self.assertIn(b'"$0x0a320cad":0,', lt)                      # Jason int sweat
        # Idempotent
        again, log2 = charstate.apply(out, {'clearDirt': True})
        self.assertEqual((again, log2), (out, []))

    def test_per_character_hygiene_values_and_sweat_scaling(self):
        b = build_save()
        out, log = charstate.apply(b, {
            'lucia': {'dirtiness': 2500, 'dirtinessSkin': 0, 'sweatScale': 80},
            'jason': {'dirtiness': 100, 'sweatScale': 25},
        })
        self.assertEqual(len(log), 5)
        info = {c['key']: c for c in charstate.read(out)['characters']}
        self.assertEqual(info['lucia']['dirtiness'], 2500.0)
        self.assertEqual(info['lucia']['dirtinessSkin'], 0.0)
        self.assertEqual(info['lucia']['sweatScale'], 80.0)
        self.assertEqual(info['jason']['dirtiness'], 100.0)
        self.assertEqual(info['jason']['sweatScale'], 25.0)
        # Lucia's float SweatScale stored as 0.800000; Jason's int stored as 25
        lt = fl.Save(out).text(P.LOOKS)
        self.assertIn(b'"$0x0a320cad":0.800000', lt)
        self.assertIn(b'"$0x0a320cad":25,', lt)
        # Idempotent
        again, log2 = charstate.apply(out, {
            'lucia': {'dirtiness': 2500, 'dirtinessSkin': 0, 'sweatScale': 80},
            'jason': {'dirtiness': 100, 'sweatScale': 25},
        })
        self.assertEqual((again, log2), (out, []))

    def test_dry_and_neaten_zeroes_wetness_and_hair_messiness(self):
        b = build_save()
        out, log = charstate.apply(b, {'dryAndNeaten': True})
        self.assertEqual(len(log), 1)
        info = charstate.read(out)
        self.assertFalse(info['wetAny'])
        self.assertTrue(info['dirtyAny'])                           # dirt untouched
        for c in info['characters']:
            self.assertEqual((c['wetnessWhole'], c['wetnessRain'], c['wetnessHair'], c['hairMessiness']),
                             (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(charstate.apply(out, {'dryAndNeaten': True}), (out, []))

    def test_heal_scars_clears_players_only_and_preserves_npcs(self):
        b = build_save()
        out, log = charstate.apply(b, {'healScars': True})
        self.assertEqual(len(log), 2)
        info = charstate.read(out)
        self.assertEqual(info['scars']['total'], 0)
        # Verify NPC entry in PersChars is untouched!
        pers = fl.payload(fl.Save(out).text(charstate.PERS), charstate.PERS)['$0xdeadbeef']
        npc = next(e for e in pers if e.get('$key') == '0x%08x' % fl.joaat('npc_raul_bautista'))
        self.assertEqual(npc[charstate.K_PACKED_DECALS], [{'npc': 99}])
        self.assertEqual(npc[charstate.K_DEATH_INFOS], [{'npc_death': 7}])
        self.assertEqual(npc[charstate.K_REVIVE_INFOS], [{'npc_revive': 8}])
        # Verify player entries were cleared
        jason_pers = next(e for e in pers if e.get('$key') == '0x%08x' % fl.joaat('player_jason'))
        self.assertEqual(jason_pers[charstate.K_PACKED_DECALS], [])
        self.assertEqual(jason_pers[charstate.K_DEATH_INFOS], [])
        self.assertEqual(jason_pers[charstate.K_REVIVE_INFOS], [])
        # Idempotent
        self.assertEqual(charstate.apply(out, {'healScars': True}), (out, []))

    def test_heal_scars_real_flat_perschars_layout_preserves_npcs(self):
        """Real PS5/Xbox PersChars stores flat top-level PackedDecalArray/DeathInfos/ReviveInfos
        with $0xbdd63bb7 (persCharName) as uint32 on each record."""
        base = build_save()
        s = fl.Save(base)
        flat_pers = synth.code_section(charstate.PERS, {
            charstate.K_PACKED_DECALS: [
                {'$0xbdd63bb7': fl.joaat('player_lucia'), '$0x54dc6dce': {'$data': '0x45e9b93e'}},
                {'$0xbdd63bb7': fl.joaat('player_jason'), '$0x54dc6dce': {'$data': '0x616d7045'}},
                {'$0xbdd63bb7': fl.joaat('npc_raul_bautista'), '$0x54dc6dce': {'$data': '0x11223344'}},
            ],
            charstate.K_REVIVE_INFOS: [
                {'$0xbdd63bb7': fl.joaat('player_jason'), 't': 10},
                {'$0xbdd63bb7': fl.joaat('npc_raul_bautista'), 't': 20},
            ],
            charstate.K_DEATH_INFOS: [],
        })
        s.set_text(charstate.PERS, flat_pers)
        b = s.build()

        info = charstate.read(b)
        self.assertTrue(info['hasPers'])
        self.assertEqual(info['scars']['persDecals'], 2)
        self.assertEqual(info['scars']['revives'], 1)
        self.assertEqual(info['scars']['deaths'], 0)
        self.assertEqual(info['scars']['projDecals'], 3)
        self.assertEqual(info['scars']['total'], 6)

        out, log = charstate.apply(b, {'healScars': True})
        self.assertEqual(len(log), 2)
        after = charstate.read(out)
        self.assertEqual(after['scars']['total'], 0)
        pers_after = fl.payload(fl.Save(out).text(charstate.PERS), charstate.PERS)
        self.assertEqual(pers_after[charstate.K_PACKED_DECALS], [
            {'$0xbdd63bb7': fl.joaat('npc_raul_bautista'), '$0x54dc6dce': {'$data': '0x11223344'}},
        ])
        self.assertEqual(pers_after[charstate.K_REVIVE_INFOS], [
            {'$0xbdd63bb7': fl.joaat('npc_raul_bautista'), 't': 20},
        ])
        self.assertEqual(charstate.apply(out, {'healScars': True}), (out, []))

    def test_int_hygiene_rounding_and_kinds_metadata(self):
        b = build_save()
        info = {c['key']: c for c in charstate.read(b)['characters']}
        self.assertEqual(info['jason']['kinds']['dirtiness'], 'int')
        self.assertEqual(info['lucia']['kinds']['dirtiness'], 'float')
        self.assertEqual(info['lucia']['kinds']['sweatScale'], 'float')
        out, log = charstate.apply(b, {'jason': {'dirtiness': 1500.6}})
        self.assertEqual(log[0]['to'], 1501.0)
        after = {c['key']: c for c in charstate.read(out)['characters']}
        self.assertEqual(after['jason']['dirtiness'], 1501.0)

    def test_scrub_cheats_tolerates_duplicate_keys_in_unrelated_objects(self):
        b = build_save()
        s = fl.Save(b)
        sv_raw = b'{"$0x7a47cb05":{"$0x765fb4e3":{"$0x11111111":{"$0x063fa3f2":1,"$0x063fa3f2":2},"$0xa3808255":true}}}'
        s.set_text(0x765fb4e3, sv_raw)
        b2 = s.build()
        info = charstate.read(b2)
        self.assertTrue(info['cheats']['tainted'])
        out, _ = charstate.apply(b2, {'scrubCheats': True})
        self.assertFalse(charstate.read(out)['cheats']['tainted'])

    def test_scrub_cheats_clears_stats_and_money_cheated_flags(self):
        b = build_save()
        out, log = charstate.apply(b, {'scrubCheats': True})
        self.assertEqual(len(log), 2)
        info = charstate.read(out)
        self.assertFalse(info['cheats']['tainted'])
        self.assertEqual(info['cheats']['timesCheated'], 0)
        self.assertEqual(info['cheats']['moneyCheatedFlags'], 0)
        # Unrelated values in SimpleVariables, Persistence, and Stats untouched
        sv = fl.payload(fl.Save(out).text(0x765fb4e3), 0x765fb4e3)
        self.assertEqual(sv, {charstate.K_MONEY_CHEATED: False, '$0x11111111': 42})
        perst = fl.payload(fl.Save(out).text(0x5399d3f4), 0x5399d3f4)
        self.assertEqual(perst, {'nested': {charstate.K_MONEY_CHEATED: 0, '$0x22222222': False}})
        self.assertEqual(synth.stats_of(out).value('kills', 0, fl.STORY), 123)
        self.assertEqual(synth.stats_of(out).value('deaths', 0, fl.STORY), 7)
        # Idempotent
        self.assertEqual(charstate.apply(out, {'scrubCheats': True}), (out, []))

    def test_wipe_records_zeroes_deaths_suicides_busted_and_preserves_other_stats(self):
        b = build_save()
        out, log = charstate.apply(b, {'wipeRecords': True})
        self.assertEqual(len(log), 1)
        info = charstate.read(out)
        self.assertEqual(info['records']['nonzeroRows'], 0)
        self.assertEqual(info['records']['deaths'], 0)
        self.assertEqual(info['records']['suicides'], 0)
        self.assertEqual(info['records']['busted'], 0)
        self.assertEqual(info['records']['diedinmission'], 0)
        # Unrelated stats & cheat stats untouched
        st = synth.stats_of(out)
        self.assertEqual(st.value('kills', 0, fl.STORY), 123)
        self.assertEqual(st.value('timescheated', 0, fl.STORY), 4)
        self.assertEqual(st.value('deaths', 'drowned', 'player_story000_00'), 0)
        self.assertEqual(charstate.apply(out, {'wipeRecords': True}), (out, []))

    def test_validation_errors(self):
        b = build_save()
        for bad, code in (
            ({'unknown': True}, 'bad_request'),
            ({'clearDirt': False}, 'bad_request'),
            ({'clearDirt': True, 'jason': {'dirtiness': 10}}, 'bad_request'),
            ({'jason': {'dirtiness': -1}}, 'out_of_range'),
            ({'jason': {'dirtiness': 3001}}, 'out_of_range'),
            ({'lucia': {'sweatScale': 101}}, 'out_of_range'),
            ({'lucia': {'dirtinessSkin': True}}, 'bad_value'),
            ({'lucia': {'dirtinessSkin': float('nan')}}, 'bad_value'),
        ):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError) as e:
                charstate.apply(b, bad)
            self.assertEqual(str(e.exception), code)


class PlayerExtensionTests(unittest.TestCase):
    def test_relationship_level_edit_and_bounds(self):
        b = build_save(rel=(52, 22, 69, 2, False, False))
        out, log = P.apply(b, {'relationshipLevel': 3})
        self.assertEqual(log, [{'what': 'world', 'label': 'Relationship level', 'from': 2, 'to': 3}])
        self.assertEqual(P.read(out)['relationship']['level'], 3)
        self.assertEqual(P.apply(out, {'relationshipLevel': 3}), (out, []))

        for bad, code in (
            ({'relationshipLevel': 0}, 'out_of_range'),
            ({'relationshipLevel': 5}, 'out_of_range'),
            ({'relationshipLevel': 2.5}, 'bad_value'),
            ({'relationshipLevel': True}, 'bad_value'),
            ({'relationshipLevel': 3, 'relationshipForce': True}, 'bad_request'),
        ):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError) as e:
                P.apply(b, bad)
            self.assertEqual(str(e.exception), code)

    def test_relationship_raise_cap_and_lower_cap(self):
        b = build_save(rel=(52, 22, 69, 2, False, False))
        # Without relationshipRaiseCap, 100 is still refused
        with self.assertRaises(fl.FeatureError) as e:
            P.apply(b, {'relationship': 100})
        self.assertEqual(str(e.exception), 'out_of_range')

        # With relationshipRaiseCap, cap rises to 100 and value sets to 100
        out, log = P.apply(b, {'relationship': 100, 'relationshipRaiseCap': True})
        self.assertEqual(len(log), 1)
        self.assertTrue(log[0].get('capRaised'))
        R = P.read(out)['relationship']
        self.assertEqual((R['value'], R['cap'], R['lowerCap']), (100, 100, 22))
        self.assertEqual(P.apply(out, {'relationship': 100, 'relationshipRaiseCap': True}), (out, []))

        # Lowering below lowerCap lowers lowerCap too
        out2, log2 = P.apply(b, {'relationship': 0, 'relationshipRaiseCap': True})
        self.assertTrue(log2[0].get('capRaised'))
        R2 = P.read(out2)['relationship']
        self.assertEqual((R2['value'], R2['lowerCap'], R2['cap']), (0, 0, 69))

        # Cannot combine relationshipRaiseCap with relationshipForce
        with self.assertRaises(fl.FeatureError) as e:
            P.apply(b, {'relationshipForce': True, 'relationshipRaiseCap': True})
        self.assertEqual(str(e.exception), 'bad_request')

    def test_per_character_armour_bar_and_vest_composition(self):
        b = build_save(lucia_armour=(0.0, 0.0, False), jason_armour=(50.0, 150.0, True))
        out, log = P.apply(b, {'lucia': {'armour': 120}, 'jason': {'armour': 150}})
        self.assertEqual(len(log), 2)
        by_key = {c['key']: c['vest'] for c in P.read(out)['characters']}
        self.assertEqual((by_key['lucia']['armour'], by_key['lucia']['max']), (120.0, 150.0))
        self.assertEqual((by_key['jason']['armour'], by_key['jason']['max']), (150.0, 150.0))
        self.assertEqual(P.apply(out, {'lucia': {'armour': 120}, 'jason': {'armour': 150}}), (out, []))

        # Lowering to 0 works cleanly
        out_zero, log_z = P.apply(out, {'jason': {'armour': 0}})
        self.assertEqual(len(log_z), 1)
        by_key_z = {c['key']: c['vest'] for c in P.read(out_zero)['characters']}
        self.assertEqual(by_key_z['jason']['armour'], 0.0)

        # Composing vest + armour on a bare character sets vest max 150 and armour 80
        out_comp, _ = P.apply(b, {'lucia': {'vest': True, 'armour': 80}})
        by_key_c = {c['key']: c['vest'] for c in P.read(out_comp)['characters']}
        self.assertEqual((by_key_c['lucia']['armour'], by_key_c['lucia']['max']), (80.0, 150.0))

        # Bounds & conflict with removeVest
        for bad, code in (
            ({'jason': {'armour': -1}}, 'out_of_range'),
            ({'jason': {'armour': 151}}, 'out_of_range'),
            ({'jason': {'armour': True}}, 'bad_value'),
            ({'jason': {'armour': 50, 'removeVest': True}}, 'bad_request'),
        ):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError) as e:
                P.apply(b, bad)
            self.assertEqual(str(e.exception), code)


class IntegrationTests(unittest.TestCase):
    def test_savedit_and_copyedits_end_to_end(self):
        b = build_save()
        edits = {
            'world': {
                'lucia': {'armour': 110, 'profile': 4.0},
                'jason': {'armour': 140, 'profile': 4.0},
                'relationship': 100,
                'relationshipRaiseCap': True,
                'relationshipLevel': 3,
                'charstate': {
                    'clearDirt': True,
                    'dryAndNeaten': True,
                    'healScars': True,
                    'scrubCheats': True,
                    'wipeRecords': True,
                },
            }
        }
        # copyedits.count does not double-count relationshipRaiseCap:
        # 2 (lucia) + 2 (jason) + 1 (relationship) + 1 (relationshipLevel) + 5 (charstate) = 11
        self.assertEqual(copyedits.count(edits), 11)

        out, log = savedit.apply(b, edits)
        self.assertTrue(len(log) >= 8)
        cs = charstate.read(out)
        self.assertFalse(cs['dirtyAny'])
        self.assertFalse(cs['wetAny'])
        self.assertEqual(cs['scars']['total'], 0)
        self.assertFalse(cs['cheats']['tainted'])
        self.assertEqual(cs['records']['nonzeroRows'], 0)
        pl = P.read(out)
        self.assertEqual((pl['relationship']['value'], pl['relationship']['cap'], pl['relationship']['level']),
                         (100, 100, 3))
        by_key = {c['key']: c for c in pl['characters']}
        self.assertEqual((by_key['lucia']['profile'], by_key['jason']['profile']), (4.0, 4.0))
        self.assertEqual((by_key['lucia']['vest']['armour'], by_key['jason']['vest']['armour']), (110.0, 140.0))

        # Copying those edits onto a fresh save with cap=69 succeeds without dropping relationship!
        target = build_save(rel=(40, 22, 69, 1, False, False))
        kept, skipped = copyedits.translate(b, target, edits)
        self.assertEqual(skipped, [])
        self.assertEqual(kept['world']['relationship'], 100)
        self.assertTrue(kept['world']['relationshipRaiseCap'])
        self.assertEqual(kept['world']['relationshipLevel'], 3)
        self.assertEqual(kept['world']['charstate'], edits['world']['charstate'])

        # Copying onto a locked-relationship save drops relationship + relationshipRaiseCap cleanly and keeps the rest
        locked_target = build_save(rel=(40, 22, 69, 1, True, False))
        kept2, skipped2 = copyedits.translate(b, locked_target, edits)
        self.assertNotIn('relationship', kept2['world'])
        self.assertNotIn('relationshipRaiseCap', kept2['world'])
        self.assertEqual(kept2['world']['charstate'], edits['world']['charstate'])
        self.assertTrue(any(s['label'] == 'relationship' and s['why'] == 'relationship_locked' for s in skipped2))

    def test_ui_wiring_and_no_em_dash(self):
        js = (TESTS.parent / 'ui' / 'app.js').read_text('utf-8')
        for marker in (
            'function charStateGroup(s)',
            'data-what="cs-clearDirt"',
            'data-what="cs-dryAndNeaten"',
            'data-what="cs-healScars"',
            'data-what="cs-scrubCheats"',
            'data-what="cs-wipeRecords"',
            'data-what="profileBothPro"',
            'data-what="relationshipLevel"',
            'data-world-rel-cap',
            "what: 'armour'",
            "'world.charstate':",
        ):
            self.assertIn(marker, js, marker)
        self.assertNotIn("what: 'cs_dirtiness'", js)
        self.assertNotIn("what: 'cs_dirtinessSkin'", js)
        self.assertNotIn("what: 'cs_sweatScale'", js)
        s = js.index('  function charStateGroup(s) {')
        e = js.index('  const PROFILE_PS5 = {', s)
        self.assertNotIn('—', js[s:e])


if __name__ == '__main__':
    unittest.main()
