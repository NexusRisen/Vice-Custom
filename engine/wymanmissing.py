# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The cars Wyman never finished ('wymanMissing'), shown by storyfixes.py in the Completion tab. Experimental.

WHAT IT IS FOR (GitHub #298 and #827, zondazar)
  Wyman's Classic Car Collection can stop for good on "Building the ..." and "Wait for a message", although every shell
  is scanned. The cars he still owes never come. wymancars.py can't help there: it brings back a car that was sold or
  registered, and these have no entry at all.

WHERE IT LIVES (zondazar's save, launch-model PS5, 14.42, 25 Dec 2026)
  Each car is an objective of ScriptAmbientObjective (wymancars.py). His save had the Transgressor and the Riata and no
  row for the other three, with all 15 shells scanned in play.

WHAT WAS TESTED (zondazar, PS5)
  He gave the Mamba GT and the Kit Car a row like the Riata's (Flags 0, State 2, the same time) and a place on the active
  list. Both stood in the yard and could be registered, and the game then set them to Flags 65 / State 3 itself. The
  Deviant came the same way. The Collections page didn't tick them, so he set their three collectibles to (1, 5), as the
  game has it for a car it handed out itself. The map still says "Building the Mamba GT": where the mission keeps its
  stage isn't known, and this doesn't touch it.

WHAT IT WRITES
  For every car without a row: the row, copied from a car the save has; its place on the active list (wymancars._place);
  and its tick on the Collections page, unless it has one. Nothing else.

WHEN IT IS OFFERED
  At least one car is there (the row to copy), one or more are missing, and all 15 shells are scanned. With shells left
  the mission still goes on, and the way to the cars is to scan them.
"""
import json
from collections import Counter

import collectibles2 as C
import featurelib as fl
import wymancars as W
from moseslist import INNER, K_ACTIVE, K_ALL, K_FLAGS, K_ID, K_STATE, K_TIME, SCRIPT, SEC, _id

KEY = 'wymanMissing'
NAME = 'Wyman never finishes his other cars'
TICK = {0x24c1e12e: 'transgressor', 0x5cedb317: 'riata', 0x6644ef53: 'mamba', 0x16022cf2: 'kitcar', 0x874e48b8: 'deviant'}
TICKED = (1, C.DONE)                               # as the game marks a car the player got from him


def _look(s):
    """(state, the missing cars, the objectives' payload) or None when a section isn't there or laid out as known."""
    got = W._look(s)
    if got is None:
        return None
    state, gone, yard, p = got
    if state in ('not_reached', 'unknown'):
        return state, [], p
    missing = [c for c in W.ORDER if c not in gone and c not in yard]
    if not missing:
        return 'done', [], p
    try:
        tabs = C._tables(s.text(C.SEC))
    except (fl.money.SaveError, fl.FeatureError, ValueError, KeyError, IndexError):
        return None
    if C._found(tabs, 'U', C.WYMAN_SHELLS_ALL)[0] < len(C.WYMAN_SHELLS_ALL):
        return 'shells', missing, p
    return 'stuck', missing, p


def read_fix(s):
    """This entry of storyfixes.read(), or None when the save can't be read for it."""
    got = _look(s)
    if got is None:
        return None
    state, missing, _ = got
    return {'key': KEY, 'name': NAME, 'state': state, 'canFix': state == 'stuck', 'status': 'reported',
            'missing': [W.CARS[c] for c in missing]}


def _objectives(t, want, missing):
    """The section's text with a row and a place on the active list for every missing car; want follows along."""
    path = (SCRIPT, fl.key(SEC), INNER)
    active = [_id(e[K_ID]) for e in want[K_ACTIVE]]
    times = Counter(e[K_TIME] for e in want[K_ALL] if _id(e[K_ID]) in active)
    model = next(n for n, e in enumerate(want[K_ALL]) if _id(e[K_ID]) in W.CARS)
    when = times.most_common(1)[0][0] if times else want[K_ALL][model][K_TIME]
    new = {K_TIME: when, K_FLAGS: W.YARD[0], K_STATE: W.YARD[1]}
    for car in missing:
        arr, _ = fl.walk(t, *path, K_ACTIVE)
        els = fl.elements(t, arr)
        at = W._place(active, car)
        rec = b'{"%s":{"$data":"0x%08x"},"%s":0}' % (K_ID.encode(), car, W.K_BITS.encode())
        if not els:
            t = fl.splice(t, arr + 1, arr + 1, rec)
        elif at < len(els):
            t = fl.splice(t, els[at][0], els[at][0], rec + b',')
        else:
            t = fl.splice(t, els[-1][1], els[-1][1], b',' + rec)
        active.insert(at, car)
        want[K_ACTIVE].insert(at, {K_ID: {'$data': '0x%08x' % car}, W.K_BITS: 0})
        arr, _ = fl.walk(t, *path, K_ALL)
        els = fl.elements(t, arr)
        a, z = els[model]
        row = bytes(t[a:z])
        for k, v in ((K_ID, b'{"$data":"0x%08x"}' % car), *((k, b'%d' % v) for k, v in new.items())):
            vs, ve = fl.member(row, 0, k)
            row = fl.splice(row, vs, ve, v)
        t = fl.splice(t, els[-1][1], els[-1][1], b',' + row)
        want[K_ALL].append({**want[K_ALL][model], K_ID: {'$data': '0x%08x' % car}, **new})
    if json.loads(t)[SCRIPT][fl.key(SEC)][INNER] != want:
        raise fl.FeatureError('verify_failed')
    return t


def _ticks(t, missing):
    """The Collectibles text with the missing cars ticked; one that has any mark already keeps it."""
    tabs, edits = C._tables(t), {}
    for car in missing:
        at = tabs['U']['pos'].get(C.WYMAN[TICK[car]] & C.M32)
        if not at:
            raise fl.FeatureError('layout_changed')
        if any(C._entry(tabs, 'U', at[0])):
            continue
        for col, v in zip(C.COLS['U'][1:], TICKED):
            edits.setdefault(('U', col), {})[at[0]] = b'%d' % v
    return C._write(t, tabs, edits) if edits else t


def apply(b):
    """-> (new bytes, log). Puts every car Wyman still owes in his yard; no change when none is missing.
    'fix_not_applicable' (detail: the state) otherwise, 'verify_failed' if the read-back finds anything else changed."""
    s = fl.Save(b)
    got = _look(s)
    if got is None:
        raise fl.FeatureError('layout_changed')
    state, missing, want = got
    if state == 'done':
        return b, []
    if state != 'stuck':
        raise fl.FeatureError('fix_not_applicable', detail=state)
    new = {SEC: _objectives(s.text(SEC), want, missing), C.SEC: _ticks(s.text(C.SEC), missing)}
    for sec, t in new.items():
        s.set_text(sec, t)
    out = s.build()
    s0, s2 = fl.Save(b), fl.Save(out)
    at = {s0.index(sec): t for sec, t in new.items()}
    if [e[0] for e in s0.ents] != [e[0] for e in s2.ents] or len(s0.secs) != len(s2.secs) \
            or any(y != at.get(n, x) for n, (x, y) in enumerate(zip(s0.secs, s2.secs))) or _look(s2)[0] != 'done':
        raise fl.FeatureError('verify_failed')
    return out, [{'what': 'story_fix', 'fix': KEY, 'label': 'Story fix: ' + NAME, 'name': NAME,
                  'cars': [W.CARS[c] for c in missing], 'from': 'missing', 'to': 'in the yard'}]
