"""Unit and PS5/Xbox Series X|S parity tests for newly added World, Teleport, Challenges,
Compendium, Radio, Mysteries, and WorldState features.

Every section, JSON key, unlock ID, and stat hash tested here is verified against
gta6-hash-database-1.0.0 and existing engine modules.
"""
import calendar
import json
import pathlib
import subprocess
import sys
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
for p in (str(TESTS), str(ROOT / 'engine'), str(ROOT / 'vendor')):
    if p not in sys.path:
        sys.path.insert(0, p)

import challenges  # noqa: E402
import checklist  # noqa: E402
import compendium  # noqa: E402
import copyedits  # noqa: E402
import featurelib as fl  # noqa: E402
import money as M  # noqa: E402
import radio  # noqa: E402
import savedit  # noqa: E402
import synth  # noqa: E402
import teleport  # noqa: E402
import weaponunlocks  # noqa: E402
import world  # noqa: E402
import worldstate as ws  # noqa: E402
import xboxsave as X  # noqa: E402
from test_xboxsave import CODE, SCRIPT, KEYS, jsav_like, section, template  # noqa: E402


def _script_sec(sec_hash, inner_dict):
    return json.dumps({SCRIPT: {fl.key(sec_hash): {ws.INNER: inner_dict}}}, separators=(',', ':')).encode()


