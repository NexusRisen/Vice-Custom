import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth
import test_storyfixes as fixtures
import featurelib as fl
import missions
import nextmission as n
import savedit
import socialposts
import storyfixes as flow
import tasks


def sample(version=4099, extra=(), flag=256):
    ids = []
    for m in missions.MISSIONS:
        if m['id'] == 'bil_preci':
            break
        if m['chapter'] == 5 and not m['optional']:
            ids.extend(p['records'][0] for p in m['parts'])
    stats = synth.stats_section([
        ('int32', 0x702d5a0c, 0, 'story000', 123),
        ('u8', 0x88b7a27f, 0, n.CURRENT, 0),
        ('float', 0xd3526971, 0xae6e9c22, 'story000', tasks.percent_for(len(ids))),
        ('float', 0xd3526971, 0, 'story000', 40.0)])
    disc = {'$0xe7c7e525': [{'$0xacec22be': n.ref(n.CURRENT), '$0x56df0684': flag}],
            '$0x84a65919': [n.ref(n.CURRENT)]}
    commands = [(i, 1, 0) for i in n.REMOVE] + [(12, 3, 8)] + list(extra)
    return synth.container([
        (fl.STATS, stats),
        (socialposts.SEC_TAGS, fixtures.tags_section(5, 4)),
        (flow.SEC, fixtures.flow_section(commands, [123], version)),
        (tasks.SEC_COMPLETION, fixtures.completion_section(ids)),
        (n.DISCOVERY, n.encode({fl.CODE: {fl.key(n.DISCOVERY): disc}})),
        (0x12345678, b'{}')])


class Advance(unittest.TestCase):
    def test_one_step(self):
        data = sample()
        self.assertIn(n.KEY, [f['key'] for f in flow.read(data)['fixes']])
        out, log = savedit.apply(data, {'completion': {'storyFixes': {n.KEY: True}}})
        self.assertEqual(missions.read(out)['upNext'], 'bil_pent')
        self.assertEqual(fl.Save(out).text(0x12345678), b'{}')
        cmds, nodes = fixtures.lists(out)
        self.assertEqual(set(cmds), {(12, 3, 8), (0xe912df0b, 1, 0), (0x79791cd0, 1, 0)})
        self.assertEqual(set(nodes), {123} | n.FINISH)
        self.assertEqual(fl.Stats(fl.Save(out).text(fl.STATS)).value(0x88b7a27f, owner=n.CURRENT), 1)
        with self.assertRaises(fl.FeatureError):
            n.apply(out)

    def test_refuse_unrecognized_state(self):
        for data in (sample(version=1), sample(flag=0), sample(extra=[(n.OTHER, 1, 0)]),
                     sample(extra=[(0x94173328, 1, 0)]), fixtures.save()):
            self.assertIsNone(n.preview(fl.Save(data)))
            with self.assertRaises(fl.FeatureError):
                flow.apply(data, {n.KEY: True})

    def test_no_combined_fix(self):
        with self.assertRaises(fl.FeatureError):
            flow.apply(sample(), {n.KEY: True, 'raulCall': True})

    def test_read_back(self):
        data = sample()
        with patch.object(fl.Save, 'build', return_value=data):
            with self.assertRaisesRegex(fl.FeatureError, 'verify_failed'):
                n.apply(data)


if __name__ == '__main__':
    unittest.main()
