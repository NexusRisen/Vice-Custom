"""End-to-end tests for all 24 Jason & Lucia Skills & Armour cheats across PS5 and Xbox Series X|S.

Covers:
  1. Max health, Max stamina, Max melee stamina, Max focus, and All skills max (4 copies synced to 100).
  2. Full body armour ('full' & 150) on worn/stored/can_add vests, and clean 'no_vest' refusal when bare.
  3. Strength LVL 4 (Jason) / LVL 5/5 (Lucia), Cardio LVL 4/4, Focus LVL 4/4 (preserving weight & look slots).
  4. Match body to Strength (repairs stuck body value & corrupted BodyWeight slot 14 = 99).
  5. Full special meter (attribute slot 24 -> 100).
  6. Hidden skills 99 (7 slots 9, 10, 13, 15, 19, 20, 35 -> 99, strictly leaving BodyWeight slot 14 untouched).
  7. Byte-identical PS5 (ASAV v1 / JSAV) and Xbox Series X|S (ASAV v2 + 296-byte Save Game Header) parity.
  8. copyedits.translate / copyedits.count handling (including no_vest destination fallback).
  9. UI wiring & JS syntax verification.
"""
import json
import pathlib
import struct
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
import growth  # noqa: E402
import levels  # noqa: E402
import money  # noqa: E402
import player  # noqa: E402
import savedit  # noqa: E402
import world as W  # noqa: E402
import xboxsave as X  # noqa: E402
from test_xboxsave import CODE, KEYS, SCRIPT, jsav_like, section, template  # noqa: E402

REAL_SAVE = ROOT / 'data' / 'decrypted-edits' / '336354e19285a69728ea7e4f' / 'dec' / 'sdimg_SAVEDATASARC0009' / 'SARC0009'


