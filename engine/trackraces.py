"""Races marked as won, track by track: Mud Club, Gellhorn, Boone, Animal Crackers and Ambrosia (experimental, GitHub #779).

The same writes as the Hit 'n' Run VC pick (activities2.py): the raceswon rows, the group's counters, the best-finish ints
the map reads and the four places of each race in ContentPools. The ids come from one Xbox player's saves, each compared
with the one before it after a known set of races (21 Dec 2026). 'Complete' on the races line is left as it is.
Which row belongs to which single race is mostly unknown, so a set is written whole. Gellhorn's first four and Boone's two
were new in the same save, so they are one set. The game keeps a place and no time for these races, but for Long Loop CCW
and Basic Loop CCW: those have their best time in ms in the ints list and no place there; their place comes from the pool.
Offered only when every pool is in the save (the game makes it with the track's first race) and the wins the rows and the
ints show agree. An int holds the last result, not the best: a race quit after it was won holds dnf there, and the map still
shows the win (tested on an Xbox with the VC race Port Cruise, #779; not tried on these tracks). So a race also counts as won
when the pools leave no doubt. No cash is written, but the game may add store unlocks afterwards (seen twice on an Xbox).
Seen on an Xbox: mudclub, gellhornboone, gellhornmore, gellhornsuper and animalcrackers were loaded and kept by the game's
own save. longloopccw, ambrosia and the two times haven't been tried on a console. Nothing was tested on a PS5.
apply: {'experimental': True, 'tracks': [ids], 'times': {'longloopccw' or 'gellhornsuper': ms}}, either key or both."""
import json

import activities2 as A
import featurelib as fl
import money