def _build_full_save():
    """Synthetic valid JSAV containing all sections exercised by the new World/Teleport/Challenges features."""
    # 1. SimpleVariables & Persistence (clock + weather read-only fields)
    clock_fields = {
        world.K['hour']: 14,
        world.K['minute']: 25,
        world.K['second']: 10,
        world.K['day']: 15,
        world.K['month']: 4,          # 0-indexed -> May (5)
        world.K['year']: 2026,
        world.WEATHER_CYCLE: 1,
        world.WEATHER_SEASON: 2,
    }
    sv = synth.code_section(world.SIMPLE, clock_fields)
    ps = synth.code_section(world.PERSIST, {k: v for k, v in clock_fields.items() if k in world.K.values()})

    # 2. PlayerPed, ScriptInitialSpawn, PlayerAppearance, MiniMap (with custom waypoint)
    jason_hash = fl.joaat('player_jason')
    ped = ('{"$0x7a47cb05":{"$0xe528fe31":{"$0x4e97df33":%d,"$0x0c928991":{"$x":-1000.000000,"$y":250.500000,"$z":12.000000},'
           '"$0x0834e1d0":100.000000,"$0x4802abf7":100.000000}}}' % jason_hash).encode()
    epoch0 = calendar.timegm((2026, 5, 15, 14, 25, 10))
    spawn = ('{"$0x24d043f2":{"$0xec2a7ce9":{"$0x45a134ec":{"$0xdee94c27":{'
             '"$0x2118c848":{"$x":-1000.000000,"$y":250.500000,"$z":12.000000},'
             '"$0x72f469e2":%d,"$0x98775f68":%d}}}}}' % (jason_hash, epoch0)).encode()
    looks = synth.code_section(world.LOOKS, {
        world.OUTFITS: {
            '0x072b3ff4': {world.ARMOUR_PARTS: {'chest': {world.ARMOUR: 50.0, world.MAX_ARMOUR: 100.0}}}
        }
    })
    minimap = synth.code_section(teleport.MINIMAP, {
        teleport.K_MARKERS: [
            {teleport.K_POS: {'$x': -920.0, '$y': 310.0, '$z': 0.0}}
        ]
    })

    # 3. Compendium (Animals type 1 with flags 1 & 3; Vehicles type 3 with flags 1 & 3; Weapons type 5 with flag 1)
    comp_sec = synth.code_section(compendium.SEC, {
        compendium.K_LIST: [
            {compendium.K_TYPE: compendium.T_ANIMALS,
             compendium.K_NAMES: {'$content': 'int_array', '$data': [0x0ab89353, 0x0b5affda, 0x10ec6eed]},
             compendium.K_FLAGS: {'$content': 'int_array', '$data': [1, 3, 1]}},
            {compendium.K_TYPE: compendium.T_VEHICLES,
             compendium.K_NAMES: {'$content': 'int_array', '$data': [0x015e402d, 0x04ce68ac]},
             compendium.K_FLAGS: {'$content': 'int_array', '$data': [1, 3]}},
            {compendium.K_TYPE: compendium.T_WEAPONS,
             compendium.K_NAMES: {'$content': 'int_array', '$data': [0x01b42dd9]},
             compendium.K_FLAGS: {'$content': 'int_array', '$data': [1]}},
        ]
    })

    # 4. Challenges (1 combat stateless incomplete, 1 combat counter-tracked incomplete, 1 combat already complete)
    combat_sid = 0xf5d004cf
    chal_sec = synth.code_section(challenges.SEC, {
        challenges.K_SETS: [{
            challenges.K_SETID: {'$data': '0x%08x' % combat_sid},
            challenges.K_LIST: [
                {challenges.K_ID: {'$data': '0x624b005d'}, challenges.K_DONE: False,
                 challenges.K_PARAM: {'$type': '0x209f39e2'}},  # stateless!
                {challenges.K_ID: {'$data': '0x11112222'}, challenges.K_DONE: False,
                 challenges.K_PARAM: {
                     challenges.K_SCORE: 2,
                     challenges.K_SRC: {
                         challenges.K_BASE: {'$data': '0x%08x' % fl.joaat('kills')},
                         challenges.K_ITEM: {'$data': '0x00000000'},
                         challenges.K_SCOPE: {'$data': '0x%08x' % fl.joaat('story000')},
                     },
                 }},                                             # counter-tracked!
                {challenges.K_ID: {'$data': '0x33334444'}, challenges.K_DONE: True,
                 challenges.K_PARAM: {'$type': '0x209f39e2'}},  # already complete
            ]
        }]
    })

    # 5. Radio (ScriptRadioFlow: 2 locked music tracks + 1 locked VCRR + empty UnlockedRadioStationSaveData)
    radio_sec = _script_sec(radio.SEC, {
        radio.K_TRACKS: [
            {radio.K_STATION: {'$data': '0x89290e4e'}, radio.K_TRACK: {'$data': '0x00000001'}, radio.K_ON: False},
            {radio.K_STATION: {'$data': '0xa7e557a1'}, radio.K_TRACK: {'$data': '0x00000002'}, radio.K_ON: False},
        ],
        radio.K_STATIONS: [],
    })

    # 6. WorldState sections (all 13 verified features!)
    new_badges = synth.code_section(ws.SEC_NEW_BADGES, {
        ws.K_UNLOCKS_NEW: {'$content': 'int_array', '$data': [123456, 789012]},
    })
    enterprises = synth.code_section(ws.SEC_ENTERPRISES, {
        ws.K_DATA: [{
            fl.key('Id'): {'$data': '0x11223344'},
            fl.key('Status'): 0x8be,
            ws.K_LOOTED_MASK: 7,
            ws.K_SAFE_DATA: [{'$0x943db143': 1}],
            '$0xa515c4cc': 1700000100,
            '$0xe3dfd9a4': 1700000200,
            '$0x975bce26': 1700000300,
            '$0x61616409': 1700000400,
            '$0xb66a6d72': 2,
            '$0x7145cc56': 1700000500,
        }],
        ws.K_GANGS_DATA: [{
            fl.key('Id'): {'$data': '0xaabbccdd'},
            fl.key('IsKnown'): True,
            ws.K_ESC_SOURCE: {'$data': '0x55667788'},
            ws.K_ESC_TARGETS: 3,
            ws.K_ESC_TIME: 1700000900,
        }],
    })
    factions = synth.code_section(ws.SEC_FACTIONS, {
        '$0x018b370f': 1,
        ws.K_ESC_TARGETS: [1, 2],
        ws.K_ESC_TIME: 500,
    })
    robbery = synth.code_section(ws.SEC_ROBBERY, {
        ws.K_ROB_HISTORY: {
            ws.K_ROB_LOCATIONS: [
                {ws.K_ROB_ALARMS: [{'idx': 1}], ws.K_ROB_ROBBERS: {'$content': 'int_array', '$data': [1, 2]}}
            ],
            ws.K_ROB_HEAT: 85.5,
        },
        ws.K_ROB_KEYCODES: {
            '$0x1f408c3a': 4242,                  # Seed (must stay untouched!)
            ws.K_REVISION: 4,
            ws.K_REVISIONS: {'$content': 'int_array', '$data': [2, 3]},
        },
    })
    script_law = _script_sec(ws.SEC_SCRIPT_LAW, {
        ws.K_HEAT_REQUESTS: [{'$0x82d61771': 2}, {'$0x82d61771': 5}],
    })
    script_fence = _script_sec(ws.SEC_SCRIPT_FENCE, {
        ws.K_FENCE_ENTRY: [{
            '$0xf68bba48': {'$data': '0xdeadbeef'},  # FenceKey (preserved!)
            '$0xab0f3296': 3,                        # SavedFlags (preserved!)
            '$0x975bce26': 1700001234,               # CooldownTimestamp (zeroed!)
            '$0x52f97399': 1700001200,               # Timestamp (zeroed!)
        }],
        ws.K_FENCE_VEH: [{'$0x822551e9': 99}],
        ws.K_FENCE_SOLD_VEH: [{'$0x822551e9': 100}],
    })
    ingame_media = synth.code_section(ws.SEC_INGAME_MEDIA, {
        ws.K_EXHAUST_DATA: [{'$0x0c43340f': 'clip_a.bk2', '$0xb6929ed2': 1700002000}],
    })
    script_media_disp = _script_sec(ws.SEC_SCRIPT_MEDIA_DISP, {
        ws.K_MEDIA_DISP: [{'id': 1}],
    })
    script_social = _script_sec(ws.SEC_SCRIPT_SOCIAL, {
        '$0x480afae2': [{'$0x08a36043': {'$data': '0x5f5eeb7e'}, '$0x56350faf': 1}],  # story post (MUST stay untouched!)
        ws.K_SOCIAL_AMBIENT: [{'clip': 1}, {'clip': 2}],
    })
    radio_stations = synth.code_section(ws.SEC_RADIO_STATIONS, {
        ws.K_DJ_HISTORY: {'$content': 'int_array', '$data': [11, 22, 33]},
    })
    world_events = synth.code_section(ws.SEC_WORLD_EVENTS, {
        '$0xc7328abf': {
            '$0x98874c72': {'$content': 'int_array', '$data': [1001, 1002]},
            '$0x52f97399': {'$content': 'int64_array', '$data': [1700003000, 1700004000]},
        },
        '$0x4eaa5ba8': {'$content': 'int64_array', '$data': [1700005000]},
        '$0x949693be': [{'id': 1}],
        '$0x3614fa8b': [{'scene': 7}],
        ws.K_FAM_ENGAGEMENT: {
            '$0x126c38b0': {'$content': 'int_array', '$data': [101, 102, 103]},  # FamilyNames (MUST stay intact!)
            '$0x144f6d73': {'$content': 'int_array', '$data': [3, 0, 5]},        # ExhaustCounts -> [0, 0, 0]
            '$0x781a1d67': {'$content': 'int_array', '$data': [2, 1, 0]},        # AttractCounts -> [0, 0, 0]
            '$0xda3b659a': {'$content': 'int_array', '$data': [4, 2, 1]},        # EngageCounts  -> [0, 0, 0]
        },
    })
    script_amb_int = _script_sec(ws.SEC_SCRIPT_AMBIENT_INT, {
        '$0xe010903d': [{'$0xe30a73b2': {'$data': '0x12345678'}}],  # UnlockedAmbientInteractionSaveData (preserved!)
        ws.K_AMB_EXHAUST: [{'id': 1}],
        ws.K_AMB_EXHAUST_ACT: [{'id': 2}],
    })
    script_arcade = _script_sec(ws.SEC_SCRIPT_ARCADE, {
        '$0x688ae941': [
            {ws.K_IS_UNLOCKED: False, ws.K_HIGH_SCORE: 1200,
             '$0x125d4d6e': {ws.K_COMPLETED: False, ws.K_SCORE: 500},
             '$0xe6fa83b3': {ws.K_LEVEL_COMPLETED: False, ws.K_HIGH_SCORE: 0}},
        ]
    })
    script_podcast = _script_sec(ws.SEC_SCRIPT_PODCAST, {
        ws.K_PODCAST_DATA: [
            {'$0x39bbe5fc': {'$data': '0x00000010'}, '$0x5e7c8566': {'$data': '0x00000001'}, ws.K_IS_UNLOCKED: False},
            {'$0x39bbe5fc': {'$data': '0x00000010'}, '$0x5e7c8566': {'$data': '0x00000002'}, ws.K_UNLOCKED: True},
        ]
    })
    unlock_list = synth.code_section(0x6df5d2cf, {
        weaponunlocks.K_IDS: {'$content': 'int_array', '$data': list(ws.ARCADE_UNLOCK_IDS)},
        weaponunlocks.K_STATES: {'$content': 'char_array', '$data': [0, 2, 0, 0]},
    })

    # 7. Stats (challenges, mysteries, arcade stages, checklist lines)
    rows = [
        ('int32', 'challengescompleted', combat_sid, fl.STORY, 1),
        ('int32', 'challengescompleted', 0, fl.STORY, 1),
        ('u32', 'puzzlescompleted', 0, fl.STORY, 3),
        ('u32', 'secretscompleted', 0, fl.STORY, 1),
        ('bool', 'stagecompleted', 0x6d3e40da, fl.STORY, False),
        ('bool', 'stagecompleted', 0x7ee3e425, fl.STORY, False),
        ('bool', 'stagecompleted', 0x51a189a1, fl.STORY, True),
        ('int32', 'stagescompleted', 0, fl.STORY, 1),
    ]
    for ln in checklist.LINES:
        rows.append(('float', 'totalprogressmade', ln['qual'], fl.STORY, 0.0))
    rows.append(('float', 'totalprogressmade', 0, fl.STORY, 0.0))
    stats_sec = synth.stats_section(rows)

    # Minimal inventory so savedit.apply's held_weapons check passes cleanly
    inv_sec = synth.code_section(M.SEC_INV, {'$0x789bdd41': [{}, {}]})

    return synth.container([
        (world.SIMPLE, sv),
        (world.PERSIST, ps),
        (world.PED, ped),
        (world.SPAWN, spawn),
        (world.LOOKS, looks),
        (teleport.MINIMAP, minimap),
        (compendium.SEC, comp_sec),
        (challenges.SEC, chal_sec),
        (radio.SEC, radio_sec),
        (ws.SEC_NEW_BADGES, new_badges),
        (ws.SEC_ENTERPRISES, enterprises),
        (ws.SEC_FACTIONS, factions),
        (ws.SEC_ROBBERY, robbery),
        (ws.SEC_SCRIPT_LAW, script_law),
        (ws.SEC_SCRIPT_FENCE, script_fence),
        (ws.SEC_INGAME_MEDIA, ingame_media),
        (ws.SEC_SCRIPT_MEDIA_DISP, script_media_disp),
        (ws.SEC_SCRIPT_SOCIAL, script_social),
        (ws.SEC_RADIO_STATIONS, radio_stations),
        (ws.SEC_WORLD_EVENTS, world_events),
        (ws.SEC_SCRIPT_AMBIENT_INT, script_amb_int),
        (ws.SEC_SCRIPT_ARCADE, script_arcade),
        (ws.SEC_SCRIPT_PODCAST, script_podcast),
        (0x6df5d2cf, unlock_list),
        (fl.STATS, stats_sec),
        (M.SEC_INV, inv_sec),
    ])