def _build_full_skills_save(
    cap_lucia=50,
    cap_jason=50,
    cap_disagree=False,
    lucia_levels=(1, 1, 1, 2),
    jason_levels=(1, 1, 1, 2),
    lucia_body=None,
    jason_body=None,
    lucia_look=None,
    jason_look=None,
    meter_lucia=20,
    meter_jason=25,
    skills_lucia=30,
    skills_jason=35,
    vest_lucia='stored',
    vest_jason='worn',
    armour_lucia=40.0,
    armour_jason=60.0,
):
    """Construct a complete valid story JSAV containing PlayerCharacter, ScriptCharacterPhysique,
    Stats, PlayerAppearance, and Inventory for both Lucia and Jason."""
    # 1. PlayerCharacter (attributes + profile + relationship)
    char_sets = []
    for who, cap, lv, look, meter, sk in (
        ('lucia', cap_lucia, lucia_levels, lucia_look, meter_lucia, skills_lucia),
        ('jason', cap_jason, jason_levels, jason_look, meter_jason, skills_jason),
    ):
        a = [50] * 37
        for q, idx in growth.CAPACITY.items():
            a[idx] = cap
            a[idx + 30] = (cap - 10) if (cap_disagree and q == 'healthmax') else cap
        a[player.METER_SLOT] = meter
        for si in player.SKILL_SLOTS:
            a[si] = sk
        # Body look slots (14 = BodyWeight fat, 29 = muscle)
        if look is not None:
            a[levels.SLOT_WEIGHT], a[levels.SLOT_MUSCLE] = look
        else:
            a[levels.SLOT_WEIGHT] = levels.WEIGHT_LOOK[min(lv[3], 3)]
            a[levels.SLOT_MUSCLE] = levels.MUSCLE_LOOK[who][min(lv[0], len(levels.MUSCLE_LOOK[who]) - 1)]
        char_sets.append({
            player.K_NAME: {'$data': '0x%08x' % fl.h(who)},
            player.K_ATTRS: {'$content': 'int_array', '$data': a},
            player.K_PROFILE: 4.0,
            player.K_PROFILE_LEVEL: 0,
        })
    pchar_doc = {fl.CODE: {fl.key(player.CHAR): {
        player.K_SETS: char_sets,
        player.K_REL: 55,
        player.K_REL_CAP: 100,
        player.K_REL_LOW: 0,
        player.K_REL_LEVEL: 2,
        player.K_REL_LOCKED: False,
        player.K_REL_OFF: False,
    }}}

    # 2. ScriptCharacterPhysique
    phys_records = {}
    for who, lv, bv in (('lucia', lucia_levels, lucia_body), ('jason', jason_levels, jason_body)):
        st, ca, fo, wt = lv
        body_v = (4 * st + wt) if bv is None else bv
        phys_records[levels.RECORD[who]] = {
            levels.LEVEL['muscle']: st,
            levels.POINTS['muscle']: 0,
            levels.LEVEL['cardio']: ca,
            levels.POINTS['cardio']: 0,
            levels.LEVEL['focus']: fo,
            levels.POINTS['focus']: 0,
            levels.WEIGHT_LEVEL: wt,
            levels.WEIGHT_POINTS: 0,
            levels.PROGRESS: body_v,
            levels.METER['muscle']: 1,
            levels.METER['cardio']: 1,
        }
    phys_doc = {levels.PATH[0]: {levels.PATH[1]: {levels.PATH[2]: phys_records}}}

    # 3. Stats (growth points/rank + levels currentlevel/numlevelups/numleveldowns)
    base_h = [fl.h(k) for k in ('points', 'rank', 'currentlevel', 'numlevelups', 'numleveldowns')]
    qual_names = list(growth.CAPACITY.keys()) + ['muscle', 'cardio', 'focus', 'weight']
    qual_h = [0] + [fl.h(k) for k in qual_names]
    owner_h = [0, fl.h('charlucia'), fl.h('charjason')]
    s_base, s_qual, s_owner, s_val = [], [], [], []
    for oi, (who, cap, lv) in enumerate((('lucia', cap_lucia, lucia_levels), ('jason', cap_jason, jason_levels)), start=1):
        # Growth rows
        for qi, q in enumerate(growth.CAPACITY.keys(), start=1):
            for bi in (0, 1):
                s_base.append(bi)
                s_qual.append(qi)
                s_owner.append(oi)
                val = (cap + 15) if (cap_disagree and q == 'healthmax' and bi == 1) else cap
                s_val.append(val)
        # Level rows (muscle, cardio, focus, weight)
        lv_map = {'muscle': lv[0], 'cardio': lv[1], 'focus': lv[2], 'weight': lv[3]}
        for offset, aname in enumerate(('muscle', 'cardio', 'focus', 'weight')):
            qi = 1 + len(growth.CAPACITY) + offset
            v = lv_map[aname]
            # currentlevel (bi=2), numlevelups (bi=3), numleveldowns (bi=4)
            s_base.append(2); s_qual.append(qi); s_owner.append(oi); s_val.append(v)
            s_base.append(3); s_qual.append(qi); s_owner.append(oi); s_val.append(v)
            s_base.append(4); s_qual.append(qi); s_owner.append(oi); s_val.append(0)
    stats_doc = {fl.CODE: {fl.key(fl.STATS): {
        '$0x085ee24c': {
            '$0x92f37a48': s_base,
            '$0x4d20ff5b': s_qual,
            '$0x46be9d78': s_owner,
            '$0x450ce2f0': s_val,
        },
        '$0x50983a95': base_h,
        '$0x592f1d24': qual_h,
        '$0xe93457ea': owner_h,
    }}}

    # 4. PlayerAppearance (outfits + ArmourParts + IncludedKits)
    def _part(cur, mx):
        return {player.K_ARMOUR: cur, player.K_MAX: mx, player.K_PART_FLAG: False}

    outfits = []
    inv_entries = []
    for who, vstate, cur_arm in (('lucia', vest_lucia, armour_lucia), ('jason', vest_jason, armour_jason)):
        if vstate in ('no_vest', 'can_add'):
            parts = [_part(0.0, 0.0) for _ in range(player.N_PARTS)]
            cached = False
            kits = []
        else:
            parts = [_part(0.0, 0.0) for _ in range(player.N_PARTS)]
            parts[player.VEST_PART] = _part(cur_arm, player.VEST_ARMOUR)
            cached = True
            kits = [{player.K_KIT: {'$data': '0x%08x' % player.VEST[who]},
                     player.K_KIT_STATE: {'$data': '0x%08x' % player.KIT_BASE}}] if vstate == 'worn' else []
        active_key = '0x11111111'
        outfits.append({
            '$key': '0x%08x' % player.OUTFIT_KEY[who],
            player.K_PARTS: parts,
            player.K_CACHED: cached,
            player.K_ACTIVE: {'$data': active_key},
            player.K_SAVED: [{'$key': active_key, player.K_KITS: kits}],
        })
        if vstate == 'no_vest':
            ward = {money.K_ITEM: {'$content': 'int_array'},
                    money.K_SLOT: {'$content': 'int_array'},
                    money.K_FLAG: []}
        else:
            ward = {money.K_ITEM: {'$content': 'int_array', '$data': [player.VEST[who]]},
                    money.K_SLOT: {'$content': 'int_array', '$data': [player.VEST_SLOT]},
                    money.K_FLAG: [vstate == 'worn']}
        inv_entries.append({
            player.K_INVENTORY_ID: player.INVENTORY_ID[who] - (1 << 32),
            player.K_WARDROBE: ward,
        })
    looks_doc = {fl.CODE: {fl.key(player.LOOKS): {player.K_OUTFITS: outfits}}}
    inv_doc = {fl.CODE: {fl.key(money.SEC_INV): {player.K_INVENTORIES: inv_entries}}}

    # Format floats with 6 decimals just like the game writes PlayerAppearance
    looks_bytes = json.dumps(looks_doc, separators=(',', ':')).encode()
    for val in (0.0, armour_lucia, armour_jason, player.VEST_ARMOUR):
        looks_bytes = looks_bytes.replace(str(float(val)).encode(), b'%.6f' % val)

    clock_body = {W.K[k]: v for k, v in (('hour', 12), ('minute', 0), ('second', 0), ('day', 10), ('month', 6), ('year', 2026))}
    simple_sec = section(CODE, W.SIMPLE, clock_body)
    persist_sec = section(CODE, W.PERSIST, clock_body)
    ped_sec = section(CODE, W.PED, {W.HEALTH: 190.0, W.MAX_HEALTH: 190.0})
    spawn_sec = section(SCRIPT, W.SPAWN, {'$0x45a134ec': {W.SPAWN_DATA: {W.LAST_TIME: 1781256600}}})

    code_blocks = [
        (player.CHAR, json.dumps(pchar_doc, separators=(',', ':')).encode()),
        (fl.STATS, json.dumps(stats_doc, separators=(',', ':')).encode()),
        (player.LOOKS, looks_bytes),
        (money.SEC_INV, json.dumps(inv_doc, separators=(',', ':')).encode()),
        (W.SIMPLE, simple_sec),
        (W.PERSIST, persist_sec),
        (W.PED, ped_sec),
    ]
    script_blocks = [
        (levels.SEC, json.dumps(phys_doc, separators=(',', ':')).encode()),
        (W.SPAWN, spawn_sec),
    ]
    return jsav_like(code_blocks, script_blocks)


