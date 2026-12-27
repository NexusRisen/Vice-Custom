# Vice Custom - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Story fix "VCIA Takedown softlock after Restart Mission" ('vciaTakedown'), shown by storyfixes.py.

THE PROBLEM (Chapter 4, air_final)
  If the player hits Restart Mission from the pause menu late in VCIA Takedown (past the scripted deaths) and then
  saves, the game rolls the mission back but leaves the heist's five characters in CodeSaveBlock PersChars (56e4cf96)
  DeathInfos (24447d1b). From then on Nate never spawns at the start of the mission and the story softlocks.

WHAT IT WRITES (one section, nothing else)
  Removes only the matching heist character records (nate, raina, karim, francisco_delgado, kordell_grant) from
  PersChars DeathInfos, leaving every other DeathInfos record and every other section byte-for-byte identical.
  Only offered when Chapter 4 is in progress, air_final (0x360a9f27) is not completed in ScriptGameCompletion,
  and at least one of the five characters is present in DeathInfos.
"""
import json

import featurelib as fl
import socialposts

KEY = 'vciaTakedown'
NAME = 'VCIA Takedown softlock (Nate won’t spawn)'

SEC_PERS = 0x56e4cf96                   # CodeSaveBlock -> PersChars
K_DEATH_INFOS = '$0x24447d1b'           # DeathInfos array
K_CHAR_NAME = '$0xd8469403'             # PersCharName field inside each DeathInfos record
AIR_FINAL = 0x360a9f27                  # ScriptGameCompletion record for VCIA Takedown (air_final)

# Five heist characters left in DeathInfos by Restart Mission during VCIA Takedown
VCIA_CHARS = {
    0x0c5b75fb: 'Nate',
    0x24fb352a: 'Raina',
    0xdb158746: 'Karim',
    0x3a5a51d5: 'Francisco Delgado',
    0x873c07c8: 'Kordell Grant',
}


def _char_id(val):
    if isinstance(val, dict) and isinstance(val.get('$data'), str):
        return int(val['$data'], 16)
    if isinstance(val, int):
        return val & 0xffffffff
    raise ValueError('bad_char_id')


def _death_infos(s):
    """Return list of PersCharName ints in PersChars DeathInfos, or None if unreadable."""
    try:
        doc = json.loads(s.text(SEC_PERS))
        arr = doc[fl.CODE][fl.key(SEC_PERS)][K_DEATH_INFOS]
        if not isinstance(arr, list):
            return None
        return [_char_id(e[K_CHAR_NAME]) for e in arr]
    except (fl.money.SaveError, ValueError, KeyError, IndexError, TypeError):
        return None


def _look(s):
    """Return (state, dead_names) or None when PersChars cannot be read."""
    deaths = _death_infos(s)
    if deaths is None:
        return None
    records = socialposts._records(s)
    if records is not None and AIR_FINAL in records:
        return 'done', []
    stuck_ids = [cid for cid in deaths if cid in VCIA_CHARS]
    if not stuck_ids:
        ch = socialposts.chapter(s)
        if ch and ch[0] < 4:
            return 'not_reached', []
        return 'clear', []
    ch = socialposts.chapter(s)
    if ch and ch[0] != 4:
        return 'not_reached', []
    names = [VCIA_CHARS[cid] for cid in dict.fromkeys(stuck_ids)]
    return 'stuck', names


def read_fix(s):
    """This fix's entry for storyfixes.read(), or None when PersChars isn't readable."""
    got = _look(s)
    if got is None:
        return None
    state, dead_names = got
    return {
        'key': KEY,
        'name': NAME,
        'state': state,
        'canFix': state == 'stuck',
        'status': 'experimental',
        'deadChars': dead_names,
    }


def _splice_remove(t):
    """Remove all VCIA_CHARS records from PersChars DeathInfos via exact byte splicing."""
    arr_s = fl.walk(t, fl.CODE, fl.key(SEC_PERS), K_DEATH_INFOS)[0]
    els = fl.elements(t, arr_s)
    drop_idx = [i for i, (a, z) in enumerate(els) if _char_id(json.loads(t[a:z])[K_CHAR_NAME]) in VCIA_CHARS]
    if not drop_idx:
        return t
    # Remove from back to front so earlier indices/spans stay valid
    for i in reversed(drop_idx):
        arr_s = fl.walk(t, fl.CODE, fl.key(SEC_PERS), K_DEATH_INFOS)[0]
        els = fl.elements(t, arr_s)
        a, z = els[i]
        if len(els) == 1:
            t = fl.splice(t, a, z, b'')
        elif i < len(els) - 1:
            t = fl.splice(t, a, els[i + 1][0], b'')
        else:
            t = fl.splice(t, els[i - 1][1], z, b'')
    return t


def apply(b):
    """-> (new bytes, log). Removes stuck VCIA Takedown heist characters from PersChars DeathInfos."""
    s = fl.Save(b)
    got = _look(s)
    if got is None:
        raise fl.FeatureError('layout_changed')
    state, dead_names = got
    if state == 'clear':
        return b, []
    if state != 'stuck':
        raise fl.FeatureError('fix_not_applicable', detail=state)

    orig_text = s.text(SEC_PERS)
    expected = json.loads(orig_text)
    arr = expected[fl.CODE][fl.key(SEC_PERS)][K_DEATH_INFOS]
    expected[fl.CODE][fl.key(SEC_PERS)][K_DEATH_INFOS] = [e for e in arr if _char_id(e[K_CHAR_NAME]) not in VCIA_CHARS]

    new_text = _splice_remove(orig_text)
    if json.loads(new_text) != expected:
        raise fl.FeatureError('verify_failed')

    s.set_text(SEC_PERS, new_text)
    out = s.build()
    s0, s2 = fl.Save(b), fl.Save(out)
    changed_idx = s0.index(SEC_PERS)
    if [e[0] for e in s0.ents] != [e[0] for e in s2.ents] or len(s0.secs) != len(s2.secs) \
            or any(y != (new_text if n == changed_idx else x) for n, (x, y) in enumerate(zip(s0.secs, s2.secs))):
        raise fl.FeatureError('verify_failed')
    after = _look(s2)
    if not after or after[0] != 'clear':
        raise fl.FeatureError('verify_failed')

    log = [{
        'what': 'story_fix',
        'fix': KEY,
        'label': 'Story fix: ' + NAME,
        'name': NAME,
        'from': ', '.join(dead_names),
        'to': 'cleared',
    }]
    return out, log