FEATURE = 'trackraces'
MUD, GEL, BOONE, LC, AMB = 'thrillbillymudclubgroup', 'gellhornracewaygroup', 'hamletboonespeedwaygroup', 'lcgroup', 'ambrosiagroup'
# the races' ContentIds by pool; those activities2 has already are taken from there, in its order
MUD_CONTENT = A.MUD_CONTENT + (4811724570658957761, 10185257648005578806, 16784166808144382910, 14320664996387376458, 2239388264970363519)
RALLYCROSS = 17840055136248928344
CCW_POOL_ID, CCW_CONTENT = 0x1f34d7c2, (13025858227868371125, 1055918245373025402, 12782810242465819753)    # Long, then Short and Full in some order
SUPER_POOL_ID, SUPER_CONTENT = 0xb787ddc5, (9575171683640795916, 10369173055453853368, 7835001531331106742)
BOONE_POOL_ID, BOONE_CONTENT = 0x1db1d389, (15138881205248943165, 17791781650385063227)
AMBROSIA_POOL_ID, AMBROSIA_CONTENT = 0x5817eb3f, (13390334994304345520, 4507775264382761673)
DNF = 0xd56f86b2                                # a race that was quit
TIME_MIN, TIME_MAX = 1000, 3599999              # one second to just under an hour, in ms
TRACKS = {
    'mudclub': {
        'label': 'Thrillbilly Mud Club', 'content': ((A.OFFROAD_POOL_ID, MUD_CONTENT),),
        'rows': (0x138ed13e, 0x1545ad16, 0x3bc1fa0e, 0x4849131c, 0x7a88f79b, 0x933828f9, 0xe9bf7da0, 0xff7f818a),
        'races': ((0xf3b0fb25, 'Trash Dash', MUD), (0x1047b452, 'Sludge Rush', MUD), (0xe19ad6f9, 'Dirt Slam', MUD),
                  (0xfd7c8ebc, 'Muck Scramble', MUD), (0x2cc46d4b, 'Hog Hustle', MUD), (0xc5ef1fa2, 'Big Mud', MUD),
                  (0x0e56e76a, 'Skid Loop', MUD), (0xdc1902ef, 'Figure 8 Blitz', MUD))},
    'gellhornboone': {
        'label': 'Gellhorn Raceway and Boone Speedway', 'content': ((A.GELLHORN_POOL_ID, A.GELLHORN_CONTENT), (BOONE_POOL_ID, BOONE_CONTENT)),
        'rows': (0x2c40df1a, 0xbc6ebba5, 0xbf54853b, 0xcd8a21a6, 0xe2b74c00, 0xf600aec8),
        'races': ((0x998aaf1c, 'Gellhorn: Basic Loop', GEL), (0x857486f0, 'Gellhorn: Short Loop', GEL),
                  (0xfd177638, 'Gellhorn: Intermediate Loop CCW', GEL), (0x6a5650b4, 'Gellhorn: Long Loop', GEL),
                  (0x0da211e9, 'Boone: Oval', BOONE), (0x50ed987f, 'Boone: Figure 8', BOONE))},
    'gellhornmore': {
        'label': 'Gellhorn Raceway: Rallycross and two CCW loops',
        'content': ((A.GELLHORN_POOL_ID, (RALLYCROSS,)), (CCW_POOL_ID, CCW_CONTENT[1:])),
        'rows': (0x1759b54c, 0x39ef7a77, 0x8a528867),
        'races': ((0x17a76b0b, 'Rallycross Loop', GEL), (0xcfc91b9c, 'Short Loop CCW', GEL), (0xeb50d2ab, 'Full Loop CCW', GEL))},
    'longloopccw': {
        'label': 'Gellhorn Raceway: Long Loop CCW', 'content': ((CCW_POOL_ID, CCW_CONTENT[:1]),),
        'rows': (0xaad55c3d,), 'races': ((None, 'Long Loop CCW', GEL),), 'time': 0xd0841d0e},
    'gellhornsuper': {
        'label': 'Gellhorn Raceway: supercars', 'content': ((SUPER_POOL_ID, SUPER_CONTENT),),
        'rows': (0x40500734, 0x968b33a9, 0xb9dffa52),
        'races': ((None, 'Basic Loop CCW', GEL), (0xb3206247, 'Intermediate Loop', GEL), (0xa2d1c1aa, 'Full Loop', GEL)), 'time': 0xe1ecbfe3},
    'ambrosia': {
        'label': 'Ambrosia Raceway: demolition derby', 'content': ((AMBROSIA_POOL_ID, AMBROSIA_CONTENT),),
        'rows': (0xecd5c9f9, 0xfc237a04), 'races': ((0xaf734146, 'Demolition Derby: Oval', AMB), (0xd72fc000, 'Demolition Derby: Figure 8', AMB))},
    'animalcrackers': {
        'label': 'Animal Crackers', 'content': ((A.LC_POOL_ID, A.LC_CONTENT),),
        'rows': (0x063f3aef, 0x2df90ee6, 0x3a97b294, 0x520f3da1, 0x959544ac, 0xa9710164, 0xdc4de70d, 0xf2f6f630),
        'races': ((0x76ead056, 'Grayson: Red Canyon Run', LC), (0x553e0d01, 'Grayson: Farm Tour', LC),
                  (0xe8c6312b, 'Red Shaw: Strip Mine', LC), (0xa9118e7d, 'Red Shaw: Mountainside', LC),
                  (0xe20aa69c, 'Ranchers: Golf Tour', LC), (0x8eb4ffea, 'Ranchers: Log Jam', LC),
                  (0xb560d7e6, 'Big Pine: Wetlands Circuit', LC), (0xaff8c279, 'Big Pine: Landfill', LC))},
}
GROUP = {MUD: 'Thrillbilly Mud Club', GEL: 'Gellhorn Raceway', BOONE: 'Boone Speedway', LC: 'Animal Crackers', AMB: 'Ambrosia Raceway'}
PLACE = {A.FIRST: 'first', A.SECOND: 'second', A.THIRD: 'third', A.FINISHED: 'finished', DNF: 'dnf'}


def _pools(tr):
    return [(p, fl.hexid(p), tr['label'], c) for p, c in tr['content']]        # rows like activities2.RACE_CONTENT


def _held(s):
    rows = json.loads(s.text(A.SCRIPT_PERSISTENT))['$0x24d043f2'][fl.key(A.SCRIPT_PERSISTENT)]['$0x45a134ec']['$0x0924889d']
    return {int(r['$0x6098a50e']['$data'], 16): r['$0xf4e53011'] & fl.M32 for r in rows}