class SkillsAndArmourParityTests(unittest.TestCase):
    def test_capacities_individual_and_all_four_copies(self):
        """Covers Jason & Lucia: Max health, Max stamina, Max melee stamina, Max focus, All skills max."""
        raw = _build_full_skills_save(cap_lucia=55, cap_jason=45, cap_disagree=True)
        rd = growth.read(raw)
        self.assertIsNone(rd['problem'])
        for c in rd['characters']:
            self.assertFalse(c['capacities']['healthmax']['consistent'])
        # Raise one single bar first (Jason Max health)
        one, log1 = savedit.apply(raw, {'world': {'growth': {'jason': {'healthmax': 100}}}})
        self.assertEqual(len(log1), 1)
        j1 = next(c for c in growth.read(one)['characters'] if c['key'] == 'jason')
        self.assertEqual(j1['capacities']['healthmax']['value'], 100)
        self.assertTrue(j1['capacities']['healthmax']['consistent'])
        self.assertEqual(j1['capacities']['staminamax']['value'], 45)
        # Max all 4 bars for both Lucia and Jason
        choice = {'world': {'growth': {
            who: {q: 100 for q in growth.CAPACITY} for who in ('lucia', 'jason')
        }}}
        out, log = savedit.apply(raw, choice)
        self.assertEqual(len(log), 8)
        for c in growth.read(out)['characters']:
            for q in growth.CAPACITY:
                self.assertEqual(c['capacities'][q]['value'], 100)
                self.assertTrue(c['capacities'][q]['consistent'])

    def test_full_body_armour_and_no_vest_refusal(self):
        """Covers Jason & Lucia: Full body armour (worn, stored, can_add, and no_vest guard)."""
        # Worn + Stored -> 'full' raises both to 150.0
        raw = _build_full_skills_save(vest_lucia='stored', vest_jason='worn', armour_lucia=35.0, armour_jason=70.0)
        out, log = savedit.apply(raw, {'world': {'lucia': {'armour': 'full'}, 'jason': {'armour': 'full'}}})
        self.assertEqual(len(log), 2)
        rd = player.read(out)
        for c in rd['characters']:
            self.assertEqual(c['vest']['armour'], 150.0)
            self.assertEqual(c['vest']['max'], 150.0)

        # can_add (vest owned in wardrobe, 0/0 armour) -> 'full' sets 150/150 + cached=true
        can_add = _build_full_skills_save(vest_lucia='can_add', vest_jason='can_add')
        out2, log2 = savedit.apply(can_add, {'world': {'lucia': {'armour': 'full'}, 'jason': {'armour': 150}}})
        self.assertEqual(len(log2), 2)
        for c in player.read(out2)['characters']:
            self.assertEqual(c['vest']['state'], 'stored')
            self.assertEqual(c['vest']['armour'], 150.0)
            self.assertEqual(c['vest']['max'], 150.0)

        # no_vest -> MUST refuse with 'no_vest' for both 'full' and numeric 150
        bare = _build_full_skills_save(vest_lucia='no_vest', vest_jason='no_vest')
        for who in ('lucia', 'jason'):
            for val in ('full', 150):
                with self.assertRaises(fl.FeatureError) as ctx:
                    savedit.apply(bare, {'world': {who: {'armour': val}}})
                self.assertEqual(str(ctx.exception), 'no_vest')

    def test_strength_cardio_focus_levels_and_jason_cap(self):
        """Covers Jason Strength LVL 4, Lucia Strength LVL 5/5, Cardio LVL 4/4, Focus LVL 4/4, preserving weight."""
        raw = _build_full_skills_save(lucia_levels=(1, 1, 0, 2), jason_levels=(1, 0, 1, 3))
        out, log = savedit.apply(raw, {'world': {'levels': {
            'lucia': {'muscle': 4, 'cardio': 3, 'focus': 3},
            'jason': {'muscle': 3, 'cardio': 3, 'focus': 3},
        }}})
        self.assertTrue(len(log) >= 6)
        rd = levels.read(out)
        l_ch = next(c for c in rd['characters'] if c['key'] == 'lucia')
        j_ch = next(c for c in rd['characters'] if c['key'] == 'jason')
        self.assertEqual((l_ch['levels']['muscle']['value'], l_ch['levels']['cardio']['value'], l_ch['levels']['focus']['value']), (4, 3, 3))
        self.assertEqual((j_ch['levels']['muscle']['value'], j_ch['levels']['cardio']['value'], j_ch['levels']['focus']['value']), (3, 3, 3))
        # Weight preserved and body consistent!
        self.assertEqual(l_ch['weight']['value'], 2)
        self.assertEqual(j_ch['weight']['value'], 3)
        self.assertFalse(l_ch['body']['needsRepair'])
        self.assertFalse(j_ch['body']['needsRepair'])

        # Jason Strength 4 (LVL 5) is refused for direct write
        with self.assertRaises(fl.FeatureError) as ctx:
            savedit.apply(raw, {'world': {'levels': {'jason': {'muscle': 4}}}})
        self.assertEqual(str(ctx.exception), 'out_of_range')

        # Save where Jason ALREADY has Strength LVL 5 (4): raising Cardio/Focus alone keeps LVL 5 intact!
        j5_raw = _build_full_skills_save(jason_levels=(4, 1, 1, 1), jason_body=17)
        j5_out, _ = savedit.apply(j5_raw, {'world': {'levels': {'jason': {'cardio': 3, 'focus': 3}}}})
        j5 = next(c for c in levels.read(j5_out)['characters'] if c['key'] == 'jason')
        self.assertEqual(j5['levels']['muscle']['value'], 4)
        self.assertEqual((j5['levels']['cardio']['value'], j5['levels']['focus']['value']), (3, 3))

    def test_match_body_to_strength_repairs_stuck_body_and_slot_14(self):
        """Covers Jason & Lucia: Match body to Strength (stuck body value + corrupted BodyWeight slot 14 = 99)."""
        # Corrupt both: Lucia has stuck body=0 (for strength 3, weight 2), Jason has BodyWeight slot 14 = 99
        corrupted = _build_full_skills_save(
            lucia_levels=(3, 2, 2, 2), lucia_body=0,
            jason_levels=(2, 2, 2, 1), jason_look=(99, 80),
        )
        rd = levels.read(corrupted)
        l_before = next(c for c in rd['characters'] if c['key'] == 'lucia')
        j_before = next(c for c in rd['characters'] if c['key'] == 'jason')
        self.assertTrue(l_before['body']['needsRepair'])
        self.assertTrue(j_before['body']['needsRepair'])
        self.assertEqual(j_before['body']['problems'], ['look'])

        repaired, log = savedit.apply(corrupted, {'world': {'levels': {
            'lucia': {'body': l_before['body']['pick']},
            'jason': {'body': j_before['body']['pick']},
        }}})
        self.assertTrue(len(log) >= 2)
        rd2 = levels.read(repaired)
        l_after = next(c for c in rd2['characters'] if c['key'] == 'lucia')
        j_after = next(c for c in rd2['characters'] if c['key'] == 'jason')
        self.assertFalse(l_after['body']['needsRepair'])
        self.assertFalse(j_after['body']['needsRepair'])
        # Strength & weight preserved
        self.assertEqual((l_after['levels']['muscle']['value'], l_after['weight']['value']), (3, 2))
        self.assertEqual((j_after['levels']['muscle']['value'], j_after['weight']['value']), (2, 1))
        # Verify Jason slot 14 was restored from 99 back to WEIGHT_LOOK[1] (60)
        ents, secs, _, _, _ = money._load(repaired)
        pchar = json.loads(secs[money._sec(ents, player.CHAR)])[fl.CODE][fl.key(player.CHAR)][player.K_SETS]
        jason_attrs = pchar[1][player.K_ATTRS]['$data']
        self.assertEqual(jason_attrs[levels.SLOT_WEIGHT], levels.WEIGHT_LOOK[1])

    def test_full_special_meter_and_hidden_skills_99_preserves_bodyweight(self):
        """Covers Jason & Lucia: Full special meter (slot 24 -> 100) and Hidden skills 99 (7 slots, leaves slot 14)."""
        raw = _build_full_skills_save(
            lucia_levels=(2, 2, 2, 1), jason_levels=(2, 2, 2, 2),
            meter_lucia=10, meter_jason=15, skills_lucia=20, skills_jason=25,
        )
        out, log = savedit.apply(raw, {'world': {
            'lucia': {'meter': 'full', 'skills': 99},
            'jason': {'meter': 'full', 'skills': 99},
        }})
        self.assertEqual(len(log), 4)
        rd = player.read(out)
        for c in rd['characters']:
            self.assertEqual(c['meter'], 100)
            self.assertEqual(c['skills'], [99] * 7)
            self.assertEqual(len(c['skills']), 7)
        # Confirm slot 14 (BodyWeight) is NOT in SKILL_SLOTS and was NOT changed to 99!
        self.assertNotIn(levels.SLOT_WEIGHT, player.SKILL_SLOTS)
        ents, secs, _, _, _ = money._load(out)
        sets = json.loads(secs[money._sec(ents, player.CHAR)])[fl.CODE][fl.key(player.CHAR)][player.K_SETS]
        self.assertEqual(sets[0][player.K_ATTRS]['$data'][levels.SLOT_WEIGHT], levels.WEIGHT_LOOK[1])
        self.assertEqual(sets[1][player.K_ATTRS]['$data'][levels.SLOT_WEIGHT], levels.WEIGHT_LOOK[2])
        # Body must still read completely clean (no repair triggered by skills: 99)
        for c in levels.read(out)['characters']:
            self.assertFalse(c['body']['needsRepair'])

    def test_ps5_and_xbox_series_console_parity(self):
        """Applies all 24 skills & armour edits identically to PS5 (ASAV v1) and Xbox Series X|S (ASAV v2 + header)."""
        jsav = _build_full_skills_save(
            cap_lucia=50, cap_jason=40, cap_disagree=True,
            lucia_levels=(1, 1, 1, 2), jason_levels=(1, 1, 1, 1),
            meter_lucia=10, meter_jason=20, skills_lucia=30, skills_jason=30,
            vest_lucia='stored', vest_jason='worn', armour_lucia=50.0, armour_jason=45.0,
        )
        edits = {'world': {
            'growth': {who: {q: 100 for q in growth.CAPACITY} for who in ('lucia', 'jason')},
            'levels': {
                'lucia': {'muscle': 4, 'cardio': 3, 'focus': 3},
                'jason': {'muscle': 3, 'cardio': 3, 'focus': 3},
            },
            'lucia': {'meter': 'full', 'skills': 99, 'armour': 'full'},
            'jason': {'meter': 'full', 'skills': 99, 'armour': 'full'},
        }}

        # PS5 path (ASAV v1 -> decode -> patch -> re-encode -> decode)
        ps5_in = X.encode(jsav, template(version=X.PS5, slot='SARC0001', index=1), KEYS)
        ps5_jsav_in, h_ps5 = X.decode(ps5_in, KEYS)
        self.assertEqual(h_ps5.version, X.PS5)
        ps5_jsav_out, ps5_log = savedit.apply(ps5_jsav_in, edits)
        ps5_reencoded = X.encode(ps5_jsav_out, ps5_in, KEYS, version=X.PS5)
        ps5_roundtrip = X.decode(ps5_reencoded, KEYS)[0]

        # Xbox Series X|S path (ASAV v2 + 296-byte Save Game Header -> decode -> patch -> re-encode -> decode)
        xb_in = X.encode(jsav, template(version=X.XBOX, slot='SARC0001', index=1), KEYS)
        xb_jsav_in, h_xb = X.decode(xb_in, KEYS)
        self.assertEqual(h_xb.version, X.XBOX)
        xb_jsav_out, xb_log = savedit.apply(xb_jsav_in, edits)
        xb_reencoded = X.encode(xb_jsav_out, xb_in, KEYS, version=X.XBOX)
        sgh = X.save_game_header(xb_reencoded)
        self.assertTrue(X.check_save_game_header(sgh, xb_reencoded))
        xb_roundtrip = X.decode(xb_reencoded, KEYS)[0]

        # Byte-for-byte identical JSAV output & identical log & identical readouts on PS5 vs Xbox!
        self.assertEqual(ps5_roundtrip, xb_roundtrip)
        self.assertEqual(ps5_log, xb_log)
        self.assertEqual(growth.read(ps5_roundtrip), growth.read(xb_roundtrip))
        self.assertEqual(levels.read(ps5_roundtrip), levels.read(xb_roundtrip))
        self.assertEqual(player.read(ps5_roundtrip), player.read(xb_roundtrip))

    def test_copyedits_translate_and_count_with_no_vest_fallback(self):
        src = _build_full_skills_save(vest_lucia='worn', vest_jason='worn', armour_lucia=50.0, armour_jason=50.0)
        dst_with_vest = _build_full_skills_save(vest_lucia='stored', vest_jason='can_add', armour_lucia=20.0)
        dst_no_vest = _build_full_skills_save(vest_lucia='no_vest', vest_jason='no_vest')
        edits = {'world': {
            'growth': {'jason': {'healthmax': 100}},
            'levels': {'jason': {'muscle': 3, 'cardio': 3}},
            'jason': {'meter': 'full', 'skills': 99, 'armour': 'full'},
        }}
        self.assertEqual(copyedits.count(edits), 6)

        copied_ok, skipped_ok = copyedits.translate(src, dst_with_vest, edits)
        self.assertEqual(skipped_ok, [])
        self.assertEqual(copied_ok['world']['jason']['armour'], 'full')

        # Copying to a save with no vest cleanly skips the refused character block rather than failing
        copied_bare, skipped_bare = copyedits.translate(src, dst_no_vest, edits)
        self.assertTrue(any(s['why'] == 'no_vest' for s in skipped_bare))
        self.assertIn('growth', copied_bare['world'])
        self.assertIn('levels', copied_bare['world'])

    @unittest.skipUnless(REAL_SAVE.exists(), 'real decrypted SARC0009 fixture not present')
    def test_real_sarc0009_in_memory_roundtrip(self):
        raw = REAL_SAVE.read_bytes()
        g = growth.read(raw)
        lv = levels.read(raw)
        pl = player.read(raw)
        self.assertIsNone(g['problem'])
        self.assertIsNone(lv['problem'])
        self.assertEqual(len(pl['characters']), 2)
        # Apply in memory only (never modify disk fixture)
        edits = {'world': {
            'growth': {c['key']: {q: 100 for q in growth.CAPACITY} for c in g['characters']},
            'levels': {
                'lucia': {'muscle': 4, 'cardio': 3, 'focus': 3},
                'jason': {'muscle': 3, 'cardio': 3, 'focus': 3},
            },
            'lucia': {'meter': 'full', 'skills': 99},
            'jason': {'meter': 'full', 'skills': 99},
        }}
        for c in pl['characters']:
            if c['vest']['state'] in ('can_add', 'stored', 'worn'):
                edits['world'][c['key']]['armour'] = 'full'
        out, _ = savedit.apply(raw, edits)
        for c in growth.read(out)['characters']:
            for q in growth.CAPACITY:
                self.assertEqual(c['capacities'][q]['value'], 100)
                self.assertTrue(c['capacities'][q]['consistent'])
        for c in player.read(out)['characters']:
            self.assertEqual(c['meter'], 100)
            self.assertEqual(c['skills'], [99] * 7)

    def test_ui_wiring_syntax_and_safety(self):
        js_path = ROOT / 'ui' / 'app.js'
        self.assertGreater(js_path.stat().st_size, 1_000_000)
        res = subprocess.run(['node', '--check', str(js_path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        src = js_path.read_text(encoding='utf-8')
        for marker in (
            'data-what="cap-one"',
            'Match body to Strength (LVL ${B.pick + 1})',
            'Needs a vest in this save.',
            'BodyWeight slot 14 is left untouched',
            "e.armour === 'full' ? (P?.vestArmour ?? 150) : e.armour",
        ):
            self.assertIn(marker, src)


if __name__ == '__main__':
    unittest.main()