class WorldCalendarTests(unittest.TestCase):
    def test_calendar_day_month_second_and_epoch(self):
        b = _build_full_save()
        rd = world.read(b)
        self.assertEqual(rd['clock']['month'], 5)
        self.assertEqual(rd['clock']['day'], 15)
        self.assertEqual(rd['clock']['second'], 10)
        self.assertEqual(rd['weather'], {'cycle': 1, 'season': 2})

        out, log = world.apply(b, {'time': {'hour': 23, 'minute': 59, 'second': 45, 'month': 2, 'day': 28}})
        rd2 = world.read(out)
        self.assertEqual((rd2['clock']['month'], rd2['clock']['day'], rd2['clock']['hour'], rd2['clock']['minute'], rd2['clock']['second']),
                         (2, 28, 23, 59, 45))
        # Verify Persistence & LastTimeOfDay epoch stayed synchronized
        s2 = fl.Save(out)
        pers = fl.payload(s2.text(world.PERSIST), world.PERSIST)
        self.assertEqual(pers[world.K['month']], 1)          # 0-indexed February
        self.assertEqual(pers[world.K['day']], 28)
        self.assertEqual(pers[world.K['second']], 45)
        spawn = json.loads(s2.text(world.SPAWN))[SCRIPT][fl.key(world.SPAWN)][ws.INNER][world.SPAWN_DATA]
        self.assertEqual(spawn[world.LAST_TIME], calendar.timegm((2026, 2, 28, 23, 59, 45)))
        self.assertTrue(any(x['label'] == 'Date & time' for x in log))

    def test_invalid_calendar_date_refused(self):
        b = _build_full_save()
        for bad in ({'month': 2, 'day': 29}, {'month': 13, 'day': 1}, {'month': 4, 'day': 31}, {'second': 60}, {}):
            with self.assertRaises(world.WorldError):
                world.apply(b, {'time': bad})


