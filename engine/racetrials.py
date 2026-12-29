"""Race trials one at a time: a race challenge's medal and best time or score, set by hand (experimental, GitHub #779).

Where they are kept (Xbox story saves, December 2026)
  stats   highestmedal.<challenge> (activities2: 2 bronze, 3 silver, 4 gold) and besttime.<challenge> in ms, or
          bestscore.<challenge> for the Mud Club air time and the two stunt runs
  map     ScriptContentPersistent (c5c89169) 0924889d: the medal int (activities2.RACE_MEDAL_INT: 1 bronze, 2 silver,
          3 gold) and, right before it, the result. The game makes both the first time a trial is finished.
Only a trial whose medal int is in the save is offered, and its result only where the stats and the list agree: nothing is
made up for a trial never finished. The gold medal counter follows the medals, with its part of the 100% figure.
Seen on an Xbox: eight trials set to gold with a new result, kept by the game's own saves; Boone and Mount Kalaga were
looked at on the map and showed gold. Ambrosia isn't offered: nobody has written its medal and looked. Not tested on a PS5.
TARGETS are what a medal takes, from players' guides and not from the game's files: thegameswiki.com/gta6/wiki/
racing-challenges, and games.gg for Mount Kalaga and the stunt runs. The page suggests a result from them; nothing here
refuses one that doesn't fit. One looks wrong: the game gave gold for a Swamp Run of 37.231, where the wiki says 32.
apply: {'experimental': True, 'trials': {id: {'time': ms or 'score': n, 'medal': 'bronze' | 'silver' | 'gold'}}}, either key or both."""
import json

import activities2 as A
import featurelib as fl
import money

FEATURE = 'racetrials'
MEDALS = {'bronze': A.BRONZE, 'silver': A.SILVER, 'gold': A.GOLD}
NAMES = {v: k for k, v in MEDALS.items()}
TIME_MIN, TIME_MAX = 1000, 3599999              # one second to just under an hour, in ms
SCORE_MAX = 99999
SCORED = ('mudclubairtime', 'hamletbackyardbmx', 0x5d16f293)     # bestscore, not besttime
TARGETS = {0x5f1c728d: (20000, 25000, 30000), 0x751cc590: (21000, 32000, 55000), 0x9caae678: (165000, 195000, 240000),
           'gellhornracewayambienttimetrial': (195000, 225000, 255000), 'gellhornracewaydragstrip': (11000, 15000, 20000),
           'mudclubairtime': (1600, 800, 400), 'mudclubhillclimb': (20000, 30000, 60000), 'mudclubswamprun': (32000, 45000, 60000),
           'mudclubdragstrip': (8000, 10000, 12000), 'mountkalagadownhillmtb': (65000, 75000, 85000),
           'hamletbackyardbmx': (3000, 2000, 1000), 0x5d16f293: (3000, 2000, 1000)}    # gold, silver, bronze: at most this time, or at least this score
LABELS = {0x5f1c728d: 'Mud Club oval trial', 0x9caae678: 'Mud Club dirt track trial', 0x751cc590: 'Boone Speedway time trial',
          'mountkalagadownhillmtb': 'Mount Kalaga cycling trial', 'hamletbackyardbmx': 'Hamlet BMX stunt run',
          0x5d16f293: 'Waning Sands motocross stunt run'}


def _id(c):
    return c if isinstance(c, str) else fl.hexid(c)


TRIALS = {_id(c): (c, LABELS.get(c) or lab) for c, lab in A.RACE_CHALLENGES if c in A.RACE_MEDAL_INT}


def _list(t):
    return fl.walk(t, fl.key(0x24d043f2), fl.key(A.SCRIPT_PERSISTENT), fl.key(0x45a134ec), fl.key(0x0924889d))[0]


def _ints(t):
    """[(key, value, start, end)] of the ints list, in file order."""
    out = []
    for x, _ in fl.elements(t, _list(t)):
        vs, ve = fl.member(t, x, fl.key(0xf4e53011))
        out.append((int(json.loads(t[slice(*fl.member(t, x, fl.key(0x6098a50e)))])['$data'], 16), int(t[vs:ve]), vs, ve))
    return out


def _golds(value):
    """How many of the race challenges hold gold themselves; value: a reader or an edit's get."""
    return sum(1 for c, _ in A.RACE_CHALLENGES if (value('highestmedal', c) or 0) >= A.GOLD)


def _key(c):
    return 'score' if c in SCORED else 'time'


def _base(c):
    return 'bestscore' if c in SCORED else 'besttime'


def _find(st, ints):
    """{id: {'medal': (value, start, end), 'time': the same or None, 'ms': n or None}} of the trials that can be set."""
    out = {}
    for i, (c, _) in TRIALS.items():
        at = [n for n, r in enumerate(ints) if r[0] == A.RACE_MEDAL_INT[c]]
        m = st.value('highestmedal', c)
        if len(at) != 1 or at[0] == 0 or m not in NAMES or ints[at[0]][1] not in (1, 2, 3):
            continue
        before, ms = ints[at[0] - 1], st.value(_base(c), c)
        timed = ms is not None and ms > 0 and before[1] == ms
        out[i] = {'medal': ints[at[0]][1:], 'time': before[1:] if timed else None, 'ms': ms if timed else None}
    return out


