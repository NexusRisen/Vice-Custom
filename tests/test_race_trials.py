"""Race trials (engine/racetrials.py): one trial's medal and best time."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth
import activities2 as A
import challenges
import featurelib as fl
import racetrials as R
import savedit

GIR, BOONE, AIR = 'gellhornracewayambienttimetrial', fl.hexid(0x751cc590), 'mudclubairtime'
T_GIR, T_BOONE = 0x3740a1c1, 0x6366ba65
AMBROSIA = 0x83bc934e


def save(ints=None, golds=0, ms=217148):
    rows = [('u8', 'highestmedal', c, A.ST, {GIR: 3, 0x751cc590: 3, AIR: 3}.get(c, 0)) for c, _ in A.RACE_CHALLENGES]
    rows += [('u32', 'besttime', GIR, A.ST, ms), ('u32', 'besttime', 0x751cc590, A.ST, 23292), ('u32', 'bestscore', AIR, A.ST, 918),
             ('int32', 'numgoldmedals', 'racechallenges', A.ST, golds), ('float', 'totalprogressmade', 'racechallenges', A.ST, fl.pct32(golds, 10)),
             ('float', 'totalprogressmade', 0, A.ST, 0.0)]
    ints = ints if ints is not None else [(0x11223344, 7), (0x889230e4, 918), (0xc36ba446, 2), (T_GIR, 217148), (0x7cb93563, 2), (T_BOONE, 23292), (0x289f2ec7, 2)]
    ls = [{'$0x6098a50e': {'$data': '0x%08x' % k}, '$0xf4e53011': v} for k, v in ints]
    doc = json.dumps({'$0x24d043f2': {'$0xc5c89169': {'$0x45a134ec': {'$0x0924889d': ls}}}}, separators=(',', ':')).encode()
    return synth.container([(fl.STATS, synth.stats_section(rows)), (challenges.SEC, synth.empty_challenges()), (A.SCRIPT_PERSISTENT, doc)])


def ints(b):
    return [(k, v) for k, v, _, _ in R._ints(synth.sections(b)[A.SCRIPT_PERSISTENT])]


def pick(**trials):
    return {'experimental': True, 'trials': trials}


class Trials(unittest.TestCase):
    def test_every_challenge_has_its_ints_targets_and_name(self):
        self.assertEqual({c for c, _ in A.RACE_CHALLENGES} - {AMBROSIA}, set(A.RACE_MEDAL_INT))
        self.assertEqual(set(R.TARGETS), set(A.RACE_MEDAL_INT))
        self.assertTrue(all(lab for _, lab in R.TRIALS.values()))
        for c, (gold, silver, bronze) in R.TARGETS.items():
            self.assertTrue(gold > silver > bronze if c in R.SCORED else gold < silver < bronze, c)

    def test_ambrosia_is_not_offered_or_raised(self):
        b = save([(0xa12fb8e9, 16000), (0xead62c4b, 2)])
        self.assertNotIn(fl.hexid(AMBROSIA), {t['id'] for t in R.read(b)['trials']})
        with self.assertRaisesRegex(fl.FeatureError, 'bad_request'):
            R.apply(b, pick(**{fl.hexid(AMBROSIA): {'medal': 'gold'}}))

    def test_raise_to_gold_reaches_boone_and_kalaga_on_the_map_but_not_ambrosia(self):
        b = save([(T_BOONE, 23292), (0x289f2ec7, 2), (0x64b79a65, 66623), (0x2f4e0ec7, 2), (0xa12fb8e9, 16000), (0xead62c4b, 2)])
        out, _ = A.apply(b, {'lines': ['racechallenges'], 'level': 'full', 'unverified_ok': True})
        got = dict(ints(out))
        self.assertEqual((got[0x289f2ec7], got[0x2f4e0ec7], got[0xead62c4b]), (3, 3, 2))

    def test_read(self):
        got = {t['id']: t for t in R.read(save())['trials']}
        self.assertEqual((got[GIR]['medal'], got[GIR]['mapMedal'], got[GIR]['time']), ('silver', 'silver', 217148))
        self.assertEqual((got[BOONE]['available'], got[BOONE]['time']), (True, 23292))
        self.assertEqual((got[AIR]['available'], got[AIR]['time'], got[AIR]['score']), (True, None, 918))
        self.assertFalse(got['mudclubdragstrip']['available'])

    def test_gold_and_time_change_all_four_places_and_the_counter(self):
        b = save()
        out, log = R.apply(b, pick(**{GIR: {'medal': 'gold', 'time': 194500}}))
        st = synth.stats_of(out)
        self.assertEqual((st.value('highestmedal', GIR), st.value('besttime', GIR), st.value('numgoldmedals', 'racechallenges')), (4, 194500, 1))
        self.assertAlmostEqual(st.value('totalprogressmade', 'racechallenges'), 10.0, places=4)
        want = [(k, {T_GIR: 194500, 0x7cb93563: 3}.get(k, v)) for k, v in ints(b)]
        self.assertEqual(ints(out), want)
        self.assertEqual(R.apply(out, pick(**{GIR: {'medal': 'gold', 'time': 194500}})), (out, []))
        self.assertTrue(log)

    def test_only_the_time(self):
        out, _ = R.apply(save(), pick(**{BOONE: {'time': 21999}}))
        st = synth.stats_of(out)
        self.assertEqual((st.value('besttime', 0x751cc590), st.value('highestmedal', 0x751cc590), st.value('numgoldmedals', 'racechallenges')), (21999, 3, 0))
        self.assertEqual([(a, b) for a, b in zip(ints(save()), ints(out)) if a != b], [((T_BOONE, 23292), (T_BOONE, 21999))])

    def test_two_trials_with_a_longer_and_a_shorter_number(self):
        out, _ = R.apply(save(), pick(**{GIR: {'time': 99999}, BOONE: {'time': 100000, 'medal': 'bronze'}}))
        self.assertEqual([v for _, v in ints(out)][3:], [99999, 2, 100000, 1])

    def test_the_air_time_score(self):
        out, _ = R.apply(save(), pick(**{AIR: {'medal': 'gold', 'score': 1650}}))
        st = synth.stats_of(out)
        self.assertEqual((st.value('bestscore', AIR), st.value('highestmedal', AIR)), (1650, 4))
        self.assertEqual(ints(out)[1:3], [(0x889230e4, 1650), (0xc36ba446, 3)])

    def test_refused(self):
        cases = ((dict(pick(**{GIR: {'time': 200000}}), experimental=False), 'unverified'), (pick(), 'bad_request'), (pick(nope={'time': 5000}), 'bad_request'),
                 (pick(**{GIR: {'time': 0}}), 'bad_request'), (pick(**{GIR: {'time': True}}), 'bad_request'), (pick(**{GIR: {'medal': 'none'}}), 'bad_request'),
                 (pick(**{GIR: {}}), 'bad_request'), (pick(**{AIR: {'time': 5000}}), 'bad_request'), (pick(**{GIR: {'score': 5}}), 'bad_request'), (pick(**{AIR: {'score': 0}}), 'bad_request'), (pick(mudclubdragstrip={'medal': 'gold'}), 'not_offered'))
        for choice, code in cases:
            with self.subTest(code=code, choice=choice), self.assertRaisesRegex(fl.FeatureError, code):
                R.apply(save(), choice)

    def test_a_time_that_does_not_agree_is_not_offered(self):
        got = {t['id']: t for t in R.read(save(ms=200000))['trials']}
        self.assertIsNone(got[GIR]['time'])

    def test_through_savedit(self):
        self.assertIn('raceTrials', savedit.COMPLETION_KEYS)
        self.assertIn('raceTrials', savedit.COMPLETION_PARTS)
        out, _ = savedit.apply(save(), {'completion': {'raceTrials': pick(**{GIR: {'medal': 'gold'}})}})
        self.assertEqual(dict(ints(out))[0x7cb93563], 3)


if __name__ == '__main__':
    unittest.main()