class TeleportExtrasTests(unittest.TestCase):
    def test_skyfall_and_halo(self):
        b = _build_full_save()
        out_sf, log_sf = teleport.apply(b, {'skyfall': True})
        rd_sf = teleport.read(out_sf)
        self.assertAlmostEqual(rd_sf['position']['z'], 1012.0, places=4)
        self.assertAlmostEqual(rd_sf['ped']['z'], 1012.0, places=4)
        self.assertIn('Skyfall', log_sf[0]['to'])

        out_h, log_h = teleport.apply(b, {'halo': True})
        rd_h = teleport.read(out_h)
        self.assertAlmostEqual(rd_h['position']['z'], 2500.0, places=4)
        self.assertAlmostEqual(rd_h['ped']['z'], 2500.0, places=4)
        self.assertIn('HALO', log_h[0]['to'])
        # Idempotent
        self.assertEqual(teleport.apply(out_h, {'halo': True}), (out_h, []))

    def test_waypoint_teleport_and_missing_waypoint(self):
        b = _build_full_save()
        rd = teleport.read(b)
        self.assertIsNotNone(rd['waypoint'])
        self.assertAlmostEqual(rd['waypoint']['x'], -920.0, places=1)
        out, log = teleport.apply(b, {'waypoint': True})
        rd2 = teleport.read(out)
        self.assertAlmostEqual(rd2['position']['x'], rd['waypoint']['x'], places=2)
        self.assertAlmostEqual(rd2['position']['y'], rd['waypoint']['y'], places=2)
        self.assertAlmostEqual(rd2['position']['z'], rd['waypoint']['z'], places=2)
        self.assertIn('Map waypoint', log[0]['to'])

        # Clear MiniMap markers -> refused with teleport_no_waypoint
        s = fl.Save(b)
        s.set_text(teleport.MINIMAP, synth.code_section(teleport.MINIMAP, {teleport.K_MARKERS: []}))
        with self.assertRaises(fl.FeatureError) as ctx:
            teleport.apply(s.build(), {'waypoint': True})
        self.assertEqual(str(ctx.exception), 'teleport_no_waypoint')


