"""Unit tests for engine/vciatakedown.py (VCIA Takedown Chapter 4 Restart-Mission softlock fix)."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))

import featurelib as fl
import savedit
import storyfixes as F
import synth
import test_storyfixes as TS
import vciatakedown as VT

OTHER_CHAR_1 = 0x11112222
OTHER_CHAR_2 = 0x33334444
ALL_FIVE = list(VT.VCIA_CHARS.keys())


def pers_section(char_ids):
    recs = ','.join('{"%s":{"$data":"0x%08x"},"$0x99999999":1}' % (VT.K_CHAR_NAME, cid) for cid in char_ids)
    return ('{"%s":{"%s":{"%s":[%s],"$0xabcdef01":[]}}}' % (
        fl.CODE, fl.key(VT.SEC_PERS), VT.K_DEATH_INFOS, recs
    )).encode()


def make_save(char_ids=None, completed_air_final=False):
    records = [VT.AIR_FINAL] if completed_air_final else []
    base = TS.save(records=records)
    s = fl.Save(base)
    secs = [(e[0], t) for e, t in zip(s.ents, s.secs) if e[0] != VT.SEC_PERS]
    if char_ids is not None:
        secs.append((VT.SEC_PERS, pers_section(char_ids)))
    return synth.container(secs)


def find_fix(b):
    return next((f for f in F.read(b)['fixes'] if f['key'] == VT.KEY), None)


class VciaTakedownTests(unittest.TestCase):
    def test_detects_stuck_when_heist_chars_in_death_infos(self):
        b = make_save([OTHER_CHAR_1] + ALL_FIVE + [OTHER_CHAR_2])
        f = find_fix(b)
        self.assertIsNotNone(f)
        self.assertEqual((f['state'], f['canFix'], f['status']), ('stuck', True, 'experimental'))
        self.assertEqual(len(f['deadChars']), 5)
        self.assertIn('Nate', f['deadChars'])

    def test_removes_only_five_heist_chars_and_keeps_others_byte_exact(self):
        b = make_save([OTHER_CHAR_1] + ALL_FIVE + [OTHER_CHAR_2])
        nb, log = F.apply(b, {VT.KEY: True})
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]['fix'], VT.KEY)
        self.assertEqual(log[0]['to'], 'cleared')

        # Only PersChars changed
        s0, s2 = fl.Save(b), fl.Save(nb)
        changed = {e[0] for e, x, y in zip(s0.ents, s0.secs, s2.secs) if x != y}
        self.assertEqual(changed, {VT.SEC_PERS})

        # Other DeathInfos entries remain untouched
        doc = json.loads(s2.text(VT.SEC_PERS))
        rem = [VT._char_id(e[VT.K_CHAR_NAME]) for e in doc[fl.CODE][fl.key(VT.SEC_PERS)][VT.K_DEATH_INFOS]]
        self.assertEqual(rem, [OTHER_CHAR_1, OTHER_CHAR_2])

        # Re-reading shows clear and re-applying is a no-op
        f2 = find_fix(nb)
        self.assertEqual((f2['state'], f2['canFix']), ('clear', False))
        self.assertEqual(F.apply(nb, {VT.KEY: True}), (nb, []))

    def test_removes_when_only_vcia_chars_present_leaving_empty_array(self):
        b = make_save(ALL_FIVE)
        nb, _ = F.apply(b, {VT.KEY: True})
        doc = json.loads(fl.Save(nb).text(VT.SEC_PERS))
        self.assertEqual(doc[fl.CODE][fl.key(VT.SEC_PERS)][VT.K_DEATH_INFOS], [])

    def test_refuses_when_air_final_already_completed(self):
        b = make_save(ALL_FIVE, completed_air_final=True)
        f = find_fix(b)
        self.assertEqual((f['state'], f['canFix']), ('done', False))
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(b, {VT.KEY: True})
        self.assertEqual((str(e.exception), e.exception.detail), ('fix_not_applicable', 'done'))

    def test_through_savedit_apply(self):
        b = make_save([OTHER_CHAR_1, ALL_FIVE[0]])
        nb, _ = savedit.apply(b, {'completion': {'storyFixes': {VT.KEY: True}}})
        self.assertEqual(find_fix(nb)['state'], 'clear')


if __name__ == '__main__':
    unittest.main()
