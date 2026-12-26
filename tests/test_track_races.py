"""A track's races marked as won (engine/trackraces.py)."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth
import activities2 as A
import challenges
import featurelib as fl
import savedit
import trackraces as T

MUD, GB = T.TRACKS['mudclub'], T.TRACKS['gellhornboone']


def save(pools=(A.OFFROAD_POOL_ID, A.GELLHORN_POOL_ID, T.BOONE_POOL_ID), won=(0x3bc1fa0e, 0xe9bf7da0), first=(0xc5ef1fa2, 0x0e56e76a), odd=()):
    """Mud Club: all eight run, Big Mud and Skid Loop won. Gellhorn and Boone: pools there, nothing run."""
    rows = [('bool', 'raceswon', r, A.ST, r in won) for r in A.RACES] + [('int32', 'racesplayed', r, A.ST, 0) for r in A.RACES]
    for g in [x[0] for x in A.RACE_GROUPS]:
        n = 2 if g == T.MUD else 0
        rows += [('int32', b, g, A.ST, n) for b in ('uniqueraceswon', 'raceswon', 'racesplayed', 'racescompleted', 'firstplacereached')]
        rows += [('int32', 'uniqueracesplayed', g, A.ST, 8 if g == T.MUD else 0)]
    rows += [('int32', 'uniqueraceswon', 0, A.ST, len(won)), ('float', 'totalprogressmade', 'uniqueraceswon', A.ST, fl.pct32(len(won), 30)), ('float', 'totalprogressmade', 0, A.ST, 0.0)]
    ints = [(0x11223344, 7)] + [(k, A.FIRST if k in first else A.FINISHED) for k, _, _ in MUD['races']] + list(odd)
    signed = lambda v: v - (1 << 32) if v >= 1 << 31 else v
    ls = [{'$0x6098a50e': {'$data': '0x%08x' % k}, '$0xf4e53011': signed(v)} for k, v in ints]
    doc = json.dumps({'$0x24d043f2': {'$0xc5c89169': {'$0x45a134ec': {'$0x0924889d': ls}}}}, separators=(',', ':')).encode()
    states = [{'$key': '0x%08x' % p, '$0x9147ec30': [], '$0xee18971a': []} for p in pools]
    return synth.container([(fl.STATS, synth.stats_section(rows)), (challenges.SEC, synth.empty_challenges()),
                            (A.POOLS, synth.code_section(A.POOLS, {'$0x86ed7191': states})), (A.SCRIPT_PERSISTENT, doc)])


ALL, LONG, SUP = list(dict.fromkeys(p for tr in T.TRACKS.values() for p, _ in tr['content'])), 0xd0841d0e, 0xe1ecbfe3


def pick(*tracks):
    return {'experimental': True, 'tracks': list(tracks)}


class Tracks(unittest.TestCase):
    def test_the_tables(self):
        for tr in T.TRACKS.values():
            self.assertEqual(len(tr['rows']), len(tr['races']))
            self.assertTrue(set(tr['rows']) <= set(A.RACES))
            self.assertFalse(set(tr['rows']) & set(A.VC_RACES))
            self.assertEqual(sum(len(c) for _, c in tr['content']), len(tr['races']))
        rows = [r for tr in T.TRACKS.values() for r in tr['rows']]
        ids = [c for tr in T.TRACKS.values() for _, cs in tr['content'] for c in cs]
        self.assertEqual((len(rows), len(ids)), (len(set(rows)), len(set(ids))))

    def test_read(self):
        mud, gb, more, long, sup, amb, lc = T.read(save())['tracks']
        self.assertEqual([x['available'] for x in (more, long, sup, amb, lc)], [False] * 5)
        self.assertEqual((mud['available'], mud['done'], mud['won'], mud['of']), (True, False, 2, 8))
        self.assertEqual([r['place'] for r in mud['races']], ['finished'] * 5 + ['first', 'first', 'finished'])
        self.assertEqual((gb['available'], gb['won'], {r['place'] for r in gb['races']}), (True, 0, {None}))

    def test_mud_club_only(self):
        b = save()
        out, _ = T.apply(b, pick('mudclub'))
        st = synth.stats_of(out)
        self.assertTrue(all(st.value('raceswon', r) for r in MUD['rows']))
        self.assertFalse(any(st.value('raceswon', r) for r in A.RACES if r not in MUD['rows']))
        self.assertEqual((st.value('uniqueraceswon', T.MUD), st.value('uniqueraceswon', T.GEL), st.value('uniqueraceswon')), (8, 0, 8))
        self.assertAlmostEqual(st.value('totalprogressmade', 'uniqueraceswon'), 100 * 8 / 30, places=3)
        mud, gb = T.read(out)['tracks'][:2]
        self.assertEqual((mud['done'], gb['done'], gb['won']), (True, False, 0))
        self.assertEqual(T.apply(out, pick('mudclub')), (out, []))

    def test_gellhorn_and_boone_split_the_group_counters(self):
        st = synth.stats_of(T.apply(save(), pick('gellhornboone'))[0])
        self.assertEqual([st.value(b, g) for g in (T.GEL, T.BOONE) for b in ('uniqueraceswon', 'uniqueracesplayed', 'firstplacereached')], [4, 4, 4, 2, 2, 2])
        self.assertEqual(st.value('uniqueraceswon'), 8)

    def test_not_offered(self):
        for b in (save(pools=(A.GELLHORN_POOL_ID,)), save(won=(0x3bc1fa0e,)), save(odd=((0x998aaf1c, 5),), pools=(A.GELLHORN_POOL_ID, T.BOONE_POOL_ID))):
            for t in T.read(b)['tracks'][:2]:
                if not t['available']:
                    with self.assertRaisesRegex(fl.FeatureError, 'not_offered'):
                        T.apply(b, pick(t['id']))
        self.assertFalse(T.read(save(won=(0x3bc1fa0e,)))['tracks'][0]['available'])
        self.assertFalse(T.read(save(pools=(A.GELLHORN_POOL_ID,)))['tracks'][1]['available'])

    def test_all_seven(self):
        b = save(pools=ALL, odd=((LONG, 296020), (SUP, 165014)))
        self.assertTrue(all(t['available'] for t in T.read(b)['tracks']))
        out, _ = T.apply(b, dict(pick(*T.TRACKS), times={'longloopccw': 281000, 'gellhornsuper': 164000}))
        st = synth.stats_of(out)
        self.assertTrue(all(t['done'] for t in T.read(out)['tracks'] if t['available']))
        self.assertEqual((st.value('uniqueraceswon'), st.value('uniqueraceswon', T.GEL), st.value('uniqueracesplayed', T.GEL), st.value('uniqueraceswon', T.LC)), (31, 11, 11, 8))
        self.assertEqual({t['id']: t['time'] for t in T.read(out)['tracks'] if t['time']}, {'longloopccw': 281000, 'gellhornsuper': 164000})
        self.assertEqual([(q['name'], q['place'], q['timed']) for q in next(t for t in T.read(out)['tracks'] if t['id'] == 'gellhornsuper')['races']],
                         [('Basic Loop CCW', 'first', True), ('Intermediate Loop', 'first', False), ('Full Loop', 'first', False)])

    def test_the_race_without_a_place_of_its_own(self):
        tr = T.TRACKS['gellhornsuper']
        (pool, ids), = tr['content']
        inter, full = tr['races'][1][0], tr['races'][2][0]

        def places(pairs, held):
            t = synth.code_section(A.POOLS, {'$0x86ed7191': [{'$key': '0x%08x' % pool, '$0x9147ec30': [], '$0xee18971a': [
                {'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % u}} for c, u in pairs]}]})
            s = fl.Save(synth.container([(A.POOLS, t)]))
            return T._places(s, A._pool_states(s.text(A.POOLS)), held, tr)
        won = [(ids[1], u) for u in (A.FIRST, A.SECOND, A.THIRD, A.FINISHED)]
        both = {inter: A.FINISHED, full: A.FINISHED}
        self.assertEqual(places([(c, A.FINISHED) for c in ids], both), [A.FINISHED] * 3)
        self.assertEqual(places([(ids[0], A.FINISHED), (ids[2], A.FINISHED)] + won, both), [A.FIRST, A.FINISHED, A.FINISHED])
        self.assertEqual(places([(ids[0], A.FINISHED), (ids[2], A.FINISHED)] + won, {inter: A.FIRST, full: A.FINISHED}), [A.FINISHED, A.FIRST, A.FINISHED])
        self.assertEqual(places([(ids[0], A.FINISHED)], both)[0], 'unclear')

    def _quit(self, track, ints, wins):
        tr = T.TRACKS[track]
        won, states = wins, []
        for p, cs in tr['content']:
            states.append({'$key': '0x%08x' % p, '$0x9147ec30': [], '$0xee18971a': [
                {'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % (A.FIRST if i < won else A.FINISHED)}} for i, c in enumerate(cs)]})
            won = max(0, won - len(cs))
        s = fl.Save(synth.container([(A.POOLS, synth.code_section(A.POOLS, {'$0x86ed7191': states}))]))
        held = {k: v for (k, _, _), v in zip(tr['races'], ints) if k is not None and v is not None}
        return T._places(s, A._pool_states(s.text(A.POOLS)), held, tr)

    def test_quit_after_a_win(self):
        W, D, F = A.FIRST, T.DNF, A.FINISHED
        self.assertEqual(self._quit('ambrosia', [D, W], 2), [W, W])
        self.assertEqual(self._quit('ambrosia', [D, W], 1), [D, W])
        self.assertEqual(self._quit('ambrosia', [D, F], 1), [D, F])
        self.assertEqual(self._quit('ambrosia', [D, None], 1), [W, None])
        self.assertEqual(self._quit('ambrosia', [None, None], 2), [None, None])
        self.assertEqual(self._quit('gellhornboone', [W, W, D, W, W, A.THIRD], 6), [W] * 6)
        self.assertEqual(self._quit('gellhornsuper', [None, D, W], 3), [W] * 3)
        self.assertEqual(self._quit('gellhornsuper', [None, D, W], 2)[0], 'unclear')

    def test_a_quit_race_on_the_page(self):
        b, _ = T.apply(save(), pick('mudclub'))
        s = fl.Save(b)
        t = s.text(A.SCRIPT_PERSISTENT)
        s.set_text(A.SCRIPT_PERSISTENT, T._set_int(t, json.loads(t), MUD['races'][0][0], T.DNF - (1 << 32))[0])
        b = s.build()
        mud = T.read(b)['tracks'][0]
        self.assertEqual((mud['available'], mud['done'], mud['won']), (True, True, 8))
        self.assertEqual([(r['place'], r.get('last')) for r in mud['races']], [('first', 'dnf')] + [('first', None)] * 7)
        self.assertEqual(T.apply(b, pick('mudclub')), (b, []))

    def test_a_race_quit_and_never_won(self):
        b = save(odd=())
        s = fl.Save(b)
        t = s.text(A.SCRIPT_PERSISTENT)
        s.set_text(A.SCRIPT_PERSISTENT, T._set_int(t, json.loads(t), MUD['races'][0][0], T.DNF - (1 << 32))[0])
        b = s.build()
        mud = T.read(b)['tracks'][0]
        self.assertEqual((mud['available'], mud['done'], mud['races'][0]['place']), (True, False, 'dnf'))
        out, _ = T.apply(b, pick('mudclub'))
        self.assertTrue(T.read(out)['tracks'][0]['done'])
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), 8)

    def test_only_the_time(self):
        b = save(pools=ALL, odd=((LONG, 296020),))
        out, _ = T.apply(b, {'experimental': True, 'times': {'longloopccw': 1000}})
        self.assertEqual([synth.stats_of(x).value('uniqueraceswon') for x in (b, out)], [2, 2])
        self.assertEqual(synth.sections(out)[A.POOLS], synth.sections(b)[A.POOLS])
        self.assertEqual(T._held(fl.Save(out)), {**T._held(fl.Save(b)), LONG: 1000})
        for t in ({'longloopccw': 0}, {'longloopccw': True}, {'mudclub': 5000}, {}):
            with self.assertRaisesRegex(fl.FeatureError, 'bad_request'):
                T.apply(b, {'experimental': True, 'times': t})
        with self.assertRaisesRegex(fl.FeatureError, 'not_offered'):
            T.apply(save(pools=ALL), {'experimental': True, 'times': {'longloopccw': 5000}})

    def test_refused(self):
        for choice, code in (({'tracks': ['mudclub']}, 'unverified'), (pick(), 'bad_request'), (pick('vc'), 'bad_request'), ({'experimental': True, 'tracks': 'mudclub'}, 'bad_request')):
            with self.assertRaisesRegex(fl.FeatureError, code):
                T.apply(save(), choice)

    def test_after_complete_on_the_races_line(self):
        b, _ = A.apply(save(), {'lines': ['races'], 'level': 'full', 'unverified_ok': True})
        before = synth.stats_of(b).value('uniqueraceswon')
        out, _ = savedit.apply(b, {'completion': {'trackRaces': pick('mudclub', 'gellhornboone')}})
        self.assertEqual(synth.stats_of(out).value('uniqueraceswon'), before)
        self.assertTrue(all(t['done'] for t in T.read(out)['tracks'] if t['available']))


if __name__ == '__main__':
    unittest.main()