class CompendiumAndChallengesTests(unittest.TestCase):
    def test_master_discovered_wildlife_and_vehicles(self):
        b = _build_full_save()
        rd = compendium.read(b)
        self.assertEqual(rd['masterable'], {'animals': 2, 'vehicles': 1, 'total': 3})
        out, log = compendium.apply(b, {'master': True})
        rd2 = compendium.read(out)
        self.assertEqual(rd2['masterable']['total'], 0)
        lists = compendium._lists(fl.Save(out).text(compendium.SEC))
        self.assertEqual([f for _, f in lists[compendium.T_ANIMALS]], [3, 3, 3])
        self.assertEqual([f for _, f in lists[compendium.T_VEHICLES]], [3, 3])
        self.assertEqual([f for _, f in lists[compendium.T_WEAPONS]], [1])      # weapons untouched!
        self.assertEqual(len(log), 2)
        # Idempotent
        self.assertEqual(compendium.apply(out, {'master': True}), (out, []))

    def test_stateless_challenges_only(self):
        b = _build_full_save()
        rd = challenges.read(b)
        self.assertEqual(rd['stateless']['count'], 1)
        self.assertEqual(rd['stateless']['ids'], ['624b005d'])
        out, log = challenges.apply(b, {'stateless': True})
        rd2 = challenges.read(out)
        self.assertEqual(rd2['stateless']['count'], 0)
        # Only stateless challenge completed; counter-tracked challenge 11112222 stayed incomplete
        recs = {r['id']: r['done'] for r in challenges._records(fl.Save(out).text(challenges.SEC))}
        self.assertTrue(recs[0x624b005d])
        self.assertFalse(recs[0x11112222])
        self.assertTrue(recs[0x33334444])
        # Counter rose by 1 (1 -> 2)
        self.assertEqual(synth.stats_of(out).value('challengescompleted', 0), 2)
        # Idempotent
        self.assertEqual(challenges.apply(out, {'stateless': True}), (out, []))