def read(b):
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    try:
        got = _find(st, _ints(s.text(A.SCRIPT_PERSISTENT)))
    except (money.SaveError, KeyError, TypeError, ValueError):
        got = {}
    return {'feature': FEATURE, 'min': TIME_MIN, 'max': TIME_MAX, 'scoreMax': SCORE_MAX,
            'counted': st.value('numgoldmedals', 'racechallenges') or 0, 'golds': _golds(st.value),
            'trials': [{'id': i, 'label': lab, 'available': i in got, 'medal': NAMES.get(st.value('highestmedal', c)),
                        'mapMedal': NAMES.get(got[i]['medal'][0] + 1) if i in got else None,
                        'time': None, 'score': None, _key(c): got[i]['ms'] if i in got else None,
                        'targets': dict(zip(('gold', 'silver', 'bronze'), TARGETS[c]))}
                       for i, (c, lab) in TRIALS.items()]}


def _check(choice):
    picks = choice.get('trials', {}) if isinstance(choice, dict) else None
    if not isinstance(picks, dict) or set(choice) - {'trials', 'experimental', 'recount'} or set(picks) - set(TRIALS) \
            or choice.get('recount', True) is not True or not (picks or 'recount' in choice):
        raise fl.FeatureError('bad_request')
    for i, p in picks.items():
        k = _key(TRIALS[i][0])
        low, high = (1, SCORE_MAX) if k == 'score' else (TIME_MIN, TIME_MAX)
        if not isinstance(p, dict) or not p or set(p) - {k, 'medal'} or ('medal' in p and p['medal'] not in MEDALS) \
                or (k in p and (type(p[k]) is not int or not low <= p[k] <= high)):
            raise fl.FeatureError('bad_request')
    if choice.get('experimental') is not True:
        raise fl.FeatureError('unverified')
    return picks


def apply(b, choice):
    picks = _check(choice)
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    ed = A.Edit(st)
    t = s.text(A.SCRIPT_PERSISTENT)
    ints = _ints(t)
    got = _find(st, ints)
    writes, log, golds, want = [], [], 0, {r[0]: r[1] for r in ints}
    keys = {r[2]: r[0] for r in ints}
    for i, p in picks.items():
        c, lab = TRIALS[i]
        k = _key(c)
        if i not in got or (k in p and got[i]['time'] is None):
            raise fl.FeatureError('not_offered')
        before = {'medal': NAMES[st.value('highestmedal', c)], k: got[i]['ms']}
        if 'medal' in p:
            old, new = st.value('highestmedal', c), MEDALS[p['medal']]
            golds += (new == A.GOLD) - (old == A.GOLD)
            ed.put('highestmedal', c, A.ST, new, '%s: medal' % lab)
            writes.append((got[i]['medal'], new - 1))
        if k in p:
            ed.put(_base(c), c, A.ST, p[k], '%s: best %s' % (lab, k))
            writes.append((got[i]['time'], p[k]))
        if any(p[q] != before[q] for q in p):
            log.append({'what': 'race_trial', 'trial': i, 'label': lab, 'from': before, 'to': dict(p), 'confidence': 'experimental'})
    changed = [((v, vs, ve), n) for (v, vs, ve), n in writes if v != n]
    for (_, vs, ve), n in sorted(changed, key=lambda w: -w[0][1]):
        t = t[:vs] + b'%d' % n + t[ve:]
        want[keys[vs]] = n
    if golds:
        n = max(0, ed.get('numgoldmedals', 'racechallenges') + golds)
        ed.put('numgoldmedals', 'racechallenges', A.ST, n, 'Race challenge gold medals')
        A._percent(ed, 'racechallenges', n)
    if choice.get('recount'):
        n, old = _golds(ed.get), st.value('numgoldmedals', 'racechallenges') or 0
        if n != old:
            ed.put('numgoldmedals', 'racechallenges', A.ST, n, 'Race challenge gold medals')
            A._percent(ed, 'racechallenges', n)
            log.append({'what': 'race_recount', 'from': old, 'to': n, 'confidence': 'experimental'})
    if not changed and not ed.moved:
        return b, []
    if changed:
        s.set_text(A.SCRIPT_PERSISTENT, t)
    out, log = A.finish(s, st, ed.moved, log, keep=bool(changed))
    o = fl.Save(out)
    now = _ints(o.text(A.SCRIPT_PERSISTENT))
    have = {x['id']: x for x in read(out)['trials']}
    if [r[0] for r in now] != [r[0] for r in ints] or {r[0]: r[1] for r in now} != want \
            or any(have[i][k] != v for i, p in picks.items() for k, v in p.items()) \
            or any('medal' in p and have[i]['mapMedal'] != p['medal'] for i, p in picks.items()):
        raise fl.FeatureError('verify_failed')
    return out, log