def _won_before(s, have, tr, ints):
    """Whether every raced race of the track has been won, though some ints hold a later result: the pools have a win for
    each. Which ContentId is which race isn't known, so it is all of them or none."""
    raced = [p for p in ints if p is not None]
    if any(p not in have for p, _ in tr['content']) or not any(p != A.FIRST for p in raced):
        return False
    t = s.text(A.POOLS)
    wins = sum(1 for p, contents in tr['content'] for c in contents if (c, A.FIRST) in A._pool_pairs(t, have[p])[0])
    # with a race that has no int, a win could be that one's: only wins for the whole track leave no doubt
    return wins == (len(raced) if tr['races'][0][0] is not None else len(tr['races']))


def _places(s, have, held, tr):
    """[place or None] of a track's races: the ints. The one race without an int (Long or Basic Loop CCW) gets the best
    place in the pools that no other race of the track accounts for, or 'unclear' when they don't fit each other."""
    places = [held.get(k) for k, _, _ in tr['races']]
    timed = tr['races'][0][0] is None
    if _won_before(s, have, tr, places[1:] if timed else places):
        return [A.FIRST if p is not None or (timed and i == 0) else None for i, p in enumerate(places)]
    if not timed:
        return places
    left = []
    for pool, contents in tr['content']:
        pairs = A._pool_pairs(s.text(A.POOLS), have[pool])[0] if pool in have else []
        for c in contents:
            got = {u for x, u in pairs if x == c}
            left.append(next((u for u in (A.FIRST, A.SECOND, A.THIRD, A.FINISHED) if u in got), None))
    for p in places[1:]:
        if p not in left:
            return ['unclear'] + places[1:]
        left.remove(p)
    return left + places[1:]


def _state(s, st, held, have, tr):
    """(available, done, rows not won, races not won) of a track."""
    rows = [r for r in tr['rows'] if not st.value('raceswon', r)]
    places = _places(s, have, held, tr)
    ints = [x for x, p in zip(tr['races'], places) if p != A.FIRST]
    known = all(p is None or p in PLACE for p in places) and ('time' not in tr or TIME_MIN <= held.get(tr['time'], 0) <= TIME_MAX)
    ok = known and all(p in have for p, _ in tr['content']) and all(st.value('raceswon', r) is not None for r in tr['rows'])
    # rows all won and the ints behind: what 'Complete' on the races line leaves (it has no ints for these tracks)
    ok = ok and (not rows or len(rows) == len(ints))
    pairs = _missing(s, tr) if ok else []
    return ok, ok and not rows and not ints and not pairs, rows, ints


def _missing(s, tr):
    t = s.text(A.POOLS)
    return A._race_content(t, _pools(tr), {p for p, _ in tr['content']})[1]


def _race(name, k, place, held):
    """A race for the page; 'last' is its last result when that isn't the win it had before."""
    last = held.get(k) if held and k is not None and place == A.FIRST else A.FIRST
    return dict({'name': name, 'place': PLACE.get(place), 'timed': k is None}, **({'last': PLACE[last]} if last in PLACE and last != A.FIRST else {}))


def read(b):
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    try:
        held, have = _held(s), A._pool_states(s.text(A.POOLS))
    except (money.SaveError, KeyError, TypeError, ValueError):
        held = have = None
    out = []
    for i, tr in TRACKS.items():
        places = [None] * len(tr['races'])
        try:
            ok, done, _, _ = _state(s, st, held, have, tr) if held is not None else (False, False, 0, 0)
            places = _places(s, have, held, tr) if held is not None else places
        except (money.SaveError, KeyError, TypeError, ValueError):
            ok = done = False
        out.append({'id': i, 'label': tr['label'], 'available': ok, 'done': done, 'of': len(tr['races']),
                    'won': sum(1 for r in tr['rows'] if st.value('raceswon', r)),
                    'time': held[tr['time']] if ok and 'time' in tr else None,
                    'races': [_race(n, k, p, held) for (k, n, _), p in zip(tr['races'], places)]})
    return {'feature': FEATURE, 'min': TIME_MIN, 'max': TIME_MAX, 'tracks': out}


def _set_int(t, doc, key, v):
    """The ints text, and the parsed section expected, with one int set."""
    arr = fl.walk(t, fl.key(0x24d043f2), fl.key(A.SCRIPT_PERSISTENT), fl.key(0x45a134ec), fl.key(0x0924889d))[0]
    for x, _ in fl.elements(t, arr):
        if int(json.loads(t[slice(*fl.member(t, x, fl.key(0x6098a50e)))])['$data'], 16) == key:
            vs, ve = fl.member(t, x, fl.key(0xf4e53011))
            t = t[:vs] + b'%d' % v + t[ve:]
            break
    for r in doc['$0x24d043f2'][fl.key(A.SCRIPT_PERSISTENT)]['$0x45a134ec']['$0x0924889d']:
        if int(r['$0x6098a50e']['$data'], 16) == key:
            r['$0xf4e53011'] = v
    return t, doc