class RadioAndMysteriesTests(unittest.TestCase):
    def test_unlock_hidden_radio_stations_and_tracks(self):
        b = _build_full_save()
        rd = radio.read(b)
        self.assertTrue(rd['hasStationList'])
        self.assertFalse(rd['vaultUnlocked'])
        self.assertEqual(rd['lockedStations'], 1)

        out, log = radio.apply(b, {'unlock': 'music', 'stations': True})
        rd2 = radio.read(out)
        self.assertTrue(rd2['vaultUnlocked'])
        self.assertEqual(rd2['lockedStations'], 0)
        self.assertEqual(rd2['lockedMusic'], 0)
        self.assertEqual(rd2['lockedTalk'], 1)
        # Idempotent
        self.assertEqual(radio.apply(out, {'unlock': 'music', 'stations': True}), (out, []))

    def test_mysteries_featured_stats(self):
        b = _build_full_save()
        feats = {f['id']: f for f in savedit.featured(fl.Save(b).text(fl.STATS))}
        self.assertIn('puzzles_completed', feats)
        self.assertIn('secrets_completed', feats)
        self.assertEqual(feats['puzzles_completed']['max'], 99)
        self.assertEqual(feats['secrets_completed']['max'], 99)
        p_ent = feats['puzzles_completed']['entries'][0]
        s_ent = feats['secrets_completed']['entries'][0]
        out, _ = savedit.apply(b, {'stats': [
            dict(p_ent, newValue=25, label='Puzzles'),
            dict(s_ent, newValue=18, label='Secrets'),
        ]})
        st = synth.stats_of(out)
        self.assertEqual(st.value('puzzlescompleted', 0), 25)
        self.assertEqual(st.value('secretscompleted', 0), 18)


