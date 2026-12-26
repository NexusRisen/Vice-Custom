"""moseslost (Story fixes, experimental, GitHub #699): reopens any lost Moses vehicle job in three
sections: its time and the active list (ScriptAmbientObjective), StateFlags and the two Discovery lists, and its
completion record. Every other value and section stay as they were; every other state is refused."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import moseslist as ML
import moseslost as M
import savedit
import storyfixes as F
import test_storyfixes as TS

OTHER_ID = 0xc2019d83
CAR = 0xc655f1b7                                                 # the Yosemite 1500 job
DONE, FAILED, OPEN = (65, 3), (70, 0), (0, 2)


def jobs(job=CAR):
    """All seven over, only `job` failed."""
    return tuple(FAILED if j == job else DONE for j in ML.JOBS)


def _ao_base(j, lst=ML.OPEN, active=None, ltime=200000):
    rows = [b'{"$0xe30a73b2":{"$data":"0x%08x"},"$0xa7840733":176792,"$0x4b621302":0,"$0x53261866":2}' % i
            for i in (0x11111111, 0x22222222)]
    for idx, (job_id, st) in enumerate(zip(ML.JOBS, j)):
        if st is not None:
            rows.append(b'{"$0xe30a73b2":{"$data":"0x%08x"},"$0xa7840733":%d,"$0x4b621302":%d,"$0x53261866":%d}' %
                        (job_id, 100000 + idx * 1000, st[0], st[1]))
    if lst is not None:
        rows.append(b'{"$0xe30a73b2":{"$data":"0x%08x"},"$0xa7840733":%d,"$0x4b621302":%d,"$0x53261866":%d}' %
                    (ML.LIST, ltime, lst[0], lst[1]))
    if active is None:
        active = [OTHER_ID] + ([ML.LIST] if lst == ML.OPEN else []) + [job_id for job_id, st in zip(ML.JOBS, j) if st == OPEN]
    act = [b'{"$0xe30a73b2":{"$data":"0x%08x"},"$0xbf79dde4":0}' % i for i in active]
    return b'{"$0x24d043f2":{"$0x86572177":{"$0x45a134ec":{"$0xaf556d70":[%s],"$0x94a3467d":[%s]}}}}' % (b','.join(rows), b','.join(act))


def ao_section(j, **kw):
    return _ao_base(j, **kw)


def _refs(ids):
    return ','.join('{"$data":"0x%08x"}' % i for i in ids)


def disc_section(job=CAR, flag=192, found=(), order=()):
    states = ','.join('{"$0xacec22be":{"$data":"0x%08x"},"$0x56df0684":%d}' % x
                      for x in ((OTHER_ID, 128), (job, flag), (ML.LIST, 64)))
    return ('{"$0x7a47cb05":{"$0x940e954d":{"$0x78807d00":[%s],"%s":[%s],"$0x84a65919":[%s]}}}'
            % (_refs((OTHER_ID,) + found), M.K_FLAGSTATE, states, _refs((OTHER_ID,) + order))).encode()


def done_section(job=CAR, record=True):
    ids = [(OTHER_ID, 1)] + ([(job, 2)] if record else []) + [(next(j for j in ML.JOBS if j != job), 2)]
    r = ','.join('{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":%d}' % x for x in ids)
    return ('{"$0x24d043f2":{"$0x5299e475":{"$0x45a134ec":{"$0x7ed0c5af":[%s]}}}}' % r).encode()


def save(job=CAR, ao=None, disc=None, done=None):
    s = fl.Save(TS.save())
    secs = [(e[0], t) for e, t in zip(s.ents, s.secs) if e[0] not in M.SECTIONS]
    secs += [(ML.SEC, ao or ao_section(jobs(job))), (M.SEC_DISC, disc or disc_section(job)),
             (M.SEC_DONE, done or done_section(job))]
    return synth.container(secs)


def fix(b, key=M.KEY):
    return next((f for f in F.read(b)['fixes'] if f['key'] == key), None)


def doc(b, sec):
    return M._payload(json.loads(fl.Save(b).text(sec)), sec)


def ident(e, k):
    return int(e[k]['$data'], 16)


class Read(unittest.TestCase):
    def test_stuck(self):
        f = fix(save())
        self.assertEqual((f['state'], f['canFix'], f['status']), ('stuck', True, 'experimental'))

    def test_states(self):
        seven = (DONE,) * 7
        for kw, want in [
                (dict(ao=ao_section(seven, lst=(0, 0))), 'done'),
                (dict(ao=ao_section((DONE, OPEN) + (None,) * 5)), 'open'),
                (dict(ao=ao_section((None,) * 7, lst=None)), 'not_reached'),
                (dict(ao=ao_section(jobs(), lst=(0, 0))), 'unknown'),                        # the list closed
                (dict(ao=ao_section(jobs()[:6] + (OPEN,))), 'unknown'),                   # a job still open
                (dict(ao=ao_section(jobs()[:6] + (FAILED,))), 'unknown'),                 # two lost jobs
                (dict(ao=ao_section(jobs(), active=[OTHER_ID, ML.LIST, CAR])), 'unknown'),   # half reopened
                (dict(disc=disc_section(flag=128)), 'unknown'),
                (dict(disc=disc_section(found=(CAR,))), 'unknown'),
                (dict(disc=disc_section(order=(CAR,))), 'unknown'),
                (dict(done=done_section(record=False)), 'unknown')]:
            with self.subTest(want=want, kw=list(kw)):
                f = fix(save(**kw))
                self.assertEqual((f['state'], f['canFix']), (want, False))

    def test_a_save_without_the_sections_has_no_entry(self):
        self.assertIsNone(fix(TS.save()))


class Apply(unittest.TestCase):
    def test_writes_the_three_sections_and_nothing_else(self):
        b = save()
        nb, log = F.apply(b, {M.KEY: True})
        self.assertEqual([(x['fix'], x['objective'], x['from'], x['to']) for x in log], [(M.KEY, 'c655f1b7', 'lost', 'open')])
        ref = {'$data': '0x%08x' % CAR}

        want = doc(b, ML.SEC)
        row = next(e for e in want[ML.K_ALL] if ident(e, ML.K_ID) == CAR)
        row[ML.K_TIME] = 176792                                      # the time the open objectives share
        row[ML.K_FLAGS], row[ML.K_STATE] = OPEN                   # without this the car never appears
        want[ML.K_ACTIVE].append({ML.K_ID: ref, M.K_SINCE: 0})
        self.assertEqual(doc(nb, ML.SEC), want)

        want = doc(b, M.SEC_DISC)
        next(e for e in want[M.K_FLAGSTATE] if ident(e, M.K_LOC) == CAR)[M.K_SF] = 64
        want[M.K_DISCOVERED].append(ref)
        want[M.K_ORDER].append(ref)
        self.assertEqual(doc(nb, M.SEC_DISC), want)

        want = doc(b, M.SEC_DONE)
        want[M.K_RECORDS] = [e for e in want[M.K_RECORDS] if ident(e, M.K_RECORD_ID) != CAR]
        self.assertEqual(doc(nb, M.SEC_DONE), want)

        a, z = fl.Save(b), fl.Save(nb)
        self.assertEqual({e[0] for e, x, y in zip(a.ents, a.secs, z.secs) if x != y}, set(M.SECTIONS))
        self.assertEqual(fix(nb)['state'], 'open')
        self.assertEqual(F.apply(nb, {M.KEY: True}), (nb, []))

    def test_the_list_is_no_longer_offered_to_close(self):
        nb, _ = F.apply(save(), {M.KEY: True})
        self.assertEqual(fix(nb, ML.KEY)['state'], 'running')
        with self.assertRaises(fl.FeatureError):
            F.apply(save(), {M.KEY: True, ML.KEY: True})

    def test_the_record_last_in_its_list(self):
        t = done_section().decode()
        a = '{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":2}' % CAR
        b = '{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":2}' % ML.JOBS[0]
        t = t.replace(a + ',' + b, b + ',' + a).encode()
        nb, _ = F.apply(save(done=t), {M.KEY: True})
        self.assertNotIn(CAR, [ident(e, M.K_RECORD_ID) for e in doc(nb, M.SEC_DONE)[M.K_RECORDS]])

    def test_other_states_are_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(save(ao=ao_section((DONE,) * 7, lst=(0, 0))), {M.KEY: True})
        self.assertEqual((str(e.exception), e.exception.detail), ('fix_not_applicable', 'done'))
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(TS.save(), {M.KEY: True})
        self.assertEqual(str(e.exception), 'layout_changed')

    def test_through_the_edit_engine(self):
        nb, _ = savedit.apply(save(), {'completion': {'storyFixes': {M.KEY: True}}})
        self.assertEqual(fix(nb)['state'], 'open')


class AnyJob(unittest.TestCase):
    def test_every_one_of_the_seven_jobs_is_found(self):
        for job in ML.JOBS:
            with self.subTest(job='%08x' % job):
                b = save(job)
                self.assertEqual((fix(b)['state'], fix(b)['objective']), ('stuck', '%08x' % job))
                nb, log = F.apply(b, {M.KEY: True})
                self.assertEqual(log[0]['objective'], '%08x' % job)
                self.assertIn(job, [ident(e, ML.K_ID) for e in doc(nb, ML.SEC)[ML.K_ACTIVE]])
                self.assertIn(job, [int(e['$data'], 16) for e in doc(nb, M.SEC_DISC)[M.K_DISCOVERED]])
                self.assertNotIn(job, [ident(e, M.K_RECORD_ID) for e in doc(nb, M.SEC_DONE)[M.K_RECORDS]
                                       if e[M.K_TYPE] == 2])
                self.assertEqual(fix(nb)['state'], 'open')


class Page(unittest.TestCase):
    def test_wired_in_ui(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('mosesLostCar:', js)
        self.assertIn("delete sf.mosesLostCar", js)


if __name__ == '__main__':
    unittest.main()