def apply(b, choice):
    ids, times = (choice.get('tracks', []), choice.get('times', {})) if isinstance(choice, dict) else (None, None)
    if not isinstance(ids, list) or not isinstance(times, dict) or not (ids or times) or set(choice) - {'tracks', 'times', 'experimental'} \
            or any(not isinstance(i, str) or i not in TRACKS for i in ids) \
            or any(i not in TRACKS or 'time' not in TRACKS[i] or type(v) is not int or not TIME_MIN <= v <= TIME_MAX for i, v in times.items()):
        raise fl.FeatureError('bad_request')
    if choice.get('experimental') is not True:
        raise fl.FeatureError('unverified')
    ids = list(dict.fromkeys(ids))
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    ed = A.Edit(st)
    held, have = _held(s), A._pool_states(s.text(A.POOLS))
    log, total, keys, pools = [], 0, [], []
    for i in ids:
        tr = TRACKS[i]
        ok, done, rows, ints = _state(s, st, held, have, tr)
        if not ok:
            raise fl.FeatureError('not_offered')
        if done:
            continue
        for r in rows:
            ed.put('raceswon', r, A.ST, 1, 'Race %s won' % fl.hexid(r))
            ed.add('racesplayed', r, A.ST, 1, 'Race %s played' % fl.hexid(r))
        if rows:
            for g in dict.fromkeys(x[2] for x in tr['races']):
                n = sum(1 for x in ints if x[2] == g)
                new = sum(1 for x, p in zip(tr['races'], _places(s, have, held, tr)) if x[2] == g and p is None)
                for base, what in (('uniqueraceswon', 'unique races won'), ('raceswon', 'races won'), ('racesplayed', 'races entered'),
                                   ('racescompleted', 'races completed'), ('firstplacereached', 'first places')):
                    if n:
                        ed.add(base, g, A.ST, n, '%s: %s' % (GROUP[g], what))
                if new:
                    ed.add('uniqueracesplayed', g, A.ST, new, GROUP[g] + ': unique races entered')
        total += len(rows)
        keys += [x[0] for x in tr['races'] if x[0] is not None]
        pools += _pools(tr)
        log.append({'what': 'track_races', 'track': i, 'label': tr['label'], 'added': len(rows), 'confidence': 'experimental'})
    for i, v in times.items():
        if not _state(s, st, held, have, TRACKS[i])[0]:
            raise fl.FeatureError('not_offered')
        if held[TRACKS[i]['time']] != v:
            log.append({'what': 'track_time', 'track': i, 'label': TRACKS[i]['label'], 'from': held[TRACKS[i]['time']], 'to': v, 'confidence': 'experimental'})
    if not log:
        return b, []
    if total:
        A._counter(ed, 'races', total)
    expect = {}
    t = s.text(A.POOLS)
    new, added = t, {}
    for row in pools:                           # one row at a time: two tracks can share a pool
        new, more, _ = A._race_content(new, [row], {row[0]})
        for p, v in more.items():
            added.setdefault(p, []).extend(v)
    if new != t:
        expect[A.POOLS] = A._expect_pools(t, added)
        s.set_text(A.POOLS, new)
    t = s.text(A.SCRIPT_PERSISTENT)
    new = A._vc_best(t, keys)
    doc = A._expect_best(t, keys)
    for i, v in times.items():
        new, doc = _set_int(new, doc, TRACKS[i]['time'], v)
    if new != t:
        expect[A.SCRIPT_PERSISTENT] = doc
        s.set_text(A.SCRIPT_PERSISTENT, new)
    out, log = A.finish(s, st, ed.moved, log, keep=bool(expect))
    A._verify_records(out, expect, pools)
    now = {x['id']: x for x in read(out)['tracks']}
    if any(not now[i]['done'] for i in ids) or any(now[i]['time'] != v for i, v in times.items()):
        raise fl.FeatureError('verify_failed')
    return out, log