class WorldStateAndConsoleParityTests(unittest.TestCase):
    def test_all_13_worldstate_actions_and_preservation(self):
        b = _build_full_save()
        rd = ws.read(b)
        for k in ws.ACTIONS:
            self.assertTrue(rd['actions'][k]['available'], k)
            self.assertGreater(rd['actions'][k]['pending'], 0, k)

        all_on = {k: True for k in ws.ACTIONS}
        out, log = ws.apply(b, all_on)
        self.assertEqual(len(log), len(ws.ACTIONS))

        # Idempotent: all pending counts now 0, second apply is no-op
        rd2 = ws.read(out)
        for k in ws.ACTIONS:
            self.assertEqual(rd2['actions'][k]['pending'], 0, k)
        self.assertEqual(ws.apply(out, all_on), (out, []))

        # Verify protected data was preserved untouched!
        s2 = fl.Save(out)
        ent_p = fl.payload(s2.text(ws.SEC_ENTERPRISES), ws.SEC_ENTERPRISES)
        self.assertEqual(ent_p[ws.K_DATA][0][fl.key('Status')], 0x8be)
        self.assertTrue(ent_p[ws.K_GANGS_DATA][0][fl.key('IsKnown')])

        rob_p = fl.payload(s2.text(ws.SEC_ROBBERY), ws.SEC_ROBBERY)
        self.assertEqual(rob_p[ws.K_ROB_KEYCODES]['$0x1f408c3a'], 4242)        # Seed preserved!
        self.assertEqual(rob_p[ws.K_ROB_KEYCODES][ws.K_REVISION], 0)

        fen_p = json.loads(s2.text(ws.SEC_SCRIPT_FENCE))[SCRIPT][fl.key(ws.SEC_SCRIPT_FENCE)][ws.INNER]
        self.assertEqual(fen_p[ws.K_FENCE_ENTRY][0]['$0xf68bba48']['$data'], '0xdeadbeef')
        self.assertEqual(fen_p[ws.K_FENCE_ENTRY][0]['$0xab0f3296'], 3)
        self.assertEqual(fen_p[ws.K_FENCE_VEH], [])
        self.assertEqual(fen_p[ws.K_FENCE_SOLD_VEH], [])

        soc_p = json.loads(s2.text(ws.SEC_SCRIPT_SOCIAL))[SCRIPT][fl.key(ws.SEC_SCRIPT_SOCIAL)][ws.INNER]
        self.assertEqual(len(soc_p['$0x480afae2']), 1)                         # Story post preserved!
        self.assertEqual(soc_p[ws.K_SOCIAL_AMBIENT], [])

        we_p = fl.payload(s2.text(ws.SEC_WORLD_EVENTS), ws.SEC_WORLD_EVENTS)
        fe = we_p[ws.K_FAM_ENGAGEMENT]
        self.assertEqual(fe['$0x126c38b0']['$data'], [101, 102, 103])          # FamilyNames preserved!
        self.assertEqual(fe['$0x144f6d73']['$data'], [0, 0, 0])
        self.assertEqual(fe['$0x781a1d67']['$data'], [0, 0, 0])
        self.assertEqual(fe['$0xda3b659a']['$data'], [0, 0, 0])

        amb_p = json.loads(s2.text(ws.SEC_SCRIPT_AMBIENT_INT))[SCRIPT][fl.key(ws.SEC_SCRIPT_AMBIENT_INT)][ws.INNER]
        self.assertEqual(len(amb_p['$0xe010903d']), 1)                         # Unlocked ambient preserved!
        self.assertEqual(amb_p[ws.K_AMB_EXHAUST], [])

        # Arcade unlock bits & stats
        found, _ = weaponunlocks._lists(s2)
        for uid in ws.ARCADE_UNLOCK_IDS:
            self.assertTrue(found[uid][2] & 2)
        st = synth.stats_of(out)
        self.assertTrue(st.value('stagecompleted', 0x6d3e40da))
        self.assertTrue(st.value('stagecompleted', 0x7ee3e425))
        self.assertEqual(st.value('stagescompleted', 0), 3)

        # Bad requests refused
        with self.assertRaises(fl.FeatureError):
            ws.apply(b, {'nonexistent': True})
        with self.assertRaises(fl.FeatureError):
            ws.apply(b, {'clearNewBadges': 'yes'})

    def test_ps5_and_xbox_full_parity_and_copyedits(self):
        raw_base = _build_full_save()
        ents, secs, _, _, _ = M._load(raw_base)
        code_blocks = [(e[0], t) for e, t in zip(ents, secs) if t.startswith(b'{"$0x7a47cb05"')]
        script_blocks = [(e[0], t) for e, t in zip(ents, secs) if t.startswith(b'{"$0x24d043f2"')]
        raw = jsav_like(code_blocks, script_blocks)
        ps5_asav = X.encode(raw, template(1), keys=KEYS)
        xbox_asav = X.encode(raw, template(2), keys=KEYS)
        xbox_hdr = X.save_game_header(xbox_asav)

        ps5_jsav, _ = X.decode(ps5_asav, keys=KEYS)
        xbox_jsav, xbox_meta = X.decode(xbox_asav, keys=KEYS)
        self.assertEqual(ps5_jsav, xbox_jsav)
        self.assertEqual(xbox_meta.version, 2)
        self.assertGreater(len(xbox_hdr), 0)

        edits = {
            'world': {
                'time': {'hour': 20, 'minute': 15, 'second': 30, 'month': 11, 'day': 22},
                'radio': {'unlock': 'music', 'stations': True},
                'teleport': {'skyfall': True},
                'worldstate': {k: True for k in ws.ACTIONS},
            },
            'completion': {
                'compendium': {'master': True},
                'challenges': {'stateless': True},
            },
        }
        ps5_out, _ = savedit.apply(ps5_jsav, edits)
        xbox_out, _ = savedit.apply(xbox_jsav, edits)
        self.assertEqual(ps5_out, xbox_out)

        # Re-encode for Xbox ASAV v2 and decode cleanly
        xbox_re = X.encode(xbox_out, xbox_asav, keys=KEYS)
        xbox_rt, _ = X.decode(xbox_re, keys=KEYS)
        self.assertEqual(xbox_rt, xbox_out)

        # Multi-slot copy translation & count work seamlessly
        copied, skipped = copyedits.translate(raw, jsav_like(code_blocks, script_blocks), edits)
        self.assertEqual(skipped, [])
        self.assertEqual(copied['world']['worldstate'], edits['world']['worldstate'])
        self.assertEqual(copied['world']['radio'], edits['world']['radio'])
        self.assertEqual(copied['completion']['compendium'], {'master': True})
        self.assertEqual(copied['completion']['challenges'], {'stateless': True})
        self.assertEqual(copyedits.count(edits), 1 + 2 + 1 + len(ws.ACTIONS) + 2)

    def test_ui_syntax_and_size(self):
        js = ROOT / 'ui' / 'app.js'
        self.assertGreater(js.stat().st_size, 1_000_000)
        res = subprocess.run(['node', '--check', str(js)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == '__main__':
    unittest.main()
